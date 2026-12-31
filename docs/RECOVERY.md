# Private recovery · R41

Run from a trusted checkout with Python 3.11+ on Linux. Use an encrypted filesystem with space for two copies. A snapshot includes credentials, job evidence and camera images. Never commit or upload it. Keep the returned digest in a separate trusted record. It detects corruption but cannot authenticate a snapshot if an attacker controls both.

1. Confirm idle on the printer and stop all writers including Compose, native tools and external clients. The required `--stopped` flag is an operator attestation. The offline tool cannot detect other writers.
2. Choose a new private destination outside the checkout. In the standard deployment run the following commands after `bash studio hub down`. Adjust the manager, connector and staging locations to match your deployment.

```bash
umask 077
vault="$HOME/private-studio"
mkdir -p "$vault"
digest=$(python3 tools/recovery.py backup "$PWD" "$vault/before" --stopped \
  --manager "${STUDIO_MANAGER:-$PWD.manager}" --connector "$PWD/connector" \
  --staging /var/opt/qidi-mcp/staging) || exit 1
printf '%s\n' "$digest"
python3 tools/recovery.py restore "$vault/before" "$vault/rehearsal" --stopped --digest "$digest"
```

3. Inspect the new directory. Compare history, SQLite settings, profiles, jobs, approvals, calibration, detector evidence and notification policy. Staging appears at `staging/` and the public catalog and installed components at `manager/`. Missing optional paths and empty directories are omitted. Retain the original installation until rehearsal passes.
4. For recovery, stop while idle, retain any newer state separately and reconcile intervening changes. Use a clean matching release. Map the verified directories back to their original locations with correct ownership before initialization. Never merge stale staging or approvals into a running installation. Recheck the bed, job, material and operator approvals before any physical action.

Store the offline signer, deployment environment, TLS material, external credentials, custom source models and exact images separately. The snapshot excludes the signing key, code, caches and host configuration. Verify the authority before reconnecting. If verification fails keep services stopped and select a known-good pair. A restore never starts services or sends a printer command.

## Packaged LAN migration

With all writers stopped, take and rehearse a backup before the first 1.4 LAN startup. The wrapper stages vision data and the optional multicolor template in a private sibling named after the checkout plus `.state`. Set STUDIO_PRIVATE in the operator environment for another absolute location outside the checkout. Supply the same path to backup with `--private` after migration. The migration verifies each copy and switches directories only after completion. A repeat preserves newer state. Never mount an old backup as live data.

The packaged LAN process uses immutable application files and separate data mounts. Existing jobs, settings, evidence and profiles retain their host paths. Host initialization and build commands retain operator permissions. Keep the original checkout and credential mounts private. For rollback while idle, reconcile newer data from the private directory with a verified restore in a clean checkout before starting the old version. Do not reuse stale auto-pause policy. SMTP credentials remain a separate read-only mount. Rotate push keys while stopped and explicitly provision the new pair in the private vision directory.


## Named printers and fleet recovery

Use one snapshot and one fresh restore directory per printer. Keep the corresponding private environment, inventory and credentials in separate operator storage. Export the same `STUDIO_PRINTER_ID`, `STUDIO_BINDING_REVISION`, `STUDIO_FLEET_FILE`, `STUDIO_FLEET_STATUS_ROOT` and `STUDIO_EXECUTION` values as the selected installation. Verify the physical target, stop its writers, and preserve the calibration and active plate references through the dedicated account. Never relax its permissions for backup.

Use the backup command above with `--staging "$STUDIO_EXECUTION/staging"` instead of the legacy staging path. If `STUDIO_STAGING` is exported it must match this directory. Verify the restored ID, slot and hardware profiles, calibration, job counts and history. Missing or mismatched registrations prevent a fleet snapshot. A verified restore contains only this printer’s registration under `fleet/<id>/registration.json`, with its label and binding revision preserved, a new edit counter and **enabled set to false**. Camera summaries, running controls and pending review tickets are excluded from this registration.

For disaster recovery, use a fresh status directory for that printer. Restore the disabled registration there while stopped. Never overwrite another member’s directory. Keep old staging files for reconciliation only, discard pending approvals and restage reviewed jobs. Confirm the private endpoint, calibration and live camera on the physical machine before enabling it in Settings. Recheck independent monitoring before resuming fleet operations.

For subsequent compatible releases, see [controlled upgrades](UPGRADES.md).

## Adopt a legacy printer backup

Use a verified cold backup and the 32-character lowercase hexadecimal device ID from the authenticated `/api/identity` endpoint. Run `python3 -m tools.migrate_printer BUNDLE DIGEST DEVICE_ID` for an offline rehearsal. Confirm physical identity, camera and ownership of every unmarked legacy job. Repeat from a private recovery workspace with `--adopt --verified-owner` only after review. The destination is always a new `adopted-printer` directory in the current workspace. This produces a fresh recovery tree. Keep the original untouched. Review quarantine, retired staging and history before restoring into the matching printer environment. Re-stage and approve again. Never point a second printer at the original root.
