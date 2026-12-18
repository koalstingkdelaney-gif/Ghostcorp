# Contributing to GhostCorp

Thanks for helping improve the project. The public repository does not yet
have a declared license. Publication is not a grant of reuse rights; check
with the repository owner about contributions and licensing before relying on
or redistributing the code.

## Set up and test

Use Python 3.11 or newer (CI uses 3.12):

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m ruff check --select F821,F822,F823 app tests scripts
.venv/bin/python -m pytest -q
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8791
```

`GET /health` is a local smoke check; `/docs` shows the current API schema.
Tests should use temporary SQLite databases and mocked external services.
Do not use real credentials, private customer data, or paid services in tests.
Do not commit `.env`, database files, generated model weights, or secrets.

## Mandatory idea-to-production gate

Follow the [canonical idea-to-production standard](docs/IDEA-TO-PRODUCTION.md) for every proposal from every hive. Before implementation, deduplicate and validate the idea, record its explicit disposition, map integration points, and complete security, legal, consent, and economic review. A PR or passing mock test is not proof of deployment or operational verification.

Every new feature/idea issue must include the problem, evidence vs assumptions, affected repositories/components, lead and partner hives, dependencies, risks/permissions, cost ceiling, acceptance tests, rollback plan, and success metric. Use the lifecycle statuses defined in the standard and keep them evidence-based.

## Make a change

1. Read [current AI status](docs/ai-intelligence/STATUS.md) and the relevant
   existing architecture and tests; check issues and open PRs for overlaps.
2. Keep changes focused. Add regression tests for fixes, test permission
   boundaries and failure paths, and document behavior and known limitations.
3. Run the test suite and include the command and results in your pull request.
   State whether live services, deployment or hardware were actually tested.
4. Use GitHub issues for reproducible non-sensitive bugs and feature requests.
   Include steps, expected/actual behavior, environment and sanitized logs.
   Do not post credentials, private data or vulnerability details in issues;
   follow [SECURITY.md](SECURITY.md) instead.

No integration is considered active, paid, deployed or verified solely because
code or a passing mock test exists. Provider access and spending require the
appropriate owner authorization.
