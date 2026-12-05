import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

const code = await readFile(new URL('../infra/cloudflare/collection-trigger.js', import.meta.url), 'utf8');
const { runCollectionTick, default: worker } = await import('data:text/javascript;base64,' + Buffer.from(code).toString('base64'));
const token = 'a'.repeat(48);
const env = { GHOSTCORP_TRIGGER_ENABLED: '1', GHOSTCORP_COORDINATOR_ORIGIN: 'https://example.org', GHOSTCORP_TRIGGER_TOKEN: token };
let requests = 0;
const ok = async (url, options) => {
  requests++;
  assert.equal(url, 'https://example.org/api/v1/collection/tick');
  assert.equal(options.method, 'POST');
  assert.equal(options.redirect, 'manual');
  assert.equal(options.headers.Authorization, 'Bearer ' + token);
  return { status: 200 };
};
assert.equal(await runCollectionTick({}, ok), 'disabled');
assert.equal(requests, 0);
assert.equal(await runCollectionTick(env, ok), 'completed');
assert.equal(await runCollectionTick(env, async () => ({ status: 429 })), 'rate_limited');
await assert.rejects(runCollectionTick(env, async () => ({ status: 302 })), /Collection trigger failed/);
await assert.rejects(runCollectionTick(env, async () => { throw new Error(token); }), e => !e.message.includes(token));
for (const origin of ['http://example.org', 'https://u:p@example.org', 'https://example.org/path', 'https://example.org?x=1']) {
  await assert.rejects(runCollectionTick({ ...env, GHOSTCORP_COORDINATOR_ORIGIN: origin }, ok));
}
await assert.rejects(runCollectionTick({ ...env, GHOSTCORP_TRIGGER_TOKEN: 'bad' }, ok));
let promise;
worker.scheduled(null, {}, {waitUntil(p) {promise = p;}});
assert.equal(await promise, 'disabled');
