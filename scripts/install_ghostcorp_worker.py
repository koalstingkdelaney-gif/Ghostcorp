#!/usr/bin/env python3
"""One-time installer for GhostCorp's persistent, governed Linux queue worker.

Requires a persistent Linux host, systemd, Git, Python 3, and a local Ollama
instance with a model already installed. It does not deploy the GhostCorp API.
"""
from __future__ import annotations

import getpass
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

REPO = "https://github.com/koalstingkdelaney-gif/Ghostcorp.git"
INSTALL_DIR = Path("/opt/ghostcorp-worker")
ENV_DIR = Path("/etc/ghostcorp")
ENV_FILE = ENV_DIR / "worker.env"
INSTALLER = Path("/usr/local/bin/ghostcorp-worker")
SYNC_SCRIPT = Path("/usr/local/sbin/ghostcorp-worker-sync")


def run(args: list[str], *, cwd: Path | None = None) -> None:
    subprocess.run(args, cwd=cwd, check=True)


def systemd_quote(value: str) -> str:
    if "\n" in value or "\r" in value:
        raise ValueError("environment values must be single-line")
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def validate_api_base(value: str) -> str:
    parsed = urllib.parse.urlsplit(value)
    if (not parsed.hostname or parsed.username or parsed.password or parsed.query
            or parsed.fragment or parsed.path not in ("", "/")
            or not (parsed.scheme == "https" or
                    (parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}))):
        raise ValueError("API base must be an HTTPS origin, or loopback HTTP for local testing")
    if parsed.port is not None and not 1 <= parsed.port <= 65535:
        raise ValueError("invalid API port")
    return value.rstrip("/")


def get_json(url: str, timeout: int = 8) -> dict:
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}")
        raw = response.read(1_000_001)
    if len(raw) > 1_000_000:
        raise ValueError("health response too large")
    result = json.loads(raw)
    if not isinstance(result, dict):
        raise ValueError("expected a JSON object")
    return result


def check_ollama(model: str) -> None:
    tags = get_json("http://127.0.0.1:11434/api/tags")
    names = {item.get("name", "") for item in tags.get("models", [])}
    if model not in names:
        raise RuntimeError(f"model {model!r} is not installed in local Ollama; available: {', '.join(sorted(names)) or 'none'}")


def check_host() -> None:
    if not sys.platform.startswith("linux"):
        raise RuntimeError("this installer requires a persistent Linux server, not Android/Termux")
    if os.geteuid() != 0:
        raise RuntimeError("run once with sudo: sudo python3 install_ghostcorp_worker.py install")
    for command in ("systemctl", "git", "python3", "useradd"):
        if shutil.which(command) is None:
            raise RuntimeError(f"required command not found: {command}")
    if not Path("/run/systemd/system").exists():
        raise RuntimeError("systemd is not running on this host")


