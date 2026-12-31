# Launch prepared Studio Core

Use this path for a **prepared Linux installation** with one private checkout per approved printer. The launcher runs a read-only prerequisite check and one Compose launch. After sign-in, finish setup in the browser. The [demo](INSTALL.md) needs no printer access. Existing [manual installations](DOCKER.md) can keep using the original commands.

## Launch

From the matching checkout, as the non-root operator, run the following command. Replace the example profile path with the private file prepared by the administrator.

```bash
python3 -m tools.core /srv/studio/workshop.env
```

If the check fails, no startup command is issued. Give the administrator the displayed remedies. A successful launch message confirms only that Compose accepted the request. Open the approved HTTPS address and sign in. Use **Setup Wizard** to confirm the printer, installed hardware and live camera. Check **Settings → System health** before relying on monitoring.

Running the same command again checks the same inventory, image IDs and existing connector. It never requests a pull, build or container replacement. Do not use this command for an upgrade, rebinding, or recovery from an uncertain physical operation. Follow [upgrade and recovery checks](UPGRADES.md) instead.

## Administrator preparation

1. Follow [dedicated engine preparation](EXECUTION.md) and [printer isolation](FLEET.md). Use the supported Linux host, Python 3.12 with the [pinned application dependencies](../deploy/requirements.lock), the local Docker Engine and Docker Compose 2.24.4 or later. Start with a clean checkout of the intended version. Use the normal private sibling directories for state and the component manager.
2. Prepare the [vendor software, machine profiles, password and TLS certificate](DOCKER.md). The certificate must cover the exact approved DNS name or IP address. Keep the unencrypted service key private. Set the network to the smallest permitted range. Prepare the [private layout](../tools/layout.py) and one inventory record per destination. Keep separate work, staging, registration, pair and reference directories. Resolve existing job ownership before adding an identifier.
3. Verify and locally [approve the images](COMPONENTS.md) from that release and load them on the correct engines. The signed catalog selects the exact dashboard and worker image IDs. Grant operator maintenance access to the worker socket only during preparation and launch. Remove temporary access as part of administrator handoff. The broker retains independent group access.
4. Create a private, operator-owned profile outside the checkout, mode 0600. This is a literal file with one field per line. Use absolute paths, no quotes, spaces, substitutions or shell commands. Lines beginning with `#` are comments. The sample uses fictional values and requires replacement.

```dotenv
STUDIO_PRINTER_ID=11111111111111111111111111111111
STUDIO_FLEET_FILE=/srv/studio/fleet.json
STUDIO_FLEET_STATUS_ROOT=/srv/studio/status
STUDIO_ENGINE_SOCKET=/run/user/12345/docker.sock
STUDIO_ENGINE_ID=replace-with-approved-engine-identity
STUDIO_ENGINE_GID=12345
STUDIO_CERT=/srv/studio/tls/certificate.pem
STUDIO_KEY=/srv/studio/tls/key.pem
STUDIO_NETWORK=192.0.2.0/24
MOONRAKER_URL=http://printer.example.test:7125
CAMERA_BASE=http://printer.example.test:10088
```

The inventory supplies the approved dashboard address, hostname and binding revision. The launcher derives the operator IDs, mapped socket group, project name, execution paths and managed calibration setting. Optional fields are `STUDIO_USER`, `STUDIO_EMAIL` and `STUDIO_VISION`. Leave vision unset for a new printer-only installation. Preserve the existing choice on an established installation. Arbitrary Docker settings, shell overrides and additional profile fields are rejected or ignored.

## Check without launching

```bash
python3 -m tools.core /srv/studio/workshop.env --check
```

| Message | Administrator action |
| --- | --- |
| Profile or inventory | Verify ownership, literal fields, unique ID, hostname, HTTPS origin and binding revision. |
| Storage or permissions | Recheck the owner, group, directory modes, staging access and private state schema. Never attach another printer’s data. |
| Engine or catalog | Verify the dedicated socket and trusted engine ID. Check resource delegation, the signed catalog version and approved local images. |
| Existing connector or project | Identify the conflicting installation and schedule an idle migration. The launcher never stops a different connector. |
| Compose or startup | Inspect logs privately. Resolve the failure and reconcile any partially started services before retrying. |

The check reads the two configured engines and the standard Studio connector names. It does not discover unmanaged integrations, prove that a hostname resolves to the intended physical machine or approve new trust. The administrator must rule out separate controllers and verify host policy. Camera and printer identity checks remain part of onboarding. No setup step grants print authority.
