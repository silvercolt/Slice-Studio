# Controlled upgrades and rollback

The 1.4 host coordinator operates only between two trusted, compatible 1.4-or-later Hub releases with matching publisher evidence, the shared rootless engine and an unchanged printer and connector configuration. The first 1.3 migration remains a manual cold cutover. Do not use this coordinator for a source deployment, private fork, changed hardware, remote engine, parallel operator session or shared chat connector migration.

## Check the source release first

The original 1.0.0 release includes preview Compose, image digests and checks, without the signed inventory required by the managed coordinator. Keep the original installation intact. A direct managed upgrade from it is blocked. Use a separate clean installation and [cold recovery](RECOVERY.md) only for records whose ownership and compatibility can be verified. Never assume an unpublished intermediate release exists.

From a trusted checkout matching a published tag, download the release assets into an empty directory using GitHub CLI. Use a revision verified independently of those downloads. Run this read-only check before approving images.

```bash
gh release download "v$(cat VERSION)" --dir "$EVIDENCE"
python3 -m tools.release_inputs "$EVIDENCE" "$(git rev-parse HEAD)"
```

A missing asset, mismatched preview, unexpected image digest or failed attestation blocks the managed path. This checks inventory consistency and the signed manifest. Continue with image resolution and independent backups below. A matching inventory alone never establishes migration compatibility.

## Prepare while the installation is idle

1. Confirm printer, bed and staging state locally. Suspend chat and browser changes. Keep an independent [backup](RECOVERY.md). Use a trusted Linux operator session with the dashboard Python environment, Git, Compose and GitHub CLI. Export the same MOONRAKER_URL and [worker settings](EXECUTION.md) as the active installation.
2. Use two trusted clean release checkouts on the same filesystem as a separate private encrypted vault. Each checkout uses sibling directories ending in `.manager`, `.state` and `.evidence`. Prepare the candidate with matching private environment, calibration and certificates, approved worker images and its own signed catalog. Leave candidate job, state and login paths empty. Use distinct worker storage for incompatible models. Preserve the old engine images and manager. Do not start the candidate yet.
3. Cache the exact signed [release inventory and images](COMPONENTS.md) for each checkout. Pin STUDIO_TRUSTED_ROOT independently for offline verification. Check the source commit, approval, disk space and current revision. Recovery requires identical staging and calibration bindings. Do not change printer policies during the operation.
4. Run from the trusted coordinator checkout. Choose the actual absolute checkout and vault paths.

```bash
python3 -m tools.lifecycle /srv/studio/current-release /srv/studio/next-release /srv/studio/vault --confirm-idle-switch
```

The coordinator checks both catalogs and the current instance, blocks competing broker writes and checks idle telemetry before stopping. It snapshots private data into a new transaction directory and seeds a clean candidate from the verified copy. It waits for two increasing observations from the expected revision, attempt and instance. The running service must report ready and the independent printer check must still indicate idle.

## Fleet maintenance

Keep other printers online but idle. Export the same operator inventory and status exchange as the selected installation. Use the [named recovery procedure](RECOVERY.md#named-printers-and-fleet-recovery) for each member. Use one maintenance session and one shared vault lock. Suspend submissions and control requests from every client for the entire window.

The host checks each registration, the selected printer’s identity and fresh summaries before stopping. It independently queries the selected printer and asks each peer broker to confirm its own idle telemetry and operation lock. Disabled, missing, stale, paused or busy peers block promotion. During the selected stack’s downtime its own summary is unavailable by design, so direct telemetry remains mandatory. Every peer must continue reporting. These checks are observations and cannot freeze external printer clients.

Promotion reuses the live registration exchange and the same private printer staging directory. A disabled copy of the registration remains in the verified snapshot for manual disaster recovery. If the inventory, bindings or active printer change, halt maintenance, reconcile state and restart verification before retrying.

## Interrupted switch

Inspect the newest transaction.json under the vault. **promoted** means the candidate is active. **rolled-back** means the candidate failed and the previous deployment returned healthy. A failed promotion exits unsuccessfully even when rollback succeeds. Retain the candidate for diagnosis.

For **stopping**, **copying**, **checking** or **recovery-required**, do not start another deployment. Check the printer in person, verify the controller and identify the active containers. Unavailable or busy telemetry prevents disruptive rollback. When confirmed idle, stop the failed deployment, reconcile any intervening records against the verified snapshot and start the known-good release with its original trust and state. Verify health again. A stale maintenance marker should only be retired by the operator after confirming no switch remains active. Never replay pending print approvals during recovery.
