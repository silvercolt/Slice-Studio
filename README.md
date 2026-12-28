# Slice Studio

![AI generated with Astra and OpenAI Codex](docs/ai.svg)

Slice Studio is a self-hosted workspace for the QIDI Plus4 and QIDI Box. It brings model review, slicing, filament profiles, supervised uploads, camera monitoring and past prints into one browser dashboard. Try the included twist cup on a Linux computer before connecting any equipment.

[![Unit tests](https://github.com/silvercolt/Slice-Studio/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/silvercolt/Slice-Studio/actions/workflows/tests.yml)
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

These badges link to workflow runs and the SonarQube Cloud project. They can show no status until the first analysis. A green workflow means its configured checks finished successfully. See the [local review](docs/REVIEW.md) for measured results, open findings and checks still pending.

## Quick start

Use Linux x86-64 with Python 3.11 or 3.12, pip, venv, Git and a browser with WebGL. On Windows use a Linux environment such as WSL2. The Python services use Linux file locking. Docker and a printer are optional for exploring the application.

From a local checkout or the extracted release directory, run these commands in Bash.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python initialize.py
python dashboard/app.py
```

Open the **complete temporary URL** shown in the terminal, including its fragment. It opens the local interface on port 8766. Keep the terminal open. Stop the launcher with Ctrl+C. The session changes at restart.

1. In **Workspace**, rotate the twist cup, then open an STL in millimetres. The uploader accepts STL files up to 64 MiB. Multipart 3MF support needs the optional template.
2. In **Library**, inspect the four sample Box slots. These are local examples. Verify the actual reels before using any of them.
3. In **Jobs**, use search and the status filter. A new installation starts empty. Saved slices appear after configuring the slicer. Offline printer history and unavailable camera views are expected at this stage.
4. Follow [Printer installation and calibration](docs/PRINTER.md) for slicing, authenticated HTTPS access, upload review, supervised printing and optional detection.

## Dependencies

| Component | Required for | Installation |
| --- | --- | --- |
| Flask, Waitress, Gunicorn, Werkzeug | API, local launcher and authenticated service | `requirements.txt` includes the web stack |
| defusedxml, tzdata, requests, cryptography, pywebpush | Project parsing, timestamps and alert integrations | Installed with the dashboard |
| Three.js, OrbitControls, STLLoader | In-browser 3D review | Included with the [MIT notice](dashboard/static/THREE-LICENSE.txt) |
| Docker Engine and QIDI Studio 2.7.2.73 Linux AppImage | Headless slicing and profile generation | Supply the vendor distribution locally |
| Moonraker, QIDI Plus4, Box, 0.4 mm nozzle, textured PEI | Printer telemetry and the supported physical workflow | Configure and check your own equipment |
| MCP Python SDK, HTTPX and Pillow | Optional local transfer and approval connector | `connector/requirements.txt` and `connector/Dockerfile` |
| Fixed camera, ONNX Runtime, NumPy, Pillow and model weights | Plate checks or optional fault detection | See [camera setup](docs/PRINTER.md#4-optional-verified-upload-and-print-approval) |
| Node.js 22+, pytest, pytest-cov, Ruff, Bandit, pip-audit | Tests, coverage and local review | `requirements-dev.txt` plus Node.js |

## Configuration

The default dashboard is loopback-only. Copy [the example](.env.example) to `.env` and edit the values. The application reads the process environment at startup. In Bash use `set -a; . ./.env; set +a` before launching. Keep credentials and model files out of version control.

| Setting | Default | Meaning |
| --- | --- | --- |
| `STUDIO_HOST` | `127.0.0.1:8766` | Exact HTTPS Host header including the port for LAN mode |
| `STUDIO_USER` | `operator` | HTTPS account. Set its password with `python initialize.py --password` |
| `STUDIO_NETWORK` | `127.0.0.0/8` | Client CIDR accepted by the HTTPS wrapper |
| `MOONRAKER_URL` | `http://127.0.0.1:7125` | Printer API origin |
| `CAMERA_BASE` | `http://127.0.0.1:10088` | Camera origin. Snapshot requests use `/webcam/?action=snapshot` |
| `STUDIO_VISION` | `0` | Set to `1` after building the detector to start the LAN vision worker |
| `STUDIO_DETECTOR` | `slice-studio-vision:local` | Local detector image tag or verified image ID |
| `STUDIO_EMAIL` | Empty | Optional alert destination and Web Push contact |

For a remote printer use origins reachable from the Linux host and connector container. Container loopback refers to the container. No external cloud account is needed to use the dashboard. The Sonar token belongs exclusively in GitHub Actions.

## From model to print

1. **Review the model.** Check size, orientation, geometry and selected material. For multipart PLA, assign a Box slot to each color and review the prime tower.
2. **Slice and inspect.** Review warnings, layer height, toolpath, material usage and time estimate. Download the G-code or project for additional inspection.
3. **Stage.** Confirm the reviewed file. The host retains a checksum and the slot information. Staging does not start a print.
4. **Upload.** Use Monitor’s staged review on the authenticated dashboard. Check the selected tools and inspect the layer preview. Upload verification compares the remote file with staged bytes. QIDI preview comments contain 96 × 96 and 272 × 272 PNGs. Older files without both sizes may require restaging.
5. **Start and monitor.** Check the physical build plate, material, printer state and preview. Approve a supervised start separately. Use Monitor for progress, pause, resume, camera checks and alert review. Keep the operator present.

### Jobs and replay

| Status | What it means |
| --- | --- |
| Saved | A local slice is available for review. |
| Staged | A matching export or multicolor staging marker exists. |
| Restaged | A fresh copy is ready for reprint review. |
| Uploaded / Upload unconfirmed | A verified receipt exists or the transfer still needs investigation. |
| Printing / Printed | A matching printer attempt is active or completed. |
| Cancelled / Interrupted / Failed | The printer recorded a non-successful end state. |

Expand a row to inspect the model, settings, slot colors, material estimates, file identity and recorded attempts. Select a run for its latest retained snapshot, issues and suggested checks. **Replay print** animates the recorded timeline over 30 seconds. Drag the slider to inspect a point in time. The replay is built from events and snapshots. It sends no printer commands. Missing files, historical frames and unrecorded checks cannot be reconstructed.

**Restage** creates a new job identity and preserves earlier attempts. **Reprint** is enabled for a fresh staged copy and opens the review workflow. Previously uploaded or used copies cannot be sent through that button again. **Delete** removes the selected record from the dashboard, retaining files on disk and printer history. Reimport a model if an older printer-only record lacks a verified source.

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
- `tests/` contains the Python and JavaScript suites. `.github/workflows/` contains the seven CI workflows.

### CI and security

Tests publish JUnit files, a summary and coverage. Ruff checks formatting and correctness and reports complex functions. Bandit and Gitleaks scan the source. pip-audit checks each runtime dependency set. CodeQL analyzes Python and JavaScript. OWASP ZAP passively inspects a disposable local fixture. SonarQube Cloud imports coverage and evaluates the project quality gate. Reports are retained as workflow artifacts for 14 days where configured. Dependabot checks Actions, pip and Docker weekly.

Read [Security and Sonar setup](SECURITY.md) before enabling CI or connecting hardware. The scans cover specific checks and carry no certification or guarantee.

## Troubleshooting

- **Session unavailable** — reopen the URL from the running process. Check the hostname, protocol and port.
- **Offline slots or printer history** — verify the origins are reachable from the host and check that the printer offers the expected Moonraker endpoints.
- **Slice fails** — check `jobs/<id>/slice.log`, local storage, Docker access, the image tag and the extracted profile names.
- **Restage blocked** — refresh printer history, check for a pending receipt and restore the exact saved Box profile. Reslice if the material or model changed.
- **Missing snapshot** — verify the camera and detector worker. An old attempt may have no retained image.
- **Missing Sonar badges** — check the first main-branch analysis, Actions secret and CI configuration.

## AI attribution and license

**AI-generated and AI-assisted software.** The maintainer identifies **Astra** for earlier development. **OpenAI Codex, based on GPT-6**, prepared the Jobs changes, repository packaging, tests and documentation in this release. Earlier model versions were not independently verified. Optional runtime detection and local language models are separate from this development attribution.

The repository retains its original [CC0 1.0 Universal dedication](LICENSE). Third-party software and model weights retain their own terms. QIDI Studio, printer firmware, personal print files, service credentials and camera calibration images are not distributed here.
