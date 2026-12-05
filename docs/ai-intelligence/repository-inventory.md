# Repository inventory — 2026-12-05 UTC

Scope: backend checkout `5db990575e359bee3cadb453726332fdf2ac0a05` (also GitHub main at inspection); site GitHub main `2a51e99dea86327b933dfee1fc47661b6041b9f0`. Site inspected via GitHub tree and selected raw files; **not** a full source audit or a live deployment verification. Classifications describe inspected code; none of the features below is verified in production in this session.

| Area | Classification | Evidence / limits |
|---|---|---|
| Backend API | Implemented | `app/main.py`, FastAPI; requirements specify FastAPI >=0.110, not pinned. CI Python 3.12; local 3.11.2, FastAPI 0.165.2. |
| State | Partially implemented | SQLite via `app/store.py` and other modules, schema initialized in code; no ORM/Alembic. Supabase SQL migrations and optional PostgREST adapter exist, but SQLite remains authoritative; no registry Supabase cutover. Persistent volume required. |
| Auth | Partially implemented | `require_federation_admin` accepts deployment-only token or GitHub OAuth owner session; session mutation requires same-origin + CSRF. Single owner gate, not tenant-aware RBAC. |
| Model inference | Partially implemented | `app/model_gateway.py` provides explicitly enabled loopback-only Ollama, bounded prompts, no paid/cloud fallback or tool execution. Registry is not wired into it. |
| Agents/memory | Partially implemented | `agent_runtime.py`, `worker.py`, `agent_lifecycle.py`, `agent_world.py`, other existing modules. Worker processes constrained tasks, not unrestricted Jarvis orchestration. No verified registry integration or searchable intelligence memory. |
| Queues/events | Partially implemented | SQLite jobs and agent worker exist; no AI registry discovery/benchmark worker or authorized live AI WebSocket implemented here. |
| Model/provider registry | Partially implemented | This branch adds owner-only manual SQLite catalog, pending/unapproved by default. No approvals, discovery adapter, integration credentials, routing or deployment. |
| Benchmark lab, routing, costs | Planned | No independent AI benchmark execution or policy routing added in this work. Existing spend governor defaults to $0; this catalog never invokes inference. |
| Website | Partially implemented | Static HTML/JS site and PWA; `admin-app/`, `vr/`, GitHub Pages workflows; site also has its own FastAPI `backend/` and separate SQLite world core with bearer-token auth. Do not assume it shares this backend or merge state without a deliberate migration. |
| VR | Partially implemented | `vr/README.md` describes Three.js/WebXR controls and desktop fallback; `world-connection.js` polls public Worker/static feed, not private registry data. No hardware verification in this session. |
| Security and operations | Partially implemented | OAuth/CSRF and private owner gate, kill switch, Docker, tests, backup tooling, optional Supabase; no demonstrated multi-tenant authorization, AI-specific rate limits, migration runner, per-actor token identity, denied-attempt audit, event filtering, or deployed AI service. |
| Deployment | Blocked | Host, durable storage, OAuth/domain routing and owner approval must be verified before production; code/Pages CI success is not proof of backend deployment. No deployments made. |

## Development state

At inspection backend main latest CI was successful; older runs included failures. Website recent Pages and VR smoke workflows were successful; no full CI history reviewed. Open backend PRs #2–#10 include auth, VR scope, migration and Jarvis work; site has open PRs #1–#15, #17, #26–#29, #35 (including Quest gateway and VR smoke fixes). Outstanding issues include backend #11–#14, #16, #18 and site #12, #16, #18, #19, #34. GitHub branch list was inspected; no branches were checked out or altered. Recheck before integrating any overlapping work.

## Baseline and order

Baseline `.venv/bin/python -m pytest -q`: **201 passed**, one upstream Starlette/httpx deprecation warning. Bare `python` initially lacked pytest; invoking `.venv/bin/pytest` rather than `python -m pytest` produced import errors in this environment; CI uses the latter. First implementation follows SQLite and existing auth, not a new database. Next: review schema evolution, build permitted bounded source adapter + durable idempotent jobs, then benchmark lab, policy routing and authorized frontend/VR. Address security gaps before any public or multi-tenant deployment.
