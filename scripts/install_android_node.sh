#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

REPO="https://github.com/koalstingkdelaney-gif/Ghostcorp.git"
REF="${GHOSTCORP_NODE_REF:-main}"
INSTALL_DIR="${HOME}/ghostcorp-node"
CONFIG_DIR="${HOME}/.config/ghostcorp-node"
TOKEN_FILE="${CONFIG_DIR}/node.token"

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
read -r -s -p "Approved node token (input hidden): " NODE_TOKEN
printf '\n'

if [ -z "${COORDINATOR}" ] || [ -z "${NODE_TOKEN}" ]; then
  echo "Coordinator and approved node token are required."
  exit 2
fi

mkdir -p "${CONFIG_DIR}"
chmod 700 "${CONFIG_DIR}"
umask 077
printf '%s' "${NODE_TOKEN}" > "${TOKEN_FILE}"
chmod 600 "${TOKEN_FILE}"
unset NODE_TOKEN

# Bash %q prevents user-entered coordinator text from becoming executable
# shell syntax when the private environment file is sourced.
{
  printf 'GHOSTCORP_NODE_COORDINATOR=%q\n' "${COORDINATOR}"
  printf 'GHOSTCORP_NODE_TOKEN_FILE=%q\n' "${TOKEN_FILE}"
  printf 'GHOSTCORP_NODE_ENABLED=1\n'
} > "${CONFIG_DIR}/node.env"
chmod 600 "${CONFIG_DIR}/node.env"

echo
echo "Bootstrap complete. Starting the presence agent in the foreground."
echo "Keep Termux open while testing. Stop with Ctrl+C."
set -a
. "${CONFIG_DIR}/node.env"
set +a
cd "${INSTALL_DIR}"
python -m scripts.compute_presence
