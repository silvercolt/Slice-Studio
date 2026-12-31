"""Read-only evidence for the Settings page. No machine commands."""

import broker_client
import json
import os
import subprocess
import time
from pathlib import Path
import studio_config as config

from flask import jsonify, request


def inspect_local(kind):
    commands = {
        "connector": ["container", "inspect", "--format", "{{.State.Running}}", "qidi-mcp"],
        "slicer": ["image", "inspect", "--format", "{{.Id}}", "slice-studio-qidi:2.7.2.73"],
    }
    try:
        result = subprocess.run(
            broker_client.command(kind, ["docker", *commands[kind]]),
            timeout=2,
            capture_output=True,
            check=True,
            text=True,
        )
    except (OSError, subprocess.SubprocessError):
        return "Unknown"
    output = result.stdout.strip()
    if kind == "connector":
        return "Running" if output == "true" else "Stopped"
    return "Installed" if output.startswith("sha256:") else "Unknown"


def fresh(timestamp):
    return type(timestamp) in (float, int) and 0 <= time.time() - timestamp <= 45


def detector(path):
    if os.getenv("STUDIO_VISION") != "1":
        return "Disabled"
    try:
        data = json.loads(path.read_text(encoding="utf8"))
    except (ValueError, OSError):
        return "Unknown"
    if not isinstance(data, dict) or not fresh(data.get("at")):
        return "Stale"
    return "Check worker" if data.get("misses") else "Reporting"


def capabilities(root: Path, state, lan):
    if not lan:
        return {"mode": "Demo"}
    online = isinstance(state, dict) and state.get("online") is True and fresh(state.get("checked"))
    native = os.getenv("STUDIO_SLICER") == "native"
    return {
        "mode": "LAN",
        "printer": "Online" if online else "Check telemetry",
        "connector": inspect_local("connector"),
        "slicer": "Native · unverified" if native else inspect_local("slicer"),
        "detector": detector(config.vision_state(root / "dashboard" / "v61") / "vision.json"),
        "profile": "Present" if (root / "profiles" / "machine.json").is_file() else "Missing",
    }


def install(app, root, snapshot):
    @app.get("/api/health")
    def health():
        return jsonify(capabilities(root(), snapshot(), request.is_secure))
