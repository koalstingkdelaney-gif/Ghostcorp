# GhostCorp free-first backend deployment

## Planned resource

A Render Blueprint plan has been created for one Docker web service:

- Service: `ghostcorp-api-adpa`
- Plan: Free
- Region: Ohio
- Health check: `/ready`
- Source: this repository, `main`
- Database: the existing GhostCorp Supabase project
- No persistent Render disk and no paid add-ons

The plan is not applied yet. Applying it requires owner approval in the Render Dashboard and the private values below. The Render free service can sleep when idle; it is not a 24/7 always-on worker. The daily GitHub Actions discovery workflow will wake it when configured.

## Private environment values

Set these only in the Render service Environment page. Never commit them or paste them into chat.

- `SUPABASE_SERVICE_ROLE_KEY`: the server-side service-role/secret key from the existing GhostCorp Supabase project. Never use the publishable/anon key for this backend.
- `FEDERATION_ADMIN_TOKEN`: a strong random owner/admin token. Set the same value as GitHub Actions secret `GHOSTCORP_OWNER_TOKEN`.
- `AGENCY_PAUSED`: set to `1` for first boot. Change to `0` only after owner sign-in, CRM health, and the API connection have been verified.
- `GITHUB_OAUTH_CLIENT_ID` and `GITHUB_OAUTH_CLIENT_SECRET`: create a GitHub OAuth App with homepage `https://ghostcorpnet.com` and callback `https://api.ghostcorpnet.com/auth/github/callback`.
- `GHOSTCORP_OWNER_EMAIL`: the email address that is verified on the authorized GitHub account.
- `OWNER_SESSION_SECRET`: a separate random secret of at least 32 characters.

Preset values in the Blueprint include the Supabase project URL, `AGENCY_STORE_BACKEND=supabase`, `OWNER_GITHUB_LOGIN=koalstingkdelaney-gif`, site origin, zero spend cap, disabled payments, disabled calling, and disabled SMS.

## Custom API domain

After the service is created:

1. Add `api.ghostcorpnet.com` as a custom domain on the Render service.
2. In the domain's DNS provider, create the CNAME Render specifies. The planned Render hostname is `ghostcorp-api-adpa.onrender.com`; use the exact target shown by Render's custom-domain panel.
3. Keep the DNS record DNS-only until Render verifies the domain and provisions TLS.
4. Keep the OAuth callback URL exactly `https://api.ghostcorpnet.com/auth/github/callback`.

The owner Action Center uses `https://api.ghostcorpnet.com` and credentialed CORS restricted to `https://ghostcorpnet.com`.

## Scheduled discovery configuration

After the API domain responds successfully:

- GitHub repository variable `GHOSTCORP_API_URL`: `https://api.ghostcorpnet.com`
- GitHub repository secret `GHOSTCORP_OWNER_TOKEN`: the same value as Render's `FEDERATION_ADMIN_TOKEN`

The daily workflow imports public business listing data only. It does not send outreach. It will skip while these values are missing.

## Data durability boundary

The Supabase migration creates private, RLS-enabled tables for CRM leads, email/prospect suppressions, proposal drafts, idempotent jobs, and audit events. Those records persist across Render sleeps/redeploys.

The existing service-intake, product pipeline, Gumroad cache, owner-session revocation table, and some agent registries still use legacy SQLite stores under `/tmp/agency.db` in this plan. Those subsystems are not durable across a Render restart and must be migrated before the whole GhostCorp platform can be described as production-durable.

## Go-live gate

Do not unpause until all of the following are true:

- Supabase agency tables are visible with RLS enabled and no anon/authenticated access.
- The Render `/ready` health check succeeds using the Supabase-backed store.
- GitHub OAuth owner sign-in succeeds from the GhostCorp Action Center.
- The owner can search prospects, view provenance, qualify a service, and create a private proposal draft.
- The scheduled workflow imports a test city and reports counts.
- No outbound communications, live payments, or paid spend are enabled without separate approval.
