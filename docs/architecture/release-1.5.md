# Slice Studio 1.5.0 release plan

**Implementation baseline** · [Backlog](backlog.md) · [Hardware #18](https://github.com/silvercolt/Slice-Studio/issues/18) · [Multiple printers #19](https://github.com/silvercolt/Slice-Studio/issues/19)

An operator can monitor two printers at once, choose one by name, and see which nozzle, filament, plate and material slots a job will use. Switching targets never redirects an existing job or transfers permission to print.

The baseline is the merged 1.4.0 code at `3660948`. Its official publication is still on hold. Development now targets 1.5.0. Resolve the public upgrade path before publishing 1.5.0. Do not promise an automatic upgrade from the published 1.0.0 release based on a 1.4.0 migration test.

## Decisions for review

- **Hardware support** comes from verified machine, process, material and plate presets. Keep the existing Plus4 defaults for existing installations. A different filament diameter needs evidence for the complete feed path. A synthetic fixture proves software behavior only. Record the exact supported combinations and evidence before marking #18 complete.
- **Concurrency** starts with two independent printer fixtures as the minimum acceptance case. Run simultaneous monitoring and keep physical operations serialized per printer. Bound expensive local slicing and inference by measured host capacity. Show queued work or unavailable monitoring explicitly. Establish the documented operating limit from load tests.
- **Chat** uses explicit targets and matching previews in the existing integration. A legacy connector with no target support remains pinned to its verified printer. A multi-printer request without a unique target must prompt for clarification before any action. [C61 / #42](https://github.com/silvercolt/Slice-Studio/issues/42) retains the new scoped MCP adapter for 1.6.0. Keep #19 open if the existing integration cannot demonstrate the required target selection.
- **Scope exclusions** include automatic job rerouting, autonomous starts, arbitrary network discovery and unverified printer families. Keep existing operator confirmation for bed calibration, transfer and start.

## Delivery sequence

Each row is one proposed PR. Follow the dependencies in the [ordered backlog](backlog.md). Review and integrate each step before promoting the next. Keep the single-printer workflow usable throughout.

| Step | Deliverable | Evidence required to proceed |
| --- | --- | --- |
| P51 | Inventory current state and introduce stable printer IDs. Migrate the existing installation under a verified default ID. | Dry-run inventory, interrupted migration and repeated startup preserve job counts, hashes, history, settings, slots and calibration. Quarantine records of uncertain ownership. Never revive approvals. |
| P52 | Add a hardware section to Setup Wizard and Settings. Save revisioned configurations with an explanation for disabled choices. | Default and alternative values survive restart. Reject stale edits and incomplete preset combinations. Two fixture records retain different selections. |
| D51 | Apply one resolved profile to STL and multipart 3MF slicing, job details, dashboard and chat preview. | Compare generated G-code, material calculations, plate temperatures and metadata with known fixtures. A changed slicing input requires a new slice. Replay preserves the original record. |
| P53 | Add named printer registration, edit, connection test, disable and per-session selection. Show target and online state in the header, Jobs and existing chat workflow. | Two sessions select independently. Reject duplicate physical bindings, wrong cameras and untrusted endpoints. A rename preserves history. Disabling a busy printer cannot orphan its monitor. |
| P54 | Resolve the target at the broker and enforce separate queues, staging, calibration and approvals. | Race two sessions using identical filenames. Change target, slot, binding or profile between preview and dispatch. Zero wrong-device requests. Reject replay and require restaging before reprint. |
| P55 | Show both active jobs with independent camera, Detect Agent, snapshot, timeline, alerts and history. | Disconnect and reconnect one simulated printer during two jobs. Its stale events cannot enter either current job. The other printer continues reporting. Measure CPU, memory and observation intervals under pressure. |
| W51 | Deliver managed onboarding with P55 using the same controls as Settings. | Verify Core boot, registration, calibration, optional components and finish checks with no post-launch shell command. |
| D52 | Rehearse recovery and complete the integrated two-printer workflow across dashboard, CLI and chat. | Verify per-printer backup and restoration, failure isolation, resource limits, wrong-target denial and continued single-printer operation. Update README, setup, hardware matrix, chat examples and recovery guide. |

## Design and validation notes

**Migration.** Start from a verified cold backup. Stop mutations, inventory private state and write a versioned mapping to a fresh destination. Compare source and restored records before switching. An unverified default stays read-only until the operator matches the printer and camera. Keep the original data intact. On failure stop while idle, reconcile any new records and restore the matching binaries and snapshot. Never flatten multiple printers into a single legacy directory.

**Implementation boundaries.** Replace fixed presets in `prepare.py`, `box42.py`, `dashboard/app.py` and `slice` through a shared profile resolver. Check the same effective profile in `dashboard/multi88.py` and `dashboard/dispatch89.py`. Keep historical snapshots immutable. Review the single connector references in `broker_server.py`, `compose.execution.yaml` and `dashboard/health.py`. Scope observations in `dashboard/v6monitor.py` and `dashboard/v61/vision.py`. Extend the idle checks in `component_install.py` and the lifecycle coordinator to cover every affected printer.

**Acceptance scenario.** Give printers A and B the same model filename and different profiles. Preview A, change the selection to B, and attempt to reuse A’s approval. Both connector logs must show zero writes. Issue a fresh approval for A in the simulator. Confirm only A receives the expected artifact once. Disconnect A while B reports progress. Restart, restore and replay with a changed plate. Require a new slice and approvals. Keep private logs out of the repository.

**Promotion.** Run architecture, version, lint, coverage and compatibility checks. Use simulated devices for all writes. Validate the exact commit in an isolated development environment first. For live DEV confirm idle state, recoverability, printer identity, chat tool continuity and fresh readiness. Use read-only checks on physical equipment. Stop on drift, lost monitoring or a failed recovery check. Do not install a competing connector. Follow the [development guide](../DEVELOPMENT.md) before pushing.

**Release gate.** For each PR and integrated main, require all eight workflows, the existing Sonar quality gate, A ratings, zero bugs, vulnerabilities and code smells, and at least 80% meaningful coverage. Rehearse the release with publishing disabled. Record the tested commit, compatibility matrix and recovery evidence. Review outstanding acceptance criteria before closing #18 and #19. Publication requires separate approval.
