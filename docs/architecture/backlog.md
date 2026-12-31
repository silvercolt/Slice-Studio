# Codex delivery backlog

Read top to bottom. Each row is an independently testable increment. The prerequisite column references a prior ID. Versions are targets, not release authorizations. See [requirements](ASR.md), [decisions](ADR.md) and [models](C4.md). P13 tracks #23, D51 tracks #18 and D52 tracks #19. Preserve the existing issues. The [1.5.0 release plan](release-1.5.md) proposes the P51–P55 steps around D51 and D52. The [1.6.0 release plan](release-1.6.md) sequences guided Core setup, scoped chat and the remaining fleet acceptance tests.

| ID | Version | Requires | Requirement | Decision | Work | Acceptance |
| --- | --- | --- | --- | --- | --- | --- |
| G01 | 1.1.0 | - | ASR-08 | ADR-001 | Establish design and delivery checks | Validate the ordered backlog in hooks and CI. |
| P11 | 1.1.0 | G01 | ASR-02 | ADR-002 | Migrate installation preferences to SQLite | Repeat initialization without data loss. Reject stale saves and unknown schemas. |
| P12 | 1.1.0 | P11 | ASR-05 | ADR-001 | Create a dedicated Settings page | Persist preferences and return to the same workspace. Keep confirmation and notifications. |
| P13 | 1.1.0 | P12 | ASR-03 | ADR-003 | Show service health in Settings and the header | Distinguish partial, disabled and unknown evidence. Simulate failure without a printer. |
| P14 | 1.1.0 | P13 | ASR-08 | ADR-002 | Validate the 1.1 upgrade and recovery path | Document rollback, test the DEV deployment and verify all images without publishing. |
| W21 | 1.2.0 | P14 | ASR-01 | ADR-001 | Add resumable first-run setup | Persist nonsecret progress. Resume after restart or skip safely. |
| W22 | 1.2.0 | W21 | ASR-03 | ADR-003 | Verify printer and camera connectivity | Validate trusted destinations, timeouts and wrong-device handling. |
| W23 | 1.2.0 | W22 | ASR-04 | ADR-006 | Guide visual bed calibration | Require two checked frames and operator confirmation. Keep old references on failure. |
| M31 | 1.3.0 | W23 | ASR-06 | ADR-004 | Isolate Docker operations behind a broker | Reject arbitrary images, paths and commands. Remove direct dashboard socket access. |
| M32 | 1.3.0 | M31 | ASR-06 | ADR-004 | Install optional components from one Compose deployment | Resolve compatible signed versions and recover from interrupted model downloads. |
| R41 | 1.4.0 | M32 | ASR-02 | ADR-004 | Back up and restore private state | Restore a disposable installation and compare evidence, history and settings. |
| H41 | 1.4.0 | R41 | ASR-09 | ADR-008 | [#49](https://github.com/silvercolt/Slice-Studio/issues/49) Verify publisher-signed release manifests | Reject substitution and replay before local signing. Rehearse offline rollback. |
| H42 | 1.4.0 | H41 | ASR-10 | ADR-009 | [#50](https://github.com/silvercolt/Slice-Studio/issues/50) Separate immutable application files from writable state | Deny code writes under the runtime UID. Restore after interrupted migration. |
| H43 | 1.4.0 | H42 | ASR-11 | ADR-010 | [#51](https://github.com/silvercolt/Slice-Studio/issues/51) Isolate broker execution on a dedicated engine | Prove host isolation and real worker compatibility. Fail closed on engine loss. |
| H44 | 1.4.0 | H43 | ASR-12 | ADR-011 | [#52](https://github.com/silvercolt/Slice-Studio/issues/52) Report continuous component health and gate upgrades | Detect stalled observations within three intervals and one refresh. Check recovery and idle states. |
| R42 | 1.4.0 | H44 | ASR-06 | ADR-004 | Upgrade and roll back components | Verify the complete set and fresh readiness. Block changes on busy or unknown states. Rehearse recovery while idle. |
| P51 | 1.5.0 | R42 | ASR-07 | ADR-005 | Migrate to stable printer identities | Preserve verified records on restart and rollback. Quarantine ambiguous ownership. |
| P52 | 1.5.0 | P51 | ASR-13 | ADR-012 | Configure verified hardware profiles | Restore independent settings and reject incompatible presets and stale edits. |
| D51 | 1.5.0 | P52 | ASR-13 | ADR-012 | Apply profiles across slicing and replay (#18) | Verify STL and 3MF output, previews and required reslicing after changes. |
| P53 | 1.5.0 | D51 | ASR-07 | ADR-005 | Register printers and select explicit targets | Isolate concurrent sessions and verify device and camera bindings. |
| P54 | 1.5.0 | P53 | ASR-07 | ADR-012 | Scope commands, staging and approvals | Reject cross-device operations and stale approvals under concurrent dispatch. |
| P55 | 1.5.0 | P54 | ASR-14 | ADR-012 | Monitor simultaneous jobs independently | Disconnect one fixture without interrupting the other or mixing alerts. |
| W51 | 1.5.0 | P55 | ASR-15 | ADR-013 | Managed Core onboarding and Settings | Verify live-only initial calibration on fixtures and browser setup after Core launch. |
| D52 | 1.5.0 | W51 | ASR-14 | ADR-012 | Verify multi-printer isolation and recovery (#19) | Rehearse concurrent jobs, backup, restore and single-printer compatibility. |
| R61 | 1.6.0 | D52 | ASR-09 | ADR-008 | Verify release inputs and migration baseline | Check published assets, clean install, supported upgrade sources and recovery. |
| W61 | 1.6.0 | R61 | ASR-16 | ADR-014 | Package one Core launch and prerequisite checks | Repeat launch without duplicate workers and report every missing prerequisite safely. |
| W62 | 1.6.0 | W61 | ASR-16 | ADR-014 | Guide three-screen setup and resume | Finish without host commands or file transfers. Test stale evidence and interrupted steps. |
| W63 | 1.6.0 | W62 | ASR-17 | ADR-014 | Share optional module and repair paths with Settings | Preserve protections and recover from failed installs without blocking printer-only setup. |
| C61 | 1.6.0 | W63 | ASR-18 | ADR-015 | Pair scoped read-only MCP clients (#42) | Enforce ADR-005 and ASR-07 across clients. Deny wrong targets and revoked grants. |
| C62 | 1.6.0 | C61 | ASR-19 | ADR-015 | Prepare jobs and hand off to human review (#42) | Require separate preparation permission and human approval for each physical action. |
| D61 | 1.6.0 | C62 | ASR-14 | ADR-012 | Verify integrated fleet, chat and recovery (#19) | Exercise parallel jobs, stale reviews, disconnected peers, rollback and nonpublishing release checks. |
