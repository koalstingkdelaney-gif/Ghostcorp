# GhostCorp Release Readiness Action

A small, dependency-free GitHub Action that checks release hygiene and writes a JSON report plus a GitHub Actions step summary.

## Current scope

- Checks that the configured changelog exists and is non-empty.
- Checks that the configured GitHub Actions workflow directory contains YAML workflows.
- Detects common dependency manifests and warns when a recognized lockfile is missing.
- Writes a machine-readable report with the source commit and check results.
- Uses only Node.js built-ins. It makes no network requests, reads no credentials, and does not publish releases or modify dependency files.

This is an early prototype. It does **not** verify that CI has passed, validate changelog semantics, inspect dependency vulnerabilities, guarantee reproducible builds, or certify a release as safe. Its warnings are evidence gaps, not a security verdict.

## Usage

```yaml
name: Release readiness
on:
  pull_request:
  push:
    tags:
      - "v*"

permissions:
  contents: read

jobs:
  readiness:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          persist-credentials: false
      - uses: ./marketplace/release-readiness-action
        id: readiness
        with:
          fail-on-warnings: "false"
      - uses: actions/upload-artifact@v4
        with:
          name: ghostcorp-release-readiness
          path: ghostcorp-release-readiness.json
```

For a standalone Marketplace listing, this package must be extracted to a dedicated public repository so `action.yml` is at that repository's root. The current backend repository is not itself a Marketplace Action repository.

## Inputs

| Input | Default | Purpose |
|---|---|---|
| `changelog` | `CHANGELOG.md` | Changelog path relative to the repository root |
| `workflow-dir` | `.github/workflows` | Workflow directory relative to the repository root |
| `fail-on-warnings` | `false` | Fail the step if warnings exist |
| `report-path` | `ghostcorp-release-readiness.json` | Relative JSON report path |

## Outputs

- `passed`: whether no warnings were emitted
- `warning-count`: number of warnings
- `report-path`: generated report path

## Development

Run the tests with Node.js:

```sh
node --test marketplace/release-readiness-action/test/*.test.js
```

No Marketplace listing or paid plan exists yet. This prototype is not a paid product and must not be described as one. Any commercial GitHub App would be a separate product with its own installation, permission, privacy, billing, and support requirements.
