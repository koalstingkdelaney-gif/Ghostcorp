# Website audit transport: current security evidence

**Review date:** 2026-12-21  
**Repository:** `koalstingkdelaney-gif/Ghostcorp`  
**Reviewed branch:** `main`  
**Scope:** Static source review of `app/audit_site.py` and `tests/test_audit_transport.py`. No application code was changed and no test suite was executed in this review.

## Current source findings

The current `app/audit_site.py` implementation contains connection-time DNS pinning:

- `_checked_destination()` resolves the hostname, inspects every returned address, and rejects non-global, multicast, unspecified, or reserved addresses.
- `_PinnedHTTPConnection` and `_PinnedHTTPSConnection` connect to the selected validated numeric IP rather than resolving the hostname again at socket connection time.
- HTTPS retains the original hostname for TLS SNI and certificate verification.
- Redirects are processed through `fetch_public()`; each new destination is passed back through `_checked_destination()`.
- The transport uses direct sockets and intentionally ignores environment proxy settings.
- The module itself explicitly says network-level egress controls remain necessary as defense in depth.

This is stronger than the stale README sentence that says DNS is checked separately from the connection and therefore DNS rebinding remains a risk. That README statement should be corrected only after the current tests and deployment-level controls have been verified.

## Existing regression-test coverage

`tests/test_audit_transport.py` contains local, non-public-network tests for:

- pinning the validated DNS result and ignoring proxy environment variables;
- revalidating redirect destinations before connecting;
- rejecting loopback, link-local, IPv6 loopback, a NAT64 private-address representation, credential-bearing URLs, invalid ports, file URLs, and CRLF injection;
- rejecting mixed public/private DNS answers;
- preserving original-host HTTPS certificate verification.

The tests are source-present. Their presence is not proof that they pass. This review did not execute them.

## Remaining verification gates

1. Run `pytest -q tests/test_audit_transport.py` in the repository's supported environment and record the actual result.
2. Run the complete configured test and security suites; distinguish failures, skips, and unavailable checks.
3. Verify deployed network egress policy blocks private, loopback, link-local, metadata, and other prohibited destinations even if application controls regress.
4. Verify redirect, DNS, IPv4/IPv6, proxy, timeout, response-size, and TLS behavior in the actual deployment environment.
5. Reconcile README and product-ledger claims with the code and test evidence.
6. Do not expose arbitrary customer-submitted URLs until the application and deployment gates are satisfied.

## Operational status

- Source implementation: **present**.
- Regression tests: **present, execution not verified in this review**.
- CI test result for this review: **not verified**.
- Production egress controls: **not verified**.
- Customer-facing arbitrary URL audit: **not approved for launch on this evidence alone**.

This review narrows the previously described DNS-rebinding concern: the current source includes DNS pinning and redirect revalidation. It does not establish production security or remove the need for network-level egress controls.
