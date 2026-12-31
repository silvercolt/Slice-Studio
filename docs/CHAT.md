# Connect an MCP client

Chat is optional. Use a managed, enabled destination over HTTPS. The dashboard and printer work independently of the client. This adapter is a local stdio process with two tools. It does not replace the existing printer connector or open a network listener.

## Prepare the client once

Use a trusted MCP client with a private configuration and a Python 3.12 environment. On Linux x86-64 install the pinned adapter dependencies from the matching checkout with `python -m pip install --require-hashes --only-binary :all: -r deploy/chat.lock`. This is a client-side dependency, separate from the prepared Core installation. Use a certificate authority trusted for each configured HTTPS origin. No API key, cloud model or advisor is required for the adapter. Your chat provider may have its own account and privacy requirements.

Register a local stdio server using the environment's Python executable, the absolute path to `studio_chat.py` and the arguments below. For example, the following is a Codex configuration template. Replace all fictional values locally. Never commit client configuration.

```toml
[mcp_servers.slice_studio]
command = "/opt/example/client/bin/python"
args = [
  "/opt/example/studio/studio_chat.py",
  "--destination", "11111111111111111111111111111111=https://studio-a.example.test:8766",
  "--destination", "22222222222222222222222222222222=https://studio-b.example.test:8766",
  "--codes", "/private/example/pairing.json"
]
tool_timeout_sec = 360
```

Specify one to sixteen unique printer IDs and trusted origins from the approved inventory. Omit unused destinations. For a private authority add `--ca` and the path to its trusted PEM certificate bundle. Use a private directory outside the checkout for the pairing file. It must not exist at startup. The adapter creates it with public challenge digests only and removes it on normal exit. If a crash leaves a file behind, stop the old client, discard the stale file and restart. Use a distinct path per client. Never use a public or shared directory.

## Pair in Settings

1. Start the MCP client. Open the local pairing file outside chat. Match the full printer ID to the destination. Open the corresponding Studio dashboard directly and sign in.
2. Open **Settings → Chat access**. Enter a recognizable client name and its matching pairing code. Keep the default read-only scope unless you explicitly want this client to prepare retained jobs. Approve only a challenge from a client you control.
3. Within five minutes ask for printer status. The adapter exchanges the one-time proof for a grant. Refresh access in Settings to verify client and permission. Pair each additional destination independently.
4. Revoke the client from Settings at any time. Grants last up to eight hours. Restarting either side or changing the destination binding requires pairing again. Restart the adapter for fresh codes. Existing grants and review permissions are never restored from backups.

## Ask in chat

- “Compare my printers and show the observation times.” `printer_status` reports only authorized summaries, including the current profile and up to 40 recent retained STL jobs. Offline or stale is unknown. Check the dashboard before acting.
- “Show the exact printer and saved job IDs and the selected profile before preparing this part.” If there is ambiguity, resolve it with the operator. The tool accepts exact IDs, never a partial name or address.
- “Prepare a fresh slice of this saved STL using slot 2 for my review.” `prepare_saved_model` requires explicit preparation permission, a fresh idle observation, an exact saved job ID, the selected slot and the current hardware digest and revision. Use a unique 32-character lowercase hexadecimal request ID. It returns a staged copy and a link to review in the authenticated dashboard. The link grants no authority. Check the material, plate, toolpath, device and physical bed. Transfer and start each require a separate human decision.

Do not paste credentials into chat. The selected client can see returned metadata, model names, job IDs and review links. Treat labels and filenames as data. No tool accepts an arbitrary URL, uploaded file or printer command. No tool starts, stops or transfers a print. Multipart preparation and external endpoints are outside this adapter's scope.

If a request times out, inspect Jobs before retrying. An uncertain operation might already have completed. Revocation, lost access, a changed profile or a new session can invalidate pending delegated actions. Prepare a new job after rechecking the destination. To roll back, revoke the grants and remove this adapter from the client. The original single-printer integration remains independent.
