# Common problems

[← Slice Studio](../README.md)

## Troubleshooting

- **Session unavailable** — reopen the URL from the running process. Check the hostname, protocol and port.
- **Offline slots or printer history** — verify the origins are reachable from the host and check that the printer offers the expected Moonraker endpoints.
- **Slice fails** — check `jobs/<id>/slice.log`, local storage, Docker access, the image tag and the extracted profile names.
- **Restage blocked** — refresh printer history, check for a pending receipt and restore the exact saved Box profile. Reslice if the material or model changed.
- **No detection updates** — check that you launched the LAN service with `STUDIO_VISION=1`, the image is present on its Docker daemon, and the printer is actively printing. Check the latest timestamp in `dashboard/v61/vision.json`.
- **No LLM suggestion** — a normal scan may have no trigger. Run the [printer-free model check](DETECTION.md#test-the-model-without-a-printer) to separate engine problems from a lack of evidence.
- **Missing snapshot** — verify the camera and detector worker. An old attempt may have no retained image.
- **Missing Sonar badges** — check the first main-branch analysis, Actions secret and CI configuration.
