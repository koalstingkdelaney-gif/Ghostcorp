#!/usr/bin/env bash
# GhostCorp persistent worker bootstrap.
# One-time install on a Linux host with systemd and an existing local Ollama model.
# The worker processes only the backend's approved queue task types. It does not
# execute shell commands, contact customers, publish, spend, or deploy.

set -Eeuo pipefail
umask 077

REPO="https://github.com/koalstingkdelaney-gif/Ghostcorp.git"
INSTALL_DIR="/opt/ghostcorp-worker"
ENV_DIR="/etc/ghostcorp"
ENV_FILE="${ENV_DIR}/worker.env"
SERVICE="ghostcorp-worker"
SYNC_SCRIPT="/usr/local/sbin/ghostcorp-worker-sync"
SELF="/usr/local/bin/ghostcorp-worker"

fail() { printf '[GhostCorp] ERROR: %s\n' "$*" >&2; exit 1; }
info() { printf '[GhostCorp] %s\n' "$*"; }

need_root() {
  [[ "$(id -u)" -eq 0 ]] || fail "Run once with sudo: sudo bash $0 install"
}

check_platform() {
  [[ "$(uname -s)" == "Linux" ]] || fail "This installer targets a persistent Linux server, not Android/Termux."
  command -v systemctl >/dev/null 2>&1 || fail "systemd is required for reliable background restart."
  command -v git >/dev/null 2>&1 || fail "git is required."
  command -v python3 >/dev/null 2>&1 || fail "Python 3 is required."
  command -v curl >/dev/null 2>&1 || fail "curl is required."
}

valid_api_base() {
  python3 - "$1" <<'PY'
import sys
from urllib.parse import urlsplit
try:
    p = urlsplit(sys.argv[1])
    valid = bool(p.hostname) and not p.username and not p.password and not p.query and not p.fragment
    valid = valid and (p.scheme == "https" or (p.scheme == "http" and p.hostname in {"localhost", "127.0.0.1", "::1"}))
    valid = valid and (p.port is None or 1 <= p.port <= 65535)
except ValueError:
    valid = False
raise SystemExit(0 if valid else 1)
PY
}

check_ollama_model() {
  local model="$1" tags
  tags="$(curl --fail --silent --show-error --max-time 5 http://127.0.0.1:11434/api/tags)" \
    || fail "Ollama is not responding on 127.0.0.1:11434. Install/start Ollama and pull a model first."
  python3 - "$model" "$tags" <<'PY'
import json, sys
wanted = sys.argv[1]
try:
    models = json.loads(sys.argv[2]).get("models", [])
except Exception:
    raise SystemExit(1)
names = {m.get("name", "") for m in models}
raise SystemExit(0 if wanted in names else 1)
PY
}

install_worker() {
  need_root
  check_platform
  info "This installs a persistent, restartable worker. It does not deploy the API."
  printf 'GhostCorp HTTPS API base (for example https://api.example.com): '
  read -r API_BASE
  valid_api_base "$API_BASE" || fail "API base must be HTTPS, or loopback HTTP for local testing."
  printf 'Provisioned GhostCorp machine bearer token (input hidden): '
  read -r -s MACHINE_TOKEN
  printf '\n'
  [[ -n "$MACHINE_TOKEN" ]] || fail "A provisioned machine token is required."
  [[ "$MACHINE_TOKEN" != *
  printf 'Exact local Ollama model name (as shown by ollama list): '
  read -r OLLAMA_MODEL
  [[ -n "$OLLAMA_MODEL" && "$OLLAMA_MODEL" != *
  check_ollama_model "$OLLAMA_MODEL" || fail "Model '$OLLAMA_MODEL' was not found in the local Ollama model list."

  if ! id ghostcorp-worker >/dev/null 2>&1; then
    useradd --system --home-dir /var/lib/ghostcorp-worker --create-home \
      --shell /usr/sbin/nologin ghostcorp-worker
  fi
  install -d -o root -g root -m 0755 "$INSTALL_DIR"
  if [[ ! -d "$INSTALL_DIR/.git" ]]; then
    git clone --depth 1 --branch main "$REPO" "$INSTALL_DIR"
  else
    git -C "$INSTALL_DIR" fetch origin main
    git -C "$INSTALL_DIR" merge --ff-only origin/main
  fi

  python3 -m venv "$INSTALL_DIR/.venv"
  "$INSTALL_DIR/.venv/bin/python" -m pip install --disable-pip-version-check -r "$INSTALL_DIR/requirements.txt"

  install -d -o root -g ghostcorp-worker -m 0750 "$ENV_DIR"
  GHOSTCORP_API_BASE="$API_BASE" GHOSTCORP_MACHINE_TOKEN="$MACHINE_TOKEN" GHOSTCORP_OLLAMA_MODEL="$OLLAMA_MODEL" python3 - "$ENV_FILE" <<'PY'
import os, sys
path = sys.argv[1]
values = {
    "GHOSTCORP_API_BASE": os.environ["GHOSTCORP_API_BASE"],
    "GHOSTCORP_MACHINE_TOKEN": os.environ["GHOSTCORP_MACHINE_TOKEN"],
    "GHOSTCORP_LOCAL_MODEL_ENABLED": "1",
    "GHOSTCORP_OLLAMA_URL": "http://127.0.0.1:11434",
    "GHOSTCORP_OLLAMA_MODEL": os.environ["GHOSTCORP_OLLAMA_MODEL"],
    "GHOSTCORP_WORKER_MAX_TASKS": "20",
    "GHOSTCORP_WORKER_MAX_RUNTIME_SECONDS": "3300",
    "GHOSTCORP_WORKER_IDLE_SECONDS": "15",
}
def quote(value):
    if "\n" in value or "\r" in value:
        raise SystemExit("environment values must be single-line")
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
with open(path, "w", encoding="utf-8") as f:
    for key, value in values.items():
        f.write(f"{key}={quote(value)}\n")
PY
  chown root:ghostcorp-worker "$ENV_FILE"
  chmod 0640 "$ENV_FILE"
  unset MACHINE_TOKEN

  cat > "/etc/systemd/system/${SERVICE}.service" <<'UNIT'
[Unit]
Description=GhostCorp governed local-model queue worker
Wants=network-online.target
After=network-online.target ollama.service

[Service]
Type=simple
User=ghostcorp-worker
Group=ghostcorp-worker
WorkingDirectory=/opt/ghostcorp-worker
EnvironmentFile=/etc/ghostcorp/worker.env
ExecStart=/opt/ghostcorp-worker/.venv/bin/python /opt/ghostcorp-worker/scripts/run_worker_loop.py
Restart=always
RestartSec=15
TimeoutStopSec=20
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
LockPersonality=true
RestrictSUIDSGID=true
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
UMask=0077

[Install]
WantedBy=multi-user.target
UNIT

  cat > "$SYNC_SCRIPT" <<'SYNC'
#!/usr/bin/env bash
set -Eeuo pipefail
DIR="/opt/ghostcorp-worker"
SERVICE="ghostcorp-worker"
cd "$DIR"
if [[ -n "$(git status --porcelain)" ]]; then
  echo "Refusing automatic update: checkout contains local modifications."
  exit 1
fi
old="$(git rev-parse HEAD)"
git fetch --quiet origin main
git merge --ff-only --quiet origin/main
new="$(git rev-parse HEAD)"
if [[ "$old" != "$new" ]]; then
  if ! git diff --quiet "$old" "$new" -- requirements.txt; then
    "$DIR/.venv/bin/python" -m pip install --disable-pip-version-check -r "$DIR/requirements.txt"
  fi
  systemctl restart "$SERVICE"
  echo "GhostCorp worker updated to $new and restarted."
else
  echo "GhostCorp worker already current at $new."
fi
SYNC
  chmod 0755 "$SYNC_SCRIPT"

  cat > /etc/systemd/system/ghostcorp-worker-sync.service <<'UNIT'
[Unit]
Description=Fast-forward GhostCorp worker checkout to reviewed main branch
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/ghostcorp-worker-sync
UNIT

  cat > /etc/systemd/system/ghostcorp-worker-sync.timer <<'UNIT'
[Unit]
Description=Periodically check GhostCorp main for reviewed updates

[Timer]
OnBootSec=3min
OnUnitActiveSec=15min
Persistent=true
Unit=ghostcorp-worker-sync.service

[Install]
WantedBy=timers.target
UNIT

  [[ -f "$0" ]] || fail "Run this installer from a saved script file, not standard input."
  install -m 0755 "$0" "$SELF"
  systemctl daemon-reload
  systemctl enable --now "${SERVICE}.service"
  systemctl enable --now ghostcorp-worker-sync.timer
  info "Installed. Worker restarts automatically; reviewed main-branch updates are checked every 15 minutes."
  info "Check status: sudo ghostcorp-worker status"
}

status_worker() {
  systemctl --no-pager --full status "${SERVICE}.service" || true
  printf '\n'
  systemctl --no-pager list-timers ghostcorp-worker-sync.timer || true
}

logs_worker() {
  journalctl -u "${SERVICE}.service" -n 80 --no-pager
}

remove_worker() {
  need_root
  systemctl disable --now ghostcorp-worker-sync.timer 2>/dev/null || true
  systemctl disable --now "${SERVICE}.service" 2>/dev/null || true
  rm -f /etc/systemd/system/ghostcorp-worker-sync.timer \
    /etc/systemd/system/ghostcorp-worker-sync.service \
    "/etc/systemd/system/${SERVICE}.service" "$SYNC_SCRIPT" "$SELF"
  systemctl daemon-reload
  info "Services removed. Repository and secret file retained at $INSTALL_DIR and $ENV_FILE."
  info "Remove those manually only after backing up anything you need."
}

cmd="${1:-install}"
case "$cmd" in
  install) install_worker ;;
  status) status_worker ;;
  logs) logs_worker ;;
  uninstall) remove_worker ;;
  *) printf 'Usage: %s {install|status|logs|uninstall}\n' "$0"; exit 2 ;;
