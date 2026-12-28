"use strict";

const fs = require("node:fs");
const path = require("node:path");

function readInput(name, fallback) {
  const value = process.env[`INPUT_${name.toUpperCase().replace(/-/g, "_")}`];
  return value === undefined || value.trim() === "" ? fallback : value.trim();
}

function inside(root, candidate) {
  return candidate === root || candidate.startsWith(root + path.sep);
}

function resolveWorkspacePath(root, relative, label) {
  const rootReal = fs.realpathSync(root);
  const resolved = path.resolve(rootReal, relative);
  if (!inside(rootReal, resolved) || resolved === rootReal) {
    throw new Error(`${label} path must stay inside the repository`);
  }
  let ancestor = resolved;
  while (!fs.existsSync(ancestor) && ancestor !== rootReal) ancestor = path.dirname(ancestor);
  const realAncestor = fs.realpathSync(ancestor);
  if (!inside(rootReal, realAncestor)) throw new Error(`${label} path resolves outside the repository`);
  if (fs.existsSync(resolved)) {
    const real = fs.realpathSync(resolved);
    if (!inside(rootReal, real)) throw new Error(`${label} path resolves outside the repository`);
    return real;
  }
  return resolved;
}

function listFiles(directory) {
  try {
    return fs.readdirSync(directory, { withFileTypes: true })
      .filter((entry) => entry.isFile())
      .map((entry) => entry.name);
  } catch (error) {
    if (error.code === "ENOENT" || error.code === "ENOTDIR") return [];
    throw error;
  }
}

function inspectRepository(root, options = {}) {
  const changelog = options.changelog || "CHANGELOG.md";
  const workflowDir = options.workflowDir || ".github/workflows";
  const checks = [];
  const warnings = [];

  const changelogPath = resolveWorkspacePath(root, changelog, "changelog");
  if (fs.existsSync(changelogPath) && fs.statSync(changelogPath).isFile()) {
    const text = fs.readFileSync(changelogPath, "utf8").trim();
    checks.push({ name: "changelog", status: text ? "passed" : "warning", detail: text ? "Changelog exists and is non-empty." : "Changelog is empty." });
    if (!text) warnings.push("Changelog is empty.");
  } else {
    checks.push({ name: "changelog", status: "warning", detail: `Missing ${changelog}.` });
    warnings.push(`Missing ${changelog}.`);
  }

  const workflowPath = resolveWorkspacePath(root, workflowDir, "workflow directory");
  const workflows = listFiles(workflowPath).filter((name) => /\.ya?ml$/i.test(name));
  checks.push({ name: "workflows", status: workflows.length ? "passed" : "warning", detail: workflows.length ? `${workflows.length} workflow file(s) found.` : `No workflow YAML files found in ${workflowDir}.` });
  if (!workflows.length) warnings.push(`No workflow YAML files found in ${workflowDir}.`);

  const lockfileRules = [
    { manifest: "package.json", locks: ["package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "bun.lockb"] },
    { manifest: "pyproject.toml", locks: ["uv.lock", "poetry.lock", "Pipfile.lock"] },
    { manifest: "Pipfile", locks: ["Pipfile.lock"] },
    { manifest: "Cargo.toml", locks: ["Cargo.lock"] },
    { manifest: "go.mod", locks: ["go.sum"] },
    { manifest: "Gemfile", locks: ["Gemfile.lock"] },
    { manifest: "composer.json", locks: ["composer.lock"] },
  ];
  const missing = [];
  const detected = [];
  for (const rule of lockfileRules) {
    const manifest = resolveWorkspacePath(root, rule.manifest, "manifest");
    if (fs.existsSync(manifest)) {
      detected.push(rule.manifest);
      const hasLock = rule.locks.some((lock) => fs.existsSync(resolveWorkspacePath(root, lock, "lockfile")));
      if (!hasLock) missing.push(rule.manifest);
    }
  }
  if (!detected.length) {
    checks.push({ name: "dependency-lockfiles", status: "skipped", detail: "No supported dependency manifest detected." });
  } else if (missing.length) {
    const detail = `No recognized lockfile found for: ${missing.join(", ")}.`;
    checks.push({ name: "dependency-lockfiles", status: "warning", detail });
    warnings.push(detail);
  } else {
    checks.push({ name: "dependency-lockfiles", status: "passed", detail: `Lockfile evidence found for ${detected.join(", ")}.` });
  }

  return {
    schema_version: 1,
    generated_at: new Date().toISOString(),
    source_commit: process.env.GITHUB_SHA || null,
    source_ref: process.env.GITHUB_REF || null,
    checks,
    warnings,
    passed: warnings.length === 0,
  };
}

function writeOutputs(report, reportPath, root) {
  const resolved = resolveWorkspacePath(root, reportPath, "report");
  fs.mkdirSync(path.dirname(resolved), { recursive: true });
  const parentReal = fs.realpathSync(path.dirname(resolved));
  const rootReal = fs.realpathSync(root);
  if (!inside(rootReal, parentReal)) throw new Error("report parent resolves outside the repository");
  if (fs.existsSync(resolved) && !inside(rootReal, fs.realpathSync(resolved))) {
    throw new Error("report target resolves outside the repository");
  }
  fs.writeFileSync(resolved, JSON.stringify(report, null, 2) + "\n", { mode: 0o600 });
  const output = process.env.GITHUB_OUTPUT;
  if (output) {
    fs.appendFileSync(output, `passed=${report.passed}\nwarning-count=${report.warnings.length}\nreport-path=${path.relative(rootReal, resolved)}\n`);
  }
  const summary = process.env.GITHUB_STEP_SUMMARY;
  if (summary) {
    const rows = report.checks.map((check) => `| ${check.name} | ${check.status} | ${check.detail.replace(/\|/g, "\\|")} |`).join("\n");
    fs.appendFileSync(summary, `## GhostCorp release readiness\n\n| Check | Status | Detail |\n|---|---|---|\n${rows}\n\nWarnings: ${report.warnings.length}\n\nReport: ${path.relative(rootReal, resolved)}\n`);
  }
  return resolved;
}

function run() {
  const root = process.env.GITHUB_WORKSPACE || process.cwd();
  const report = inspectRepository(root, {
    changelog: readInput("changelog", "CHANGELOG.md"),
    workflowDir: readInput("workflow-dir", ".github/workflows"),
  });
  const reportPath = writeOutputs(report, readInput("report-path", "ghostcorp-release-readiness.json"), root);
  console.log(`GhostCorp release readiness: ${report.passed ? "passed" : "warnings"}; ${report.warnings.length} warning(s); report at ${path.relative(root, reportPath)}`);
  if (readInput("fail-on-warnings", "false").toLowerCase() === "true" && report.warnings.length) {
    process.exitCode = 1;
  }
}

if (require.main === module) {
  try {
    run();
  } catch (error) {
    console.error(`GhostCorp Release Readiness failed: ${error.message}`);
    process.exitCode = 1;
  }
}

module.exports = { inspectRepository, writeOutputs };
