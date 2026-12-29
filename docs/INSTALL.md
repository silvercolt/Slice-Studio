# Installation guide

[← Slice Studio](../README.md)

## Quick start

Choose one of three paths on Linux x86-64. Start with the sample workspace on a non-root account. No printer, camera, LLM or cloud login is required. Open the full temporary URL printed in the terminal on the same machine. Keep its fragment private. Stop with Ctrl+C.

### 1. Docker Compose with prebuilt images

Use Docker Engine and Compose v2.24+. In an empty directory, download the Compose file from the [published release](https://github.com/silvercolt/Slice-Studio/releases/latest).

~~~bash
curl -fLO https://github.com/silvercolt/Slice-Studio/releases/latest/download/compose.prebuilt.yaml
docker compose -f compose.prebuilt.yaml pull
docker compose -f compose.prebuilt.yaml up
~~~

This runs the version pinned in the Compose file on loopback port 8766 with no Docker socket. The sample data lives in the container. Running `docker compose -f compose.prebuilt.yaml down` removes it. For a persistent workspace or a printer, clone the matching tag using the command in the [README](https://github.com/silvercolt/Slice-Studio#quick-start), enter the checkout and follow the [print host guide](DOCKER.md). Use `bash studio hub demo` to try that checkout.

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
