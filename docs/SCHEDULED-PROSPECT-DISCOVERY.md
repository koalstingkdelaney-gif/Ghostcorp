# Scheduled prospect discovery

## Current automation

The GitHub Actions workflow `.github/workflows/daily-prospect-discovery.yml`
runs once daily at 13:17 UTC. It imports a bounded list of public business
records for Connersville, Indiana through the owner-gated backend endpoint.
Manual dispatch can select another city/state and a maximum of 50 results.

The workflow only imports public listing metadata. It does not send email,
make calls, submit contact forms, sign contracts, spend money, or initiate
security tests. Prospects remain unqualified until reviewed and assigned an
existing service package by the owner.

## Required repository configuration

After the backend is deployed and reachable over HTTPS, configure:

- Repository variable `GHOSTCORP_API_URL`: the backend HTTPS origin only,
  with no path, for example `https://your-backend.example`.
- Repository secret `GHOSTCORP_OWNER_TOKEN`: the exact owner/admin token
  configured privately on the backend.

The workflow fails closed when either value is missing. It never prints the
owner token. Do not put the token in a workflow file, issue, commit, or chat.

## Operational limits

The workflow runs once per day, sends at most one request, and uses the
backend's per-worker 15-minute Overpass rate limit and 50-result cap. The
workflow is not proof that the backend is deployed or that the live provider
responded; check the Actions run result and CRM import counts.

A production deployment still needs durable database storage, backups,
owner authentication, monitoring, and a reviewed legal/privacy policy before
outbound customer communications are enabled.
