# Website audit transport security review

**Review date:** 2026-12-21  
**Repository baseline:** `01caa393787452664ea25589618fa86254eec30c`  
**Scope:** Source-level review of `app/audit_site.py` and `tests/test_audit_transport.py`. This is not a penetration test, production security certification, or proof of deployed controls.

## Observed controls in source

- Accepts HTTP and HTTPS only; rejects missing hosts, embedded URL credentials, invalid ports, whitespace/control characters and malformed destinations.
- Resolves hostnames before connecting and rejects non-global, multicast, unspecified and reserved IP addresses. If any DNS answer is non-public, the destination is rejected.
- Connects sockets to the validated numeric IP address instead of resolving the hostname again at connection time. Each redirect is independently parsed, resolved and checked.
- Uses the original hostname for the HTTP Host header and TLS SNI/certificate validation.
- Does not use environment proxy settings for the pinned transport.
- Bounds each connection with an 8-second timeout, caps response bodies at 512,000 bytes and limits redirects to three.
- Uses a crawler-specific user agent and checks `robots.txt` before fetching the audited page.

## Existing regression-test coverage

`tests/test_audit_transport.py` uses local test servers and mocks; it does not contact external sites. It covers:
- DNS pinning when a hypothetical second lookup would return loopback.
- Redirect destination revalidation before a second connection.
- Loopback, link-local, IPv6 loopback, IPv4-mapped IPv6/private, credential-bearing, invalid-port and non-HTTP URL rejection.
- Mixed public/private DNS answer rejection.
- Proxy environment bypass.
- HTTPS certificate verification against the original hostname.

These tests are source-present. The complete suite must pass in CI before this capability is treated as CI_TESTED for the current change.

## Defect found and current remediation

The original `robots_allows` implementation treated fetch exceptions and all non-200 responses as permission to continue. This is fail-open for DNS/TLS/network failures and HTTP 5xx.

Draft PR [#88](https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/88) changes this behavior:
- HTTP 4xx `robots.txt` responses are treated as unavailable, for which RFC 9309 permits access.
- HTTP 5xx and unexpected non-success responses deny the crawl.
- DNS, TLS, timeout, network and redirect failures deny the crawl.
- The crawler product-token match is case-insensitive.
- New local tests cover these cases.

**PR #88 verification is pending.** Its first full CI run failed one newly added test because the fixture encoded literal backslash-n characters instead of line breaks; the assertion was retained and the fixture corrected in commit `3ff5201d955f83ae91b4850b55a342de1a216cc3`. A new complete CI run is queued. No passing result is claimed until that run finishes successfully.

## Residual risks and limitations

1. No network-level egress firewall or outbound destination allowlist has been verified for a deployed host. Keep this defense-in-depth requirement before exposing arbitrary user-submitted URLs.
2. No production deployment, production configuration, live runtime smoke test, external target audit, or Quest/Android test was performed in this review.
3. The current robots parser is intentionally narrow: it handles user-agent and Disallow prefix rules, but does not implement the complete RFC 9309 parsing/matching model, including Allow precedence and all path-pattern semantics. Do not describe it as a full robots.txt implementation.
4. The transport's three-redirect cap is lower than RFC 9309's recommendation that crawlers should follow at least five consecutive redirects for robots.txt. Longer chains fail closed rather than proceeding.
5. DNS pinning reduces rebinding risk at the application connection boundary; it does not replace network egress controls, a sandbox, or provider-level isolation.

## Release gate

Before arbitrary customer URLs are accepted:
- PR #88's complete CI test suite must pass.
- A host-level outbound egress policy must be configured and verified.
- The service must run with bounded CPU, memory, request size, concurrency and time budgets.
- Authenticated customer submission, rate limiting, audit logging and tenant isolation must be tested.
- A controlled end-to-end test must verify that a disallowed or unreachable robots.txt prevents the target page request.
- Production deployment and customer-facing activation remain owner-approval gates.

## Normative reference

- [RFC 9309, Robots Exclusion Protocol, Section 2.3.1](https://datatracker.ietf.org/doc/html/rfc9309#section-2.3.1) — successful, unavailable (4xx), and unreachable (5xx/network) robots.txt handling.
