# Slice Studio

![AI generated with Astra and OpenAI Codex](docs/ai.svg)

Slice Studio is a self-hosted print workspace for a **QIDI Plus4 with a QIDI Box**. It helps an operator answer three questions throughout a print. Which model, material and settings am I about to send? What is happening at the printer now? If the print fails, what should I check before trying again?

A Linux host runs the dashboard, keeps the files and talks to the printer over the local network. Open the dashboard in a browser to inspect a model, match its colors to the loaded spools, slice with QIDI Studio, and review the toolpath. Upload and print approval are separate steps. During a print you can follow the camera, inspect possible failures and record feedback. Afterwards, Jobs links the slice to its print attempts, snapshots and event timeline.

The supported setup uses a **0.4 mm nozzle, 1.75 mm filament and a textured PEI plate**. The supplied profiles target PLA and PETG, with a separate multipart PLA workflow. Start with the sample model before configuring hardware. The camera detector and the local language model are optional. Neither is required to slice a model.

[Quick start](#quick-start) · [Components](#how-the-components-work-together) · [Dependencies](#dependencies) · [Configuration](#configuration) · [Print workflow](#from-model-to-print) · [Detect Agent](#detect-agent) · [Local LLM](#local-llm-setup) · [Troubleshooting](#troubleshooting)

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

## How the components work together

| Component | What you use it for | Where it runs |
| --- | --- | --- |
| **Workspace** | Rotate an STL, check dimensions and orientation, select a slot and inspect the resulting slice. For multipart 3MF, map each tool to a physical slot. | [Browser UI](dashboard/static/app.js) with WebGL |
| **Filaments** | Save a spool profile and assign it to one of four local slots. Compare the expected material, vendor, color and temperatures with the actual Box. The assignment does not load filament. | [Profile checks](box42.py) on the host |
| **Slicer** | Apply the machine, process and material presets. Produce G-code, a slice report and model previews. | [Slice launcher](slice) and the local QIDI Studio Docker image |
| **Jobs** | Search saved slices and printer history, compare attempts, inspect the last frame, replay events and restage a verified source. | [Job API](dashboard/jobs91.py), [previews](dashboard/previews91.py) and [timeline](dashboard/static/jobs91.js) |
| **Staging and print connector** | Check the reviewed file, transfer it, verify the upload and handle separate start or resume approval. A fixed camera and calibrated empty-bed references support the plate check. | [Staging records](tracking67.py) and the private [MCP connector](connector/server.py) in the `qidi-mcp` container |
| **Monitor** | Read printer state, temperatures, progress, history and camera snapshots. Inspect an alert or check why a job paused. | [Monitor service](dashboard/v6monitor.py) on the host, using Moonraker and the camera endpoint |
| **Detect Agent** | Check camera frames during printing, compare observations over time and flag possible defects. Start in alerts-only mode. | [Vision worker](dashboard/v61/vision.py) and [ONNX image analysis](dashboard/v61/stream66.py) |
| **Local LLM** | Turn selected measurements and relevant prior observations into a short inspection suggestion. | An optional, separate `llama-cli` process in an isolated container |
| **Feedback and alerts** | Review missed detections and false positives, keep incident evidence, and optionally deliver Web Push or email alerts. | [Feedback](dashboard/v61/feedback.py), [run archive](dashboard/v61/archive91.py) and [notification dispatcher](dashboard/v61/notify.py) |

### Choose a setup

1. **Explore offline.** Follow [Quick start](#quick-start). The loopback launcher opens the UI and sample model. It does not start the continuous LAN monitor, detector or alert dispatcher.
2. **Prepare slices.** Add [QIDI Studio](docs/PRINTER.md#1-add-the-slicing-engine) and [configure staging and slots](docs/PRINTER.md#2-configure-the-printer-and-staging). Review the generated files before connecting the transfer service.
3. **Operate on a trusted LAN.** Start the [single-worker HTTPS dashboard](docs/PRINTER.md#3-enable-the-authenticated-dashboard) for continuous telemetry. Add the [calibrated connector](docs/PRINTER.md#4-optional-verified-upload-and-print-approval) for supervised transfers and approvals.
4. **Add print monitoring.** Configure the [Detect Agent](#detect-agent). You can use its camera checks without the [optional text model](#local-llm-setup). Enable notification channels separately.

**Keep an operator present.** A clear image, a low detector score or a model suggestion cannot establish that the printer is safe. Inspect the actual machine before starting or resuming, and whenever an alert or camera outage leaves the result uncertain.

## Quick start

Use Linux x86-64 with Python 3.11 or 3.12, pip, venv, Git and a browser with WebGL. On Windows use a Linux environment such as WSL2. The Python services use Linux file locking. Docker and a printer are optional for exploring the application.

For a first checkout, run the following in Bash. Skip the first two commands if you already have the source and are in its root directory.

```bash
git clone https://github.com/silvercolt/Slice-Studio.git
cd Slice-Studio
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python initialize.py
python dashboard/app.py
```

Open the **complete temporary URL** shown in the terminal, including its fragment. It opens the local interface on port 8766. Keep the terminal open. Stop the launcher with Ctrl+C. The session changes at restart.

1. In **Workspace**, rotate the twist cup, then open an STL in millimetres. The uploader accepts STL files up to 64 MiB. Multipart 3MF support needs the optional template.
2. In **Filaments**, inspect the four sample Box slots. These are local examples. Verify the actual reels before using any of them.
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
| Fixed camera and two private 640 × 480 empty-bed references | Connector plate checks before a supervised start | [Calibrate the connector](docs/PRINTER.md#4-optional-verified-upload-and-print-approval) |
| Fixed camera, Docker, ONNX Runtime, NumPy, Pillow and Obico ONNX weights | Optional Detect Agent for in-print camera checks | [Detector dependencies](dashboard/v61/model/requirements.txt) and [image build](#detect-agent) |
| Linux CPU `llama-cli`, its runtime libraries, a compatible Qwen GGUF model and the detector image | Optional local LLM for text-based inspection advice | Supply the engine and weights separately using [Local LLM setup](#local-llm-setup). They are not installed by pip. |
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
| `STUDIO_DETECTOR` | `slice-studio-vision:local` | Local image tag or verified image ID shared by the detector and optional LLM runner |
| `STUDIO_EMAIL` | Empty | Optional alert destination and Web Push contact |

For a remote printer use origins reachable from the Linux host and connector container. Container loopback refers to the container. No external cloud account is needed to use the dashboard. The Sonar token belongs exclusively in GitHub Actions.

### Local files and service settings

| Location or setting | When it matters |
| --- | --- |
| `build/studio.AppImage` | Provide the vendor slicer before extracting profiles and building the slicer image. |
| `multi88.3mf` | Optional multipart PLA template in the repository root. Use the [specified QIDI Studio project settings](docs/PRINTER.md#1-add-the-slicing-engine), including a prime tower. |
| `slots/1.json` through `slots/4.json` and `library/` | Match the actual Box and saved filament profiles. |
| `jobs/<id>/` and `/var/opt/qidi-mcp/staging` | Local slice artifacts and the reviewed export shared with the connector. Preserve these files for comparisons and restaging. |
| `STUDIO_CERT` and `STUDIO_KEY` | Paths passed to Gunicorn for HTTPS in the [LAN launch command](docs/PRINTER.md#3-enable-the-authenticated-dashboard). |
| `dashboard/v61/manual-only` | The initial alerts-only policy. Change the policy in Monitor, independently of whether vision is running. |
| `/var/opt/slice-studio/engine/llama-cli` and `/var/opt/slice-studio/engine/qwen.gguf` | Fixed paths for optional local advice. [Install and test the LLM](#local-llm-setup) before relying on its availability. |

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

## Detect Agent

The Detect Agent is the background camera worker behind **Monitor → Detection**. It watches an active print even when the browser is closed, provided the LAN service is running. The connector's empty-bed check happens before a start and uses its own calibration images. The Detect Agent looks for changes during printing.

### Enable camera checks

Run these commands on the Linux host from the repository root after setting up the [authenticated dashboard](docs/PRINTER.md#3-enable-the-authenticated-dashboard). Use the same account and Docker daemon as the service.

```bash
export STUDIO_DETECTOR=slice-studio-vision:local
docker build -t "$STUDIO_DETECTOR" dashboard/v61/model
docker image inspect "$STUDIO_DETECTOR" --format '{{.Id}}'
export STUDIO_VISION=1
```

The [image build](dashboard/v61/model/Dockerfile) downloads an Obico ONNX model and checks its digest. The worker uses the local image with pulling disabled. Make sure container UID 65534 can read the mounted `dashboard/v61/stream66.py` script. The detector runs on CPU with a limit of two CPUs and 1500 MiB of memory.

Set the same two variables in the environment used to launch Gunicorn and restart that service. Exports in a terminal only affect processes launched from that shell. Keep one Gunicorn worker. On the first initialization, `python initialize.py` creates `dashboard/v61/manual-only`. Check the displayed pause policy on existing installations because initialization preserves prior choices.

1. Open **Monitor → Live**. Confirm that the camera shows the correct printer, the plate is visible and telemetry is current.
2. Open **Detection**. Before an active print, expect a waiting or offline state. During startup the model can warm up without scoring a frame. Once printing is confirmed, the worker takes periodic JPEG snapshots. It checks again after a roughly three-second delay, so the interval also includes processing time.
3. Inspect the full view and close-up, changes in strand density, movement and visibility. Surface lift checks focus on the first five layers. A dark part, glare or an obstructed nozzle can hide a problem. **View last detection** shows retained evidence when available.
4. Review repeated findings at the machine. With alerts only, the worker asks for inspection. If you separately enable automatic pause, matching detections can request one pause per job after the service rechecks the active run and freshness. A missing or changed job identity blocks the request. Verify the actual printer state after any pause request.
5. In Monitor history, use **Missed detection** or flag a false positive against the correct run and frame. Reviewed examples can influence later comparisons. This feedback does not retrain the ONNX or language model.

For example, if loose strands appear near the nozzle, compare the close-up with the previous view and inspect the part in person. Check whether the part is still attached and whether filament is accumulating. After the run, expand the job and scrub the timeline to compare the first alert with later checks, pauses and the final outcome.

### Evidence and notifications

- The host stores current detection state in `dashboard/v61/vision.json` and recent checks in `checks69.jsonl` beside it. The [run archive](dashboard/v61/archive91.py) keeps the latest frame and a compact event log under `dashboard/v61/runs91/` for up to 60 monitored runs. A replay can have events without an image. It is not a video recording.
- The optional [evidence lookup](dashboard/v61/graph86.py) reads a locally generated `dashboard/monitor/evidence86.json`. The public repository does not supply a personal index or its publishing service. Fresh slice lookups expect `/var/opt/qidi-slicer/jobs`. When matching history is unavailable, standard camera checks can still run.
- The notification dispatcher starts with the vision worker. See [alert setup](docs/PRINTER.md#5-optional-detection-and-alerts) for browser subscriptions, Gmail and service credentials. Email and push delivery can send information outside the host. Keep job files, frames, labels and credentials private.

## Local LLM setup

**What the LLM sees.** The optional large language model receives a short text prompt describing selected observations, such as growing loose strands, repeated movement, limited visibility or possible lifting. When available, the prompt includes relevant history from reviewed examples. The ONNX worker processes the camera image. The text model receives neither the image nor the G-code.

**What the operator sees.** Look under **Monitor → Detection → Local model review**. The [advisory code](dashboard/v61/vision.py) checks the answer against the observed evidence and selects a predefined suggestion such as “Check whether the part has shifted on the bed.” An inconclusive answer calls for manual inspection. The model has no printer commands. The separate pause policy uses detector evidence and printer state independently of this answer.

### Install the local engine

1. Build the detector image above. Obtain a trusted Linux CPU build of `llama-cli` from [llama.cpp](https://github.com/ggml-org/llama.cpp) and a compatible instruction-tuned Qwen GGUF file from a source whose license and integrity you have checked. Use a build compatible with the detector image's Linux libraries and the host CPU. No particular Qwen release or quantization is pinned in this repository.
2. Place the files in the following **fixed host directory**. Use the exact filenames shown. Include all required shared libraries beside the executable, preserving any required library names and symlinks. Keep unrelated files and secrets out of this directory.

```text
/var/opt/slice-studio/engine/
├── llama-cli       Linux executable
├── qwen.gguf       local model weights
└── *.so*           runtime libraries required by this build
```

3. Give the service account access to the directory. Container UID/GID `65534:65534` needs directory traversal, read access to the weights and libraries, and execute permission on `llama-cli`. The worker mounts this directory read-only at `/engine` and sets `LD_LIBRARY_PATH=/engine`. The container has no network, a 1.5 CPU limit and **1100 MiB of memory**. Choose a model small enough to fit with its runtime and context. The detector can be running at the same time.
4. Check the engine with the smoke test below, then restart the LAN service with `STUDIO_VISION=1`. There is no additional LLM switch, model-path variable, cloud endpoint or API key. Leave the engine absent to use camera detection alone.

For a **new installation**, the following example assumes you have already verified and unpacked the executable and its matching libraries into a private directory. Replace both source paths. Check for an existing installation before copying files.

```bash
runtime=/path/to/verified-linux-runtime
weights=/path/to/verified-qwen-model.gguf
engine=/var/opt/slice-studio/engine
sudo install -d -m 0755 "$engine"
sudo install -m 0755 "$runtime/llama-cli" "$engine/llama-cli"
sudo install -m 0644 "$weights" "$engine/qwen.gguf"
# For a dynamically linked build, include the matching libraries.
if compgen -G "$runtime/*.so*" > /dev/null; then
  sudo cp -a "$runtime"/*.so* "$engine/"
fi
```

### Test the model without a printer

From the repository root, activate the dashboard virtual environment and set `STUDIO_DETECTOR` to the local image you built. This invokes the same runner and flags as the dashboard with a synthetic sentence. It does not fetch a camera image or issue a printer command.

```bash
PYTHONPATH=.:dashboard python - <<'PY'
from v61.vision import query83

answer = query83("The camera view is dark. In under ten words, what should I inspect?")
if not answer.strip():
    raise SystemExit("The model returned no text.")
print(answer)
PY
```

Expect a short text response. The runner uses two threads, a 512-token context, up to 24 generated tokens and temperature zero. Its CLI build must accept `--no-display-prompt -cnv -st`. A successful test checks execution, not the accuracy of the suggestion.

During printing, only selected observations trigger an asynchronous review. The dashboard may show **No current assessment** on a normal print or **Reviewing scan measurements…** while waiting. Matching answers can be reused for 60 seconds. **Model unavailable · inspect manually** means the advisory path failed. Check the image tag, filenames, permissions, shared libraries, CLI flags and memory budget. Camera detection can continue without an LLM response.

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
- **No detection updates** — check that you launched the LAN service with `STUDIO_VISION=1`, the image is present on its Docker daemon, and the printer is actively printing. Check the latest timestamp in `dashboard/v61/vision.json`.
- **No LLM suggestion** — a normal scan may have no trigger. Run the [printer-free model check](#test-the-model-without-a-printer) to separate engine problems from a lack of evidence.
- **Missing snapshot** — verify the camera and detector worker. An old attempt may have no retained image.
- **Missing Sonar badges** — check the first main-branch analysis, Actions secret and CI configuration.

## AI attribution and license

**AI-generated and AI-assisted software.** The maintainer identifies **Astra** for earlier development. **OpenAI Codex, based on GPT-6**, prepared the Jobs changes, repository packaging, tests and documentation in this release. Earlier model versions were not independently verified. Optional runtime detection and local language models are separate from this development attribution.

The repository retains its original [CC0 1.0 Universal dedication](LICENSE). Third-party software and model weights retain their own terms. QIDI Studio, printer firmware, personal print files, service credentials and camera calibration images are not distributed here.