esac
\n'* && "$MACHINE_TOKEN" != *
  printf 'Exact local Ollama model name (as shown by ollama list): '
  read -r OLLAMA_MODEL
  [[ -n "$OLLAMA_MODEL" ]] || fail "An installed Ollama model is required."
  check_ollama_model "$OLLAMA_MODEL" || fail "Model '$OLLAMA_MODEL' was not found in the local Ollama model list."

  if ! id ghostcorp-worker >/dev/null 2>&1; then
    useradd --system --home-dir /var/lib/ghostcorp-worker --create-home \
      --shell /usr/sbin/nologin ghostcorp-worker
  fi
  install -d -o root -g root -m 0755 "$INSTALL_DIR"
  if [[ ! -d "$INSTALL_DIR/.git" ]]; then
    git clone --depth 1 --branch main "$REPO" "$INSTALL_DIR"
  else
    git -C "$INSTALL_DIR" fetch origin main
    git -C "$INSTALL_DIR" merge --ff-only origin/main
  fi

  python3 -m venv "$INSTALL_DIR/.venv"
  "$INSTALL_DIR/.venv/bin/python" -m pip install --disable-pip-version-check -r "$INSTALL_DIR/requirements.txt"

  install -d -o root -g ghostcorp-worker -m 0750 "$ENV_DIR"
  printf 'GHOSTCORP_API_BASE=%q\nGHOSTCORP_MACHINE_TOKEN=%q\nGHOSTCORP_LOCAL_MODEL_ENABLED=1\nGHOSTCORP_OLLAMA_URL=http://127.0.0.1:11434\nGHOSTCORP_OLLAMA_MODEL=%q\nGHOSTCORP_WORKER_MAX_TASKS=20\nGHOSTCORP_WORKER_MAX_RUNTIME_SECONDS=3300\nGHOSTCORP_WORKER_IDLE_SECONDS=15\n' \
    "$API_BASE" "$MACHINE_TOKEN" "$OLLAMA_MODEL" > "$ENV_FILE"
  chown root:ghostcorp-worker "$ENV_FILE"
  chmod 0640 "$ENV_FILE"
  unset MACHINE_TOKEN

  cat > "/etc/systemd/system/${SERVICE}.service" <<'UNIT'
[Unit]
Description=GhostCorp governed local-model queue worker
Wants=network-online.target
After=network-online.target ollama.service

[Service]
Type=simple
User=ghostcorp-worker
Group=ghostcorp-worker
WorkingDirectory=/opt/ghostcorp-worker
EnvironmentFile=/etc/ghostcorp/worker.env
ExecStart=/opt/ghostcorp-worker/.venv/bin/python /opt/ghostcorp-worker/scripts/run_worker_loop.py
Restart=always
RestartSec=15
TimeoutStopSec=20
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
LockPersonality=true
RestrictSUIDSGID=true
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
UMask=0077

[Install]
WantedBy=multi-user.target
UNIT

  cat > "$SYNC_SCRIPT" <<'SYNC'
#!/usr/bin/env bash
set -Eeuo pipefail
DIR="/opt/ghostcorp-worker"
SERVICE="ghostcorp-worker"
cd "$DIR"
if [[ -n "$(git status --porcelain)" ]]; then
  echo "Refusing automatic update: checkout contains local modifications."
  exit 1
fi
old="$(git rev-parse HEAD)"
git fetch --quiet origin main
git merge --ff-only --quiet origin/main
new="$(git rev-parse HEAD)"
if [[ "$old" != "$new" ]]; then
  if ! git diff --quiet "$old" "$new" -- requirements.txt; then
    "$DIR/.venv/bin/python" -m pip install --disable-pip-version-check -r "$DIR/requirements.txt"
  fi
  systemctl restart "$SERVICE"
  echo "GhostCorp worker updated to $new and restarted."
else
  echo "GhostCorp worker already current at $new."
fi
SYNC
  chmod 0755 "$SYNC_SCRIPT"

  cat > /etc/systemd/system/ghostcorp-worker-sync.service <<'UNIT'
[Unit]
Description=Fast-forward GhostCorp worker checkout to reviewed main branch
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/ghostcorp-worker-sync
UNIT

  cat > /etc/systemd/system/ghostcorp-worker-sync.timer <<'UNIT'
[Unit]
Description=Periodically check GhostCorp main for reviewed updates

[Timer]
OnBootSec=3min
OnUnitActiveSec=15min
Persistent=true
Unit=ghostcorp-worker-sync.service

