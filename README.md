# Slice Studio

**Design a part in a Codex chat, preview it in Fusion, slice it with QIDI Studio and supervise the print from the same conversation.** Slice Studio brings the model, toolpaths, material choices, camera snapshots and print history together in one dashboard. You can also use the dashboard without chat.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/workflow-static.png">
  <img width="1200" src="docs/workflow.svg" alt="A chat request becomes a Fusion model. Slice Studio coordinates QIDI Studio slicing and stages the reviewed job. The operator approves the print, monitors it and replays events.">
</picture>

[Follow a sample conversation](docs/WORKFLOW.md) · [See what each component does](docs/WORKFLOW.md#how-the-components-work-together) · [Download a release](https://github.com/silvercolt/Slice-Studio/releases/latest)

## Quick start

**Release availability.** Check [published releases](https://github.com/silvercolt/Slice-Studio/releases) before using the versioned examples below. If the candidate is unpublished, use the latest published tag and its instructions, or build this checkout locally with `bash studio demo`.

**Recommended installation — Docker Compose with prebuilt Docker Hub images.** On Linux x86-64 with Docker Engine and Compose v2.24+, start the dashboard without cloning the repository or building an image.

```bash
mkdir -p slice-studio-preview
cd slice-studio-preview
curl -fL https://github.com/silvercolt/Slice-Studio/releases/latest/download/compose.prebuilt.yaml -o docker-compose.yml
docker compose pull
docker compose up
```

Open the full private URL printed in the terminal on the same machine. Rotate the sample twist cup in **Workspace** and inspect the example filaments. Press Ctrl+C to stop.

This downloads the latest published preview. The matching image for this source version is `silvercolt/slice-studio:1.6.0` once published. The preview runs on loopback and keeps sample data inside the container. For persistent storage or printer access, follow the [print host guide](docs/DOCKER.md).

[Copy the example docker-compose.yml](docs/INSTALL.md#1-docker-compose-with-prebuilt-images) · [Build and run from source](docs/INSTALL.md#2-docker-build-and-run-from-source) · [Run without containers](docs/INSTALL.md#3-non-containerized-python-setup)

For optional chat access, [pair a local MCP client](docs/CHAT.md). Read-only access is the default. Preparation requires a separate grant and all physical actions stay under human control.

## Set up a printer

After the [Core launch and prerequisite checks](docs/CORE.md) on a [prepared installation](docs/FLEET.md), follow the [three-screen Setup Wizard](docs/WIZARD.md). Confirm the printer, check materials and camera, then verify readiness. Add monitoring when needed. Use **Settings** to change those choices later. The header switches between approved printers and Monitor shows their active jobs. Initial host provisioning and new trusted endpoints still require an administrator.

## Before printing

Review [component management and local image approval](docs/COMPONENTS.md) before starting a private Compose deployment.

Open **gear → Settings** for [preferences, service health and upgrade instructions](docs/SETTINGS.md).

Use the [resumable setup and visual calibration guide](docs/SETUP.md#calibrate-the-empty-bed) for printer checks and first-time references. Open **gear → Setup Wizard** in the dashboard or follow the [guided Docker setup](docs/SETUP.md) to configure the printer connector and optional Detect Agent. The v1.0.0 image uses the written guide only.

The verified physical baseline is **QIDI Plus4 with QIDI Box**, a 0.4 mm nozzle, 1.75 mm filament and a textured PEI plate. See [hardware compatibility](docs/HARDWARE.md) before selecting alternatives. Supply QIDI Studio separately for slicing. Codex, Fusion and printer connections require their own setup.

**Inspect the machine and approve each print locally.** Staging or uploading a job never starts it. Stay present during printing, even with camera alerts enabled.

| I want to… | Guide |
| --- | --- |
| Connect Codex, Fusion and the printer | [Chat and MCP connections](docs/WORKFLOW.md#connect-the-conversation) |
| Set up a print host | [Docker deployment](docs/DOCKER.md) · [Calibration and approvals](docs/PRINTER.md) |
| Check settings and limitations | [Dependencies and configuration](docs/CONFIGURATION.md) · [Compatibility](docs/COMPATIBILITY.md) |
| Review a slice or replay a print | [Jobs and replay](docs/WORKFLOW.md#jobs-and-replay) |
| Monitor a print | [Detect Agent](docs/DETECTION.md#detect-agent) · [Optional local LLM](docs/DETECTION.md#local-llm-setup) |
| Diagnose a problem | [Troubleshooting](docs/TROUBLESHOOTING.md) · [Security reporting](SECURITY.md) |

## Architecture and development

See the [architecture, decisions and sequenced backlog](docs/architecture/README.md) and [engineering conventions](AGENTS.md).

## Project health

[![Unit tests](https://github.com/silvercolt/Slice-Studio/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/silvercolt/Slice-Studio/actions/workflows/tests.yml)
[![Docker compatibility](https://github.com/silvercolt/Slice-Studio/actions/workflows/containers.yml/badge.svg?branch=main)](https://github.com/silvercolt/Slice-Studio/actions/workflows/containers.yml)
[![Quality gate](https://sonarcloud.io/api/project_badges/measure?project=silvercolt_Slice-Studio&metric=alert_status)](https://sonarcloud.io/dashboard?id=silvercolt_Slice-Studio)
[![Coverage](https://sonarcloud.io/api/project_badges/measure?project=silvercolt_Slice-Studio&metric=coverage)](https://sonarcloud.io/dashboard?id=silvercolt_Slice-Studio)
[![Code smells](https://sonarcloud.io/api/project_badges/measure?project=silvercolt_Slice-Studio&metric=code_smells)](https://sonarcloud.io/dashboard?id=silvercolt_Slice-Studio)
[![Security rating](https://sonarcloud.io/api/project_badges/measure?project=silvercolt_Slice-Studio&metric=security_rating)](https://sonarcloud.io/dashboard?id=silvercolt_Slice-Studio)

The quality gate checks new code and verifies overall results on main. [Critical and blocker findings](https://github.com/silvercolt/Slice-Studio/issues?q=is%3Aissue+is%3Aopen+label%3Asonarqube) are tracked automatically.

[Tests and scans](docs/DEVELOPMENT.md) · [Release workflow](docs/RELEASE.md) · [AI attribution and license](docs/DEVELOPMENT.md#ai-attribution-and-license)

![AI generated with Astra and OpenAI Codex](docs/ai.svg)
