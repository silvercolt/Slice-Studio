# 1.6.0 candidate verification

[Release plan](release-1.6.md) · [One Core launch](../CORE.md) · [Onboarding](../WIZARD.md) · [Chat pairing](../CHAT.md) · [Recovery](../RECOVERY.md)

Keep results tied to the exact commit in CI. Use only disposable fixtures for write and failure scenarios. No real printer is required for the automated tests. Follow the [development guide](../DEVELOPMENT.md) to run the full suite.

| Scope | Repeatable evidence | Required outcome |
| --- | --- | --- |
| R61 | `tests/test_provenance.py`, `tests/test_lifecycle.py`, `tests/test_recovery.py` | Reject inconsistent inventory and mismatched revisions. Keep a separate recovery point. Block direct managed upgrade from an unsigned release. |
| W61 | `tests/test_core_launch.py`, `tests/test_core_workers.py` | The approved project can be launched repeatedly. Incompatible credentials, engine, catalog, bindings or conflicting workers prevent startup. |
| W62 and W63 | Core, calibration, component and Settings scenarios in `tests/scenarios.mjs` | Verify a fresh destination and an existing one. Recheck after interruption, disconnection or changed hardware. Never replace references or turn off established monitoring on refresh. |
| C61 | `tests/test_studio_chat.py`, `tests/chat.mjs` | Confirm the two-tool surface, scoped pairing, denied reads, independently failing peers and safe local configuration. |
| C62 | `tests/test_chat_access.py`, `tests/test_target_scope.py` | Exercise the adapter against the destination handlers, grant changes, duplicate requests, wrong target and blocked transfer. Staging never starts a print. |
| D61 | `tests/test_two_printers.py`, `tests/test_fleet_status.py`, `tests/test_fleet_maintenance.py` | Compare chat and dashboard job identities in independent processes with identical filenames. Disconnect one peer, retain progress on the other, reject cross-target access and invalidate old tokens after restart. Validate independent backups and blocked shared maintenance. |

## Release review

1. Exercise the documented launcher on a clean prepared host with the exact approved images. Walk through the three screens with a keyboard and on a narrow display. Count operator steps after launch. Check repair links and verify an existing installation retains its calibration and monitoring choices.
2. Pair a supported external client with two simulated destinations. Inspect actual certificate trust, reconnect behavior, delegated review and explicit revocation. After loss of a response reconcile the job before any retry. Check manual and legacy modes separately.
3. Verify signed assets, the supported upgrade path, restoration to the previous compatible deployment, passing main workflows and a nonpublishing release run. Require separate approval to publish. Reassess [#42](https://github.com/silvercolt/Slice-Studio/issues/42) and [#19](https://github.com/silvercolt/Slice-Studio/issues/19) against integrated evidence before closure.

Fixtures do not certify physical fleet capacity, new material paths, the deployment of a customer's chat client or an automatic upgrade from the first published release. The managed workflow uses an already approved destination. Adding arbitrary network endpoints, signing images, preparing the underlying host and provisioning an external client remain outside the browser wizard.
