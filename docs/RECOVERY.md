# Private recovery · R41

Run from a trusted checkout with Python 3.11+ on Linux. Use an encrypted filesystem with space for two copies. A snapshot includes credentials, job evidence and camera images. Never commit or upload it. Keep the returned digest in a separate trusted record. It detects corruption but cannot authenticate a snapshot if an attacker controls both.

1. Confirm idle on the printer and stop all writers including Compose, native tools and external clients. The required `--stopped` flag is an operator attestation. The offline tool cannot detect other writers.
2. Choose a new private destination outside the checkout. In the standard deployment run the following commands after `bash studio hub down`. Adjust the manager, connector and staging locations to match your deployment.

```bash
umask 077
vault="$HOME/private-studio"
mkdir -p "$vault"
digest=$(python3 tools/recovery.py backup "$PWD" "$vault/before" --stopped \
  --manager "${STUDIO_MANAGER:-$PWD.manager}" --connector "$PWD/connector" \
  --staging /var/opt/qidi-mcp/staging) || exit 1
printf '%s\n' "$digest"
python3 tools/recovery.py restore "$vault/before" "$vault/rehearsal" --stopped --digest "$digest"
```

3. Inspect the new directory. Compare history, SQLite settings, profiles, jobs, approvals, calibration, detector evidence and notification policy. Staging appears at `staging/` and the public catalog and installed components at `manager/`. Missing optional paths and empty directories are omitted. Retain the original installation until rehearsal passes.
4. For recovery, stop while idle, retain any newer state separately and reconcile intervening changes. Use a clean matching release. Map the verified directories back to their original locations with correct ownership before initialization. Never merge stale staging or approvals into a running installation. Recheck the bed, job, material and operator approvals before any physical action.

Store the offline signer, deployment environment, TLS material, external credentials, custom source models and exact images separately. The snapshot excludes the signing key, code, caches and host configuration. Verify the authority before reconnecting. If verification fails keep services stopped and select a known-good pair. A restore never starts services or sends a printer command.
