# Camera monitoring and local AI

For Compose, follow [Settings → Components](COMPONENTS.md#install-optional-components-from-settings) to install Detect Agent and optional local AI review. The manual detector build is the host-managed alternative.

[← Slice Studio](../README.md)

## Monitor more than one printer

In **Monitor → Printer overview**, compare active jobs before selecting a printer. **Selected** identifies the printer whose controls, camera, detection timeline, history and alerts appear below. Verify its name and camera before any action. A job code distinguishes identical filenames. Alerts use the registered printer name and a short ID. Configure channels, notification permissions and pause policy independently on each printer's HTTPS dashboard.

Settings and the final Setup Wizard check show how many enabled printers are reporting. **Offline** means a current monitor cannot reach its printer. **No fresh data** means a summary is missing, expired, invalid or bound to a different registration. The overview removes stale job details. Check each printer locally during an outage. Fleet status grants no permission to transfer a file or start a print.

Each monitor publishes a small local summary about every ten seconds. The dashboard checks freshness against the original telemetry time and a monotonic receipt time. Readings expire at 45 seconds, then disappear on the next refresh. Summary files include the active filename, progress, a display-only job identifier, detector state and alert count. They never carry camera images, alert text, credentials or control tokens. Share summaries only between printers with the same authorized viewers on the same host. An individual printer outage leaves its peers running. Host, storage or shared engine failure can interrupt the whole fleet.

The deployment supplies `STUDIO_FLEET_STATUS` as a private read-only directory and overlays only the dashboard's own printer ID directory as writable. Leave it unset for standalone use. A binding revision change requires the corresponding dashboard process to restart. Keep this transient directory outside recovery snapshots. Monitor CPU and memory pressure with simultaneous jobs before increasing concurrency. Missing or stale detector results require manual observation.

## Detect Agent

The Detect Agent is the background camera worker behind **Monitor → Detection**. It watches an active print even when the browser is closed, provided the LAN service is running. The connector's empty-bed check happens before a start and uses its own calibration images. The Detect Agent looks for changes during printing.

### Enable camera checks

**Docker Compose users** should follow [Enable Detect Agent](SETUP.md#enable-detect-agent) and [Start and verify](SETUP.md#start-and-verify). The wrapper builds the local model image and Compose reads your settings from `.env`.

**Non-containerized dashboard** — run these commands on the Linux host from the repository root after setting up the [authenticated dashboard](PRINTER.md#3-enable-the-authenticated-dashboard). Use the same account and Docker daemon as the service.

```bash
export STUDIO_DETECTOR=slice-studio-vision:local
docker build -t "$STUDIO_DETECTOR" dashboard/v61/model
docker image inspect "$STUDIO_DETECTOR" --format '{{.Id}}'
export STUDIO_VISION=1
```

The [image build](../dashboard/v61/model/Dockerfile) downloads an Obico ONNX model and checks its digest. The worker uses the local image with pulling disabled. Make sure container UID 65534 can read the mounted `dashboard/v61/stream66.py` script. The detector runs on CPU with a limit of two CPUs and 1500 MiB of memory.

Set the same two variables in the environment used to launch Gunicorn and restart that service. Exports in a terminal only affect processes launched from that shell. Keep one Gunicorn worker. On the first initialization, `python initialize.py` creates `dashboard/v61/manual-only`. Check the pause policy under **gear → Settings** in the current dashboard (Monitor → Detection in v1.0.0) on existing installations because initialization preserves prior choices.

1. Open **Monitor → Live**. Confirm that the camera shows the correct printer, the plate is visible and telemetry is current.
2. Open **Detection**. Before an active print, expect a waiting or offline state. During startup the model can warm up without scoring a frame. Once printing is confirmed, the worker takes periodic JPEG snapshots. It checks again after a roughly three-second delay, so the interval also includes processing time.
3. Inspect the full view and close-up, changes in strand density, movement and visibility. Surface lift checks focus on the first five layers. A dark part, glare or an obstructed nozzle can hide a problem. **View last detection** shows retained evidence when available.
4. Review repeated findings at the machine. With alerts only, the worker asks for inspection. If you separately enable automatic pause, matching detections can request one pause per job after the service rechecks the active run and freshness. A missing or changed job identity blocks the request. Verify the actual printer state after any pause request.
5. In Monitor history, use **Missed detection** or flag a false positive against the correct run and frame. Reviewed examples can influence later comparisons. This feedback does not retrain the ONNX or language model.

For example, if loose strands appear near the nozzle, compare the close-up with the previous view and inspect the part in person. Check whether the part is still attached and whether filament is accumulating. After the run, expand the job and scrub the timeline to compare the first alert with later checks, pauses and the final outcome.

### Evidence and notifications

- The host stores current detection state in `dashboard/v61/vision.json` and recent checks in `checks69.jsonl` beside it. The [run archive](../dashboard/v61/archive91.py) keeps the latest frame and a compact event log under `dashboard/v61/runs91/` for up to 60 monitored runs. A replay can have events without an image. It is not a video recording.
- The optional [evidence lookup](../dashboard/v61/graph86.py) reads a locally generated `dashboard/monitor/evidence86.json`. The public repository does not supply a personal index or its publishing service. Fresh slice lookups expect `/var/opt/qidi-slicer/jobs`. When matching history is unavailable, standard camera checks can still run.
- The notification dispatcher starts with the vision worker. See [alert setup](PRINTER.md#5-optional-detection-and-alerts) for browser subscriptions, Gmail and service credentials. Email and push delivery can send information outside the host. Keep job files, frames, labels and credentials private.

## Local LLM setup

**What the LLM sees.** The optional large language model receives a short text prompt describing selected observations, such as growing loose strands, repeated movement, limited visibility or possible lifting. When available, the prompt includes relevant history from reviewed examples. The ONNX worker processes the camera image. The text model receives neither the image nor the G-code.

**What the operator sees.** Look under **Monitor → Detection → Local model review**. The [advisory code](../dashboard/v61/vision.py) checks the answer against the observed evidence and selects a predefined suggestion such as “Check whether the part has shifted on the bed.” An inconclusive answer calls for manual inspection. The model has no printer commands. The separate pause policy uses detector evidence and printer state independently of this answer.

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
