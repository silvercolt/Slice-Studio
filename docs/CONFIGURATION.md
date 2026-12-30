# Dependencies and settings

[← Slice Studio](../README.md)

See [Settings, migration and recovery](SETTINGS.md) for shared preferences and service health.

## Dependencies

| Component | Required for | Installation |
| --- | --- | --- |
| Docker Engine, Compose v2.24+, Bash | Containerized dashboard and printer deployment | [Docker guide](DOCKER.md) |
| Codex, Fusion MCP and private QIDI Plus4 MCP access | Optional chat-driven design and printer operations | [Connection roles](WORKFLOW.md#connect-the-conversation) |
| Flask, Flask-WTF, Waitress, Gunicorn, Werkzeug | API, CSRF tokens, local launcher and authenticated service | `requirements.txt` includes the web stack |
| defusedxml, tzdata, requests, cryptography, pywebpush | Project parsing, timestamps and alert integrations | Installed with the dashboard |
| Three.js, OrbitControls, STLLoader | In-browser 3D review | Included with the [MIT notice](../dashboard/static/THREE-LICENSE.txt) |
| Docker Engine and QIDI Studio 2.7.2.73 Linux AppImage | Headless slicing and profile generation | Supply the vendor distribution locally |
| Moonraker, QIDI Plus4, Box, 0.4 mm nozzle, textured PEI | Printer telemetry and the supported physical workflow | Configure and check your own equipment |
| MCP Python SDK, HTTPX and Pillow | Optional local transfer and approval connector | `connector/requirements.txt` and `connector/Dockerfile` |
| Fixed camera and two private 640 × 480 empty-bed references | Connector plate checks before a supervised start | [Calibrate the connector](PRINTER.md#4-optional-verified-upload-and-print-approval) |
| Fixed camera, Docker, ONNX Runtime, NumPy, Pillow and Obico ONNX weights | Optional Detect Agent for in-print camera checks | [Detector dependencies](../dashboard/v61/model/requirements.txt) and [image build](DETECTION.md#detect-agent) |
| Linux CPU `llama-cli`, its runtime libraries, a compatible Qwen GGUF model and the detector image | Optional local LLM for text-based inspection advice | Supply the engine and weights separately using [Local LLM setup](DETECTION.md#local-llm-setup). They are not installed by pip. |
| Chrome stable, Node.js 22+, Playwright, pytest, pytest-cov, Ruff, Bandit, pip-audit | Tests, coverage and local review | [Development setup](DEVELOPMENT.md#development-and-testing) |

### Python image compatibility

| Service | Linux x86-64 runtime | What determines compatibility |
| --- | --- | --- |
| Compose dashboard | Python 3.12 | The [wheel lock](../deploy/requirements.lock) is specific to this interpreter and platform. Regenerate it before changing either. |
| QIDI Plus4 MCP connector | Python 3.15 | The image builds Pillow from a pinned source archive and tests MCP tool registration and JPEG decoding. |
| Detect Agent | Python 3.14 | ONNX Runtime must have a compatible CPU wheel. The tested Python 3.15 build could not resolve `onnxruntime>=1.21,<2`. Keep both detector stages on 3.14 until the newer image passes real inference. |

The dashboard, connector and detector have separate Python environments. A passing dashboard test does not validate the other two. The connector and detector build a temporary [Pillow source pin](PRINTER.md#4-optional-verified-upload-and-print-approval). Building requires network access to package and model sources. The camera checks run locally. Build and test both images before upgrading, even when Dependabot groups them in one update.

```bash
bash tests/containers.sh connector
bash tests/containers.sh vision
```

These checks register MCP tools without invoking printer controls and run single-frame and streaming inference on a synthetic image. They cannot establish camera alignment, defect detection accuracy, connection to a particular printer or the availability of optional Qwen weights.

## Configuration

The default dashboard is loopback-only. Compose reads the checkout’s `.env` for the LAN service. The following shell setup applies to the native Python launch. Copy [the example](../.env.example) to `.env` and edit the values. The application reads the process environment at startup. In Bash use `set -a; . ./.env; set +a` before launching. Keep credentials and model files out of version control.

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
| `multi88.3mf` | Optional multipart PLA template in the repository root. Use the [specified QIDI Studio project settings](PRINTER.md#1-add-the-slicing-engine), including a prime tower. |
| `slots/1.json` through `slots/4.json` and `library/` | Match the actual Box and saved filament profiles. |
| `jobs/<id>/` and `/var/opt/qidi-mcp/staging` | Local slice artifacts and the reviewed export shared with the connector. Preserve these files for comparisons and restaging. |
| `STUDIO_CERT` and `STUDIO_KEY` | Paths passed to Gunicorn for HTTPS in the [LAN launch command](PRINTER.md#3-enable-the-authenticated-dashboard). |
| `dashboard/v61/manual-only` | The initial alerts-only policy. Change the policy in Monitor, independently of whether vision is running. |
| `/var/opt/slice-studio/engine/llama-cli` and `/var/opt/slice-studio/engine/qwen.gguf` | Fixed paths for optional local advice. [Install and test the LLM](DETECTION.md#local-llm-setup) before relying on its availability. |
