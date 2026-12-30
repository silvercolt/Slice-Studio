# Settings, migration and recovery

[Setup guide](SETUP.md) · [Host configuration](CONFIGURATION.md) · [Design decisions](architecture/ADR.md)

## Use Settings

Open **gear → Settings** from any tab. **Back** returns to the previous tab. The printer name appears on Monitor. It labels the display only. Use the existing machine profile and physical spool checks for print decisions.

Set a name of 1–32 printable characters. For periodic camera snapshots, enable refresh and select 15, 30 or 60 seconds. **Save preferences** applies these shared choices in this browser. Other open sessions can use **Reload** or refresh the page. Reload discards unsaved edits. A stale revision cannot overwrite another operator’s save. If a conflict occurs, reload, review and reapply the intended change. The last saved preferences stay active if a write fails. Refresh runs while Monitor is open in a visible browser. The separate Detect Agent does not use this timer.

Detection policy and browser subscriptions retain their own controls. The policy change requires confirmation. The first-import note is historical. Host networking, TLS, image versions, credentials, printer endpoints and calibration remain under operator control.

## Interpret health

Select the top-right health indicator to jump to **System health**. Visible pages check every 30 seconds. Use **Refresh** to check again. Only a recently decoded Live frame is camera evidence. No extra camera capture or test print occurs.

| Indicator | What to check |
| --- | --- |
| Demo | Only the dashboard and local preferences are observed. No printer is expected. |
| Partial | A recent camera frame or native slicer check is missing. Open Monitor → Live or verify the native installation. |
| Check | Review individual observations. Check storage access, telemetry, container availability, machine profile or detector heartbeat. Unknown can mean a timeout or insufficient access. |
| Healthy | Observed checks passed. Confirm the actual printer, spool, plate and job before starting. |

The dashboard checks fresh printer telemetry and optional worker activity within 45 seconds. Docker inspections use the fixed connector name and local QIDI slicer image with a two-second timeout each. They do not test transfers, slice a model or verify inference. Disabled detection is neutral. Notification delivery and optional LLM responses require separate verification. Use the existing [detection guide](DETECTION.md).

## Upgrade from 1.0

1. Confirm the printer is idle and stop the services using the matching [Docker instructions](DOCKER.md#maintain-and-verify). Back up the complete private checkout, external staging directory, configuration and protected credentials to trusted storage. Preserve ownership and file modes. Never put the backup in Git.
2. Install matching dashboard and connector versions. Until the new tag is published, build from the trusted source revision. Preserve existing private directories and `.env`. Start with the same deployment mode and account.
3. The first authenticated preferences read initializes schema 1 under `dashboard/monitor/preferences.sqlite3` using the standard Python SQLite library. This requires a local writable directory. No database daemon is required. The disposable preview loses preferences when its container is removed.
4. Verify the display name inherited from `profiles/machine.json` (fallback Plus4), review the recorded initial policy marker and inspect live policy separately. Browser-only refresh was never persisted in 1.0, so it starts off. The upgrade leaves job history, policy files, subscriptions, calibration, profiles, secrets and environment values in place. Initialization is transactional and repeatable.
5. Review Settings and Monitor, confirm existing jobs and test a preference save followed by a reload. Leave equipment controls untouched.

## Recovery

On an unreadable database or newer schema, Settings reports an error. Do not delete the database or start a print as a test. Check ownership and free space. While idle, stop the application, preserve the current private directory including any SQLite sidecars and restore the matching backup if required. Roll back to the previous trusted source and matching images. Version 1.0 ignores the preferences database. Preserve newer job history separately before restoring any older data. Confirm health and approvals before resuming use.
