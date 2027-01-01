# A supervised print from chat

[← Slice Studio](../README.md)

In the author's setup, Codex coordinates Autodesk Fusion through its Model Context Protocol (MCP) tools, the Slice Studio host through an authorized workspace or shell, and the printer through a QIDI Plus4 MCP connector. QIDI Studio supplies the slicing engine. Slice Studio keeps the relationship between the design export, slice, uploaded file and actual print runs. You can also work directly in the dashboard.

## Scoped Studio client

The [optional Studio adapter](CHAT.md) reads authorized destinations and can prepare a retained STL with explicit permission. It hands off to Studio for both transfer and start. CAD export, external connectors and physical controls in the broader workflow below are independent integrations.

## From a chat to a finished part

Suppose you need a cable guide that fits an existing desk. You can keep the design, review and print decisions in one Codex thread. These are example requests, each made after reviewing the previous result.

| Your message to Codex | What happens and what to verify |
| --- | --- |
| “In Fusion, make a 60 mm cable guide for three 6 mm cables. Round the edges and show the model before export.” | Codex uses the connected Fusion session to create or edit the design. Inspect the 3D view, dimensions and clearances. Ask for revisions while the model is still editable. |
| “Increase the center channel by 1 mm. Export the approved body in millimetres and show me the mesh.” | Fusion exports the selected revision. Make the file accessible to the Slice Studio host. Confirm the body, scale and orientation in Workspace. |
| “Check the loaded Box slots. Slice this revision in PLA using the matching slot. Show layer height, time, grams, warnings and the first layer. Stop before staging.” | The host runs the QIDI Studio engine. Open the Jobs preview to check toolpaths, unsupported regions, colors and bed contact. Request another slice if needed. |
| “Stage the slice I reviewed. Show its filename and checksum.” | Slice Studio creates a staged export. Match the exact job identity and selected tool to the preview. The printer has not started. |
| “Upload that file, verify the transfer and report readiness. Wait for my approval.” | The QIDI connector checks the staged file and printer metadata. Inspect the thumbnail, bed, nozzle, actual filament and machine state in person. An upload is a separate operation from a start. |
| “I inspected the printer and approved this specific file locally. Start it now.” | A start still requires the connector's matching, time-limited local authorization and live readiness checks. A chat message alone cannot supply that authorization. Stay with the printer. |
| “Show me the latest camera frame and explain the detection near layer four. Keep the print paused while I inspect.” | Codex can retrieve status and a snapshot. Compare the image and detection timeline with the actual print. Resume requires a fresh, explicit approval. |
| “Replay the interrupted attempt and suggest what to change before I try again.” | Open Jobs to compare evidence and recommendations. Revise the model or slice when needed. Restage an unchanged verified slice before reprinting. |

**Human in the loop** means you choose the design revision, inspect the slice and authorize physical actions. **Human on the loop** means you continue supervising while the monitor and Detect Agent collect evidence, issue alerts and, if enabled, request a guarded pause. A language model cannot certify a clear bed or a successful print.

### Connect the conversation