[Install]
WantedBy=timers.target
UNIT

  install -m 0755 "$0" "$SELF"
  systemctl daemon-reload
  systemctl enable --now "${SERVICE}.service"
  systemctl enable --now ghostcorp-worker-sync.timer
  info "Installed. Worker restarts automatically; reviewed main-branch updates are checked every 15 minutes."
  info "Check status: sudo ghostcorp-worker status"
}

status_worker() {
  systemctl --no-pager --full status "${SERVICE}.service" || true
  printf '\n'
  systemctl --no-pager list-timers ghostcorp-worker-sync.timer || true
}

logs_worker() {
  journalctl -u "${SERVICE}.service" -n 80 --no-pager
}

remove_worker() {
  need_root
  systemctl disable --now ghostcorp-worker-sync.timer 2>/dev/null || true
  systemctl disable --now "${SERVICE}.service" 2>/dev/null || true
  rm -f /etc/systemd/system/ghostcorp-worker-sync.timer \
    /etc/systemd/system/ghostcorp-worker-sync.service \
    "/etc/systemd/system/${SERVICE}.service" "$SYNC_SCRIPT" "$SELF"
  systemctl daemon-reload
  info "Services removed. Repository and secret file retained at $INSTALL_DIR and $ENV_FILE."
  info "Remove those manually only after backing up anything you need."
}

cmd="${1:-install}"
case "$cmd" in
  install) install_worker ;;
  status) status_worker ;;
  logs) logs_worker ;;
  uninstall) remove_worker ;;
  *) printf 'Usage: %s {install|status|logs|uninstall}\n' "$0"; exit 2 ;;
esac
\r'* ]] || fail "Machine token must be a single line."
  printf 'Exact local Ollama model name (as shown by ollama list): '
  read -r OLLAMA_MODEL
  [[ -n "$OLLAMA_MODEL" ]] || fail "An installed Ollama model is required."
  check_ollama_model "$OLLAMA_MODEL" || fail "Model '$OLLAMA_MODEL' was not found in the local Ollama model list."

  if ! id ghostcorp-worker >/dev/null 2>&1; then
    useradd --system --home-dir /var/lib/ghostcorp-worker --create-home \
      --shell /usr/sbin/nologin ghostcorp-worker
  fi
  install -d -o root -g root -m 0755 "$INSTALL_DIR"
  if [[ ! -d "$INSTALL_DIR/.git" ]]; then
    git clone --depth 1 --branch main "$REPO" "$INSTALL_DIR"
  else
    git -C "$INSTALL_DIR" fetch origin main
    git -C "$INSTALL_DIR" merge --ff-only origin/main
  fi

  python3 -m venv "$INSTALL_DIR/.venv"
  "$INSTALL_DIR/.venv/bin/python" -m pip install --disable-pip-version-check -r "$INSTALL_DIR/requirements.txt"

  install -d -o root -g ghostcorp-worker -m 0750 "$ENV_DIR"
  printf 'GHOSTCORP_API_BASE=%q\nGHOSTCORP_MACHINE_TOKEN=%q\nGHOSTCORP_LOCAL_MODEL_ENABLED=1\nGHOSTCORP_OLLAMA_URL=http://127.0.0.1:11434\nGHOSTCORP_OLLAMA_MODEL=%q\nGHOSTCORP_WORKER_MAX_TASKS=20\nGHOSTCORP_WORKER_MAX_RUNTIME_SECONDS=3300\nGHOSTCORP_WORKER_IDLE_SECONDS=15\n' \
    "$API_BASE" "$MACHINE_TOKEN" "$OLLAMA_MODEL" > "$ENV_FILE"
  chown root:ghostcorp-worker "$ENV_FILE"
  chmod 0640 "$ENV_FILE"
  unset MACHINE_TOKEN

  cat > "/etc/systemd/system/${SERVICE}.service" <<'UNIT'
[Unit]
Description=GhostCorp governed local-model queue worker
Wants=network-online.target
After=network-online.target ollama.service

[Service]
Type=simple
User=ghostcorp-worker
Group=ghostcorp-worker
WorkingDirectory=/opt/ghostcorp-worker
EnvironmentFile=/etc/ghostcorp/worker.env
ExecStart=/opt/ghostcorp-worker/.venv/bin/python /opt/ghostcorp-worker/scripts/run_worker_loop.py
Restart=always
RestartSec=15
TimeoutStopSec=20
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
LockPersonality=true
RestrictSUIDSGID=true
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
UMask=0077

[Install]
WantedBy=multi-user.target
UNIT

  cat > "$SYNC_SCRIPT" <<'SYNC'
#!/usr/bin/env bash
set -Eeuo pipefail
DIR="/opt/ghostcorp-worker"
SERVICE="ghostcorp-worker"
cd "$DIR"
if [[ -n "$(git status --porcelain)" ]]; then
  echo "Refusing automatic update: checkout contains local modifications."
  exit 1
fi
old="$(git rev-parse HEAD)"
git fetch --quiet origin main
git merge --ff-only --quiet origin/main
new="$(git rev-parse HEAD)"
if [[ "$old" != "$new" ]]; then
  if ! git diff --quiet "$old" "$new" -- requirements.txt; then
    "$DIR/.venv/bin/python" -m pip install --disable-pip-version-check -r "$DIR/requirements.txt"
  fi
  systemctl restart "$SERVICE"
  echo "GhostCorp worker updated to $new and restarted."
else
  echo "GhostCorp worker already current at $new."
fi
SYNC
  chmod 0755 "$SYNC_SCRIPT"

  cat > /etc/systemd/system/ghostcorp-worker-sync.service <<'UNIT'
[Unit]
Description=Fast-forward GhostCorp worker checkout to reviewed main branch
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/ghostcorp-worker-sync
UNIT

  cat > /etc/systemd/system/ghostcorp-worker-sync.timer <<'UNIT'
[Unit]
Description=Periodically check GhostCorp main for reviewed updates

[Timer]
OnBootSec=3min
OnUnitActiveSec=15min
Persistent=true
Unit=ghostcorp-worker-sync.service

[Install]
WantedBy=timers.target
UNIT

  install -m 0755 "$0" "$SELF"
  systemctl daemon-reload
  systemctl enable --now "${SERVICE}.service"
  systemctl enable --now ghostcorp-worker-sync.timer
  info "Installed. Worker restarts automatically; reviewed main-branch updates are checked every 15 minutes."
  info "Check status: sudo ghostcorp-worker status"
}

status_worker() {
  systemctl --no-pager --full status "${SERVICE}.service" || true
  printf '\n'
  systemctl --no-pager list-timers ghostcorp-worker-sync.timer || true
}

logs_worker() {
  journalctl -u "${SERVICE}.service" -n 80 --no-pager
}

remove_worker() {
  need_root
  systemctl disable --now ghostcorp-worker-sync.timer 2>/dev/null || true
  systemctl disable --now "${SERVICE}.service" 2>/dev/null || true
  rm -f /etc/systemd/system/ghostcorp-worker-sync.timer \
    /etc/systemd/system/ghostcorp-worker-sync.service \
    "/etc/systemd/system/${SERVICE}.service" "$SYNC_SCRIPT" "$SELF"
  systemctl daemon-reload
  info "Services removed. Repository and secret file retained at $INSTALL_DIR and $ENV_FILE."
  info "Remove those manually only after backing up anything you need."
}

