# Connect a Plus4

For browser-led registration, managed calibration and multiple printers, see [Studio Core](FLEET.md). Check the [hardware matrix](HARDWARE.md) before changing a preset.

First run the [local dashboard](../README.md#quick-start) and check the example profiles. These instructions target Linux x86-64 with Docker Engine and a dedicated non-root operator. Run commands from the repository root, with the virtual environment active. Use a trusted local network. No GitHub or Sonar credentials belong on the print host.

## 1. Add the slicing engine

Supply your own Linux QIDI Studio 2.7.2.73 AppImage from the vendor. Review its source and integrity before running it. Copy it to `build/studio.AppImage`. The profile resolver expects the stock X 4 Series directory in that specific build.

```bash
chmod u+x build/studio.AppImage slice
(cd build && ./studio.AppImage --appimage-extract)
python prepare.py
docker build -t slice-studio-qidi:2.7.2.73 build
```

The extraction step writes `build/squashfs-root`. The resolver creates local presets for the Plus4 0.4 mm nozzle and 0.16 mm Optimal process, together with PLA and PETG bases. If a profile name is absent, check your vendor build before proceeding. Do not substitute a different machine preset. Allow at least 5 GB of RAM for the slicer container plus host overhead and several GB of working space.

For multicolor PLA, save a clean QIDI Studio project to `multi88.3mf` in the root. Use the Plus4 0.4 mm nozzle, fine 0.08 mm layers, textured PEI at 60 °C and a prime tower. The template must have `Metadata/project_settings.config`, `3D/3dmodel.model`, `[Content_Types].xml` and `_rels/.rels`. The importer uses its settings and replaces the geometry. Review all generated tool assignments. Multicolor import is optional. The public repository contains no customer projects or vendor profiles.

### Native slicing

For offline slicing without Docker, follow the Python quick start. Run the extraction and preparation commands above, skipping the Docker build. Install GNU timeout, Xvfb, xauth and the [matching Linux libraries](../build/Dockerfile), including WebKitGTK 4.0 and TIFF 5. Confirm the extracted AppRun is executable. Use the virtual environment as a non-root user.

```bash
export STUDIO_SLICER=native
python dashboard/app.py
```

Only open trusted files. The slicer runs with your account's filesystem and network access, without container isolation or container resource limits. This mode covers model preview and local slicing. Use the Docker installation for the printer connector, automated detection and local LLM integration. Unset STUDIO_SLICER to restore the default.

## 2. Configure the printer and staging

Copy `.env.example` to `.env` if needed. Set the Moonraker and camera origins for your device, without a trailing path. Load only your own trusted shell configuration.

```bash
set -a
. ./.env
set +a
sudo install -d -m 0700 -o "$(id -u)" -g "$(id -g)" /var/opt/qidi-mcp/staging
./slice --slots
```

Use a new staging directory or preserve an existing installation and its ownership. The connector and dashboard need the same files. Do not change `QIDI_STAGING_DIR` on the dashboard because several components use the standard host path. For optional graph lookups the expected host checkout is `/var/opt/qidi-slicer`.

Review `slots/1.json` through `slots/4.json` against the actual Box and spools. The sample assignments are illustrative. Compare the color ID and RGB shown by the printer, the material, vendor, rated ranges, nozzle, bed and loaded slot. The UI can save and assign library profiles. Assigning a local profile does not change the physical feeder. The slicer checks for a matching Box before staging.

```bash
./slice --stl dashboard/static/twist.stl --slot 1
```

This creates a job directory and report. Review the exact model and toolpath in Jobs before selecting Stage. The command does not send or start a print.

## 3. Enable the authenticated dashboard

Use a TLS certificate trusted by the operator’s browser, matching the exact host. Keep the key outside the repository. Set `STUDIO_HOST` to the host and port the browser uses, and `STUDIO_NETWORK` to a narrow operator CIDR. Use an explicit non-default HTTPS port. Make sure the binding resolves to the intended interface.

```bash
python initialize.py --password
export STUDIO_CERT=/secure/path/to/server.crt
export STUDIO_KEY=/secure/path/to/server.key
gunicorn --chdir dashboard/lan --bind "$STUDIO_HOST" --workers 1 --threads 5 \
  --timeout 960 --graceful-timeout 930 --certfile "$STUDIO_CERT" \
  --keyfile "$STUDIO_KEY" studio_lan:application
```

Open `https://HOST:PORT/` and log in with `STUDIO_USER` and the password you chose. Use one worker for the background monitor and operation lock. Do not use a proxy that rewrites Host, origin, scheme or client address without adapting and reviewing the authentication boundary. The LAN wrapper starts monitoring. Vision is separately opt-in.

## 4. Optional verified upload and print approval

The connector and vision containers build Pillow from the [upstream fix](https://github.com/python-pillow/Pillow/pull/10641) for CVE-2026-137940. This temporary development build is pinned by commit and archive checksum. The following host dependency example uses Ubuntu. Use matching Python headers for your virtual environment. Revalidate your camera references before enabling printer controls.

The dashboard calls the local container by the name `qidi-mcp` using Docker exec. It requires an empty-bed reference and an alternate cable-chain pose from the same fixed camera. Inspect the bed in person and obtain two distinct, full-resolution 640 × 480 stills with the bed empty, the same camera framing, a clear lens and consistent light. Do not use stock images, cropped images, or another printer's references. The alternate frame supplies the chain region only. If the camera or printer differs, stop and validate the plate-check geometry before enabling starts.

```bash
sudo apt-get install build-essential python3-dev libjpeg-dev zlib1g-dev
python -m pip install -r connector/requirements.txt
install -d -m 0700 frames
install -m 0600 /private/empty.jpg frames/empty.jpg
install -m 0600 /private/alternate.jpg frames/alternate.jpg
python connector/calibrate.py --verified-empty
install -d -m 0700 connector/plate74
docker build -f connector/Dockerfile -t slice-studio-connector:local .
docker run -d --name qidi-mcp --user "$(id -u):$(id -g)" \
  --read-only --cap-drop ALL --security-opt no-new-privileges \
  --tmpfs "/run/slice-studio:rw,nosuid,nodev,uid=$(id -u),gid=$(id -g),mode=0700" \
  --tmpfs /tmp:rw,nosuid,nodev --env-file connector/calibration/checksums.env \
  -e MOONRAKER_URL -e CAMERA_BASE \
  -v /var/opt/qidi-mcp/staging:/staging:ro \
  -v "$PWD/connector/calibration/empty.jpg:/app/empty.jpg:ro" \
  -v "$PWD/connector/calibration/chain.rgb:/app/chain.rgb:ro" \
  -v "$PWD/connector/plate74:/app/plate74:rw" slice-studio-connector:local
```

Use a non-root operator and the same numeric UID for staging and container access. Keep the connector private. No published port, tunnel or public MCP endpoint is needed for the dashboard. Check `docker logs qidi-mcp` and the dashboard plate review before any start. Calibrating again requires retaining and moving the old private calibration directory first. Recheck the camera and reference if the view changes.

In Monitor, choose **Staged**, inspect the layer view and verify each tool and slot. Confirm the upload. Inspect printer metadata, the thumbnail, available filament and the actual build plate. Use the separate supervised start approval only when ready. If an upload is uncertain, check the printer and receipt before retrying. A repeated filename from history is blocked. Use **Jobs → Restage → Reprint** to review a new copy.

## 5. Optional detection and alerts

- Build the detector with `docker build -t slice-studio-vision:local dashboard/v61/model`. Its Dockerfile retrieves a checksummed third-party ONNX model. Check the upstream terms and availability before use. Ensure the unprivileged detector UID can read `dashboard/v61/stream66.py` through the read-only mount. Set `STUDIO_VISION=1` before launching Gunicorn.
- The initial configuration uses manual review. Inspect detections and false positives before considering automatic pause. A missing camera, model, or reference cannot be replaced with simulated evidence. Use Monitor to review warnings, submit a missed detection or correct a label.
- See [Detect Agent](DETECTION.md#detect-agent) for the camera workflow and [Local LLM setup](DETECTION.md#local-llm-setup) for the printer-free model test. Optional language-model advice expects a compatible local `llama-cli`, its libraries and a compatible `qwen.gguf` under `/var/opt/slice-studio/engine`. The engine, model weights, personal knowledge index and separate host services are excluded. Basic review works without them.
- For Web Push, configure `STUDIO_EMAIL`, run `python initialize.py --push`, then subscribe from the HTTPS dashboard. For optional Gmail delivery, run `PYTHONPATH=. python dashboard/v61/mailer.py` only if you intend to send a test to that account. The interactive test uses an app-specific password once and saves no password. To enable unattended delivery, configure the Gunicorn service with a private systemd credential named `studio-smtp` using `LoadCredentialEncrypted=`. The dispatcher reads the credential from the service's `CREDENTIALS_DIRECTORY` only when its permission bits deny group and public access. Restart the service after configuring the credential. Retire and rotate any legacy `smtp.secret` offline. The notification dispatcher starts with the vision worker.
- Back up local profiles and jobs privately. The frame archive retains the latest image and up to approximately 8 MB of compact events per monitored run, for up to 60 runs. Selected learning samples and alert snapshots have separate retention. Files on the printer follow the printer’s own policy.
