# Contributing and validation

[← Slice Studio](../README.md)

[![Unit tests](https://github.com/silvercolt/Slice-Studio/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/silvercolt/Slice-Studio/actions/workflows/tests.yml)
[![Docker compatibility](https://github.com/silvercolt/Slice-Studio/actions/workflows/containers.yml/badge.svg?branch=main)](https://github.com/silvercolt/Slice-Studio/actions/workflows/containers.yml)
[![Code quality](https://github.com/silvercolt/Slice-Studio/actions/workflows/quality.yml/badge.svg?branch=main)](https://github.com/silvercolt/Slice-Studio/actions/workflows/quality.yml)
[![Security scans](https://github.com/silvercolt/Slice-Studio/actions/workflows/security.yml/badge.svg?branch=main)](https://github.com/silvercolt/Slice-Studio/actions/workflows/security.yml)
[![Dependency audit](https://github.com/silvercolt/Slice-Studio/actions/workflows/dependencies.yml/badge.svg?branch=main)](https://github.com/silvercolt/Slice-Studio/actions/workflows/dependencies.yml)
[![CodeQL](https://github.com/silvercolt/Slice-Studio/actions/workflows/codeql.yml/badge.svg?branch=main)](https://github.com/silvercolt/Slice-Studio/actions/workflows/codeql.yml)
[![OWASP ZAP](https://github.com/silvercolt/Slice-Studio/actions/workflows/owasp.yml/badge.svg?branch=main)](https://github.com/silvercolt/Slice-Studio/actions/workflows/owasp.yml)
[![SonarQube Cloud](https://github.com/silvercolt/Slice-Studio/actions/workflows/sonar.yml/badge.svg?branch=main)](https://github.com/silvercolt/Slice-Studio/actions/workflows/sonar.yml)

[![Quality gate](https://sonarcloud.io/api/project_badges/measure?project=silvercolt_Slice-Studio&metric=alert_status)](https://sonarcloud.io/dashboard?id=silvercolt_Slice-Studio)
[![Coverage](https://sonarcloud.io/api/project_badges/measure?project=silvercolt_Slice-Studio&metric=coverage)](https://sonarcloud.io/dashboard?id=silvercolt_Slice-Studio)
[![Code smells](https://sonarcloud.io/api/project_badges/measure?project=silvercolt_Slice-Studio&metric=code_smells)](https://sonarcloud.io/dashboard?id=silvercolt_Slice-Studio)
[![Security rating](https://sonarcloud.io/api/project_badges/measure?project=silvercolt_Slice-Studio&metric=security_rating)](https://sonarcloud.io/dashboard?id=silvercolt_Slice-Studio)

These badges link to the workflow runs and [SonarQube Cloud](https://sonarcloud.io/dashboard?id=silvercolt_Slice-Studio).

## Automated issue tracking

Each main push runs the Sonar scan. A separate job checks that the analyzed commit matches the push, then files [GitHub issues](https://github.com/silvercolt/Slice-Studio/issues?q=is%3Aissue+label%3Asonarqube) for unresolved **Critical** and **Blocker** bugs, vulnerabilities and code smells. It runs even when the quality gate fails. It never runs on pull requests.

The bot uses a stable finding ID to avoid duplicates, including manually closed issues. Follow the linked Sonar result for evidence. Keep sensitive details out of public tickets. Verify the fix on main before closing. A recurring finding with an existing closed ticket needs manual reopening.

The overall check requires security, reliability and maintainability ratings of A, no vulnerabilities, bugs or smells, more than 80% coverage, full hotspot review and at most 3% duplication. Creating an issue cannot waive a failed check.

## Development and testing

Follow the [engineering contract](../AGENTS.md). On a fresh clone without custom hooks, run `git config core.hooksPath .githooks` to validate staged architecture and whitespace. If hooks already exist, invoke `sh .githooks/pre-commit` from the existing pre-commit hook instead. Preserve the private pre-push check. CI also validates the backlog.

Run `npm test` for the Node tests alone. The full browser command below includes those tests once, records their results in `reports/node.xml` and merges worker coverage with the browser report. Both CI workflows use the same local coverage action.

Use a clean Linux x86-64 checkout with Python 3.12 in a virtual environment, Node 22+, npm, Chrome stable, a C compiler, Python headers, libjpeg and zlib headers. The connector and detector tests use the reviewed Pillow source pin. Keep the browser fixtures separate from a live printer installation.

```bash
python -m pip install --require-hashes --only-binary :all: -r deploy/ci.lock
bash tools/pillow-wheel.sh
npm ci --ignore-scripts
python initialize.py
mkdir -p reports
python -m pytest -q --junitxml=reports/python.xml --cov --cov-report=xml:reports/coverage.xml
node tests/browser.mjs
python tools/quality.py
python -m pip install --require-hashes --only-binary :all: -r deploy/ruff.lock -r deploy/bandit.lock -r deploy/pip-audit.lock
ruff format --check
ruff check
bandit -r dashboard connector tools *.py slice -ll
python tools/audit.py requirements.txt reports/dashboard.json
python tools/audit.py connector/requirements.txt reports/connector.json
python tools/audit.py dashboard/v61/model/requirements.txt reports/vision.json
```

The browser command runs Node tests, exercises the UI in Chrome with intercepted network requests and merges both V8 reports into one LCOV file. The local quality check requires execution evidence for core modules and more than 80% line and branch coverage in each language. Sonar computes its own aggregate using its executable-line and condition counts.

The lock files target CPython 3.12 on Linux amd64. When updating dependencies, resolve the complete dependency graph in that environment, verify wheel sources and SHA-256 digests, and test a clean installation with hashes enforced. Keep the dashboard lock in sync with requirements.txt and include the connector and vision dependencies in ci.lock. The reviewed Pillow source build is separate until the pinned fix is available as a compatible wheel.

Tests use synthetic models, isolated job directories and mocked printer history. No printer connection, GitHub PAT or Sonar token is needed. Integration tests on actual hardware remain the operator’s responsibility.

### Repository map

- `dashboard/` contains the Flask API, browser application, monitoring, evidence archive, approvals and history.
- `slice`, `prepare.py`, `box42.py`, `tracking67.py` and `guard89.py` handle headless slicing, profiles and staged file integrity.
- `connector/` contains the local print connector and calibration utility.
- `examples/slots/` supplies initial profiles. `initialize.py` preserves existing slot files.
- `tests/` contains the Python and JavaScript suites. `.github/workflows/` contains the eight CI workflows.

### CI and security

Docker checks build the dashboard, connector, detector and slicer runtime. The slicer uses a test entrypoint in place of the proprietary AppImage. Tests publish JUnit files, a summary and coverage. Ruff checks formatting and correctness. The quality workflow also fails if a function exceeds the configured McCabe complexity limit of 15 (C901). Bandit and Gitleaks scan the source. pip-audit checks each runtime dependency set. CodeQL analyzes Python and JavaScript. OWASP ZAP passively inspects a disposable local fixture. SonarQube Cloud imports coverage and evaluates the project quality gate. Reports are retained as workflow artifacts for 14 days where configured. Dependabot checks Actions, pip and Docker weekly.

Read [Security and Sonar setup](../SECURITY.md) before enabling CI or connecting hardware. The scans cover specific checks and carry no certification or guarantee.

## AI attribution and license

**AI-generated and AI-assisted software.** The maintainer identifies **Astra** for earlier development. **OpenAI Codex, based on GPT-6**, prepared the Jobs changes, repository packaging, tests and documentation in this release. Earlier model versions were not independently verified. Optional runtime detection and local language models are separate from this development attribution.

The repository retains its original [CC0 1.0 Universal dedication](../LICENSE). Third-party software and model weights retain their own terms. QIDI Studio, printer firmware, personal print files, service credentials and camera calibration images are not distributed here.
