# Platform and printer support

[← Slice Studio](../README.md)

## Compatibility and limitations

| Area | Supported workflow and limits |
| --- | --- |
| Host | Linux x86-64, Docker Engine on the same machine for containers, Compose v2.24+ for the wrapper and a WebGL browser. On Windows use a Linux environment such as WSL2. Native Windows, ARM, remote Docker daemons and multiple Gunicorn workers are untested. |
| Permissions | The demo is loopback-only. Only the Compose broker receives the local Docker socket. Native operators manage their own Docker access. That grants control of the host daemon. Use a dedicated trusted host, HTTPS and a restricted LAN. Do not run unreviewed branches on a print host. |
| CAD and chat | Fusion, Codex and authorized MCP connections are configured separately. A mesh export must be accessible on the slicing host. Changing the CAD design does not update an existing slice. Export and slice the new revision. |
| Model and printer | The browser accepts STL files up to 64 MiB in millimetres. Multipart PLA requires a local 3MF template. The presets and plate checks assume a Plus4, Box, 0.4 mm nozzle, textured PEI and a fixed camera. Recalibrate after changing the camera position. |
| Monitoring | Glare, poor contrast, occlusion and stale telemetry can hide defects. Alerts can be late or wrong. The LLM gives suggestions only. Always confirm printer state and physical conditions in person. |
| History | Replay uses retained events and snapshots. It cannot recover missing frames or provide continuous video. Deleting a local job permanently removes its folder and matched staging copies. Printer files are kept by default. Optional removal requires a verified Studio upload and idle printer with an empty queue. Printer history and monitoring records remain. |

### QIDI Studio on Ubuntu 26.04

The [slicer image](../build/Dockerfile) runs on Ubuntu 26.04. QIDI Studio 2.7.2.73 for Linux still loads WebKitGTK 4.0, JavaScriptCoreGTK 4.0 and `libtiff.so.5`. The newer WebKitGTK 4.1 and TIFF 6 libraries have different binary interfaces. Changing package names or symlinking newer libraries to the older filenames can break slicing.

The build uses a separate Ubuntu 22.04 stage to supply missing libraries under `/opt/qidi-compat`. It prefers native 26.04 libraries wherever the requested shared-library name exists. **The image still depends on older Ubuntu packages.** Rebuild to pick up updates to those copied files. Updating packages inside the final image alone will not update them. Keep the compatibility stage until the vendor binary and its dependencies have been retested.

**What was verified.** GitHub Actions checks native library resolution and starts Xvfb with a test entrypoint. QIDI Studio itself is supplied privately. In a local Linux Docker test, QIDI Studio 2.7.2.73 sliced the bundled twist cup on both Ubuntu versions. The output passed the G-code checks, SHA-256 verification and 96 × 96 and 272 × 272 thumbnail checks. This exercise did not validate a physical print, multicolor tool changes or display of the thumbnails on printer firmware.

**Known log messages.** Both headless runs reported Wayland and GLFW display initialization errors and an invalid `TIMELAPSE_TAKE_FRAME` command while producing the slice. Timelapse behavior remains unverified. Inspect `jobs/<id>/slice.log`, the report and the toolpath before staging. Stop if the slice fails, the output is incomplete or a warning is unexplained.

To repeat the checks after [building with your own AppImage](DOCKER.md#prepare-a-print-host), run the following from the repository root. The first command uses only the public fixture. The second uses your running LAN service to slice the sample STL with stock PLA. Neither command stages, uploads or prints the model.

```bash
bash tests/containers.sh slicer
bash studio slice --stl dashboard/static/twist.stl
```

For the [native setup](PRINTER.md#1-add-the-slicing-engine), use `./slice --stl dashboard/static/twist.stl` instead of the second command. Review the generated job before proceeding.
