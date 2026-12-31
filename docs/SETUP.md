# Guided Docker setup

For Compose, follow [Settings → Components](COMPONENTS.md#install-optional-components-from-settings) to install Detect Agent and optional local AI review. The manual detector build is the host-managed alternative.

[Slice Studio](../README.md) / [Installation options](INSTALL.md)

Open **gear → Setup Wizard** in the dashboard header or follow this page from a terminal. Choose **Start setup** on the first visit. **Continue** and **Back** save the selected path, image source and step on this installation. Close the guide and use **Resume setup** after restarting. **Skip for now** hides the prompt without clearing progress. Reopen from the gear and choose **Start over** to reset the guide only. **Finish** dismisses the prompt. The following manual steps apply to legacy and self-managed installs. For browser setup after the initial Compose launch see [Studio Core](FLEET.md).

Progress is shared across sessions. If another operator saves first, reload before continuing. The additive setup table in the private [preferences database](SETTINGS.md) contains no URLs, images, keys or approvals. A disposable container loses progress on removal. Version 1.1 ignores this table when rolling back. If storage is unavailable you can review the guide without saving. **The v1.0.0 dashboard predates the wizard.** Use this page with its matching release checkout, or build the current source for the interactive guide.

The top-right gear also opens **Settings** from any tab. Adjust Live camera refresh, review the detection pause policy and manage browser alerts there. [Save installation preferences and inspect health](SETTINGS.md). Camera refresh applies while Monitor is open. Changing the printer pause policy requires confirmation.

## Choose your installation

| Path | What runs | Steps |
| --- | --- | --- |
| [Disposable preview](INSTALL.md#1-docker-compose-with-prebuilt-images) | Dashboard only, no checkout | Use the standalone Compose file and stop there |
| Persistent demo | Dashboard only, files in your checkout | Check the host, then explore the demo |
| Private printer | LAN dashboard and connector, slicer on demand | Follow the printer steps and skip Detect Agent |
| Private printer with Detect Agent | Same services plus on-demand inference | Follow all printer steps |

**Which image goes where?** The repository's `studio` script runs Compose with the required paths, user IDs and profiles. Do not append extra services to the standalone preview file.

| Docker Hub repository | How the wrapper uses it |
| --- | --- |
| [silvercolt/slice-studio](https://hub.docker.com/r/silvercolt/slice-studio) | Runs the demo or the authenticated LAN dashboard. The LAN dashboard hosts the Detect Agent worker. |
| [silvercolt/slice-studio-connector](https://hub.docker.com/r/silvercolt/slice-studio-connector) | Runs as `qidi-mcp` alongside the LAN dashboard. The dashboard calls it through Docker exec. No published port, browser URL or separate chat connection is required. |
| [silvercolt/slice-studio-vision](https://hub.docker.com/r/silvercolt/slice-studio-vision) | Supplies the CPU runtime. The vision build adds verified model weights locally. The worker starts inference when needed. |

The QIDI slicer is a separate private image built from your licensed AppImage. For chat integration, see the [Codex workflow](WORKFLOW.md).

## Check the host

Use a dedicated Linux x86-64 host with Git, Bash, Docker Engine and Compose v2.24 or newer. Run as the non-root checkout owner with access to the local Docker daemon.

```bash
uname -m
docker version
docker compose version
```

**Docker Hub (recommended for releases)** — use a fresh checkout of a [published tag](https://github.com/silvercolt/Slice-Studio/releases) with matching images. For example, to install the original release, run

```bash
git clone --branch v1.0.0 https://github.com/silvercolt/Slice-Studio.git
cd Slice-Studio
cat VERSION
```

**Development build** — start in the root of your trusted development checkout and replace every `bash studio hub` below with `bash studio`. For example, run `bash studio demo` to try the wizard. A development checkout can still say 1.0.0 in VERSION. Rebuild the dashboard and connector together to include the updated bridge and dependencies.

## Explore the demo

```bash
bash studio hub demo
```

Open the entire temporary URL on the same host. Rotate the twist cup in Workspace and inspect Filaments. Stop with Ctrl+C. Data remains in the checkout. **Demo users can stop here.** This mode has no Docker socket or printer access.

## Configure the private host

[Set up the dedicated rootless engine](EXECUTION.md) first. Only the Compose broker receives its socket. Approve reviewed local images before startup. Keep it on a trusted private network. Never run unreviewed code on this host. For an upgrade, back up data and follow [maintenance instructions](DOCKER.md#maintain-and-verify) while idle. The following commands assume a new installation.

Place the verified QIDI Studio 2.7.2.73 Linux AppImage at `build/studio.AppImage`. See [vendor prerequisites](PRINTER.md#1-add-the-slicing-engine).

```bash
cp -n .env.example .env
sudo install -d -m 0700 -o "$(id -u)" -g "$(id -g)" /var/opt/qidi-mcp/staging
```

Edit the private `.env` on the host. Shell exports override this file.

| Setting | What to supply |
| --- | --- |
| `STUDIO_HOST`, `STUDIO_NETWORK` | LAN bind address and port, and a narrow trusted client CIDR |
| `STUDIO_USER`, `STUDIO_CERT`, `STUDIO_KEY` | Login name and readable absolute paths to the matching certificate chain and private key |
| `MOONRAKER_URL`, `CAMERA_BASE` | Printer API and camera origins including scheme and port, reachable from the host **and** connector. Inside the connector, 127.0.0.1 refers to itself. |
| `STUDIO_VISION` | Leave at `0` until the local detector image is ready |

## Prepare the connector

```bash
bash studio hub config
bash studio hub build
bash studio hub password
```

`config` checks Compose syntax. `build` pulls the dashboard and connector, initializes storage and builds the private slicer. Set the HTTPS password interactively. The connector starts later with `up`. It reads the staging directory read-only and uses its own empty-bed calibration independently of Detect Agent.

## Managed Studio Core

On a managed printer’s HTTPS dashboard, open **Settings → Setup Wizard**. The wizard uses the services already provided by Core. Choose the printer-only path or include Detect Agent. Setup saves your place for this printer and can be resumed here.

1. Match the registered hostname to the physical printer. Use the header selector to change targets before registration.
2. Test the printer and camera. Check the image in person, enable the printer, tick the verification box and save it.
3. Match the installed nozzle, filament and plate. Save changes before slicing.
4. If initial references are missing, capture and review both empty-bed views and select **Install first references**. Preserve existing valid calibration.
5. On the monitoring path, install Detect Agent. Local AI review is optional. Verify the component status before continuing.
6. Review the readiness result. **Finish** checks registration, hardware and live service readiness again. Resolve any warnings and retry. Finishing never authorizes a transfer or print.

The demo and manually provisioned installations retain their existing guides.

## Calibrate the empty bed

### First calibration from the managed wizard

For an opt-in managed connector, open its **HTTPS** Setup Wizard and choose **Check printer**. Use **Capture first** and **Capture second** on the verified printer, then inspect the physical plate and both previews. Tick the inspection checkbox and choose **Install first references** within five minutes. Keep the printer idle. Check **Settings → System health** for the connector before continuing.

This path accepts only live captures from the configured camera on the same host as Moonraker. It rejects local uploads, a changed printer registration, an unexpected hostname and old captures. Matching hosts cannot prove which camera a proxy serves. Verify the view in person. A separate receiver checks printer identity, idle state, dimensions, contrast and cable-chain movement before installing the first pair atomically. It then exits. A timeout may mean that installation already succeeded. Check the connector before repeating the review. Leave existing calibrations intact and use a supervised recovery procedure if references are damaged.

On a dedicated Linux host, the managed deployment layers `compose.calibration.yaml` over `compose.execution.yaml` using Compose 2.24.4 or newer. Only the approved receiver can create the initial reference set. The connector reads it through a read-only mount. The dashboard passes reviewed frames over a temporary private socket. No Docker socket or calibration directory is mounted on the dashboard. Back up the entire printer-specific `references/calibration` directory, including its binding and checksums. A different printer ID, registration revision or camera origin requires a separate verified calibration. Keep each printer’s reference directory private.

### Manual calibration and offline export

Use **gear → Setup Wizard** and select a printer path. Already have validated references? Continue without importing anything. The wizard cannot move the printer or approve a print.

1. Configure the printer and camera origins on the host. Restart the persistent demo with `bash studio hub demo` after editing `.env`, or use the configured LAN dashboard. The disposable preview has no configured printer. A demo only contacts these origins when you request a check. Use a trusted host and a private network.
2. Enter the expected Klipper host name from the intended machine’s Moonraker `/printer/info` response (`result.hostname`). Choose **Check printer**. The server uses the configured origin, requires a ready state and compares the name ignoring case. It rejects redirects and applies a five-second socket timeout to each request. Browser checks time out after twelve seconds. A hostname match alone does not establish camera identity. Stop if the machine, geometry or view differs.
3. Physically inspect the empty plate. Use **Capture first** and **Capture second**, or choose two private JPEGs offline. Live capture repeats the printer identity check before each camera request. Verify the same fixed camera, lighting and framing with a distinct cable-chain pose in the alternate view. Follow the [physical requirements](PRINTER.md#4-optional-verified-upload-and-print-approval). Each image must be 640 × 480, high contrast and no more than 4 MiB. The wizard checks change in the chain region. It cannot certify that a bed is empty.
4. Inspect both previews and confirm in person. **Download verified pair** saves `slice-calibration.json` with both images on this device. It contains private camera data. Keep it outside Git and shared folders. Closing the wizard, leaving the step or changing the hostname clears the previews and confirmation. Progress saves no images, hostname or approvals.
5. Transfer the pair privately to the print host. While idle, install the first references with the matching checkout and connector image. The offline importer validates the images again before installing the complete reference directory. It refuses existing references. A failed check leaves the old directory in place.

```bash
bash studio hub calibrate /private/slice-calibration.json --verified-empty
```

If using a source build, omit `hub`. For the original two-file workflow, use the following command instead after the same inspection.

```bash
bash studio hub calibrate /private/empty.jpg /private/alternate.jpg --verified-empty
```

If a check fails, verify both configured origins, host reachability and the physical printer. Retake both frames if either preview is wrong. Use the existing installation until you can revalidate privately. Reverting to 1.1 leaves the active reference format unchanged.

Check for `empty.jpg`, `chain.rgb` and `checksums.env` under `connector/calibration/`. Verify the machine profile and all four slot profiles against the printer and loaded spools.

## Enable Detect Agent

**Optional.** For camera viewing alone, leave `STUDIO_VISION=0` and skip to [Start and verify](#start-and-verify).

```bash
bash studio hub vision
docker image inspect slice-studio-vision:local --format '{{.Id}}'
```

The build needs network access to download and verify the Obico ONNX weights. After inspection returns an image ID, set these values in `.env` before starting or recreating the LAN service.

```dotenv
STUDIO_DETECTOR=slice-studio-vision:local
STUDIO_VISION=1
```

Do not point the worker at the bare Hub runtime. It uses a local image with pulling disabled. Allow two CPUs and 1500 MiB for inference. [Local LLM review](DETECTION.md#local-llm-setup) is optional and separate.

## Start and verify

Review [local image approval](COMPONENTS.md) before running the trust step.

Stop the demo, check that the HTTPS port and container name `qidi-mcp` are free and confirm the printer is idle.

```bash
bash studio hub trust
bash studio hub up
bash studio hub logs
docker ps --filter name=qidi-mcp
bash studio hub slice --slots
```

1. Confirm the LAN service and connector are running. If startup fails, check calibration files, TLS paths, socket access and staging permissions. Keep logs private.
2. Sign in at your configured HTTPS address. In **Monitor → Live**, verify fresh telemetry, the correct camera and a visible plate. If unreachable, check both origins from the host and the Docker network.
3. With detection enabled, check **Monitor → Detection** and begin with alerts only. Waiting while idle is expected. During your next supervised print, verify fresh scored frames after warm-up. If absent, check the local image name, the LAN service environment and [camera checks](DETECTION.md#enable-camera-checks).
4. Keep [transfer and print approvals](WORKFLOW.md) separate. No test print is required. To stop services when idle, use `bash studio hub down`. This does not stop the printer.