cmd="${1:-install}"
case "$cmd" in
  install) install_worker ;;
  status) status_worker ;;
  logs) logs_worker ;;
  uninstall) remove_worker ;;
  *) printf 'Usage: %s {install|status|logs|uninstall}\n' "$0"; exit 2 ;;
esac
\n'* && "$OLLAMA_MODEL" != *
  check_ollama_model "$OLLAMA_MODEL" || fail "Model '$OLLAMA_MODEL' was not found in the local Ollama model list."

  if ! id ghostcorp-worker >/dev/null 2>&1; then
    useradd --system --home-dir /var/lib/ghostcorp-worker --create-home \
      --shell /usr/sbin/nologin ghostcorp-worker
  fi
  install -d -o root -g root -m 0755 "$INSTALL_DIR"
  if [[ ! -d "$INSTALL_DIR/.git" ]]; then
    git clone --depth 1 --branch main "$REPO" "$INSTALL_DIR"
  else
    git -C "$INSTALL_DIR" fetch origin main
    git -C "$INSTALL_DIR" merge --ff-only origin/main
  fi

  python3 -m venv "$INSTALL_DIR/.venv"
  "$INSTALL_DIR/.venv/bin/python" -m pip install --disable-pip-version-check -r "$INSTALL_DIR/requirements.txt"

  install -d -o root -g ghostcorp-worker -m 0750 "$ENV_DIR"
  printf 'GHOSTCORP_API_BASE=%q\nGHOSTCORP_MACHINE_TOKEN=%q\nGHOSTCORP_LOCAL_MODEL_ENABLED=1\nGHOSTCORP_OLLAMA_URL=http://127.0.0.1:11434\nGHOSTCORP_OLLAMA_MODEL=%q\nGHOSTCORP_WORKER_MAX_TASKS=20\nGHOSTCORP_WORKER_MAX_RUNTIME_SECONDS=3300\nGHOSTCORP_WORKER_IDLE_SECONDS=15\n' \
    "$API_BASE" "$MACHINE_TOKEN" "$OLLAMA_MODEL" > "$ENV_FILE"
  chown root:ghostcorp-worker "$ENV_FILE"
  chmod 0640 "$ENV_FILE"
  unset MACHINE_TOKEN

  cat > "/etc/systemd/system/${SERVICE}.service" <<'UNIT'
[Unit]
Description=GhostCorp governed local-model queue worker
Wants=network-online.target
After=network-online.target ollama.service

[Service]
Type=simple
User=ghostcorp-worker
Group=ghostcorp-worker
WorkingDirectory=/opt/ghostcorp-worker
EnvironmentFile=/etc/ghostcorp/worker.env
ExecStart=/opt/ghostcorp-worker/.venv/bin/python /opt/ghostcorp-worker/scripts/run_worker_loop.py
Restart=always
RestartSec=15
TimeoutStopSec=20
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
LockPersonality=true
RestrictSUIDSGID=true
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
UMask=0077

[Install]
WantedBy=multi-user.target
UNIT

  cat > "$SYNC_SCRIPT" <<'SYNC'
#!/usr/bin/env bash
set -Eeuo pipefail
DIR="/opt/ghostcorp-worker"
SERVICE="ghostcorp-worker"
cd "$DIR"
if [[ -n "$(git status --porcelain)" ]]; then
  echo "Refusing automatic update: checkout contains local modifications."
  exit 1
fi
old="$(git rev-parse HEAD)"
git fetch --quiet origin main
git merge --ff-only --quiet origin/main
new="$(git rev-parse HEAD)"
if [[ "$old" != "$new" ]]; then
  if ! git diff --quiet "$old" "$new" -- requirements.txt; then
    "$DIR/.venv/bin/python" -m pip install --disable-pip-version-check -r "$DIR/requirements.txt"
  fi
  systemctl restart "$SERVICE"
  echo "GhostCorp worker updated to $new and restarted."
else
  echo "GhostCorp worker already current at $new."
fi
SYNC
  chmod 0755 "$SYNC_SCRIPT"

  cat > /etc/systemd/system/ghostcorp-worker-sync.service <<'UNIT'
[Unit]
Description=Fast-forward GhostCorp worker checkout to reviewed main branch
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/ghostcorp-worker-sync
UNIT

  cat > /etc/systemd/system/ghostcorp-worker-sync.timer <<'UNIT'
[Unit]
Description=Periodically check GhostCorp main for reviewed updates

[Timer]
OnBootSec=3min
OnUnitActiveSec=15min
Persistent=true
Unit=ghostcorp-worker-sync.service

[Install]
WantedBy=timers.target
UNIT

  install -m 0755 "$0" "$SELF"
  systemctl daemon-reload
  systemctl enable --now "${SERVICE}.service"
  systemctl enable --now ghostcorp-worker-sync.timer
  info "Installed. Worker restarts automatically; reviewed main-branch updates are checked every 15 minutes."
  info "Check status: sudo ghostcorp-worker status"
}

status_worker() {
  systemctl --no-pager --full status "${SERVICE}.service" || true
  printf '\n'
  systemctl --no-pager list-timers ghostcorp-worker-sync.timer || true
}

logs_worker() {
  journalctl -u "${SERVICE}.service" -n 80 --no-pager
}

remove_worker() {
  need_root
  systemctl disable --now ghostcorp-worker-sync.timer 2>/dev/null || true
  systemctl disable --now "${SERVICE}.service" 2>/dev/null || true
  rm -f /etc/systemd/system/ghostcorp-worker-sync.timer \
    /etc/systemd/system/ghostcorp-worker-sync.service \
    "/etc/systemd/system/${SERVICE}.service" "$SYNC_SCRIPT" "$SELF"
  systemctl daemon-reload
  info "Services removed. Repository and secret file retained at $INSTALL_DIR and $ENV_FILE."
  info "Remove those manually only after backing up anything you need."
}

cmd="${1:-install}"
case "$cmd" in
  install) install_worker ;;
  status) status_worker ;;
  logs) logs_worker ;;
  uninstall) remove_worker ;;
  *) printf 'Usage: %s {install|status|logs|uninstall}\n' "$0"; exit 2 ;;
