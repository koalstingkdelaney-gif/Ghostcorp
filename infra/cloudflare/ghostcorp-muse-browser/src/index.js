export { BrowserSessionGate } from './browser-session.js';

import {
  base64ToBytes,
  decryptCredential,
  encryptCredential,
  generatePassword,
  normaliseOrigin,
  validatePageUrl,
} from './vault.js';

const API_PREFIX = '/api/muse/v1';
const MAX_BODY_BYTES = 8192;
const ID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

function json(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      'content-type': 'application/json; charset=utf-8',
      'cache-control': 'no-store, private',
      'pragma': 'no-cache',
      'x-content-type-options': 'nosniff',
      'referrer-policy': 'no-referrer',
    },
  });
}

function constantTimeEqual(left, right) {
  if (typeof left !== 'string' || typeof right !== 'string' || left.length !== right.length) return false;
  let difference = 0;
  for (let index = 0; index < left.length; index += 1) {
    difference |= left.charCodeAt(index) ^ right.charCodeAt(index);
  }
  return difference === 0;
}

async function readJson(request) {
  const contentType = request.headers.get('content-type') || '';
  if (!contentType.toLowerCase().startsWith('application/json')) {
    throw new TypeError('json_content_type_required');
  }
  const text = await request.text();
  if (new TextEncoder().encode(text).byteLength > MAX_BODY_BYTES) {
    throw new RangeError('request_too_large');
  }
  try {
    const body = JSON.parse(text);
    if (!body || typeof body !== 'object' || Array.isArray(body)) throw new Error('invalid_body');
    return body;
  } catch {
    throw new TypeError('invalid_json');
  }
}

function requireAuth(request, env) {
  const expected = env.MUSE_BROWSER_OPERATOR_TOKEN || '';
  if (expected.length < 32) return json({ error: 'connector_not_configured' }, 503);
  const supplied = request.headers.get('X-Muse-Browser-Operator-Key') || '';
  if (!constantTimeEqual(supplied, expected)) return json({ error: 'unauthorized' }, 401);
  return null;
}

function requireVault(env) {
  if (!env.CREDENTIALS || !env.VAULT_ENCRYPTION_KEY) {
    throw new Error('vault_not_configured');
  }
  return base64ToBytes(env.VAULT_ENCRYPTION_KEY);
}

async function getCredential(env, id) {
  if (!ID_RE.test(id || '')) throw new TypeError('invalid_credential_id');
  const raw = await env.CREDENTIALS.get(`credential:${id}`);
  if (!raw) return null;
  const record = JSON.parse(raw);
  const key = requireVault(env);
  const payload = await decryptCredential(key, id, record);
  if (payload.origin !== record.origin) throw new Error('credential_origin_mismatch');
  return { id, origin: record.origin, created_at: record.created_at, ...payload };
}

async function callBrowserGate(env, route, body = {}) {
  if (!env.BROWSER_GATE) throw new Error('browser_operator_not_configured');
  const stub = env.BROWSER_GATE.get(env.BROWSER_GATE.idFromName('ghostcorp-owner-browser'));
  const response = await stub.fetch(new Request(`https://browser-gate/${route}`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
  }));
  const result = await response.json().catch(() => ({ error: 'browser_operator_failed' }));
  if (!response.ok) {
    return json({ error: result.error || 'browser_operator_failed' }, response.status);
  }
  return json(result);
}

const OWNER_PANEL_HTML = "<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">\n<meta name=\"referrer\" content=\"no-referrer\">\n<title>GhostCorp Owner Browser</title>\n<style>\n:root{color-scheme:dark;font:16px system-ui,sans-serif;background:#0b1020;color:#eef2ff}\nbody{max-width:680px;margin:8vh auto;padding:24px}\nmain{background:#151d32;border:1px solid #34415d;border-radius:16px;padding:24px}\nh1{margin-top:0}p{color:#c3cce0;line-height:1.5}\nlabel{display:block;margin:18px 0 8px}\ninput{box-sizing:border-box;width:100%;padding:13px;border-radius:8px;border:1px solid #60708c;background:#0d1527;color:white}\nbutton,a.action{display:inline-block;margin-top:14px;padding:12px 16px;border:0;border-radius:8px;background:#b8d2ff;color:#071326;font-weight:700;text-decoration:none;cursor:pointer}\n#result{margin-top:18px;overflow-wrap:anywhere}#result a{color:#b8d2ff}\n.small{font-size:13px;color:#9ba8c0}\n</style>\n</head>\n<body>\n<main>\n<h1>GhostCorp Owner Browser</h1>\n<p>This page opens the private, Cloudflare-hosted browser session. Your computer is only displaying this owner page; website automation runs in Cloudflare.</p>\n<label for=\"operatorKey\">Private operator key</label>\n<input id=\"operatorKey\" type=\"password\" autocomplete=\"off\" spellcheck=\"false\">\n<button id=\"openView\" type=\"button\">Open hosted browser view</button>\n<div id=\"result\" role=\"status\" aria-live=\"polite\"></div>\n<p class=\"small\">The key is used only for this request and is not saved by this page. Live View links are temporary and give control of the signed-in browser. Keep them private.</p>\n</main>\n<script>\nconst keyInput=document.getElementById('operatorKey');\nconst result=document.getElementById('result');\ndocument.getElementById('openView').addEventListener('click',async()=>{\n  const key=keyInput.value;\n  if(key.length<32){result.textContent='Enter the private operator key (at least 32 characters).';return;}\n  result.textContent='Checking the hosted browser session…';\n  try{\n    const response=await fetch('/api/muse/owner/live-view',{method:'POST',headers:{'X-Muse-Browser-Operator-Key':key}});\n    keyInput.value='';\n    const data=await response.json();\n    if(!response.ok)throw new Error(data.error||'Unable to open the browser view.');\n    const view=new URL(data.live_view_url);\n    if(view.protocol!=='https:'||view.hostname!=='live.browser.run')throw new Error('Unexpected Live View host was blocked.');\n    result.replaceChildren();\n    const line=document.createElement('p');\n    line.textContent='Hosted browser ready. The link expires with the session.';\n    const link=document.createElement('a');\n    link.className='action';link.href=view.href;link.target='_blank';link.rel='noopener noreferrer';\n    link.textContent='Open private browser view';\n    result.append(line,link);\n  }catch(error){result.textContent=error.message;}\n});\n</script>\n</body>\n</html>";

