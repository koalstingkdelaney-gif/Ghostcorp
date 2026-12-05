# Next steps

1. Review this partial foundation and open work in both repositories; don't duplicate the other backend or unmerged auth/VR changes.
2. Build a versioned migration mechanism and rollback/recovery test on a realistic copy, plus cross-tenant design, scoped permissions, request limits, throttling, denied-attempt audit and security review before production.
3. Verify a permitted source's terms and network access, then build a hardcoded/allowlisted, bounded official API adapter and durable, idempotent async discovery jobs with provenance and tests; do not scrape Arena. Live source test only when authorized and reachable. No automatic approval.
4. Add model versions/multiple execution routes, independent reproducible benchmark definitions and worker, then hard-policy-first routing, budgets, safety and local gateway integration. Do not mistake model listing for access.
5. Integrate the existing website/VR against the single chosen authority using owner session, backend authorization and private event filtering; reconcile the site's separate backend first. Test browsers and actual hardware.
6. Deploy only after security and migration gates, explicit production authorization and a verified persistent host. Test real routing and record deployment evidence. Do not repeatedly request account reconnections; report only genuinely blocked owner actions.

7. Fix audit crawler DNS rebinding by enforcing destination IP at connection time with TLS/redirect/proxy tests; deploy egress controls. Choose a repository license and enable a private vulnerability-reporting channel before public promotion.

8. Reconcile any historical duplicate sale IDs, design verified purchaser-to-request matching and atomic refund/delivery checks, and verify real provider and deployment only after authorization.