esac
\n'* && "$MACHINE_TOKEN" != *
  printf 'Exact local Ollama model name (as shown by ollama list): '
  read -r OLLAMA_MODEL
  [[ -n "$OLLAMA_MODEL" ]] || fail "An installed Ollama model is required."
  check_ollama_model "$OLLAMA_MODEL" || fail "Model '$OLLAMA_MODEL' was not found in the local Ollama model list."

  if ! id ghostcorp-worker >/dev/null 2>&1; then
    useradd --system --home-dir /var/lib/ghostcorp-worker --create-home \
      --shell /usr/sbin/nologin ghostcorp-worker
  fi
  install -d -o root -g root -m 0755 "$INSTALL_DIR"
  if [[ ! -d "$INSTALL_DIR/.git" ]]; then
    git clone --depth 1 --branch main "$REPO" "$INSTALL_DIR"
  else
    git -C "$INSTALL_DIR" fetch origin main
    git -C "$INSTALL_DIR" merge --ff-only origin/main
  fi

  python3 -m venv "$INSTALL_DIR/.venv"
  "$INSTALL_DIR/.venv/bin/python" -m pip install --disable-pip-version-check -r "$INSTALL_DIR/requirements.txt"

  install -d -o root -g ghostcorp-worker -m 0750 "$ENV_DIR"
  printf 'GHOSTCORP_API_BASE=%q\nGHOSTCORP_MACHINE_TOKEN=%q\nGHOSTCORP_LOCAL_MODEL_ENABLED=1\nGHOSTCORP_OLLAMA_URL=http://127.0.0.1:11434\nGHOSTCORP_OLLAMA_MODEL=%q\nGHOSTCORP_WORKER_MAX_TASKS=20\nGHOSTCORP_WORKER_MAX_RUNTIME_SECONDS=3300\nGHOSTCORP_WORKER_IDLE_SECONDS=15\n' \
    "$API_BASE" "$MACHINE_TOKEN" "$OLLAMA_MODEL" > "$ENV_FILE"
  chown root:ghostcorp-worker "$ENV_FILE"
  chmod 0640 "$ENV_FILE"
  unset MACHINE_TOKEN

  cat > "/etc/systemd/system/${SERVICE}.service" <<'UNIT'
[Unit]
Description=GhostCorp governed local-model queue worker
Wants=network-online.target
After=network-online.target ollama.service

[Service]
Type=simple
User=ghostcorp-worker
Group=ghostcorp-worker
WorkingDirectory=/opt/ghostcorp-worker
EnvironmentFile=/etc/ghostcorp/worker.env
ExecStart=/opt/ghostcorp-worker/.venv/bin/python /opt/ghostcorp-worker/scripts/run_worker_loop.py
Restart=always
RestartSec=15
TimeoutStopSec=20
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
LockPersonality=true
RestrictSUIDSGID=true
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
UMask=0077

[Install]
WantedBy=multi-user.target
UNIT

  cat > "$SYNC_SCRIPT" <<'SYNC'
#!/usr/bin/env bash
set -Eeuo pipefail
DIR="/opt/ghostcorp-worker"
SERVICE="ghostcorp-worker"
cd "$DIR"
if [[ -n "$(git status --porcelain)" ]]; then
  echo "Refusing automatic update: checkout contains local modifications."
  exit 1
fi
old="$(git rev-parse HEAD)"
git fetch --quiet origin main
git merge --ff-only --quiet origin/main
new="$(git rev-parse HEAD)"
if [[ "$old" != "$new" ]]; then
  if ! git diff --quiet "$old" "$new" -- requirements.txt; then
    "$DIR/.venv/bin/python" -m pip install --disable-pip-version-check -r "$DIR/requirements.txt"
  fi
  systemctl restart "$SERVICE"
  echo "GhostCorp worker updated to $new and restarted."
else
  echo "GhostCorp worker already current at $new."
fi
SYNC
  chmod 0755 "$SYNC_SCRIPT"

  cat > /etc/systemd/system/ghostcorp-worker-sync.service <<'UNIT'
[Unit]
Description=Fast-forward GhostCorp worker checkout to reviewed main branch
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/ghostcorp-worker-sync
UNIT

  cat > /etc/systemd/system/ghostcorp-worker-sync.timer <<'UNIT'
[Unit]
Description=Periodically check GhostCorp main for reviewed updates

[Timer]
OnBootSec=3min
OnUnitActiveSec=15min
Persistent=true
Unit=ghostcorp-worker-sync.service

[Install]
WantedBy=timers.target
UNIT

  install -m 0755 "$0" "$SELF"
  systemctl daemon-reload
  systemctl enable --now "${SERVICE}.service"
  systemctl enable --now ghostcorp-worker-sync.timer
  info "Installed. Worker restarts automatically; reviewed main-branch updates are checked every 15 minutes."
  info "Check status: sudo ghostcorp-worker status"
}

status_worker() {
  systemctl --no-pager --full status "${SERVICE}.service" || true
  printf '\n'
  systemctl --no-pager list-timers ghostcorp-worker-sync.timer || true
}

logs_worker() {
  journalctl -u "${SERVICE}.service" -n 80 --no-pager
}

remove_worker() {
  need_root
  systemctl disable --now ghostcorp-worker-sync.timer 2>/dev/null || true
  systemctl disable --now "${SERVICE}.service" 2>/dev/null || true
  rm -f /etc/systemd/system/ghostcorp-worker-sync.timer \
    /etc/systemd/system/ghostcorp-worker-sync.service \
    "/etc/systemd/system/${SERVICE}.service" "$SYNC_SCRIPT" "$SELF"
  systemctl daemon-reload
  info "Services removed. Repository and secret file retained at $INSTALL_DIR and $ENV_FILE."
  info "Remove those manually only after backing up anything you need."
}

cmd="${1:-install}"
case "$cmd" in
  install) install_worker ;;
  status) status_worker ;;
  logs) logs_worker ;;
  uninstall) remove_worker ;;
  *) printf 'Usage: %s {install|status|logs|uninstall}\n' "$0"; exit 2 ;;
esac
\r'* ]] || fail "Machine token must be a single line."
  printf 'Exact local Ollama model name (as shown by ollama list): '
  read -r OLLAMA_MODEL
  [[ -n "$OLLAMA_MODEL" ]] || fail "An installed Ollama model is required."
  check_ollama_model "$OLLAMA_MODEL" || fail "Model '$OLLAMA_MODEL' was not found in the local Ollama model list."

  if ! id ghostcorp-worker >/dev/null 2>&1; then
    useradd --system --home-dir /var/lib/ghostcorp-worker --create-home \
      --shell /usr/sbin/nologin ghostcorp-worker
  fi
  install -d -o root -g root -m 0755 "$INSTALL_DIR"
  if [[ ! -d "$INSTALL_DIR/.git" ]]; then
    git clone --depth 1 --branch main "$REPO" "$INSTALL_DIR"
  else
    git -C "$INSTALL_DIR" fetch origin main
    git -C "$INSTALL_DIR" merge --ff-only origin/main
  fi

  python3 -m venv "$INSTALL_DIR/.venv"
  "$INSTALL_DIR/.venv/bin/python" -m pip install --disable-pip-version-check -r "$INSTALL_DIR/requirements.txt"

  install -d -o root -g ghostcorp-worker -m 0750 "$ENV_DIR"
  printf 'GHOSTCORP_API_BASE=%q\nGHOSTCORP_MACHINE_TOKEN=%q\nGHOSTCORP_LOCAL_MODEL_ENABLED=1\nGHOSTCORP_OLLAMA_URL=http://127.0.0.1:11434\nGHOSTCORP_OLLAMA_MODEL=%q\nGHOSTCORP_WORKER_MAX_TASKS=20\nGHOSTCORP_WORKER_MAX_RUNTIME_SECONDS=3300\nGHOSTCORP_WORKER_IDLE_SECONDS=15\n' \
    "$API_BASE" "$MACHINE_TOKEN" "$OLLAMA_MODEL" > "$ENV_FILE"
  chown root:ghostcorp-worker "$ENV_FILE"
  chmod 0640 "$ENV_FILE"
  unset MACHINE_TOKEN

  cat > "/etc/systemd/system/${SERVICE}.service" <<'UNIT'
