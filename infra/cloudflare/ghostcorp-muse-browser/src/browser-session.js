import { normaliseOrigin, validatePageUrl } from './vault.js';

const LIFE = 120000, RESERVE = 180000, DAILY_MAX = 540000, SCRIPT_TIMEOUT = 45000;
const json = (data, status = 200) => new Response(JSON.stringify(data), {
  status, headers: {
    'content-type': 'application/json; charset=utf-8',
    'cache-control': 'no-store, private',
    'x-content-type-options': 'nosniff',
    'referrer-policy': 'no-referrer',
  },
});

function makeStartScript(input) {
  const payload = JSON.stringify(input).replace(/</g, '\\u003c');
  return 'async ({ page }) => {' +
    'const p = ' + payload + ';' +
    'await page.goto(p.url,{waitUntil:"domcontentloaded",timeout:30000});' +
    'const users=page.locator(\'input[type="email"]:visible,input[autocomplete="username"]:visible,input[name*="user" i]:visible,input[id*="user" i]:visible\');' +
    'const usernameFieldFound=await users.count()>0;if(usernameFieldFound)await users.first().fill(p.username);' +
    'const pw=page.locator(\'input[type="password"]:visible\');const passwordFieldCount=await pw.count();' +
    'if(!passwordFieldCount)return {pageTitle:await page.title(),pageUrl:page.url(),usernameFieldFound,passwordFieldCount,submitted:false,verificationRequired:false,captchaDetected:false};' +
    'await pw.first().fill(p.password);if(p.mode==="signup"&&passwordFieldCount>1)await pw.nth(1).fill(p.password);' +
    'let submitted=false;if(p.mode==="login")submitted=await pw.first().evaluate(el=>{if(!el.form)return false;el.form.requestSubmit();return true;});' +
    'const verificationRequired=await page.locator(\'input[autocomplete="one-time-code"],input[name*="otp" i],input[id*="otp" i]\').count()>0;' +
    'const captchaDetected=await page.locator(\'iframe[src*="captcha" i],iframe[title*="captcha" i],[class*="captcha" i]\').count()>0;' +
    'return {pageTitle:await page.title(),pageUrl:page.url(),usernameFieldFound,passwordFieldCount,submitted,verificationRequired,captchaDetected};}';
}

const checkScript = 'async ({page})=>({pageTitle:await page.title(),pageUrl:page.url(),verificationRequired:await page.locator(\'input[autocomplete="one-time-code"],input[name*="otp" i],input[id*="otp" i]\').count()>0,captchaDetected:await page.locator(\'iframe[src*="captcha" i],iframe[title*="captcha" i],[class*="captcha" i]\').count()>0})';

function safePageUrl(value, origin) {
  try { const u = new URL(value); if (u.protocol === 'https:' && u.origin === origin) return origin + u.pathname; } catch {}
  return origin;
}

async function readBody(request) {
  const text = await request.text();
  if (new TextEncoder().encode(text).byteLength > 8192) throw new TypeError('request_too_large');
  const body = JSON.parse(text);
  if (!body || typeof body !== 'object' || Array.isArray(body)) throw new TypeError('invalid_request');
  return body;
}

export class BrowserSessionGate {
  constructor(state, env) { this.state = state; this.env = env; }

  async reserveBudget() {
    const id = crypto.randomUUID(), day = new Date().toISOString().slice(0, 10);
    return this.state.storage.transaction(async tx => {
      if (await tx.get('activeSession')) return { error: 'hosted_browser_session_already_active' };
      let usage = await tx.get('dailyUsage');
      if (!usage || usage.day !== day) usage = { day, used_ms: 0 };
      if (usage.used_ms + RESERVE > DAILY_MAX) return { error: 'daily_browser_budget_exhausted' };
      usage.used_ms += RESERVE;
      await tx.put('dailyUsage', usage);
      await tx.put('activeSession', { phase: 'reserved', reservation_id: id, reserved_day: day });
      return { reservationId: id };
    });
  }

  async releaseReservation(id) {
    await this.state.storage.transaction(async tx => {
      const active = await tx.get('activeSession');
      if (!active || active.phase !== 'reserved' || active.reservation_id !== id) return;
      const usage = await tx.get('dailyUsage');
      if (usage && usage.day === active.reserved_day) {
        usage.used_ms = Math.max(0, usage.used_ms - RESERVE);
        await tx.put('dailyUsage', usage);
      }
      await tx.delete('activeSession');
    });
    await this.state.storage.deleteAlarm();
  }

  async fetch(request) {
    if (request.method !== 'POST') return json({ error: 'method_not_allowed' }, 405);
    const route = new URL(request.url).pathname.slice(1);
    try {
      if (route === 'start') return await this.start(await readBody(request));
      if (route === 'check') return await this.check();
      if (route === 'view') return await this.view();
      if (route === 'close') return await this.close(await readBody(request));
      return json({ error: 'not_found' }, 404);
    } catch (error) {
      if (error instanceof TypeError || error instanceof SyntaxError) return json({ error: error.message }, 400);
      return json({ error: 'hosted_browser_unavailable' }, 502);
    }
  }

