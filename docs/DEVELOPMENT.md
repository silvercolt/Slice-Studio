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

These badges link to workflow runs and the SonarQube Cloud project. They can show no status until the first analysis. A green workflow means its configured checks finished successfully. See the [quality plan](QUALITY.md) for the current baseline and the [archived review](REVIEW.md) for earlier test results.

## Development and testing

```bash
python -m pip install -r requirements-dev.txt
mkdir -p reports
python -m pytest -q --junitxml=reports/python.xml --cov --cov-report=xml:reports/coverage.xml
node --test tests/jobs.test.mjs
node --experimental-test-coverage --test --test-reporter=lcov tests/jobs.test.mjs > reports/lcov.info
ruff format --check
ruff check --ignore E402,C901
ruff check --select C901 --exit-zero
bandit -r dashboard connector tools *.py slice -ll
python tools/audit.py requirements.txt reports/dashboard.json
python tools/audit.py connector/requirements.txt reports/connector.json
python tools/audit.py dashboard/v61/model/requirements.txt reports/vision.json
```

Tests use synthetic models, isolated job directories and mocked printer history. No printer connection, GitHub PAT or Sonar token is needed. Integration tests on actual hardware remain the operator’s responsibility.

### Repository map

- `dashboard/` contains the Flask API, browser application, monitoring, evidence archive, approvals and history.
- `slice`, `prepare.py`, `box42.py`, `tracking67.py` and `guard89.py` handle headless slicing, profiles and staged file integrity.
- `connector/` contains the local print connector and calibration utility.
- `examples/slots/` supplies initial profiles. `initialize.py` preserves existing slot files.
- `tests/` contains the Python and JavaScript suites. `.github/workflows/` contains the eight CI workflows.

### CI and security

Docker checks build the dashboard, connector, detector and slicer runtime. The slicer uses a test entrypoint in place of the proprietary AppImage. Tests publish JUnit files, a summary and coverage. Ruff checks formatting and correctness and reports complex functions. Bandit and Gitleaks scan the source. pip-audit checks each runtime dependency set. CodeQL analyzes Python and JavaScript. OWASP ZAP passively inspects a disposable local fixture. SonarQube Cloud imports coverage and evaluates the project quality gate. Reports are retained as workflow artifacts for 14 days where configured. Dependabot checks Actions, pip and Docker weekly.

Read [Security and Sonar setup](../SECURITY.md) before enabling CI or connecting hardware. The scans cover specific checks and carry no certification or guarantee.

## AI attribution and license

**AI-generated and AI-assisted software.** The maintainer identifies **Astra** for earlier development. **OpenAI Codex, based on GPT-6**, prepared the Jobs changes, repository packaging, tests and documentation in this release. Earlier model versions were not independently verified. Optional runtime detection and local language models are separate from this development attribution.

The repository retains its original [CC0 1.0 Universal dedication](../LICENSE). Third-party software and model weights retain their own terms. QIDI Studio, printer firmware, personal print files, service credentials and camera calibration images are not distributed here.