[Unit]
Description=GhostCorp governed local-model queue worker
Wants=network-online.target
After=network-online.target ollama.service

[Service]
Type=simple
User=ghostcorp-worker
Group=ghostcorp-worker
WorkingDirectory=/opt/ghostcorp-worker
EnvironmentFile=/etc/ghostcorp/worker.env
ExecStart=/opt/ghostcorp-worker/.venv/bin/python /opt/ghostcorp-worker/scripts/run_worker_loop.py
Restart=always
RestartSec=15
TimeoutStopSec=20
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
LockPersonality=true
RestrictSUIDSGID=true
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
UMask=0077

[Install]
WantedBy=multi-user.target
UNIT

  cat > "$SYNC_SCRIPT" <<'SYNC'
#!/usr/bin/env bash
set -Eeuo pipefail
DIR="/opt/ghostcorp-worker"
SERVICE="ghostcorp-worker"
cd "$DIR"
if [[ -n "$(git status --porcelain)" ]]; then
  echo "Refusing automatic update: checkout contains local modifications."
  exit 1
fi
old="$(git rev-parse HEAD)"
git fetch --quiet origin main
git merge --ff-only --quiet origin/main
new="$(git rev-parse HEAD)"
if [[ "$old" != "$new" ]]; then
  if ! git diff --quiet "$old" "$new" -- requirements.txt; then
    "$DIR/.venv/bin/python" -m pip install --disable-pip-version-check -r "$DIR/requirements.txt"
  fi
  systemctl restart "$SERVICE"
  echo "GhostCorp worker updated to $new and restarted."
else
  echo "GhostCorp worker already current at $new."
fi
SYNC
  chmod 0755 "$SYNC_SCRIPT"

  cat > /etc/systemd/system/ghostcorp-worker-sync.service <<'UNIT'
[Unit]
Description=Fast-forward GhostCorp worker checkout to reviewed main branch
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/ghostcorp-worker-sync
UNIT

  cat > /etc/systemd/system/ghostcorp-worker-sync.timer <<'UNIT'
[Unit]
Description=Periodically check GhostCorp main for reviewed updates

[Timer]
OnBootSec=3min
OnUnitActiveSec=15min
Persistent=true
Unit=ghostcorp-worker-sync.service

[Install]
WantedBy=timers.target
UNIT

  install -m 0755 "$0" "$SELF"
  systemctl daemon-reload
  systemctl enable --now "${SERVICE}.service"
  systemctl enable --now ghostcorp-worker-sync.timer
  info "Installed. Worker restarts automatically; reviewed main-branch updates are checked every 15 minutes."
  info "Check status: sudo ghostcorp-worker status"
}

status_worker() {
  systemctl --no-pager --full status "${SERVICE}.service" || true
  printf '\n'
  systemctl --no-pager list-timers ghostcorp-worker-sync.timer || true
}

logs_worker() {
  journalctl -u "${SERVICE}.service" -n 80 --no-pager
}

remove_worker() {
  need_root
  systemctl disable --now ghostcorp-worker-sync.timer 2>/dev/null || true
  systemctl disable --now "${SERVICE}.service" 2>/dev/null || true
  rm -f /etc/systemd/system/ghostcorp-worker-sync.timer \
    /etc/systemd/system/ghostcorp-worker-sync.service \
    "/etc/systemd/system/${SERVICE}.service" "$SYNC_SCRIPT" "$SELF"
  systemctl daemon-reload
  info "Services removed. Repository and secret file retained at $INSTALL_DIR and $ENV_FILE."
  info "Remove those manually only after backing up anything you need."
}

cmd="${1:-install}"
case "$cmd" in
  install) install_worker ;;
  status) status_worker ;;
  logs) logs_worker ;;
  uninstall) remove_worker ;;
  *) printf 'Usage: %s {install|status|logs|uninstall}\n' "$0"; exit 2 ;;
esac
\r'* ]] || fail "Model name must be a non-empty single line."
  check_ollama_model "$OLLAMA_MODEL" || fail "Model '$OLLAMA_MODEL' was not found in the local Ollama model list."

  if ! id ghostcorp-worker >/dev/null 2>&1; then
    useradd --system --home-dir /var/lib/ghostcorp-worker --create-home \
      --shell /usr/sbin/nologin ghostcorp-worker
  fi
  install -d -o root -g root -m 0755 "$INSTALL_DIR"
  if [[ ! -d "$INSTALL_DIR/.git" ]]; then
    git clone --depth 1 --branch main "$REPO" "$INSTALL_DIR"
  else
    git -C "$INSTALL_DIR" fetch origin main
    git -C "$INSTALL_DIR" merge --ff-only origin/main
  fi

  python3 -m venv "$INSTALL_DIR/.venv"
  "$INSTALL_DIR/.venv/bin/python" -m pip install --disable-pip-version-check -r "$INSTALL_DIR/requirements.txt"

  install -d -o root -g ghostcorp-worker -m 0750 "$ENV_DIR"
  printf 'GHOSTCORP_API_BASE=%q\nGHOSTCORP_MACHINE_TOKEN=%q\nGHOSTCORP_LOCAL_MODEL_ENABLED=1\nGHOSTCORP_OLLAMA_URL=http://127.0.0.1:11434\nGHOSTCORP_OLLAMA_MODEL=%q\nGHOSTCORP_WORKER_MAX_TASKS=20\nGHOSTCORP_WORKER_MAX_RUNTIME_SECONDS=3300\nGHOSTCORP_WORKER_IDLE_SECONDS=15\n' \
    "$API_BASE" "$MACHINE_TOKEN" "$OLLAMA_MODEL" > "$ENV_FILE"
  chown root:ghostcorp-worker "$ENV_FILE"
  chmod 0640 "$ENV_FILE"
  unset MACHINE_TOKEN

  cat > "/etc/systemd/system/${SERVICE}.service" <<'UNIT'
[Unit]
Description=GhostCorp governed local-model queue worker
Wants=network-online.target
After=network-online.target ollama.service

[Service]
Type=simple
User=ghostcorp-worker
Group=ghostcorp-worker
WorkingDirectory=/opt/ghostcorp-worker
EnvironmentFile=/etc/ghostcorp/worker.env
ExecStart=/opt/ghostcorp-worker/.venv/bin/python /opt/ghostcorp-worker/scripts/run_worker_loop.py
Restart=always
RestartSec=15
TimeoutStopSec=20
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
LockPersonality=true
RestrictSUIDSGID=true
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
UMask=0077

[Install]
WantedBy=multi-user.target
UNIT

  cat > "$SYNC_SCRIPT" <<'SYNC'
#!/usr/bin/env bash
set -Eeuo pipefail
DIR="/opt/ghostcorp-worker"
SERVICE="ghostcorp-worker"
cd "$DIR"
if [[ -n "$(git status --porcelain)" ]]; then
  echo "Refusing automatic update: checkout contains local modifications."
  exit 1
fi
old="$(git rev-parse HEAD)"
git fetch --quiet origin main
git merge --ff-only --quiet origin/main
new="$(git rev-parse HEAD)"
if [[ "$old" != "$new" ]]; then
  if ! git diff --quiet "$old" "$new" -- requirements.txt; then
    "$DIR/.venv/bin/python" -m pip install --disable-pip-version-check -r "$DIR/requirements.txt"
  fi
  systemctl restart "$SERVICE"
  echo "GhostCorp worker updated to $new and restarted."
