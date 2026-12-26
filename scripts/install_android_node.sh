#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

REPO="https://github.com/koalstingkdelaney-gif/Ghostcorp.git"
REF="${GHOSTCORP_NODE_REF:-main}"
INSTALL_DIR="${HOME}/ghostcorp-node"
CONFIG_DIR="${HOME}/.config/ghostcorp-node"
TOKEN_FILE="${CONFIG_DIR}/node.token"
CONFIG_FILE="${CONFIG_DIR}/node.env"

if [ ! -d "${PREFIX:-}/." ] || ! command -v pkg >/dev/null 2>&1; then
  echo "This bootstrap is for Termux on Android. Install Termux from a trusted source first."
  exit 1
fi

echo "GhostCorp Android node bootstrap"
echo "This installs the opt-in presence agent only. It does not enable remote shell or file access."

pkg update -y
pkg install -y python git

if [ -d "${INSTALL_DIR}/.git" ]; then
  git -C "${INSTALL_DIR}" fetch --depth 1 origin "${REF}"
  git -C "${INSTALL_DIR}" checkout -f FETCH_HEAD
else
  git clone --depth 1 --branch "${REF}" "${REPO}" "${INSTALL_DIR}"
fi

python -m pip install --upgrade httpx

read -r -p "GhostCorp coordinator HTTPS origin (example: https://api.example.com): " COORDINATOR
if [ -z "${COORDINATOR}" ]; then
  echo "Coordinator is required."
  exit 2
fi

# Validate the origin as data before writing any configuration or credentials.
python - "${COORDINATOR}" <<'PY'
import sys
from urllib.parse import urlsplit

value = sys.argv[1]
try:
    parsed = urlsplit(value)
    # Accessing .port validates numeric syntax and the 1..65535 range.
    port = parsed.port
    valid = (
        value == value.strip()
        and parsed.scheme == "https"
        and bool(parsed.hostname)
        and parsed.username is None
        and parsed.password is None
        and parsed.path in ("", "/")
        and not parsed.query
        and not parsed.fragment
        and (port is None or 1 <= port <= 65535)
    )
except ValueError:
    valid = False
if not valid:
    raise SystemExit("Coordinator must be a valid HTTPS origin with no credentials, path, query, or fragment.")
PY

mkdir -p "${CONFIG_DIR}"
chmod 700 "${CONFIG_DIR}"
umask 077

# Keep the only working credential on retries. Enrollment approval returns it once.
if [ -s "${TOKEN_FILE}" ]; then
  echo "Reusing the existing enrolled node token."
else
  read -r -s -p "Approved node token (input hidden): " NODE_TOKEN
  printf '\n'
  if [ -z "${NODE_TOKEN}" ]; then
    echo "An approved node token is required."
    exit 2
  fi
  TOKEN_TMP="${TOKEN_FILE}.tmp.$$"
  printf '%s' "${NODE_TOKEN}" > "${TOKEN_TMP}"
  chmod 600 "${TOKEN_TMP}"
  mv -f "${TOKEN_TMP}" "${TOKEN_FILE}"
  unset NODE_TOKEN
fi

# %q produces a shell-escaped value; only this generated, private file is sourced.
{
  printf 'GHOSTCORP_NODE_COORDINATOR=%q\n' "${COORDINATOR}"
  printf 'GHOSTCORP_NODE_TOKEN_FILE=%q\n' "${TOKEN_FILE}"
  printf 'GHOSTCORP_NODE_ENABLED=1\n'
} > "${CONFIG_FILE}.tmp"
chmod 600 "${CONFIG_FILE}.tmp"
mv -f "${CONFIG_FILE}.tmp" "${CONFIG_FILE}"

echo
echo "Bootstrap complete. Starting the presence agent in the foreground."
echo "Keep Termux open while testing. Stop with Ctrl+C."
set -a
. "${CONFIG_FILE}"
set +a
cd "${INSTALL_DIR}"
python -m scripts.compute_presence
