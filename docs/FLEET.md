# Studio Core and multiple printers

The managed path in 1.5 lets an operator register a prepared printer, choose hardware, install its first empty-bed references and enable approved monitoring in the browser. Opening the dashboard or completing setup cannot start a print. The [standalone demo](INSTALL.md) is for exploration and has no device access.

## Before the first Compose launch

A trusted administrator provisions each destination once. Use separate private installation roots, HTTPS origins, credentials, job directories, slots, calibration, broker sockets and signing catalogs. Use one printer per project and one connector per physical device. Share only the approved inventory, the small fleet status exchange, and the dedicated rootless engine. Never start a named connector alongside an existing integration that controls the same printer.

1. Follow [engine isolation](EXECUTION.md) and [image approval](COMPONENTS.md). Use Linux and Docker Compose 2.24.4 or later for the managed override. Prepare the host, TLS, local password hash, private data layout, vendor AppImage, trusted presets, approved image inventory and model permissions before launching Core. Use matching source or release images for every component. Keep the operator signing key outside the mounts. The dashboard cannot provision a host account, license software or approve its own images.
2. For existing data, verify ownership using the [cold migration procedure](RECOVERY.md#adopt-a-legacy-printer-backup). Preserve the original printer ID. For a new installation use a unique random 32-character lowercase hex ID. Never assign an old ID to a replacement machine.
3. Choose one expected Moonraker hostname per printer. Confirm it on the physical device. Use separate LAN origins with dedicated TLS certificates. In managed calibration the camera and Moonraker must share the same host. Provide a read-only inventory file outside the checkout. Example values below are illustrative.

```json
{
  "schema": 1,
  "printers": [
    {"id":"11111111111111111111111111111111","revision":1,"label":"Workshop","hostname":"plus4-a","origin":"https://studio-a.example.test:8766"},
    {"id":"22222222222222222222222222222222","revision":1,"label":"Lab","hostname":"plus4-b","origin":"https://studio-b.example.test:8767"}
  ]
}
```

4. Under the private status directory create a directory named by each ID, owned by the LAN service account, mode 0700. Use the same service UID across projects on this host. Each LAN service mounts its own subdirectory writable and the fleet exchange read-only. Job files, camera frames and review tokens stay private to each installation.
5. For each ID use `/var/opt/slice-execution/<id>` as the execution root. Provide `work` and `pair` directories owned by the operator with the dedicated runtime group, mode 2710. Provide `plate74` and `references` owned by the runtime account, mode 0700. Start with empty references. Give the runtime read-only access to this printer's staging files, including future files. Keep all writable directories separate. Do not reuse a different printer's private directory.

## Launch once per prepared printer

Use the [guided Core launcher](CORE.md) for preflight and a single launch. The following manual configuration remains available to administrators.

Set the following in each private Compose environment alongside the [normal deployment settings](DOCKER.md). Set the UID and GID, absolute checkout path, TLS files, approved dashboard image, pinned engine ID, socket, runtime group and mapped socket group for the installation. Use an actual reachable HTTPS bind address. The deployment's `STUDIO_HOST` must match its inventory entry.

```dotenv
STUDIO_PRINTER_ID=11111111111111111111111111111111
STUDIO_BINDING_REVISION=1
STUDIO_PRINTER_HOSTNAME=plus4-a
STUDIO_HOST=studio-a.example.test:8766
MOONRAKER_URL=http://plus4-a.example.test:7125
CAMERA_BASE=http://plus4-a.example.test:10088
STUDIO_FLEET_FILE=/srv/studio/fleet.json
STUDIO_FLEET_STATUS_ROOT=/srv/studio/status
STUDIO_EXECUTION=/var/opt/slice-execution/11111111111111111111111111111111
STUDIO_WORK=/var/opt/slice-execution/11111111111111111111111111111111/work
STUDIO_STAGING=/var/opt/slice-execution/11111111111111111111111111111111/staging
STUDIO_MANAGED_CALIBRATION=1
STUDIO_VISION=0
```

```bash
docker compose --env-file /srv/studio/workshop.env \
  -f compose.yaml -f compose.fleet.yaml -f compose.core.yaml \
  --profile printer up -d --no-build --pull never broker lan
```

The broker verifies its dedicated engine and signed catalog before starting the approved connector and first-calibration receiver. The receiver exits after installing a verified pair. The connector waits for those references. A waiting connector during setup is expected. No Docker socket is exposed to the browser or LAN service.

## Complete setup in the browser

1. Sign in over HTTPS. Open **Gear → Setup Wizard** and choose printer-only operation or monitoring.
2. Match the name and ID. Choose **Test printer and camera**, inspect the returned image, select **Enable this printer**, confirm the physical match and choose **Add printer**.
3. Match the [nozzle, filament diameter and plate](HARDWARE.md) to the installed hardware. Save changes and review the assigned spools. Unsupported preset combinations cannot be selected.
4. With the machine idle and empty, verify the hostname, capture the two required live views, inspect both, and choose **Install first references**. Never move the machine from the wizard. An existing reference set cannot be replaced by setup.
5. If desired, install Detect Agent from the approved catalog. The local model advisor is optional and requires a separately approved engine and model. Check readiness and finish. Readiness never substitutes for inspecting the bed.
6. Use **Settings** for the same printer and hardware controls. To switch, choose a printer from the header. The destination opens at its own authenticated origin. Recheck the target and review the job there. Save a disabled configuration while idle to block operations without deleting history.

No shell command is required for those steps on a prepared Core installation. Adding an unprovisioned host, altering trusted endpoints, replacing a camera or granting new image trust remains an administrator operation. Increment the binding revision for an endpoint change and reverify before use. Never carry over old approvals. The manual path and existing single-printer installations remain available.

## Chat and monitoring

Ask for the printer by name and verify its ID before sending a command. Use the selected project's `bash studio slice --hardware` for a read-only preview and pass `--printer ID` on job commands. If the name is ambiguous, ask which printer the operator means. A legacy MCP connector stays pinned to its original printer. Automatic routing through a shared MCP adapter is tracked in [#42](https://github.com/silvercolt/Slice-Studio/issues/42).

Monitor shows separate summaries. Open the matching destination for a camera, history, replay or full detection timeline. Offline or stale data must never be interpreted as idle. A shared engine outage can affect every printer. Check per-printer observations under load before enabling additional cameras. Two simulated printers are the validation baseline. Physical fleet capacity and alternate hardware support require real deployment evidence. There is no automatic load balancing or job redirection.

## Recovery

Stop new work while reconciling a failed registration or restore. Keep the backup, environment and reference set matched to each ID. Restore registrations disabled and reverify them independently. Follow [recovery](RECOVERY.md) and [upgrade checks](UPGRADES.md). An offline or busy peer blocks shared maintenance. An operator must resolve an uncertain physical result before retrying any command.