else
  echo "GhostCorp worker already current at $new."
fi
SYNC
  chmod 0755 "$SYNC_SCRIPT"

  cat > /etc/systemd/system/ghostcorp-worker-sync.service <<'UNIT'
[Unit]
Description=Fast-forward GhostCorp worker checkout to reviewed main branch
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/ghostcorp-worker-sync
UNIT

  cat > /etc/systemd/system/ghostcorp-worker-sync.timer <<'UNIT'
[Unit]
Description=Periodically check GhostCorp main for reviewed updates

[Timer]
OnBootSec=3min
OnUnitActiveSec=15min
Persistent=true
Unit=ghostcorp-worker-sync.service

[Install]
WantedBy=timers.target
UNIT

  install -m 0755 "$0" "$SELF"
  systemctl daemon-reload
  systemctl enable --now "${SERVICE}.service"
  systemctl enable --now ghostcorp-worker-sync.timer
  info "Installed. Worker restarts automatically; reviewed main-branch updates are checked every 15 minutes."
  info "Check status: sudo ghostcorp-worker status"
}

status_worker() {
  systemctl --no-pager --full status "${SERVICE}.service" || true
  printf '\n'
  systemctl --no-pager list-timers ghostcorp-worker-sync.timer || true
}

logs_worker() {
  journalctl -u "${SERVICE}.service" -n 80 --no-pager
}

remove_worker() {
  need_root
  systemctl disable --now ghostcorp-worker-sync.timer 2>/dev/null || true
  systemctl disable --now "${SERVICE}.service" 2>/dev/null || true
  rm -f /etc/systemd/system/ghostcorp-worker-sync.timer \
    /etc/systemd/system/ghostcorp-worker-sync.service \
    "/etc/systemd/system/${SERVICE}.service" "$SYNC_SCRIPT" "$SELF"
  systemctl daemon-reload
  info "Services removed. Repository and secret file retained at $INSTALL_DIR and $ENV_FILE."
  info "Remove those manually only after backing up anything you need."
}

cmd="${1:-install}"
case "$cmd" in
  install) install_worker ;;
  status) status_worker ;;
  logs) logs_worker ;;
  uninstall) remove_worker ;;
  *) printf 'Usage: %s {install|status|logs|uninstall}\n' "$0"; exit 2 ;;
esac
\n'* && "$MACHINE_TOKEN" != *
  printf 'Exact local Ollama model name (as shown by ollama list): '
  read -r OLLAMA_MODEL
  [[ -n "$OLLAMA_MODEL" ]] || fail "An installed Ollama model is required."
  check_ollama_model "$OLLAMA_MODEL" || fail "Model '$OLLAMA_MODEL' was not found in the local Ollama model list."

  if ! id ghostcorp-worker >/dev/null 2>&1; then
    useradd --system --home-dir /var/lib/ghostcorp-worker --create-home \
      --shell /usr/sbin/nologin ghostcorp-worker
  fi
  install -d -o root -g root -m 0755 "$INSTALL_DIR"
  if [[ ! -d "$INSTALL_DIR/.git" ]]; then
    git clone --depth 1 --branch main "$REPO" "$INSTALL_DIR"
  else
    git -C "$INSTALL_DIR" fetch origin main
    git -C "$INSTALL_DIR" merge --ff-only origin/main
  fi

  python3 -m venv "$INSTALL_DIR/.venv"
  "$INSTALL_DIR/.venv/bin/python" -m pip install --disable-pip-version-check -r "$INSTALL_DIR/requirements.txt"

  install -d -o root -g ghostcorp-worker -m 0750 "$ENV_DIR"
  printf 'GHOSTCORP_API_BASE=%q\nGHOSTCORP_MACHINE_TOKEN=%q\nGHOSTCORP_LOCAL_MODEL_ENABLED=1\nGHOSTCORP_OLLAMA_URL=http://127.0.0.1:11434\nGHOSTCORP_OLLAMA_MODEL=%q\nGHOSTCORP_WORKER_MAX_TASKS=20\nGHOSTCORP_WORKER_MAX_RUNTIME_SECONDS=3300\nGHOSTCORP_WORKER_IDLE_SECONDS=15\n' \
    "$API_BASE" "$MACHINE_TOKEN" "$OLLAMA_MODEL" > "$ENV_FILE"
  chown root:ghostcorp-worker "$ENV_FILE"
  chmod 0640 "$ENV_FILE"
  unset MACHINE_TOKEN

  cat > "/etc/systemd/system/${SERVICE}.service" <<'UNIT'
[Unit]
Description=GhostCorp governed local-model queue worker
Wants=network-online.target
After=network-online.target ollama.service

[Service]
Type=simple
User=ghostcorp-worker
Group=ghostcorp-worker
WorkingDirectory=/opt/ghostcorp-worker
EnvironmentFile=/etc/ghostcorp/worker.env
ExecStart=/opt/ghostcorp-worker/.venv/bin/python /opt/ghostcorp-worker/scripts/run_worker_loop.py
Restart=always
RestartSec=15
TimeoutStopSec=20
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
LockPersonality=true
RestrictSUIDSGID=true
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
UMask=0077

[Install]
WantedBy=multi-user.target
UNIT

  cat > "$SYNC_SCRIPT" <<'SYNC'
#!/usr/bin/env bash
set -Eeuo pipefail
DIR="/opt/ghostcorp-worker"
SERVICE="ghostcorp-worker"
cd "$DIR"
if [[ -n "$(git status --porcelain)" ]]; then
  echo "Refusing automatic update: checkout contains local modifications."
  exit 1
fi
old="$(git rev-parse HEAD)"
git fetch --quiet origin main
git merge --ff-only --quiet origin/main
new="$(git rev-parse HEAD)"
if [[ "$old" != "$new" ]]; then
  if ! git diff --quiet "$old" "$new" -- requirements.txt; then
    "$DIR/.venv/bin/python" -m pip install --disable-pip-version-check -r "$DIR/requirements.txt"
  fi
  systemctl restart "$SERVICE"
  echo "GhostCorp worker updated to $new and restarted."
else
  echo "GhostCorp worker already current at $new."
fi
SYNC
  chmod 0755 "$SYNC_SCRIPT"

  cat > /etc/systemd/system/ghostcorp-worker-sync.service <<'UNIT'
[Unit]
Description=Fast-forward GhostCorp worker checkout to reviewed main branch
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/ghostcorp-worker-sync
UNIT

  cat > /etc/systemd/system/ghostcorp-worker-sync.timer <<'UNIT'
[Unit]
Description=Periodically check GhostCorp main for reviewed updates

[Timer]
OnBootSec=3min
OnUnitActiveSec=15min
Persistent=true
Unit=ghostcorp-worker-sync.service

[Install]
WantedBy=timers.target
UNIT

  install -m 0755 "$0" "$SELF"
  systemctl daemon-reload
  systemctl enable --now "${SERVICE}.service"
  systemctl enable --now ghostcorp-worker-sync.timer
  info "Installed. Worker restarts automatically; reviewed main-branch updates are checked every 15 minutes."
  info "Check status: sudo ghostcorp-worker status"
}