  async start(input) {
    if (!['signup', 'login'].includes(input.mode) || typeof input.username !== 'string' || !input.username || input.username.length > 254 ||
        typeof input.password !== 'string' || input.password.length < 20 || input.password.length > 128) {
      return json({ error: 'invalid_browser_request' }, 400);
    }
    let origin, url;
    try { origin = normaliseOrigin(input.origin); url = validatePageUrl(input.url, origin); }
    catch { return json({ error: 'unsafe_browser_target' }, 400); }
    if (!this.env.BROWSER) return json({ error: 'cloudflare_browser_binding_missing' }, 503);

    const reservation = await this.reserveBudget();
    if (reservation.error) return json({ error: reservation.error }, reservation.error.includes('active') ? 409 : 429);
    try { await this.state.storage.setAlarm(Date.now() + 90000); }
    catch {
      await this.releaseReservation(reservation.reservationId);
      return json({ error: 'browser_session_gate_unavailable' }, 503);
    }

    let session;
    try {
      const host = new URL(origin).hostname;
      session = await this.env.BROWSER.launch({
        targets: true, keepAlive: LIFE, recording: false,
        guardrails: { allowedDomains: [host, '*.' + host], allowedDomainSets: ['common-cdns'] },
      });
      const target = (session.targets || []).find(item => item.type === 'page');
      if (!session.sessionId || !target?.id) throw new Error('missing_browser_target');
      const response = await this.env.BROWSER.script(makeStartScript({ mode: input.mode, url, username: input.username, password: input.password }), {
        sessionId: session.sessionId, targetId: target.id, library: 'playwright', timeout: SCRIPT_TIMEOUT,
      });
      const body = await response.json().catch(() => ({}));
      if (!response.ok || body.success === false) throw new Error('browser_script_failed');
      const result = body.result || body;
      const active = {
        phase: 'active', reservation_id: reservation.reservationId,
        session_id: session.sessionId, target_id: target.id, origin,
        mode: input.mode, expires_at: new Date(Date.now() + LIFE).toISOString(),
      };
      await this.state.storage.put('activeSession', active);
      await this.state.storage.setAlarm(Date.now() + LIFE);
      let status = input.mode === 'signup' ? 'ready_for_user_review' :
        (result.submitted ? 'login_form_submitted' : 'needs_manual_login_review');
      if (result.verificationRequired || result.captchaDetected) status = 'user_verification_required';
      if (!result.passwordFieldCount) status = 'password_field_not_found';
      return json({
        status, session_id: session.sessionId, origin, page_url: safePageUrl(result.pageUrl, origin),
        page_title: typeof result.pageTitle === 'string' ? result.pageTitle.slice(0, 160) : '',
        username_field_found: Boolean(result.usernameFieldFound),
        password_field_count: Number.isInteger(result.passwordFieldCount) ? result.passwordFieldCount : 0,
        verification_required: Boolean(result.verificationRequired), captcha_detected: Boolean(result.captchaDetected),
        login_form_submitted: input.mode === 'login' && Boolean(result.submitted),
        owner_review_available: true, expires_at: active.expires_at, password_returned: false,
      });
    } catch {
      if (session?.sessionId) {
        try { await this.env.BROWSER.closeSession(session.sessionId); } catch {}
        await this.state.storage.delete('activeSession');
        await this.state.storage.deleteAlarm();
      } else {
        await this.releaseReservation(reservation.reservationId);
      }
      return json({ error: 'hosted_browser_start_failed' }, 502);
    }
  }

  async check() {
    const active = await this.state.storage.get('activeSession');
    if (!active || active.phase !== 'active') return json({ error: 'no_active_browser_session' }, 404);
    if (Date.now() >= Date.parse(active.expires_at)) {
      await this.closeInternal(active);
      return json({ error: 'hosted_browser_session_expired' }, 410);
    }
    const response = await this.env.BROWSER.script(checkScript, {
      sessionId: active.session_id, targetId: active.target_id, library: 'playwright', timeout: 15000,
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok || body.success === false) return json({ error: 'browser_check_failed' }, 502);
    const result = body.result || body;
    return json({
      status: result.verificationRequired || result.captchaDetected ? 'user_verification_required' : 'active',
      session_id: active.session_id, origin: active.origin, page_url: safePageUrl(result.pageUrl, active.origin),
      page_title: typeof result.pageTitle === 'string' ? result.pageTitle.slice(0, 160) : '',
      verification_required: Boolean(result.verificationRequired), captcha_detected: Boolean(result.captchaDetected),
      expires_at: active.expires_at, password_returned: false,
    });
  }

  async view() {
    const active = await this.state.storage.get('activeSession');
    if (!active || active.phase !== 'active' || Date.now() >= Date.parse(active.expires_at)) {
      return json({ error: 'no_active_browser_session' }, 404);
    }
    const view = await this.env.BROWSER.getLiveView(active.session_id, {
      targetId: active.target_id, mode: 'tab',
    });
    if (!view?.devtoolsFrontendUrl) return json({ error: 'live_view_unavailable' }, 502);
    return json({ live_view_url: view.devtoolsFrontendUrl, expires_at: active.expires_at });
  }

  async close(input) {
    const active = await this.state.storage.get('activeSession');
    if (!active || active.phase !== 'active') return json({ closed: false });
    if (input.session_id && input.session_id !== active.session_id) return json({ error: 'session_not_found' }, 404);
    await this.closeInternal(active);
    return json({ closed: true, session_id: active.session_id });
  }

  async closeInternal(active) {
    try { await this.env.BROWSER.closeSession(active.session_id); } catch {}
    await this.state.storage.delete('activeSession');
    await this.state.storage.deleteAlarm();
  }

  async alarm() {
    const active = await this.state.storage.get('activeSession');
    if (active?.phase === 'active') await this.closeInternal(active);
    else if (active?.phase === 'reserved') await this.releaseReservation(active.reservation_id);
  }
}

export const BROWSER_SESSION_LIMITS = { maxSessionMs: LIFE, reservedMsPerSession: RESERVE, maxDailyReservedMs: DAILY_MAX };
export { makeStartScript as buildStartScript };
