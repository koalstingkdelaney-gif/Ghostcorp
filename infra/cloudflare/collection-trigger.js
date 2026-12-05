/** Optional scheduled trigger, disabled until explicitly configured.
 * One coordinator runs collection; this Worker never fetches source data.
 * No account, schedule, secrets, or deployment is created by this file.
 */
export async function runCollectionTick(env, fetcher = fetch) {
  if (env.GHOSTCORP_TRIGGER_ENABLED !== "1") return "disabled";
  let origin;
  try {
    const parsed = new URL(env.GHOSTCORP_COORDINATOR_ORIGIN);
    if (parsed.protocol !== "https:" || parsed.username || parsed.password ||
        parsed.pathname !== "/" || parsed.search || parsed.hash) throw new Error();
    origin = parsed.origin;
  } catch {
    throw new Error("Invalid coordinator configuration");
  }
  if (!/^[A-Za-z0-9_-]{32,128}$/.test(env.GHOSTCORP_TRIGGER_TOKEN || "")) {
    throw new Error("Invalid trigger configuration");
  }
  let response;
  try {
    response = await fetcher(origin + "/api/v1/collection/tick", {
      method: "POST",
      headers: { Authorization: "Bearer " + env.GHOSTCORP_TRIGGER_TOKEN },
      redirect: "manual",
      signal: AbortSignal.timeout(20000),
    });
  } catch {
    throw new Error("Collection trigger unavailable");
  }
  if (response.status === 200) return "completed";
  if (response.status === 429) return "rate_limited";
  throw new Error("Collection trigger failed");
}

export default {
  async scheduled(_event, env, ctx) {
    ctx.waitUntil(runCollectionTick(env));
  },
};
