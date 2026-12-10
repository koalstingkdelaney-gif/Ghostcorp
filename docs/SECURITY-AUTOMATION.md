# Dependency and workflow security automation

This is a backend repository CI check, not a third-party vulnerability scanner or a deployed website assessment.

## What it does

The `dependency-audit` job in `.github/workflows/tests.yml` installs `pip-audit==2.10.1`, then resolves `requirements-dev.txt` and the optional `requirements-meshtastic.txt` together and checks them against known Python advisories using the default [PyPI advisory service](https://github.com/pypa/pip-audit). It runs on the workflow's matching pushes and pull requests, its weekly schedule on the default branch, and manual dispatch. The job fails if the audit detects a vulnerability or cannot complete; investigate the output rather than bypassing a failure. CI queries PyPI with package names and versions; do not insert private project URLs or credentials into public requirement files. Running an audit resolves dependencies and is not a safe way to execute an untrusted requirements file.

The workflow pins `actions/checkout` and `actions/setup-python` to full commit IDs resolved from the official repositories' `v6` tags. Checkout disables credential persistence, and the workflow retains read-only repository-token permissions. These actions use Node 24 and require compatible GitHub Actions runners; the workflow uses GitHub-hosted Ubuntu runners. `.github/dependabot.yml` requests weekly reviewable pip and Actions update PRs after it is present on the default branch and the relevant GitHub feature runs. It does not itself enable repository security settings, auto-merge PRs or guarantee updates. Review release notes, permissions, license and changes before merging.

## Verification and limitations

A local `pip-audit 2.10.1` run against the combined requirement files returned no known vulnerabilities in its resolved Python 3.11 dependency set at the time checked. This says nothing about unknown vulnerabilities, the application source, JavaScript, OS packages, container base image, deployed environments, or another resolver/platform. Dependencies and transitive audit-tool dependencies are not hash-locked; resolving requirements today does not prove an identical production build. The audit uses network services and can fail on an outage. The optional `meshtastic` dependency has GPL-3.0-only licensing implications; inclusion here is an audit, not permission to deploy or distribute it.

The existing test workflow additionally runs Ruff checks, the Python suite, builds and smoke-tests the backend container, and tests the optional radio adapter with mocks. All scheduled execution remains dependent on GitHub Actions availability and policy; it is CI, not an always-on application. A successful CI run is not proof of secure hosting, live site behavior, actual radio operation or user safety.

## Remaining work

- Pin and hash a reviewed transitive dependency lock per supported runtime, audit the actual built image and generate an SBOM; decide a patch/incident process and retention policy.
- Inspect and separately secure `ghostcorpnet-site`, its scripts and deployment; this backend workflow does not protect that repository.
- Review GitHub's [code-scanning](https://docs.github.com/code-security/code-scanning/enabling-code-scanning/configuring-default-setup-for-code-scanning) and [secret-scanning](https://docs.github.com/en/code-security/how-tos/secure-your-secrets/detect-secret-leaks/enabling-secret-scanning-for-your-repository) options and actual repository settings. No settings, critical permissions or production deployments were changed by this branch.
- Conduct independent code, authentication, authorization, privacy and infrastructure reviews; test backups and restoration before accepting real customer data. No security tool can guarantee that the site is bug-free.
