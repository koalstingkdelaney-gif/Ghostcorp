# GhostCorp TikTok Connector

Status: first API adapter slice implemented in code; OAuth credentials, token vault, deployment routes, TikTok app review, and live account verification are still pending. This is not yet an operational posting connection.

## Official integration
- Login Kit OAuth 2.0: https://www.tiktok.com/v2/auth/authorize/.
- Token exchange and refresh: https://open.tiktokapis.com/v2/oauth/token/.
- Content Posting API v2: https://open.tiktokapis.com/v2/post/publish/.
- Direct Post requires TikTok app approval for video.publish, user authorization, creator-info query before each post, and explicit post consent.
- Draft upload uses video.upload; the user finishes the post inside TikTok.

## Implemented
- app/tiktok_connector.py builds an authorization URL and provides server-side code exchange/refresh helpers.
- API client supports creator-info lookup, video direct-post initialization, draft-upload initialization, and publish-status checks.
- Direct posting refuses to proceed without an explicit consent flag and validates the current creator privacy options.
- Tokens are passed in by the caller. This module does not persist tokens or expose secrets.
- Unit tests cover the consent gate, privacy-level validation, HTTPS redirect requirement, and draft file-size validation.

## TikTok restrictions that affect GhostCorp
- Until TikTok audits and approves the app for Direct Post, direct posts are restricted to private viewing.
- TikTok states that API clients must support authentic creator publishing for a wide audience. An app limited to a private internal team or only the owner-managed accounts is not an acceptable audited Direct Post use case.
- TikTok may cap daily posts and rate-limit individual access tokens. The adapter must honor returned creator limits and API errors.
- Videos pulled from a URL must be hosted on a domain or URL prefix verified by the TikTok developer app. Photos also require a verified domain and use URL transfer.
- TikTok's sharing guidelines prohibit unwanted branding, watermarks, links, and promotional overlays on content shared through this API.
- No unofficial browser scraping, fake engagement, view manipulation, follow automation, or account-creation bypasses.

## Required deployment configuration
- TIKTOK_CLIENT_KEY and TIKTOK_CLIENT_SECRET in the hosting secret manager.
- TIKTOK_REDIRECT_URI set to the exact HTTPS URI registered in TikTok Developer Portal.
- A server-side encrypted token vault supporting atomic refresh-token rotation. Do not store tokens in Git, plain workflow notes, browser local storage, or chat.
- An owner-session-bound, one-time OAuth state record with expiry and replay protection.
- A verified media domain for TikTok pull-from-URL publishing.

## Remaining implementation
1. Add owner-only OAuth start/callback routes to the existing FastAPI app and bind state to the existing owner session.
2. Connect token exchange to the deployment's encrypted secret store. The current SQLite store is not an acceptable token vault.
3. Add a content calendar and review queue to the existing durable job system; do not create a competing queue.
4. Implement the TikTok export/consent page that displays creator nickname, avatar, current privacy options, and interaction settings before any Direct Post.
5. Add resumable media transfer and status polling/webhooks, rate limits, idempotency, and audit events.
6. Complete TikTok app review and audit before claiming public Direct Post capability.
7. Deploy and test with the owner-authorized account; do not mark connected or published until provider responses verify it.

## Free-first cost policy
- The GhostCorp adapter is open-source code and has no connector subscription fee.
- TikTok Developer API access has no connector subscription fee in the documented flow, but developer approval, platform limits, media hosting, and GhostCorp hosting still apply.
- No paid storage, hosting, model calls, or social scheduler may be introduced without explicit owner approval.

## Official references
- https://developers.tiktok.com/docs/en/content-posting-api-overview
- https://developers.tiktok.com/docs/en/content-posting-api-get-started
- https://developers.tiktok.com/docs/en/content-sharing-guidelines
- https://developers.tiktok.com/docs/en/login-kit-web
- https://developers.tiktok.com/docs/en/oauth-get-a-user-access-token
- https://developers.tiktok.com/docs/en/oauth-refresh-a-user-access-token
