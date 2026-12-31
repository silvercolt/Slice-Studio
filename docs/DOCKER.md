# Run Slice Studio with Docker

For browser-led registration, managed calibration and multiple printers, see [Studio Core](FLEET.md). Check the [hardware matrix](HARDWARE.md) before changing a preset.

For LAN mode prepare the [dedicated rootless engine](EXECUTION.md). Before any Hub wrapper command, [download publisher evidence](INSTALL.md) and export STUDIO_EVIDENCE. See [verification and offline recovery](COMPONENTS.md#verify-official-artifacts).

For Compose, follow [Settings → Components](COMPONENTS.md#install-optional-components-from-settings) to install Detect Agent and optional local AI review. The manual detector build is the host-managed alternative.

Use a dedicated Linux x86-64 host with Bash, Docker Engine and Docker Compose v2.24 or newer. Run from a private checkout as its non-root owner. The wrapper uses the local Linux Docker daemon, host networking and Linux file permissions. On Windows, keep the checkout in the WSL Linux filesystem and use a Linux daemon. Run `docker version` and `docker compose version` first.

For a guided installation, open **gear → Setup Wizard** or follow the [same steps in the setup guide](SETUP.md).

## Choose published images or a local build

**Recommended for published releases** — use [Docker Compose with the Docker Hub images](INSTALL.md#1-docker-compose-with-prebuilt-images). The guide includes a complete `docker-compose.yml` for the standalone dashboard. For a persistent demo or LAN installation, check out the Git tag matching your release. The wrapper mounts that checkout, so use a clean tree. Read the tag number from `cat VERSION`.

For a matching published release, use `bash studio hub` in place of `bash studio` in the print host commands below. For a print host, complete the preparation below, then use `bash studio hub build`, `bash studio hub password`, `bash studio hub trust`, `bash studio hub up` and `bash studio hub logs`. Stop with `bash studio hub down`. Keep using the same mode for calibration and slicing.

The Hub build pulls the dashboard and connector. It still builds the private slicer locally from your AppImage. The optional `bash studio hub vision` pulls a runtime and builds a local layer with checksum-verified model weights. The published vision runtime alone cannot perform detection. Omit `hub` to build locally.

## Explore in one command

```bash
bash studio hub demo
```

Open the complete temporary URL printed by the launcher on the same host. Use **Workspace** to rotate the twist cup and **Filaments** to inspect the example slots. Stop with Ctrl+C. The demo binds to loopback, starts no printer services and receives no Docker socket. It uses the checkout for local data. No Python installation, vendor software, model weights or cloud account is needed on the host.

## Prepare a print host

For the security changes after v1.0.0, rebuild the dashboard and connector together with `bash studio build` before starting the updated checkout. The connector now includes the reviewed bridge program, and the dashboard needs Flask-WTF. Keep using the matching v1.0.0 checkout with v1.0.0 Hub images until the next release. Reopen the private dashboard URL after upgrading.

The live setup controls equipment. Use a trusted checkout on a private host. Before connecting equipment, [provision the dedicated rootless engine](EXECUTION.md). Only the broker receives its socket. The host Docker socket stays outside both services. The LAN dashboard uses fixed operations through a private Unix socket. Review [component trust and recovery](COMPONENTS.md). Do not expose the dashboard or daemon to the internet. Keep untrusted users and pull request code off this host. The demo is the appropriate choice for evaluating changes.

1. Copy a verified QIDI Studio 2.7.2.73 Linux AppImage to `build/studio.AppImage`. The wrapper extracts it if `build/squashfs-root` is absent. It reuses existing extracted files on later builds. Check the [vendor profiles and optional 3MF template](PRINTER.md#1-add-the-slicing-engine).
2. Create your private configuration and staging directory. For an existing installation, preserve the current owner and permissions. Use an absolute path for each TLS file. The service account must be able to read them.

```bash
cp -n .env.example .env
sudo install -d -m 0700 -o "$(id -u)" -g "$(id -g)" /var/opt/qidi-mcp/staging
```

Edit `.env`. Use a local interface address and port for `STUDIO_HOST`, a matching certificate, a narrow trusted CIDR for `STUDIO_NETWORK`, and a login name for `STUDIO_USER`. Set `STUDIO_CERT` and `STUDIO_KEY` to the certificate chain and private key files. Set `MOONRAKER_URL` and `CAMERA_BASE` to origins reachable from **both** the host and the bridge-network connector. Container loopback points to the container itself. Leave `STUDIO_VISION=0` until its image is built. Compose reads these settings from the checkout. Shell environment values take precedence.

3. Build the dashboard, slicer and connector, initialize private storage and set the HTTPS password.

```bash
bash studio config
bash studio build
bash studio password
```

4. Use [guided two-frame calibration](SETUP.md#calibrate-the-empty-bed) for a new installation, or follow the manual procedure below. Confirm the actual bed is clear. Follow the [two-frame calibration instructions](PRINTER.md#4-optional-verified-upload-and-print-approval). Only after personally verifying the empty bed and alternate cable-chain position, run the following with your own full-resolution images.

```bash
bash studio calibrate /private/empty.jpg /private/alternate.jpg --verified-empty
```

The command intentionally refuses to overwrite an existing calibration folder. Preserve it privately before recalibration. Review `slots/1.json` through `slots/4.json` against the loaded spools. Do not use sample profiles for a real print without verification.

5. Optionally run `bash studio vision` and set `STUDIO_VISION=1`. Start with alerts only. See [Detect Agent](DETECTION.md#detect-agent) and [local LLM setup](DETECTION.md#local-llm-setup) for resource limits and optional files. For Web Push, configure `STUDIO_EMAIL`, run `bash studio push` and subscribe over HTTPS. The Compose setup does not provision an SMTP credential. The [systemd instructions](PRINTER.md#5-optional-detection-and-alerts) cover that deployment.

6. Stop the demo. Check that no other deployment owns the port or the container name `qidi-mcp`. Start the services and open the HTTPS address you configured.

```bash
bash studio trust
bash studio up
bash studio logs
bash studio slice --slots
```

The dashboard uses one Gunicorn worker. The connector exposes no host port. The slicer and vision images are started on demand. The LAN service uses read-only packaged code and mounts specific data directories. The broker exchanges temporary files with workers through a private directory. Opening the dashboard does not start a print.

## Use from chat or a terminal

Give the authorized Codex session access to a **specific** model file in the checkout or a shared directory beneath it. For example, after confirming slot 1 is appropriate, ask it to run the following on the print host.

```bash
bash studio slice --stl dashboard/static/twist.stl --slot 1
```

Inspect the resulting Jobs entry and layer preview. Only after review, a separate `bash studio slice --stage JOB_ID` publishes that job to the staging directory. See the [chat walkthrough](WORKFLOW.md#from-a-chat-to-a-finished-part) for the separate transfer and print approvals. The wrapper streams just the selected regular STL (up to 128 MiB) to the running LAN service over standard input. Relative paths start in the checkout. Other operations use the same CLI as the dashboard. It does not register Fusion or a remote MCP connection in Codex.

## Maintain and verify

Use the [controlled upgrade and rollback procedure](UPGRADES.md) for compatible published releases. For source deployments use the manual procedure below.

- The Linux amd64 dashboard image installs exact wheel versions with SHA-256 verification from `deploy/requirements.lock`. When changing `requirements.txt`, run `bash deploy/lock.sh` on Linux amd64, inspect the diff and commit the reviewed lockfile. CI audits the lock and verifies that the installed packages satisfy the source requirements offline.
- `bash studio config` validates Compose syntax without printing configuration. It cannot validate hardware or the contents of a certificate.
- `bash studio down` stops the Compose services. Wait for a safe idle state first. Stopping the dashboard does not stop a printer. Local jobs, accounts, evidence and profiles persist on disk.
- Back up the private checkout data, calibration and staging directory before upgrades. With the printer idle, run `bash studio down`, update the checkout, run `bash studio build`, rebuild vision if used, and run `bash studio up`. Recheck device status, slots and calibration before a start.
- On a **clean development checkout**, run `bash tests/containers.sh dashboard`, then repeat with `connector`, `vision` and `slicer`. The dashboard test initializes sample data. The checks exercise TLS login protection, MCP registration, camera decoding, ONNX inference, and the Ubuntu runtime with a disposable Xvfb entrypoint. The proprietary QIDI binary, actual slicing, the optional LLM and physical printer actions require separate verification.
