#!/usr/bin/env bash
# Shared by Codespaces post-create and the Codespaces-image CI job.
set -euo pipefail
python3 -m venv .venv
.venv/bin/python -m pip install --disable-pip-version-check -r requirements-dev.txt
.venv/bin/python -m ruff --version
.venv/bin/python -m pytest --version
