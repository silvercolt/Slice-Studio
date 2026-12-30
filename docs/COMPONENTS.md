# Compose component manager

[Docker installation](DOCKER.md) · [Trust boundary](architecture/ADR.md#adr-007--accepted--local-trust-and-a-narrow-execution-boundary)

## Approve the installation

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

The broker alone receives the Docker socket in the Compose deployment. Treat it as host-privileged. It exposes no network port. It uses the packaged version and fixed operations for connector calls, health, slicing, detection and optional advice. Slicing copies regular inputs into private scratch space and returns validated filenames for existing job verification. Calibration and print approvals stay separate. The native operator workflow remains host-managed.

If startup fails, check the service logs and operator ownership. An incompatible or modified catalog fails closed. Restore the matching trusted release or inspect images again and repeat the trust step. A connector rebuilt under the same tag still needs fresh approval. Never bypass the broker by mounting the daemon on the dashboard. When reverting, stop the services while idle and restore the matching checkout, images, state and approvals. Versions before 1.3 gave Compose LAN direct daemon access. Consider that exposure before rollback.