function openApi() {
  const secure = [{ MuseBrowserOperatorKey: [] }];
  return {
    openapi: '3.1.0',
    info: {
      title: 'GhostCorp Cloud Browser Operator',
      version: '0.1.0',
      description: 'Private Muse connector for generating encrypted login credentials and using a guarded Cloudflare-hosted browser. Passwords are never returned by the API.',
    },
    servers: [{ url: '/' }],
    components: {
      securitySchemes: {
        MuseBrowserOperatorKey: { type: 'apiKey', in: 'header', name: 'X-Muse-Browser-Operator-Key' },
      },
      schemas: {
        GenerateCredential: {
          type: 'object', additionalProperties: false,
          required: ['origin', 'label', 'username'],
          properties: {
            origin: { type: 'string', format: 'uri', description: 'HTTPS origin only, without a path.' },
            label: { type: 'string', minLength: 1, maxLength: 80 },
            username: { type: 'string', minLength: 1, maxLength: 254 },
          },
        },
        BrowserCredentialAction: {
          type: 'object', additionalProperties: false,
          required: ['credential_id', 'url'],
          properties: {
            credential_id: { type: 'string', format: 'uuid' },
            url: { type: 'string', format: 'uri' },
            confirm_submit: { type: 'boolean', description: 'Must be true for login form submission. Signup is never auto-submitted.' },
          },
        },
      },
    },
    paths: {
      [`${API_PREFIX}/status`]: {
        get: { operationId: 'getCloudBrowserStatus', security: secure, responses: { 200: { description: 'Vault and hosted-browser readiness.' } } },
      },
      [`${API_PREFIX}/credentials/generate`]: {
        post: { operationId: 'generateAndSaveCredential', security: secure, requestBody: { required: true, content: { 'application/json': { schema: { $ref: '#/components/schemas/GenerateCredential' } } } }, responses: { 201: { description: 'Encrypted credential metadata. No password or username is returned.' } } },
      },
      [`${API_PREFIX}/credentials`]: {
        get: { operationId: 'listSavedCredentials', security: secure, responses: { 200: { description: 'Credential IDs, origins and timestamps only.' } } },
      },
      [`${API_PREFIX}/credentials/{credential_id}`]: {
        delete: { operationId: 'deleteSavedCredential', security: secure, parameters: [{ name: 'credential_id', in: 'path', required: true, schema: { type: 'string', format: 'uuid' } }], responses: { 200: { description: 'Credential deleted.' } } },
      },
      [`${API_PREFIX}/browser/signup`]: {
        post: { operationId: 'prepareSignupInHostedBrowser', security: secure, requestBody: { required: true, content: { 'application/json': { schema: { $ref: '#/components/schemas/BrowserCredentialAction' } } } }, responses: { 200: { description: 'Opens a hosted browser, fills matching signup fields and waits for owner review. Does not submit.' } } },
      },
      [`${API_PREFIX}/browser/login`]: {
        post: { operationId: 'loginWithSavedCredential', security: secure, requestBody: { required: true, content: { 'application/json': { schema: { $ref: '#/components/schemas/BrowserCredentialAction' } } } }, responses: { 200: { description: 'Submits the matched login form only with confirm_submit=true.' } } },
      },
      [`${API_PREFIX}/browser/check`]: {
        post: { operationId: 'checkHostedBrowserSession', security: secure, responses: { 200: { description: 'Returns safe page state and a short-lived Live View link.' } } },
      },
      [`${API_PREFIX}/browser/close`]: {
        post: { operationId: 'closeHostedBrowserSession', security: secure, responses: { 200: { description: 'Closes the hosted browser session.' } } },
      },
    },
  };
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === 'GET' && url.pathname === '/owner') {
      return new Response(OWNER_PANEL_HTML, { headers: {
        'content-type': 'text/html; charset=utf-8',
        'cache-control': 'no-store, private',
        'content-security-policy': "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
        'x-content-type-options': 'nosniff',
        'referrer-policy': 'no-referrer',
      } });
    }
    if (request.method === 'GET' && url.pathname === '/health') {
      return json({ service: 'ghostcorp-muse-cloud-browser', status: 'source_ready' });
    }
    if (request.method === 'GET' && url.pathname === `${API_PREFIX.replace('/v1', '')}/openapi.json`) {
      return json(openApi());
    }
    if (request.method === 'OPTIONS') return json({ error: 'method_not_allowed' }, 405);

    const authError = requireAuth(request, env);
    if (authError) return authError;

    try {
      if (request.method === 'POST' && url.pathname === '/api/muse/owner/live-view') {
        return await callBrowserGate(env, 'view');
      }
      if (request.method === 'GET' && url.pathname === `${API_PREFIX}/status`) {
        return json({
          connector: 'ghostcorp-muse-cloud-browser',
          configured: Boolean(env.BROWSER && env.BROWSER_GATE && env.CREDENTIALS && env.VAULT_ENCRYPTION_KEY),
          browser_mode: 'cloud_hosted_only',
          local_computer_required: false,
          password_returned_to_caller: false,
          max_session_seconds: 120,
          reserved_browser_budget_ms_per_utc_day: 540000,
          signup_submission: 'owner_review_required',
        });
      }

      if (request.method === 'POST' && url.pathname === `${API_PREFIX}/credentials/generate`) {
        const body = await readJson(request);
        if (typeof body.label !== 'string' || !body.label.trim() || body.label.length > 80 ||
            typeof body.username !== 'string' || !body.username.trim() || body.username.length > 254) {
          return json({ error: 'invalid_credential_details' }, 400);
        }
        let origin;
        try { origin = normaliseOrigin(body.origin); }
        catch { return json({ error: 'unsafe_origin' }, 400); }
        const key = requireVault(env);
        const id = crypto.randomUUID();
        const createdAt = new Date().toISOString();
        const password = generatePassword(32);
        const encrypted = await encryptCredential(key, id, {
          origin,
          label: body.label.trim(),
          username: body.username.trim(),
          password,
        });
        await env.CREDENTIALS.put(`credential:${id}`, JSON.stringify({
          ...encrypted,
          origin,
          created_at: createdAt,
        }));
        return json({ id, origin, created_at: createdAt, password_saved: true }, 201);
      }

      if (request.method === 'GET' && url.pathname === `${API_PREFIX}/credentials`) {
        if (!env.CREDENTIALS) return json({ error: 'vault_not_configured' }, 503);
        const keys = await env.CREDENTIALS.list({ prefix: 'credential:', limit: 100 });
        const items = [];
        for (const entry of keys.keys || []) {
          const raw = await env.CREDENTIALS.get(entry.name);
          if (!raw) continue;
          const record = JSON.parse(raw);
          items.push({
            id: entry.name.slice('credential:'.length),
            origin: record.origin,
            created_at: record.created_at,
          });
        }
        return json({ items });
      }

      const deleteMatch = url.pathname.match(new RegExp(`^${API_PREFIX}/credentials/([^/]+)$`));
      if (request.method === 'DELETE' && deleteMatch) {
        const id = deleteMatch[1];
        if (!ID_RE.test(id)) return json({ error: 'invalid_credential_id' }, 400);
        await env.CREDENTIALS.delete(`redential:${id}`);
        return json({ deleted: true, id });
      }

      if (request.method === 'POST' && [
        `${API_PREFIX}/browser/signup`,
        `${API_PREFIX}/browser/login`,
      ].includes(url.pathname)) {
        const body = await readJson(request);
        if (!ID_RE.test(body.credential_id || '')) return json({ error: 'invalid_credential_id' }, 400);
        const isLogin = url.pathname.endsWith('/login');
        if (isLogin && body.confirm_submit !== true) {
          return json({ error: 'explicit_login_confirmation_required' }, 400);
        }
        const credential = await getCredential(env, body.credential_id);
        if (!credential) return json({ error: 'credential_not_found' }, 404);
        let pageUrl;
        try { pageUrl = validatePageUrl(body.url, credential.origin); }
        catch { return json({ error: 'page_origin_mismatch' }, 400); }
        return await callBrowserGate(env, 'start', {
          mode: isLogin ? 'login' : 'signup',
          url: pageUrl,
          origin: credential.origin,
          username: credential.username,
          password: credential.password,
        });
      }

      if (request.method === 'POST' && url.pathname === `${API_PREFIX}/browser/check`) {
        return await callBrowserGate(env, 'check');
      }
      if (request.method === 'POST' && url.pathname === `${API_PREFIX}/browser/close`) {
        return await callBrowserGate(env, 'close');
      }
      return json({ error: 'not_found' }, 404);
    } catch (error) {
      if (error instanceof TypeError || error instanceof RangeError) {
        return json({ error: error.message }, 400);
      }
      return json({ error: 'internal_error' }, 500);
    }
  },
};