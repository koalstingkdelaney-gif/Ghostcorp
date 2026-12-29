# Jarvis service library, bookmarks and connector expansion

**Status:** target operating contract with an initial curated bookmark set. A bookmark is not an account connection. A connector visible in ChatGPT is not automatically available to the GhostCorp backend. Do not claim a provider is connected to Jarvis until its own authorized connection and backend health check succeed.

## Purpose

Jarvis maintains a persistent, searchable service library so it can return to trusted websites and official documentation without rediscovering them. The library is also the intake catalogue for expanding GhostCorp's connected-service network.

It has three separate layers:
1. **Bookmarks:** official websites, sign-in portals, dashboards, developer portals, documentation, status pages, pricing/quota pages and support resources. Bookmarks contain URLs and metadata, never passwords or session cookies.
2. **ChatGPT connectors available to the operator:** tools exposed in the current ChatGPT environment. Jarvis can use their results in the current delegated workflow when available, but these connections and credentials are not automatically transferable to GhostCorp's own runtime.
3. **GhostCorp-native provider connections:** provider accounts explicitly connected to the GhostCorp backend using official OAuth/API authorization, with stored scopes, revocation, audit and node health.

## Bookmark record

Each saved resource has:
- stable bookmark ID, title, canonical HTTPS URL and provider;
- category: sign_in, dashboard, developer_portal, api_docs, quota_pricing, status, support, marketplace, repository or reference;
- purpose and the GhostCorp departments/capabilities it supports;
- official-source verification date and provenance;
- preferred authentication method (OAuth, app installation, API key, none);
- whether a matching connector is available in ChatGPT and whether a GhostCorp-native connection exists;
- link health / redirect status and last checked date;
- terms, API version and pricing review date where relevant;
- tags, related account-node IDs and notes.

Never store credentials, password reset links, one-time login URLs, magic links, OAuth authorization codes, cookies or MFA material in bookmarks. Store only stable public entry points.

## Starter bookmark collection

These are official starting points, not proof of an account or service connection. Verify canonical URLs and current terms before automating workflows.

### Google ecosystem

| Resource | Purpose | Official URL |
|---|---|---|
| Google Account | Account sign-in and security settings | https://myaccount.google.com/ |
| Google sign-in | Authentication entry point | https://accounts.google.com/ |
| Google Cloud Console | Projects, cloud resources and APIs | https://console.cloud.google.com/ |
| Google Cloud Free Program | Free-tier terms and quotas | https://cloud.google.com/free |
| Google for Developers | Developer documentation index | https://developers.google.com/ |
| Google AI Studio | Gemini model experimentation and API setup | https://aistudio.google.com/ |
| Google AI for Developers | Gemini API documentation | https://ai.google.dev/ |
| Google Workspace Admin | Workspace administration, if applicable | https://admin.google.com/ |

### Existing GhostCorp engineering and infrastructure targets

| Provider | Resource | Official URL |
|---|---|---|
| GitHub | Account | https://github.com/ |
| GitHub | Developer settings | https://github.com/settings/developers |
| GitHub | Marketplace | https://github.com/marketplace |
| Cloudflare | Dashboard | https://dash.cloudflare.com/ |
| Cloudflare | Developers | https://developers.cloudflare.com/ |
| Vercel | Dashboard | https://vercel.com/dashboard |
| Vercel | Documentation | https://vercel.com/docs |
| Supabase | Dashboard | https://supabase.com/dashboard |
| Supabase | Documentation | https://supabase.com/docs |
| Render | Dashboard | https://dashboard.render.com/ |
| Render | Documentation | https://render.com/docs |
| Oracle Cloud | Cloud Console | https://cloud.oracle.com/ |
| Oracle Cloud | Free Tier | https://www.oracle.com/cloud/free/ |

### AI, model and knowledge ecosystem

| Provider | Resource | Official URL |
|---|---|---|
| Hugging Face | Account and model hub | https://huggingface.co/ |
| Hugging Face | Documentation | https://huggingface.co/docs |
| OpenRouter | Account and model API | https://openrouter.ai/ |
| Ollama | Official site and local model runtime | https://ollama.com/ |
| Qdrant | Cloud dashboard | https://cloud.qdrant.io/ |
| Qdrant | Documentation | https://qdrant.tech/documentation/ |
| Langfuse | Cloud application | https://cloud.langfuse.com/ |
| Langfuse | Documentation | https://langfuse.com/docs |

### Productivity, storage and operations

| Provider | Resource | Official URL |
|---|---|---|
| Gmail | Mail | https://mail.google.com/ |
| Google Drive | Storage | https://drive.google.com/ |
| Microsoft Account | Account portal | https://account.microsoft.com/ |
| Microsoft 365 | Office portal | https://www.microsoft365.com/ |
| Dropbox | Account | https://www.dropbox.com/ |
| Notion | Workspace | https://www.notion.so/ |

The initial collection is a starter set and should expand through provider-by-provider research. It does not imply that GhostCorp has accounts with every provider.

