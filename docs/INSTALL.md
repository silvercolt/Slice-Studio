# Installation guide

For browser-led registration, managed calibration and multiple printers, use the [Core launcher](CORE.md) after [administrator preparation](FLEET.md). Check the [hardware matrix](HARDWARE.md) before changing a preset.

[← Slice Studio](../README.md)

On managed Core, [complete the three setup screens](WIZARD.md) after signing in.

## Quick start

**Release availability.** Check [published releases](https://github.com/silvercolt/Slice-Studio/releases) before using the versioned examples below. If the candidate is unpublished, use the latest published tag and its instructions, or build this checkout locally with `bash studio demo`.

**Recommended — Docker Compose with prebuilt Docker Hub images.** Choose this for a published release on Linux x86-64. Use a [source build](#2-docker-build-and-run-from-source) for unreleased changes or the [native Python setup](#3-non-containerized-python-setup) for local development without containers.

### 1. Docker Compose with prebuilt images

Install Docker Engine and Docker Compose v2.24 or newer. Use a non-root account with Docker access. The preview requires no printer, camera, LLM or Docker Hub account.

Create an empty directory. Save the following as **`docker-compose.yml`** inside it. This is the standalone dashboard configuration for the [published release](https://github.com/silvercolt/Slice-Studio/releases/latest).

```yaml
name: slice-studio-preview
services:
  dashboard:
    image: silvercolt/slice-studio:1.6.0
    platform: linux/amd64
    network_mode: host
    stdin_open: true
    init: true
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
    tmpfs: ["/tmp:rw,nosuid,nodev,size=256m"]
```

To download the latest published file (its version may differ from this checkout) instead of copying it, run this command in the empty directory.

```bash
curl -fL https://github.com/silvercolt/Slice-Studio/releases/latest/download/compose.prebuilt.yaml -o docker-compose.yml
```

Start the dashboard from the directory containing `docker-compose.yml`.

```bash
docker compose config --quiet
docker compose pull
docker compose up
```

Open the complete URL printed in the terminal on the Docker host. Keep the part after `#` private. The dashboard listens on `127.0.0.1:8766`. Keep `stdin_open: true` so the launcher stays running. The preview uses host networking, needs no port mapping and has no access to the Docker socket.

Press Ctrl+C to stop. Use `docker compose up` to restart the same container. **Removing or recreating the container discards its sample workspace.** Run `docker compose down` only when you are ready to discard it.

#### Persistent workspace and printer setup

Use the [step-by-step setup guide](SETUP.md) to choose the right images and verify each service.

Use a separate directory and the Git tag matching the Docker Hub images. The wrapper stores data in that checkout. Start this after stopping the standalone preview.

```bash
git clone --branch v1.6.0 https://github.com/silvercolt/Slice-Studio.git
cd Slice-Studio
export STUDIO_EVIDENCE="$HOME/.local/share/slice-studio/$(cat VERSION)"
mkdir -p "$STUDIO_EVIDENCE"
gh release download "v$(cat VERSION)" --repo silvercolt/Slice-Studio --dir "$STUDIO_EVIDENCE" --pattern release.json --pattern release.sigstore.json
bash studio hub demo
```

For slicing, printer access or detection, follow the [print host guide](DOCKER.md#prepare-a-print-host). The preview starts only the dashboard. Supply the QIDI Studio AppImage separately and configure the printer before enabling the connector.

The public [dashboard](https://hub.docker.com/r/silvercolt/slice-studio), [MCP connector](https://hub.docker.com/r/silvercolt/slice-studio-connector) and [vision runtime](https://hub.docker.com/r/silvercolt/slice-studio-vision) share the release version. Only main publishes official versions. Other branches use public `dev-<version>-<short-commit>` preview tags and skip GitHub Releases. The QIDI AppImage, ONNX weights, LLM and private settings stay separate. See [release validation and versioning](RELEASE.md) and the [GitHub deployment workflow](https://github.com/silvercolt/Slice-Studio/actions/workflows/release.yml).

### 2. Docker build and run from source

Use Docker Engine with Buildx. The build uses a dedicated allowlist for the dashboard. Keep standard input open so the launcher stays running.

~~~bash
git clone https://github.com/silvercolt/Slice-Studio.git
cd Slice-Studio
docker buildx build --load --platform linux/amd64 -f deploy/Dockerfile -t slice-studio-dashboard:local .
docker run --rm -i --network host --cap-drop ALL --security-opt no-new-privileges slice-studio-dashboard:local
~~~

This disposable demo loses changes on exit. With Compose installed, `bash studio demo` builds from source and keeps data in the checkout. See the [Docker guide](DOCKER.md) for HTTPS, calibration, optional detection and supervised printing.

### 3. Non-containerized Python setup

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

For optional offline slicing without Docker, follow the [native slicer steps](PRINTER.md#native-slicing). Printer integration, containerized LLM inference and automated detection still require Docker.

### Explore the dashboard

Open the **complete temporary URL** shown in the terminal, including its fragment. It opens the local interface on port 8766. Keep the terminal open. Stop the launcher with Ctrl+C. The session changes at restart.

1. In **Workspace**, rotate the twist cup, then open an STL in millimetres. The uploader accepts STL files up to 64 MiB. Multipart 3MF support needs the optional template.
2. In **Filaments**, inspect the four sample Box slots. These are local examples. Verify the actual reels before using any of them.
3. In **Jobs**, use search and the status filter. A new installation starts empty. Saved slices appear after configuring the slicer. Offline printer history and unavailable camera views are expected at this stage.
4. Follow [Printer installation and calibration](PRINTER.md) for slicing, authenticated HTTPS access, upload review, supervised printing and optional detection.
