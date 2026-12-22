"""GhostCorp Universal Forge: bounded repository intake and capability registry.

Discovery is metadata-only. Third-party source is never executed by discovery.
Build requests require explicit owner approval and a preinstalled Docker image.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query\nfrom fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

SPDX_ALLOWLIST = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "0BSD", "MPL-2.0"}
PROFILES = {
    "python": ("ghostcorp-forge-python:3.12", ["python", "-m", "pytest", "-q"]),
    "node": ("ghostcorp-forge-node:22", ["npm", "test", "--", "--runInBand"]),
}
SAFE_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def _now() -> int:
    return int(time.time())


def evaluate_repository(item: dict) -> dict:
    """Conservative metadata triage, not a vulnerability scan or legal opinion."""
    license_info = item.get("license") or {}
    spdx = license_info.get("spdx_id") or "NOASSERTION"
    archived = bool(item.get("archived"))
    pushed = item.get("pushed_at") or ""
    age_days = None
    try:
        age_days = max(0, (_now() - int(time.mktime(time.strptime(pushed[:10], "%Y-%m-%d")))) // 86400)
    except (ValueError, TypeError, OverflowError):
        pass
    flags = []
    if archived:
        flags.append("ARCHIVED_REPOSITORY")
    if spdx not in SPDX_ALLOWLIST:
        flags.append("LICENSE_REVIEW_REQUIRED")
    if age_days is None or age_days > 730:
        flags.append("MAINTENANCE_REVIEW_REQUIRED")
    if item.get("disabled"):
        flags.append("DISABLED_REPOSITORY")
    eligible = not archived and not item.get("disabled") and spdx in SPDX_ALLOWLIST
    return {
        "license_spdx": spdx,
        "license_status": "ALLOWLISTED_NEEDS_COMPATIBILITY_REVIEW" if spdx in SPDX_ALLOWLIST else "REVIEW_REQUIRED",
        "maintenance_age_days": age_days,
        "security_status": "METADATA_TRIAGE_ONLY",
        "risk_flags": flags,
        "eligible_for_sandbox_review": eligible,
        "score": max(0, 100 - (35 if archived else 0) - (30 if spdx not in SPDX_ALLOWLIST else 0) - (15 if age_days is None or age_days > 730 else 0)),
    }


class ForgeStore:
    def __init__(self, db_path: str):
        self.path = db_path
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(db_path, check_same_thread=False, timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA busy_timeout=30000")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS forge_repositories (
          full_name TEXT PRIMARY KEY, html_url TEXT NOT NULL, description TEXT DEFAULT '',
          default_branch TEXT DEFAULT 'main', stars INTEGER DEFAULT 0, license_spdx TEXT DEFAULT '',
          evaluation_json TEXT NOT NULL, source_json TEXT NOT NULL, discovered_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS forge_capabilities (
          id INTEGER PRIMARY KEY AUTOINCREMENT, repository_full_name TEXT NOT NULL,
          capability TEXT NOT NULL, description TEXT DEFAULT '', status TEXT NOT NULL DEFAULT 'CANDIDATE',
          evidence_json TEXT DEFAULT '{}', created_at INTEGER NOT NULL,
          UNIQUE(repository_full_name, capability)
        );
        CREATE TABLE IF NOT EXISTS forge_builds (
          id INTEGER PRIMARY KEY AUTOINCREMENT, repository_full_name TEXT NOT NULL,
          profile TEXT NOT NULL, status TEXT NOT NULL, result_json TEXT DEFAULT '{}',
          created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL
        );
        """)
        self.db.commit()

    def save_repository(self, item: dict, evaluation: dict):
        full_name = item["full_name"]
        self.db.execute("""INSERT INTO forge_repositories
          (full_name,html_url,description,default_branch,stars,license_spdx,evaluation_json,source_json,discovered_at)
          VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(full_name) DO UPDATE SET
          html_url=excluded.html_url, description=excluded.description,
          default_branch=excluded.default_branch, stars=excluded.stars,
          license_spdx=excluded.license_spdx, evaluation_json=excluded.evaluation_json,
          source_json=excluded.source_json, discovered_at=excluded.discovered_at""",
          (full_name, item.get("html_url", ""), item.get("description") or "",
           item.get("default_branch") or "main", int(item.get("stargazers_count") or 0),
           evaluation["license_spdx"], json.dumps(evaluation), json.dumps(item), _now()))
        self.db.commit()

    def repositories(self, limit: int = 50):
        rows = self.db.execute("SELECT * FROM forge_repositories ORDER BY discovered_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) | {"evaluation": json.loads(r["evaluation_json"])} for r in rows]

    def add_capability(self, full_name: str, capability: str, description: str):
        if not self.db.execute("SELECT 1 FROM forge_repositories WHERE full_name=?", (full_name,)).fetchone():
            raise LookupError("repository must be discovered before adding a capability")
        self.db.execute("""INSERT INTO forge_capabilities(repository_full_name,capability,description,created_at)
          VALUES(?,?,?,?) ON CONFLICT(repository_full_name,capability) DO UPDATE SET description=excluded.description""",
          (full_name, capability, description, _now()))
        self.db.commit()

    def capabilities(self, limit: int = 100):
        rows = self.db.execute("SELECT * FROM forge_capabilities ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) | {"evidence": json.loads(r["evidence_json"])} for r in rows]

    def create_build(self, full_name: str, profile: str) -> int:
        if profile not in PROFILES:
            raise ValueError("unsupported build profile")
        row = self.db.execute("SELECT evaluation_json FROM forge_repositories WHERE full_name=?", (full_name,)).fetchone()
        if not row:
            raise LookupError("repository not found")
        evaluation = json.loads(row["evaluation_json"])
        if not evaluation["eligible_for_sandbox_review"]:
            raise ValueError("repository is not eligible for sandbox review; resolve license and archive flags first")
        cur = self.db.execute("INSERT INTO forge_builds(repository_full_name,profile,status,created_at,updated_at) VALUES(?,?,'AWAITING_OWNER_APPROVAL',?,?)",
                              (full_name, profile, _now(), _now()))
        self.db.commit()
        return int(cur.lastrowid)

    def set_build_status(self, build_id: int, status: str, result: dict):
        self.db.execute("UPDATE forge_builds SET status=?,result_json=?,updated_at=? WHERE id=?",
                        (status, json.dumps(result), _now(), build_id))
        self.db.commit()

    def builds(self, limit: int = 50):
        rows = self.db.execute("SELECT * FROM forge_builds ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) | {"result": json.loads(r["result_json"])} for r in rows]


class Forge:
    def __init__(self, db_path: str):
        self.store = ForgeStore(db_path)

    def discover(self, query: str, limit: int = 10):
        if not query.strip() or len(query) > 180:
            raise ValueError("query must contain 1-180 characters")
        response = httpx.get(
            "https://api.github.com/search/repositories",
            params={"q": query, "sort": "stars", "order": "desc", "per_page": limit},
            headers={"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"},
            timeout=12.0, follow_redirects=False,
        )
        if response.status_code == 403:
            raise RuntimeError("GitHub API rate limit or access restriction; retry later")
        response.raise_for_status()
        payload = response.json()
        results = []
        for item in payload.get("items", []):
            if not SAFE_REPO.fullmatch(item.get("full_name", "")):
                continue
            evaluation = evaluate_repository(item)
            self.store.save_repository(item, evaluation)
            results.append({"full_name": item["full_name"], "html_url": item.get("html_url"),
                            "description": item.get("description"), "stars": item.get("stargazers_count", 0),
                            "evaluation": evaluation})
        return {"total_count": payload.get("total_count", 0), "returned": len(results), "repositories": results,
                "discovery_mode": "PUBLIC_GITHUB_METADATA_ONLY"}

    def run_build(self, build_id: int):
        """Clone without submodules, then run a fixed test command in a no-network container."""
        row = self.store.db.execute("SELECT * FROM forge_builds WHERE id=?", (build_id,)).fetchone()
        if not row:
            raise LookupError("build request not found")
        if row["status"] != "AWAITING_OWNER_APPROVAL":
            raise ValueError("build request is not awaiting approval")
        profile = row["profile"]
        if profile not in PROFILES:
            raise ValueError("unsupported build profile")
        full_name = row["repository_full_name"]
        if not SAFE_REPO.fullmatch(full_name):
            raise ValueError("invalid repository identifier")
        workspace = Path(os.environ.get("GHOSTCORP_FORGE_WORKSPACES", "/tmp/ghostcorp-forge")).resolve()
        workspace.mkdir(parents=True, exist_ok=True)
        self.store.set_build_status(build_id, "RUNNING", {"phase": "clone"})
        temp_dir = Path(tempfile.mkdtemp(prefix="forge-", dir=str(workspace)))
        try:
            clone = subprocess.run(
                ["git", "-c", "protocol.file.allow=never", "clone", "--depth", "1", "--no-recurse-submodules",
                 f"https://github.com/{full_name}.git", str(temp_dir / "source")],
                capture_output=True, text=True, timeout=90, check=False,
            )
            if clone.returncode:
                raise RuntimeError("source checkout failed: " + clone.stderr[-1200:])
            image, command = PROFILES[profile]
            if shutil.which("docker") is None:
                raise RuntimeError("Docker is unavailable; install and verify Docker before running approved builds")
            run = subprocess.run(
                ["docker", "run", "--rm", "--pull=never", "--network=none", "--read-only",
                 "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=128",
                 "--memory=1g", "--cpus=1", "--tmpfs", "/tmp:rw,noexec,nosuid,size=256m",
                 "-v", f"{temp_dir / 'source'}:/workspace:ro", "-w", "/workspace", image, *command],
                capture_output=True, text=True, timeout=600, check=False,
            )
            result = {"exit_code": run.returncode, "stdout": run.stdout[-5000:], "stderr": run.stderr[-5000:],
                      "image": image, "network": "disabled", "source_mount": "read-only"}
            self.store.set_build_status(build_id, "PASSED" if run.returncode == 0 else "FAILED", result)
            return {"build_id": build_id, "status": "PASSED" if run.returncode == 0 else "FAILED", "result": result}
        except Exception as exc:
            self.store.set_build_status(build_id, "ERROR", {"error": str(exc)[:1000]})
            raise
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)


class CapabilityIn(BaseModel):
    repository_full_name: str = Field(min_length=3, max_length=200)
    capability: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=1000)


class BuildIn(BaseModel):
    repository_full_name: str = Field(min_length=3, max_length=200)
    profile: str = Field(pattern=r"^(python|node)$")


def build_forge_router(forge: Forge, require_admin, guard_mutation):
    router = APIRouter(prefix="/api/forge", tags=["universal-forge"])

    @router.get("/ui", response_class=HTMLResponse, dependencies=[Depends(require_admin)])
    def owner_dashboard_ui():
        return HTMLResponse("""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>GhostCorp Universal Forge</title><style>
:root{color-scheme:dark;font:15px system-ui;background:#090d12;color:#e8f0f6}
body{margin:0;padding:24px;max-width:1100px;margin-inline:auto}
header{display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap}
h1{font-size:25px;margin:0}p,small{color:#9aabb9}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin:22px 0}
article{background:#121a22;border:1px solid #273441;border-radius:12px;padding:16px}
strong{font-size:25px;display:block;margin-top:8px}
section{margin:22px 0}h2{font-size:17px}pre{white-space:pre-wrap;overflow-wrap:anywhere;color:#c7d6e2}
button{background:#183b3a;color:#eafffb;border:1px solid #31716c;border-radius:8px;padding:9px 14px}
</style></head><body><header><div><h1>GhostCorp Universal Forge</h1><p>Owner-only repository intelligence and capability operations</p></div><button id="refresh">Refresh</button></header>
<div class="grid" id="counts"></div><section><h2>Repositories</h2><pre id="repositories">Loading…</pre></section>
<section><h2>Capabilities</h2><pre id="capabilities">Loading…</pre></section>
<section><h2>Build queue</h2><pre id="builds">Loading…</pre></section>
<small>Metadata triage is not a security certification. Third-party builds require explicit approval and an isolated worker.</small>
<script>
const el=id=>document.getElementById(id);
async function load(){el("refresh").disabled=true;try{
const r=await fetch("/api/forge/dashboard?limit=50",{credentials:"same-origin",headers:{Accept:"application/json"}});
if(!r.ok)throw new Error(r.status===401||r.status===403?"Owner sign-in required":"Dashboard request failed: "+r.status);
const d=await r.json(),c=d.status.counts;
el("counts").replaceChildren(...Object.entries(c).map(([k,v])=>{const a=document.createElement("article"),s=document.createElement("strong");a.textContent=k.replaceAll("_"," ");s.textContent=String(v);a.append(s);return a}));
for(const [key,id] of [["repositories","repositories"],["capabilities","capabilities"],["builds","builds"]])el(id).textContent=JSON.stringify(d[key],null,2);
}catch(e){for(const id of ["repositories","capabilities","builds"])el(id).textContent=e.message}finally{el("refresh").disabled=false}}
el("refresh").addEventListener("click",load);load();
</script></body></html>""")

    @router.get("/status", dependencies=[Depends(require_admin)])
    def status():
        return {"name": "GhostCorp Universal Forge", "milestone": 1,
                "components": {"github_discovery": "READY", "metadata_evaluator": "PRELIMINARY",
                               "capability_registry": "READY", "isolated_builds": "APPROVAL_GATED",
                               "owner_dashboard": "READY"},
                "counts": {"repositories": len(forge.store.repositories(1000)),
                           "capabilities": len(forge.store.capabilities(1000)),
                           "builds": len(forge.store.builds(1000))},
                "deployment": "BACKEND_CODE_ONLY_NOT_PRODUCTION_VERIFIED"}

    @router.get("/dashboard", dependencies=[Depends(require_admin)])
    def dashboard(limit: int = Query(default=25, ge=1, le=100)):
        return {"status": status(), "repositories": forge.store.repositories(limit),
                "capabilities": forge.store.capabilities(limit), "builds": forge.store.builds(limit)}

    @router.post("/discover", dependencies=[Depends(require_admin)])
    def discover(query: str = Query(min_length=1, max_length=180), limit: int = Query(default=10, ge=1, le=20)):
        guard_mutation()
        try:
            return forge.discover(query, limit)
        except (httpx.HTTPError, RuntimeError) as exc:
            raise HTTPException(502, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post("/capabilities", dependencies=[Depends(require_admin)])
    def add_capability(body: CapabilityIn):
        guard_mutation()
        try:
            forge.store.add_capability(body.repository_full_name, body.capability, body.description)
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        return {"created": True, "capabilities": forge.store.capabilities(100)}

    @router.post("/builds", dependencies=[Depends(require_admin)])
    def request_build(body: BuildIn):
        guard_mutation()
        try:
            build_id = forge.store.create_build(body.repository_full_name, body.profile)
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"build_id": build_id, "status": "AWAITING_OWNER_APPROVAL",
                "notice": "Third-party source is not executed until this specific build is approved."}

    @router.post("/builds/{build_id}/approve", dependencies=[Depends(require_admin)])
    def approve_build(build_id: int):
        guard_mutation()
        try:
            return forge.run_build(build_id)
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            raise HTTPException(503, str(exc)) from exc

    return router