## Implemented backend bookmark registry

The first backend slice now exists in `app/bookmark_registry.py` and is initialized by `app/main.py` using the existing platform-registry SQLite connection and shared lock.

- The registry seeds a curated starter set of official Google, GitHub, Cloudflare, Vercel, Supabase, Render, Hugging Face, Ollama, OpenRouter, Qdrant and Langfuse entry points at startup.
- Seeding is idempotent and uses insert-only semantics, so subsequent startups do not overwrite owner-edited bookmark records.
- Owner-admin routes: `GET /api/platform/bookmarks`, `POST /api/platform/bookmarks`, and `DELETE /api/platform/bookmarks/{bookmark_id}`.
- Search is bounded to 200 records and supports query, provider and category filters.
- Bookmark and provenance URLs must be absolute HTTPS URLs without embedded credentials or custom ports. URL fragments are removed from canonical stored entry points.
- Every record remains `BOOKMARK_ONLY`. No OAuth grant, API token, browser session or account connection is created by saving a bookmark.
- The store shares the platform registry's re-entrant lock because both registries use the same SQLite connection. Tests cover shared locking, validation, provenance, idempotent seeding, owner edits and deletion.

This implementation is committed on the draft PR branch. CI is the source of test status; do not mark it CI-tested until the current head's test workflow succeeds.

## Connector inventory and capability mapping

The current ChatGPT tool environment exposes connector actions for at least these services/categories:
- GitHub: repositories, branches, files, issues, pull requests, workflow and release inspection.
- Gmail: messages, threads, drafts, labels and attachments.
- Microsoft Outlook Email: mailbox, contacts, drafts and messages.
- Cloudflare: documentation, account identity, DNS and supported Cloudflare operations.
- Vercel: projects, deployments, logs, domains, sandboxes and AI Gateway operations.
- Supabase: organizations, projects, database, migrations, Edge Functions and logs.
- Dropbox: files, folders, search, sharing and Paper documents.
- Notion: workspace search, pages, databases, comments and knowledge operations.
- Additional visible connector families include browser context, GitHub security workflows, analytics/marketing, communications, storage, deployment and development services.

This inventory is environment-dependent. At startup and periodically, Jarvis should enumerate the tools actually made available to its runtime, record exact tool names and schemas, map each action to a capability, and mark the source as chatgpt_session_connector rather than ghostcorp_native. A tool appearing in a catalog does not prove a user account is connected, that every operation is authorized, or that Jarvis can call it from a separate server.

## Connector expansion workflow

1. Identify the requested capability and search existing available connectors before proposing a new provider.
2. If a suitable connector exists, inspect its actual action schemas and permission scope; use it for the current task when authorized.
3. If missing, search the available plugin/app directory for a matching provider or capability. Do not assume a connector exists because a website has an API.
4. Add the official provider sign-in, developer portal, API documentation, terms, pricing, quotas and status pages to the bookmark library after source verification.
5. Assess provider fit, data sensitivity, legal/terms restrictions, free-tier limits, OAuth scopes, maintenance burden and alternatives.
6. Present the connection request with purpose and exact scopes. The owner completes official authorization or connection steps.
7. Implement a GhostCorp-native adapter separately, with tests, least privilege, secure credential custody, audit and revocation.
8. Register the account as a GhostCorp account-node only after a successful authorized backend health check.
9. Periodically recheck links, documentation versions, provider deprecations, quotas, connection expiry and health.
10. Remove or archive broken, superseded or unsafe links with provenance; do not silently replace official endpoints with lookalike domains.

## Operating rules

- Prefer existing connected connectors before adding another integration.
- Prefer official provider docs, OAuth/OIDC, SDKs and published OpenAPI specifications.
- Do not store passwords or MFA codes. Never scrape browser password managers or copy existing browser cookies into Jarvis.
- Do not claim that ChatGPT connector access has been transferred into GhostCorp. Each runtime requires its own supported connection.
- Never create duplicate accounts to evade provider limits, free-tier restrictions, identity checks or terms.
- Do not install/connect apps, grant new scopes, accept paid terms, attach payment methods or enable billable resources without owner authorization.
- Use read-only access first. Scope every write and require approval for production or consequential operations.
- Track account ownership separately from public bookmarks and from connector availability.

## Acceptance criteria

- Jarvis can search bookmarks by provider, category, purpose, department and capability.
- Each bookmark is an official, verified public entry point with last-checked provenance.
- The service library distinguishes bookmark, ChatGPT connector, and GhostCorp-native connection states.
- Jarvis enumerates only the tools and schemas actually available to its runtime.
- Existing connectors are preferred when they satisfy the task.
- Missing connectors trigger a structured discovery and owner connection workflow.
- A provider is never shown as connected until authorized credentials are stored securely and a backend health check passes.
- Revocation, expired grants, provider outages and scope mismatches fail closed.
- Secrets never enter bookmark records, model context, source control or general memory.