| Connection | Role in the author's setup | What to provide |
| --- | --- | --- |
| Codex ↔ Autodesk Fusion MCP | Work with a live CAD session, revise geometry and show a 3D preview. | A separately installed Fusion integration, access to the intended document and permission to export the selected body. |
| Codex ↔ Slice Studio ↔ QIDI Studio | Use the [host CLI](../slice) to slice, inspect reports and stage reviewed exports. The dashboard provides visual review. | An authorized host workspace or shell, a shared export path and the [locally supplied QIDI Studio distribution](DOCKER.md#prepare-a-print-host). The bundled slicer interface is a CLI and dashboard, with no separate QIDI Studio MCP server in this repository. |
| Codex ↔ QIDI Plus4 MCP | List staged files, validate and upload an export, read estimates, query status, retrieve camera images and request guarded controls. | An authorized private printer connection. See the [connector implementation](../connector/server.py) and [calibration guide](PRINTER.md#4-optional-verified-upload-and-print-approval). |
| Detect Agent ↔ optional Qwen reviewer | Check images locally and summarize selected observations for inspection. | A fixed camera, the [detector image](DETECTION.md#detect-agent) and optionally a [local text model](DETECTION.md#local-llm-setup). This reviewer is independent of the Codex conversation. |

Installing Slice Studio does not give a chat session access to CAD files, the host or the printer. Configure each connection separately. The dashboard uses a private Docker bridge to the connector. Keep the MCP service private. If one connection is unavailable, export the mesh manually, use the dashboard for the next step, or stop at the review point. Never infer that a file was transferred or a print started from a chat reply alone.

## How the components work together

| Component | What you use it for | Where it runs |
| --- | --- | --- |
| **Workspace** | Rotate an STL, check dimensions and orientation, select a slot and inspect the resulting slice. For multipart 3MF, map each tool to a physical slot. | [Browser UI](../dashboard/static/app.js) with WebGL |
| **Filaments** | Save a spool profile and assign it to one of four local slots. Compare the expected material, vendor, color and temperatures with the actual Box. The assignment does not load filament. | [Profile checks](../box42.py) on the host |
| **Slicer** | Apply the machine, process and material presets. Produce G-code, a slice report and model previews. | [Slice launcher](../slice) and the local QIDI Studio Docker image |
| **Jobs** | Search saved slices and printer history, compare attempts, inspect the last frame, replay events and restage a verified source. | [Job API](../dashboard/jobs91.py), [previews](../dashboard/previews91.py) and [timeline](../dashboard/static/jobs91.js) |
| **Staging and print connector** | Check the reviewed file, transfer it, verify the upload and handle separate start or resume approval. A fixed camera and calibrated empty-bed references support the plate check. | [Staging records](../tracking67.py) and the private [MCP connector](../connector/server.py) in the `qidi-mcp` container |
| **Monitor** | Read printer state, temperatures, progress, history and camera snapshots. Inspect an alert or check why a job paused. | [Monitor service](../dashboard/v6monitor.py) on the host, using Moonraker and the camera endpoint |
| **Detect Agent** | Check camera frames during printing, compare observations over time and flag possible defects. Start in alerts-only mode. | [Vision worker](../dashboard/v61/vision.py) and [ONNX image analysis](../dashboard/v61/stream66.py) |
| **Local LLM** | Turn selected measurements and relevant prior observations into a short inspection suggestion. | An optional, separate `llama-cli` process in an isolated container |
| **Feedback and alerts** | Review missed detections and false positives, keep incident evidence, and optionally deliver Web Push or email alerts. | [Feedback](../dashboard/v61/feedback.py), [run archive](../dashboard/v61/archive91.py) and [notification dispatcher](../dashboard/v61/notify.py) |

### Choose a setup

1. **Explore offline.** Follow [Quick start](INSTALL.md#quick-start). The loopback launcher opens the UI and sample model. It does not start the continuous LAN monitor, detector or alert dispatcher.
2. **Prepare slices.** Add [QIDI Studio](PRINTER.md#1-add-the-slicing-engine) and [configure staging and slots](PRINTER.md#2-configure-the-printer-and-staging). Review the generated files before connecting the transfer service.
3. **Operate on a trusted LAN.** Start the [single-worker HTTPS dashboard](PRINTER.md#3-enable-the-authenticated-dashboard) for continuous telemetry. Add the [calibrated connector](PRINTER.md#4-optional-verified-upload-and-print-approval) for supervised transfers and approvals.
4. **Add print monitoring.** Configure the [Detect Agent](DETECTION.md#detect-agent). You can use its camera checks without the [optional text model](DETECTION.md#local-llm-setup). Enable notification channels separately.

**Keep an operator present.** A clear image, a low detector score or a model suggestion cannot establish that the printer is safe. Inspect the actual machine before starting or resuming, and whenever an alert or camera outage leaves the result uncertain.

## From model to print

1. **Review the model.** Check size, orientation, geometry and selected material. For multipart PLA, assign a Box slot to each color and review the prime tower.
2. **Slice and inspect.** Review warnings, layer height, toolpath, material usage and time estimate. Download the G-code or project for additional inspection.
3. **Stage.** Confirm the reviewed file. The host retains a checksum and the slot information. Staging does not start a print.
4. **Upload.** Use Monitor’s staged review on the authenticated dashboard. Check the selected tools and inspect the layer preview. Upload verification compares the remote file with staged bytes. QIDI preview comments contain 96 × 96 and 272 × 272 PNGs. Older files without both sizes may require restaging.
5. **Start and monitor.** Check the physical build plate, material, printer state and preview. Approve a supervised start separately. Use Monitor for progress, pause, resume, camera checks and alert review. Keep the operator present.

### Jobs and replay

| Status | What it means |
| --- | --- |
| Saved | A local slice is available for review. |
| Staged | A matching export or multicolor staging marker exists. |
| Restaged | A fresh copy is ready for reprint review. |
| Uploaded / Upload unconfirmed | A verified receipt exists or the transfer still needs investigation. |
| Printing / Printed | A matching printer attempt is active or completed. |
| Cancelled / Interrupted / Failed | The printer recorded a non-successful end state. |

Expand a row to inspect the model, settings, slot colors, material estimates, file identity and recorded attempts. Select a run for its latest retained snapshot, issues and suggested checks. **Replay print** animates the recorded timeline over 30 seconds. Drag the slider to inspect a point in time. The replay is built from events and snapshots. It sends no printer commands. Missing files, historical frames and unrecorded checks cannot be reconstructed.

A staged file with only G-code is view-only. Workspace keeps the model and slicing controls visible on refresh. Choose **Latest staged** to inspect the toolpath and **Back to slicing** to return. Open the original STL or 3MF to change its slice.

**Restage** creates a new job identity and preserves earlier attempts. **Reprint** is enabled for a fresh staged copy and opens the review workflow. Previously uploaded or used copies cannot be sent through that button again. **Delete** permanently removes the selected local version, including its model, slice, previews, job metadata and verified staging copies. Other versions, shared monitoring evidence, backups and printer history stay intact. A small deletion marker keeps the hidden record out of Jobs. A printer-only history entry can be hidden without deleting files.

**Also delete from printer** starts unchecked. It is available in the secure dashboard for a matching, verified upload when the printer is idle and the queue is empty. Check the displayed filename before confirming. Studio rechecks the printer, binding, upload and file contents before sending one delete request. If the response is lost, inspect printer files before retrying. Local removal follows confirmed printer removal. These operations are not atomic. If local cleanup fails, refresh Jobs and verify both locations. Reimport a model if an older printer-only record lacks a verified source.


## Reading an alert

Open **Alert Center** to see the affected screen, what happened and what to check next. **Acknowledge** dismisses the receipt. It does not resolve a printer fault or authorize a transfer or start. A cleared alert needs no action.

- **Model preview** identifies the affected file. If an STL is incomplete, export it again in millimetres. Choose the replacement without losing your current preview on a failed read.
- **Slicing** links to Jobs so you can check whether a request completed before repeating it.
- **Detection** can include a local AI inspection suggestion from the current print’s existing camera analysis. The suggestion disappears if evidence is stale or belongs to another print. Guidance works with the advisor disabled. Alert Center sends no files or error messages to a model and cannot act on a recommendation.
