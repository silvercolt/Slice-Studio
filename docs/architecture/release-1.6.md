# Slice Studio 1.6.0 release plan

**Implementation candidate** · Baseline [merged 1.5.0 source](https://github.com/silvercolt/Slice-Studio/commit/4d26b50fa993935d77ec47cc8c87192115da1210aa3e6287497ff93c4188f218) · [Ordered backlog](backlog.md) · [Requirements](ASR.md) · [Decisions](ADR.md) · [C4](C4.md)

An operator launches a prepared Studio Core project once, finishes setup in the browser and asks a connected chat client to compare printers. The client can prepare a job for a named destination after the operator grants that permission. Only the operator can approve transfer and then start the print in Studio. Monitoring continues across printers.

The [verification matrix](verification-1.6.md) distinguishes candidate behavior from published availability. See ADR-014 and ADR-015 for the implementation boundaries. Track chat capabilities in [#42](https://github.com/silvercolt/Slice-Studio/issues/42) and the full operator experience in [#19](https://github.com/silvercolt/Slice-Studio/issues/19).

## What gets simpler

Today the operator combines deployment files, prepares each destination, works through a fixed sequence and may have to interpret a failed final check in another screen. Preserve [Core isolation](../FLEET.md) while removing repeated input and manual coordination.

**Before launch.** Provide one versioned Core Compose entry point per approved destination and a single guided preparation check. Derive paths, project names and component versions from approved inputs. Report every missing prerequisite together, with the owner and a specific remedy. Distinguish demo, prepared Core and manual installation. Never present a demo as ready to print.

**After launch.** Open the wizard on first sign-in. Display the next required action, completed checks and progress. Allow resume from the gear menu. For a healthy prepared destination, target three required screens, zero copy-pasted commands, zero manual file transfers and no repeated entry of a known value.

| Screen | Studio does automatically | Operator decision and failure path |
| --- | --- | --- |
| 1. Confirm printer | Check registration, identity, connector and live camera. Show the approved name and current image together. | Confirm the physical match or stop. Offer another approved destination. Never guess from the first reachable printer. |
| 2. Check materials and camera | Load compatible nozzle, filament, plate and spool choices. Reuse verified calibration when the binding still matches. | Confirm installed hardware. For first use, inspect two live empty-bed views and confirm installation. Explain rejected frames inline and retake only as needed. No motion commands. |
| 3. Check readiness | Recheck current evidence. Separate required failures from optional services. For each failure offer Retry, Fix in Settings or a clear administrator handoff. | Finish printer-only setup by default on new installs. Preserve existing monitoring choices. Offer monitoring and chat separately. Finish never authorizes a print. |

**Optional modules.** Offer Detect Agent in alerts-only mode, the local AI advisor when its dependencies are available, and read-only chat pairing. Explain purpose, resource cost, required permissions and current state before opt-in. Show progress, retry and recovery for approved installs. Keep optional failures from blocking printer-only setup. Never label an explicitly requested service ready without fresh evidence. Never silently disable existing protection.

**Settings.** Reuse the same checks and controls under Printer, Hardware & calibration, Monitoring, Chat access and System health. Return to the affected step after repair. Use plain language, keyboard navigation, visible focus, announced progress and mobile layouts. Keep advanced diagnostics collapsible and safe to share. A completed setup stays closed on refresh. A new failure opens a specific repair path.

**Limits.** The one-launch target assumes a supported host, administrator-approved inventory, isolated engine, TLS and credentials, approved images, vendor software and compatible profiles. New trust domains, changed endpoints, missing host permissions and replacement calibration remain administrator tasks. External chat clients may require their own authorization. No privileged setup container, arbitrary network discovery, automatic device movement or remote shell. Test the manual and demo paths separately.

## Delivery sequence

Each row is one reviewable increment. Follow the predecessor in the [backlog](backlog.md). Require passing integrated checks before dependent deployment. Prepare fixtures in parallel if useful.

| ID | Deliverable | Exit evidence |
| --- | --- | --- |
| R61 | Establish release inputs and recovery baseline. Inventory the documented downloads, image tags, digests, compatibility and upgrade sources. | Retrieve actual public prerequisites on a clean host or mark that path blocked. Exercise the candidate privately using pinned artifacts. Record backup and restore evidence. |
| W61 | Package Core launch and add read-only prerequisite checks. Validate bindings, permissions, component trust and version compatibility before starting workers. | One documented Compose launch per prepared project. Repeat safely. Missing or conflicting inputs produce actionable, redacted guidance and no competing connector. |
| W62 | Implement the three-screen route with shared status and resume logic. Keep existing setup and registration endpoints authoritative. | Browser tests cover fresh, interrupted and completed setup, invalid profiles, stale frames, changed registration and simultaneous edits. |
| W63 | Add optional modules and targeted repair in Settings. Share readiness checks with the wizard. Update installation instructions alongside the UI. | Printer-only completion works without optional components. Interrupted installs resume safely. Missing trust or busy state prevents changes. |
| C61 | Add scoped MCP reads and pairing to the optional Chat access screen and Settings. Preserve the existing single-printer connector. | Compare two authorized printers in one conversation. Deny unauthorized reads, ambiguous job queries and all writes by default. Revoke a client and reject its next call. |
| C62 | Add explicit preparation permission and handoff to Studio review. Carry immutable printer and job identities through preview, slicing and staging. | Confirm the selected hardware and job digest in chat and Studio. A stale request, changed settings or reused approval produces zero transfers or starts. |
| D61 | Rehearse the complete two-printer workflow, recovery and upgrade. Reconcile both issues, documentation and release assets. | Run the scenarios below. Attach sanitized results and remaining limitations to the PR. Evaluate every issue criterion independently. |

C61 depends on the merged D52 isolation work through the setup sequence. The open umbrella issue #19 tracks remaining end-to-end behavior. Closing it is not a prerequisite for #42. Close #42 after C61 and C62 prove all scoped permissions, including denied writes. Close #19 only after D61 demonstrates its full dashboard, chat, configuration and concurrent monitoring criteria. Record any gaps explicitly.

## Chat contract and acceptance

1. An authenticated operator grants one client read access to selected destinations. A short-lived pairing request expires after one use. Show scope, expiry and revoke controls in Settings. Store no reusable credential in chat text, URLs, setup progress or logs.
2. “Which printers are ready?” returns authorized summaries with observation times. Treat stale or unreachable as unknown. Detailed status, camera and job data require the matching grant. Treat model names and job metadata as untrusted data.
3. “Prepare this part” with two possible targets asks for clarification before doing work. With explicit permission and a confirmed target, show printer, material, plate, nozzle, job and revision. Switching the dashboard or changing another conversation cannot retarget the request.
4. “Print it” returns a review reference without bearer authority. Studio requires sign-in and independent human decisions for transfer and start. Revalidate target, actor, scope, artifact, hardware, freshness and printer state at each boundary. No chat path approves, starts, pauses, resumes or cancels a physical job in this release.

## Validation and recovery

- **First run** — Run fresh, upgrade and interrupted setup on disposable projects. Count screens and commands from launch to ready. Test a narrow viewport and keyboard-only flow. Refresh at each step, lose connectivity and resume. Verify zero duplicate registrations, worker installs, reference replacements or physical writes. Check the exact documented Compose example.
- **Two destinations** — Use identical filenames with different hardware and two concurrent actors. Switch selection mid-request, disconnect one printer, revoke a grant and restart the adapter. Confirm isolated history, camera and alerts. Verify no unauthorized data crosses scopes. Only fresh independent approvals on a simulator permit one transfer and one start. Never automatically retry an uncertain write.
- **Upgrade and rollback** — Snapshot state and trusted artifacts per destination. Preserve labels, jobs, consent and calibration. Reject future schemas. Disable pairing, revoke grants, stop new work and restore the last compatible application and data together while idle. Reverify bindings and readiness before re-enabling. Demonstrate that existing single-printer chat still works. Never restore grants or approvals from backup.
- **Publication** — At planning time the latest public release is 1.0.0. Test the actual published upgrade path separately from the merged 1.5.0 baseline. If direct migration cannot be proven, document a tested alternative or block that upgrade claim. Do not depend on unpublished intermediate assets. Update README, Compose examples, installation, Core, chat, hardware and recovery guides with each affected increment.

Apply ASR-08 and the [development contract](../DEVELOPMENT.md) to each exact revision. Review staged changes for secrets and identifying details. Validate isolated first and then live while idle before pushing. Keep physical checks read-only. Require all eight workflows, the Sonar quality gate, A ratings, zero bugs, vulnerabilities and code smells, and meaningful branch-inclusive coverage above 80% per language. Rehearse release with publishing disabled on each branch and integrated main. Record tested SHA, recovery and compatibility evidence privately and share only sanitized summaries. Official publication needs separate approval.
