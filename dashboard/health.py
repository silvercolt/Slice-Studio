"""Read-only evidence for the Settings page. No machine commands."""

import broker_client
import broker_transport
import target_scope
import readiness
import threading
import logging
import json
import os
import subprocess
import time
from pathlib import Path
import studio_config as config

from flask import jsonify, request


def inspect_local(kind):
    commands = {
        "connector": [
            "container",
            "inspect",
            "--format",
            "{{.State.Running}}",
            target_scope.connector_name(),
        ],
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
        if output == "waiting":
            return "Waiting for calibration"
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
    result = {
        "mode": "LAN",
        "printer": "Online" if online else "Check telemetry",
        "connector": inspect_local("connector"),
        "slicer": "Native · unverified" if native else inspect_local("slicer"),
        "detector": detector(config.vision_state(root / "dashboard" / "v61") / "vision.json"),
        "profile": "Present" if (root / "profiles" / "machine.json").is_file() else "Missing",
    }

    if os.getenv("STUDIO_PACKAGED") == "1":
        enabled = os.getenv("STUDIO_VISION") == "1"
        ipc = Path(broker_transport.ENDPOINT).parent
        advisor = (
            (ipc / "advisor.ready").exists()
            if (ipc / "vision.ready").exists()
            else Path("/var/opt/slice-studio/engine/llama-cli").is_file()
        )
        details = readiness.observations.report(state or {}, enabled, advisor)
        result.update(
            evidence=details,
            detector=details["detector"]["status"],
            advisor=details["advisor"]["status"],
        )
        result["ready"] = readiness.ready(result)
    return result


REPORT = Path("/run/slice-health/state.json")


def publish(root, snapshot):
    path = REPORT
    report = capabilities(root, snapshot(), True)
    data = dict(
        report["evidence"],
        observed=time.monotonic(),
        ready=report["ready"],
        deployment=os.getenv("STUDIO_DEPLOYMENT", ""),
    )
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data))
    temp.replace(path)


def start(root, snapshot):
    def collect():
        while True:
            try:
                publish(root, snapshot)
            except Exception as error:
                logging.warning("Readiness unavailable (%s)", type(error).__name__)
            time.sleep(readiness.INTERVAL)

    threading.Thread(target=collect, daemon=True, name="readiness").start()


def install(app, root, snapshot):
    @app.get("/api/health")
    def health():
        return jsonify(capabilities(root(), snapshot(), request.is_secure))
