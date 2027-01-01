# Compose component manager

[Backup and restore](RECOVERY.md) · [Docker installation](DOCKER.md) · [Trust boundary](architecture/ADR.md#adr-007--accepted--local-trust-and-a-narrow-execution-boundary)

## Verify official artifacts

From 1.4, the Hub wrapper requires host Python 3.11+, a trusted Git checkout of the exact release and GitHub CLI with attestation verification. Follow [installation](INSTALL.md) to download the evidence and keep STUDIO_EVIDENCE exported. The direct Compose demo alone does not verify publisher identity.

The protected main workflow signs the versioned Linux amd64 inventory after validating the images. The wrapper verifies the GitHub issuer, hosted runner, main workflow, source commit and signed inventory before pulling any images. It pulls by registry digest and compares every platform and configuration ID. The operator catalog records the inventory hash and official roles. A private slicer, local AI bundle or locally layered legacy detector remains locally approved. Source mode uses its own explicit operator trust. Never switch modes to bypass failed verification.

Use absolute paths without symbolic links or parent traversal for evidence and trusted roots. The verifier copies regular files up to 8 MiB into a private temporary directory before starting GitHub CLI. For offline recovery keep the signed inventory and bundle, independently trusted GitHub CLI root file, matching tagged checkout and digest-addressed cached images. While idle select the previous verified checkout and matching private manager backup. Export STUDIO_TRUSTED_ROOT pointing to the trusted root file and STUDIO_EVIDENCE to the previous bundle. The wrapper verifies cached images without pulling. A wrong version, branch build, invalid identity, absent digest or missing bundle blocks startup. Never set STUDIO_COMMIT from an unverified inventory. It is an override for independently pinned source archives only. Keep down and logs accessible during verification failures.

## Approve the installation

Complete the [dedicated execution setup](EXECUTION.md) first. Back up worker models from STUDIO_WORK separately if outside the manager directory.

Use a trusted release checkout on a private Linux Docker host. Complete the [printer preparation](SETUP.md) first. Stop while idle for a migration. Keep the previous images and back up private state. Review the source and local image IDs before granting trust. Verify published image digests against release assets. The operator is responsible for the private slicer and any local images.

From the checkout, use the same mode for all commands. Omit `hub` for a source build.

```bash
bash studio hub trust
bash studio hub up
bash studio hub logs
```

The trust step signs a catalog of exact local image IDs and the pinned model digest with a private Ed25519 key. It runs offline. This records the operator’s approval of the images already on this host. It does not establish upstream publisher provenance. Renew approval after a reviewed rebuild. Keep the matching previous catalog for manual rollback.

The default state directory is a private sibling of the checkout with `.manager` appended. Set `STUDIO_MANAGER` in the operator shell to use a different absolute private directory outside the checkout. Use a separate directory per deployment. Keep the signing key in `keys/` confidential. Mount only the public authority and signed catalog from `trusted/` into the broker. The LAN dashboard receives only the `ipc/` directory read-only. Neither long-running service receives the signing key. Never mount this directory inside the dashboard checkout.

## Inspect and troubleshoot

The broker alone receives the [dedicated rootless Docker socket](EXECUTION.md) in the Compose deployment. Treat it as privileged within that account. It exposes no network port. It uses the packaged version and fixed operations for connector calls, health, slicing, detection and optional advice. Slicing copies regular inputs into private scratch space and returns validated filenames for existing job verification. Calibration and print approvals stay separate. The native operator workflow remains host-managed.

If startup fails, check the service logs and operator ownership. An incompatible or modified catalog fails closed. Restore the matching trusted release or inspect images again and repeat the trust step. A connector rebuilt under the same tag still needs fresh approval. Never bypass the broker by mounting the daemon on the dashboard. When reverting, stop the services while idle and restore the matching checkout, images, state and approvals. Versions before 1.3 gave Compose LAN direct daemon access. Consider that exposure before rollback.

## Install optional components from Settings

Use the private HTTPS dashboard with the printer idle and alerts only selected. Keep `STUDIO_VISION=0` in `.env` for managed installation. For an existing installation stop the stack while idle and back up the private checkout and manager directory first. Run these commands after preparing the dashboard, connector and slicer. Omit `hub` in source mode.

```bash
bash studio hub trust --components
bash studio hub up
```

The first command pulls the matching CPU runtime (or builds the runtime stage locally) before signing. Review the release and local image IDs on the trusted host. The dashboard cannot choose an image, model URL, host path or command.

1. Open **Settings → Components** and confirm **Install** under **Detect Agent**. The broker checks printer telemetry, retrieves the pinned ONNX weights over HTTPS, verifies SHA-256, loads them in a network-isolated worker and checks the printer again. Normal print monitoring starts on activation. Automatic pause remains a separate explicit choice.
2. For **Local AI review**, supply a compatible Linux CPU `llama-cli`, `qwen.gguf` and required real `lib*.so*` files in `/var/opt/slice-studio/engine` before approval. Review licensing and origin yourself. Use `bash studio hub trust --components --advisor` in place of the trust command above. Only these regular files are allowed. The broker verifies a private copy against the signed fingerprint and runs a one-token smoke test with a 1100 MiB limit. Install this component after Detect Agent. No LLM weights or external AI API keys are supplied.
3. **Installed** indicates verification and activation. Check Monitor during a supervised print to confirm actual camera observations. The optional local model provides advice only.

Use **Refresh** after reconnecting. **Retry** resumes partial downloads where the server supports byte ranges. A server that ignores ranges triggers a fresh download. Corrupt data is discarded. Leave disk space for the download and a separate engine copy. Wait for idle telemetry if blocked. Inspect broker logs for failures. Existing installations with `STUDIO_VISION=1` remain host-managed and must use the original detector build and plain trust command. Native and demo installations cannot install through Settings.

Stop Compose before changing approved images or files. Re-approve from a trusted checkout. For a different local engine retire the previous private `work/advisor` copy and `ipc/advisor.ready` marker while stopped, then reinstall. To roll back, restore the previous checkout, images and matching private manager backup while idle. Automated upgrade and rollback are outside 1.3.0.

## Runtime health

The packaged LAN process records successful observations for its current instance and job. Settings shows the most recent report age. During printing, a worker that stops completing scans for three 15-second intervals becomes stale. A new instance starts with unknown evidence. An idle camera loop reports Idle. Waiting indicates preparation or missing work evidence. Local AI reviews run on demand. A review waiting more than 45 seconds is stale. Disabled components do not block readiness. No diagnostic read initiates a print, pause, model request or upgrade.

Inspect the camera and job identity before relying on automation. Check the broker, worker and telemetry logs if evidence stops. Repeated failures and missing profile, connector or slicer evidence block promotion. Previous job files cannot make a new instance ready.
