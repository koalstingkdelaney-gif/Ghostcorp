"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { inspectRepository, writeOutputs } = require("../index");

function fixture() {
  return fs.mkdtempSync(path.join(os.tmpdir(), "ghostcorp-readiness-"));
}

test("reports a clean repository with changelog, workflow, and lockfile", () => {
  const root = fixture();
  fs.writeFileSync(path.join(root, "CHANGELOG.md"), "# Changelog\n");
  fs.mkdirSync(path.join(root, ".github", "workflows"), { recursive: true });
  fs.writeFileSync(path.join(root, ".github", "workflows", "ci.yml"), "name: CI\n");
  fs.writeFileSync(path.join(root, "package.json"), "{}");
  fs.writeFileSync(path.join(root, "package-lock.json"), "{}");
  const report = inspectRepository(root);
  assert.equal(report.passed, true);
  assert.equal(report.warnings.length, 0);
  assert.equal(report.checks.length, 3);
});

test("warns when changelog, workflows, and dependency lockfile are missing", () => {
  const root = fixture();
  fs.writeFileSync(path.join(root, "pyproject.toml"), "[project]\nname='demo'\n");
  const report = inspectRepository(root);
  assert.equal(report.passed, false);
  assert.equal(report.warnings.length, 3);
});

test("skips lockfile checks when no supported dependency manifest exists", () => {
  const root = fixture();
  const report = inspectRepository(root);
  assert.equal(report.checks.find((item) => item.name === "dependency-lockfiles").status, "skipped");
});

test("rejects paths that escape the repository", () => {
  const root = fixture();
  assert.throws(() => inspectRepository(root, { changelog: "../outside.md" }), /inside the repository/);
  assert.throws(() => writeOutputs({ checks: [], warnings: [], passed: true }, "../report.json", root), /inside the repository/);
});

test("rejects symlink paths that escape the repository", () => {
  const root = fixture();
  const outside = fixture();
  fs.writeFileSync(path.join(outside, "secret.md"), "private");
  fs.symlinkSync(outside, path.join(root, "external"), "dir");
  assert.throws(() => inspectRepository(root, { changelog: "external/secret.md" }), /outside the repository/);
  assert.throws(() => writeOutputs({ checks: [], warnings: [], passed: true }, "external/report.json", root), /outside the repository/);
});