status_worker() {
  systemctl --no-pager --full status "${SERVICE}.service" || true
  printf '\n'
  systemctl --no-pager list-timers ghostcorp-worker-sync.timer || true
}

logs_worker() {
  journalctl -u "${SERVICE}.service" -n 80 --no-pager
}

remove_worker() {
  need_root
  systemctl disable --now ghostcorp-worker-sync.timer 2>/dev/null || true
  systemctl disable --now "${SERVICE}.service" 2>/dev/null || true
  rm -f /etc/systemd/system/ghostcorp-worker-sync.timer \
    /etc/systemd/system/ghostcorp-worker-sync.service \
    "/etc/systemd/system/${SERVICE}.service" "$SYNC_SCRIPT" "$SELF"
  systemctl daemon-reload
  info "Services removed. Repository and secret file retained at $INSTALL_DIR and $ENV_FILE."
  info "Remove those manually only after backing up anything you need."
}

cmd="${1:-install}"
case "$cmd" in
  install) install_worker ;;
  status) status_worker ;;
  logs) logs_worker ;;
  uninstall) remove_worker ;;
  *) printf 'Usage: %s {install|status|logs|uninstall}\n' "$0"; exit 2 ;;
esac
\r'* ]] || fail "Machine token must be a single line."
  printf 'Exact local Ollama model name (as shown by ollama list): '
  read -r OLLAMA_MODEL
  [[ -n "$OLLAMA_MODEL" ]] || fail "An installed Ollama model is required."
  check_ollama_model "$OLLAMA_MODEL" || fail "Model '$OLLAMA_MODEL' was not found in the local Ollama model list."

  if ! id ghostcorp-worker >/dev/null 2>&1; then
    useradd --system --home-dir /var/lib/ghostcorp-worker --create-home \
      --shell /usr/sbin/nologin ghostcorp-worker
  fi
  install -d -o root -g root -m 0755 "$INSTALL_DIR"
  if [[ ! -d "$INSTALL_DIR/.git" ]]; then
    git clone --depth 1 --branch main "$REPO" "$INSTALL_DIR"
  else
    git -C "$INSTALL_DIR" fetch origin main
    git -C "$INSTALL_DIR" merge --ff-only origin/main
  fi

  python3 -m venv "$INSTALL_DIR/.venv"
  "$INSTALL_DIR/.venv/bin/python" -m pip install --disable-pip-version-check -r "$INSTALL_DIR/requirements.txt"

  install -d -o root -g ghostcorp-worker -m 0750 "$ENV_DIR"
  printf 'GHOSTCORP_API_BASE=%q\nGHOSTCORP_MACHINE_TOKEN=%q\nGHOSTCORP_LOCAL_MODEL_ENABLED=1\nGHOSTCORP_OLLAMA_URL=http://127.0.0.1:11434\nGHOSTCORP_OLLAMA_MODEL=%q\nGHOSTCORP_WORKER_MAX_TASKS=20\nGHOSTCORP_WORKER_MAX_RUNTIME_SECONDS=3300\nGHOSTCORP_WORKER_IDLE_SECONDS=15\n' \
    "$API_BASE" "$MACHINE_TOKEN" "$OLLAMA_MODEL" > "$ENV_FILE"
  chown root:ghostcorp-worker "$ENV_FILE"
  chmod 0640 "$ENV_FILE"
  unset MACHINE_TOKEN

  cat > "/etc/systemd/system/${SERVICE}.service" <<'UNIT'
[Unit]
Description=GhostCorp governed local-model queue worker
Wants=network-online.target
After=network-online.target ollama.service

[Service]
Type=simple
User=ghostcorp-worker
Group=ghostcorp-worker
WorkingDirectory=/opt/ghostcorp-worker
EnvironmentFile=/etc/ghostcorp/worker.env
ExecStart=/opt/ghostcorp-worker/.venv/bin/python /opt/ghostcorp-worker/scripts/run_worker_loop.py
Restart=always
RestartSec=15
TimeoutStopSec=20
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
LockPersonality=true
RestrictSUIDSGID=true
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
UMask=0077

[Install]
WantedBy=multi-user.target
UNIT

  cat > "$SYNC_SCRIPT" <<'SYNC'
#!/usr/bin/env bash
set -Eeuo pipefail
DIR="/opt/ghostcorp-worker"
SERVICE="ghostcorp-worker"
cd "$DIR"
if [[ -n "$(git status --porcelain)" ]]; then
  echo "Refusing automatic update: checkout contains local modifications."
  exit 1
fi
old="$(git rev-parse HEAD)"
git fetch --quiet origin main
git merge --ff-only --quiet origin/main
new="$(git rev-parse HEAD)"
if [[ "$old" != "$new" ]]; then
  if ! git diff --quiet "$old" "$new" -- requirements.txt; then
    "$DIR/.venv/bin/python" -m pip install --disable-pip-version-check -r "$DIR/requirements.txt"
  fi
  systemctl restart "$SERVICE"
  echo "GhostCorp worker updated to $new and restarted."
else
  echo "GhostCorp worker already current at $new."
fi
SYNC
  chmod 0755 "$SYNC_SCRIPT"

  cat > /etc/systemd/system/ghostcorp-worker-sync.service <<'UNIT'
[Unit]
Description=Fast-forward GhostCorp worker checkout to reviewed main branch
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/ghostcorp-worker-sync
UNIT

  cat > /etc/systemd/system/ghostcorp-worker-sync.timer <<'UNIT'
[Unit]
Description=Periodically check GhostCorp main for reviewed updates

[Timer]
OnBootSec=3min
OnUnitActiveSec=15min
Persistent=true
Unit=ghostcorp-worker-sync.service

[Install]
WantedBy=timers.target
UNIT

  install -m 0755 "$0" "$SELF"
  systemctl daemon-reload
  systemctl enable --now "${SERVICE}.service"
  systemctl enable --now ghostcorp-worker-sync.timer
  info "Installed. Worker restarts automatically; reviewed main-branch updates are checked every 15 minutes."
  info "Check status: sudo ghostcorp-worker status"
}

status_worker() {
  systemctl --no-pager --full status "${SERVICE}.service" || true
  printf '\n'
  systemctl --no-pager list-timers ghostcorp-worker-sync.timer || true
}

logs_worker() {
  journalctl -u "${SERVICE}.service" -n 80 --no-pager
}

remove_worker() {
  need_root
  systemctl disable --now ghostcorp-worker-sync.timer 2>/dev/null || true
  systemctl disable --now "${SERVICE}.service" 2>/dev/null || true
  rm -f /etc/systemd/system/ghostcorp-worker-sync.timer \
    /etc/systemd/system/ghostcorp-worker-sync.service \
    "/etc/systemd/system/${SERVICE}.service" "$SYNC_SCRIPT" "$SELF"
  systemctl daemon-reload
  info "Services removed. Repository and secret file retained at $INSTALL_DIR and $ENV_FILE."
  info "Remove those manually only after backing up anything you need."
}

cmd="${1:-install}"
case "$cmd" in
  install) install_worker ;;
  status) status_worker ;;
  logs) logs_worker ;;
  uninstall) remove_worker ;;
  *) printf 'Usage: %s {install|status|logs|uninstall}\n' "$0"; exit 2 ;;
esac
