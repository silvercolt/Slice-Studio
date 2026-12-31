# First sign-in and repair

Use this guide for an administrator-prepared [Studio Core destination](FLEET.md). Open its authenticated HTTPS dashboard. The wizard opens automatically on a new installation when you enter at the dashboard home page. An interrupted setup shows **Resume setup**. You can also choose **Gear → Setup Wizard** or **Settings → Setup Wizard**.

Each destination keeps its own setup progress. Other authorized operators on that installation share it. The wizard has no permission to move the machine, transfer a job or start printing. The separate demo and manually managed installations retain their original setup guides.

## 1. Confirm printer

Studio checks the approved hostname and connector, then displays the current camera view. Match the name and image to the physical machine. If they differ, stop. Choose another approved destination where available, then sign in there. Ask an administrator if the correct printer is absent.

Select the physical verification checkbox and choose **Continue** to enable a new destination. Existing enabled registrations are reused. A failed camera check cannot enable a printer. Choose **Refresh camera** to retry.

## 2. Check materials and camera

Compare the nozzle, filament diameter and plate to the installed hardware. If necessary, choose a [compatible combination](HARDWARE.md) and select **Save hardware**. Compare the listed spools with the loaded materials. To correct an assignment, close setup and open **Filaments**, then resume setup. Choose **Retry checks** to reload the assignments.

If the connector verifies existing references, leave them in place. For the first calibration only, clear the bed and inspect the machine in person. Capture two full live views within five minutes, with consistent framing and different cable-chain positions. Never reach into a moving machine. Inspect both frames, confirm the empty bed and choose **Install first references**. If the second frame is unchanged, retake that view. The wizard cannot overwrite existing references or accept uploaded files on managed Core.

Once the connector reports ready, confirm the hardware and spools, then continue. If setup was interrupted after an installation, retry the checks before attempting installation again.

## 3. Check readiness

Choose [Chat access](CHAT.md) in Settings to connect an optional client. Authorize each destination independently. Skip this step to use Studio without a chat client.

Resolve any blocked required service. Choose **Retry checks** to refresh evidence or **Fix in Settings** to review the same checks with details. **Finish** checks registration, the current hardware and spool choices, service readiness and the bound camera again. A changed configuration requires a fresh review. Completed setup stays closed after a refresh. Finishing grants no print approval.

Under **Optional monitoring and chat**, leave everything unchanged for printer-only setup. Optional features can be added later in Settings.

- **Detect Agent** downloads and verifies an approved model. It needs access to camera frames and consumes local CPU and memory during prints. Install while idle with alerts only selected. Changing the pause policy requires separate confirmation.
- **Local AI review** requires Detect Agent and an approved local engine and model. It uses additional memory and processing time to explain observations. It cannot authorize a hardware action.
- **Chat access** appears when supported by the installation. Review the selected destination and permissions in Settings. Begin with read-only access.

An installed component may still be waiting for fresh health evidence. An unavailable optional installation does not prevent printer-only setup. If an already enabled protection is stale, check it before finishing. The wizard never disables protection to pass a check.

## Repair from Settings

Open **Gear → Settings → System health**. Choose **Refresh**, then use the button in **Printer setup** to return to the affected screen. Expand **Advanced service diagnostics** for status and freshness details. Review registration and hardware before making changes. A browser refresh discards in-memory confirmations and calibration images. It preserves saved configuration and setup progress.

| Symptom | Next action |
| --- | --- |
| Setup unavailable | Check connectivity and reload. Ask the administrator to verify inventory and permissions if the issue persists. |
| Wrong camera or changed registration | Stop and confirm the destination again. Reload if another operator edited the registration. |
| Waiting for calibration | Confirm the correct idle printer and follow the first-reference steps. Ask an administrator about replacing existing references. |
| Module interrupted | In **Monitoring components**, refresh status before retrying. Wait for an idle printer. Never repeat an install while it is busy. |
| Approval, engine or profile missing | Ask an administrator to resolve the prerequisite. The wizard cannot approve its own images, choose arbitrary endpoints or change host permissions. |

See [component management](COMPONENTS.md) and [recovery](RECOVERY.md) for administrator procedures.