def install() -> None:
    check_host()
    print("GhostCorp persistent worker setup. This does not deploy the backend API.")
    api_base = validate_api_base(input("GhostCorp HTTPS API origin: ").strip())
    machine_token = getpass.getpass("Provisioned GhostCorp machine bearer token (hidden): ").strip()
    if not machine_token:
        raise ValueError("a provisioned machine token is required")
    if "\n" in machine_token or "\r" in machine_token:
        raise ValueError("machine token must be a single line")
    model = input("Exact local Ollama model name (from ollama list): ").strip()
    if not model or "\n" in model or "\r" in model:
        raise ValueError("model name must be a non-empty single line")

    health = get_json(api_base + "/health")
    if health.get("ok") is not True:
        raise RuntimeError("GhostCorp API health check did not return ok=true")
    check_ollama(model)

    if subprocess.run(["id", "ghostcorp-worker"], capture_output=True).returncode != 0:
        run(["useradd", "--system", "--home-dir", "/var/lib/ghostcorp-worker",
             "--create-home", "--shell", "/usr/sbin/nologin", "ghostcorp-worker"])

    INSTALL_DIR.parent.mkdir(parents=True, exist_ok=True)
    if not (INSTALL_DIR / ".git").is_dir():
        run(["git", "clone", "--depth", "1", "--branch", "main", REPO, str(INSTALL_DIR)])
    else:
        status = subprocess.run(["git", "status", "--porcelain"], cwd=INSTALL_DIR,
                                capture_output=True, text=True, check=True).stdout
        if status.strip():
            raise RuntimeError(f"{INSTALL_DIR} has local modifications; refusing to overwrite them")
        run(["git", "fetch", "--quiet", "origin", "main"], cwd=INSTALL_DIR)
        run(["git", "merge", "--ff-only", "origin/main"], cwd=INSTALL_DIR)

    run(["python3", "-m", "venv", str(INSTALL_DIR / ".venv")])
    run([str(INSTALL_DIR / ".venv/bin/python"), "-m", "pip", "install",
         "--disable-pip-version-check", "-r", str(INSTALL_DIR / "requirements.txt")])

    ENV_DIR.mkdir(parents=True, exist_ok=True)
    ENV_DIR.chmod(0o750)
    values = {
        "GHOSTCORP_API_BASE": api_base,
        "GHOSTCORP_MACHINE_TOKEN": machine_token,
        "GHOSTCORP_LOCAL_MODEL_ENABLED": "1",
        "GHOSTCORP_OLLAMA_URL": "http://127.0.0.1:11434",
        "GHOSTCORP_OLLAMA_MODEL": model,
        "GHOSTCORP_WORKER_MAX_TASKS": "20",
        "GHOSTCORP_WORKER_MAX_RUNTIME_SECONDS": "3300",
        "GHOSTCORP_WORKER_IDLE_SECONDS": "15",
    }
    ENV_FILE.write_text("".join(f"{key}={systemd_quote(value)}\n"
                                for key, value in values.items()), encoding="utf-8")
    ENV_FILE.chmod(0o600)
    worker_gid = __import__("grp").getgrnam("ghostcorp-worker").gr_gid
    os.chown(ENV_DIR, 0, worker_gid)
    os.chown(ENV_FILE, 0, worker_gid)
    ENV_FILE.chmod(0o640)

    service = """[Unit]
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
"""
    Path("/etc/systemd/system/ghostcorp-worker.service").write_text(service, encoding="utf-8")

    sync_code = r'''#!/usr/bin/env python3
import subprocess
from pathlib import Path

root = Path("/opt/ghostcorp-worker")
def run(args):
    subprocess.run(args, cwd=root, check=True)

dirty = subprocess.run(["git", "status", "--porcelain"], cwd=root,
                       capture_output=True, text=True, check=True).stdout
if dirty.strip():
    raise SystemExit("Refusing update: worker checkout contains local modifications.")
old = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
run(["git", "fetch", "--quiet", "origin", "main"])
run(["git", "merge", "--ff-only", "--quiet", "origin/main"])
new = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
if old != new:
    changed = subprocess.run(["git", "diff", "--quiet", old, new, "--", "requirements.txt"], cwd=root)
    if changed.returncode == 1:
        run([str(root / ".venv/bin/python"), "-m", "pip", "install",
             "--disable-pip-version-check", "-r", str(root / "requirements.txt")])
    elif changed.returncode != 0:
        raise SystemExit("Could not inspect dependency changes.")
    subprocess.run(["systemctl", "restart", "ghostcorp-worker.service"], check=True)
    print("Worker updated and restarted at " + new)
else:
    print("Worker already current at " + new)
'''
    SYNC_SCRIPT.write_text(sync_code, encoding="utf-8")
    SYNC_SCRIPT.chmod(0o755)

    sync_service = """[Unit]
Description=Fast-forward GhostCorp worker checkout to reviewed main branch
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 /usr/local/sbin/ghostcorp-worker-sync
"""
    Path("/etc/systemd/system/ghostcorp-worker-sync.service").write_text(sync_service, encoding="utf-8")
    timer = """[Unit]
Description=Periodically check GhostCorp main for reviewed updates

[Timer]
OnBootSec=3min
OnUnitActiveSec=15min
Persistent=true
Unit=ghostcorp-worker-sync.service

[Install]
WantedBy=timers.target
"""
    Path("/etc/systemd/system/ghostcorp-worker-sync.timer").write_text(timer, encoding="utf-8")

    if not Path(__file__).is_file():
        raise RuntimeError("run the installer from a saved file, not standard input")
    shutil.copy2(__file__, INSTALLER)
    INSTALLER.chmod(0o755)
    run(["systemctl", "daemon-reload"])
    run(["systemctl", "enable", "--now", "ghostcorp-worker.service"])
    run(["systemctl", "enable", "--now", "ghostcorp-worker-sync.timer"])
    print("Installed. Worker is supervised by systemd; reviewed main updates are checked every 15 minutes.")
    print("Status: sudo ghostcorp-worker status")
    print("Logs:   sudo ghostcorp-worker logs")


def status() -> None:
    subprocess.run(["systemctl", "--no-pager", "--full", "status", "ghostcorp-worker.service"])
    subprocess.run(["systemctl", "--no-pager", "list-timers", "ghostcorp-worker-sync.timer"])


def logs() -> None:
    subprocess.run(["journalctl", "-u", "ghostcorp-worker.service", "-n", "80", "--no-pager"])


def uninstall() -> None:
    check_host()
    for unit in ("ghostcorp-worker-sync.timer", "ghostcorp-worker.service"):
        subprocess.run(["systemctl", "disable", "--now", unit], check=False)
    for path in (
        Path("/etc/systemd/system/ghostcorp-worker-sync.timer"),
        Path("/etc/systemd/system/ghostcorp-worker-sync.service"),
        Path("/etc/systemd/system/ghostcorp-worker.service"),
        SYNC_SCRIPT,
        INSTALLER,
    ):
        path.unlink(missing_ok=True)
    run(["systemctl", "daemon-reload"])
    print("Service files removed. Repository and private token file were retained for safety.")
    print("Review and remove /opt/ghostcorp-worker and /etc/ghostcorp/worker.env manually if desired.")


def main() -> int:
    command = sys.argv[1] if len(sys.argv) > 1 else "install"
    try:
        if command == "install":
            install()
        elif command == "status":
            status()
        elif command == "logs":
            logs()
        elif command == "uninstall":
            uninstall()
        else:
            print("Usage: ghostcorp-worker {install|status|logs|uninstall}", file=sys.stderr)
            return 2
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError,
            urllib.error.URLError) as exc:
        print(f"[GhostCorp] ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
