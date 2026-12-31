"""Boot only the fixed rootless project described in the read-only Core image."""

import os
from pathlib import Path
import subprocess
import tempfile

import reference_scope
import target_scope


def start(images):
    if not target_scope.managed_calibration():
        return
    device = target_scope.printer()
    if not device or os.getenv("STUDIO_FLEET") != "1":
        raise ValueError("Managed Core requires a registered destination")
    host = os.environ["STUDIO_PRINTER_HOSTNAME"]
    reference_scope.binding(host)
    root = Path(os.environ["STUDIO_EXECUTION"])
    if root != Path("/var/opt/slice-execution") / device:
        raise ValueError("Invalid Core execution root")
    if os.environ["BROKER_WORK"] != str(root / "work"):
        raise ValueError("Wrong exchange path")
    env = {
        "PATH": os.environ["PATH"],
        "DOCKER_HOST": "unix:///run/studio-engine.sock",
        "STUDIO_EXECUTION": str(root),
        "STUDIO_STAGING": str(root / "staging"),
        "STUDIO_EXECUTION_IMAGE": images["connector"],
        "STUDIO_PRINTER_HOSTNAME": host,
        **target_scope.expected(),
    }
    with tempfile.TemporaryDirectory(prefix="core-") as home:
        env["HOME"] = home
        subprocess.run(
            [
                "docker",
                "compose",
                "-f",
                "compose.execution.yaml",
                "-f",
                "compose.calibration.yaml",
                "up",
                "-d",
                "--pull",
                "never",
                "--no-build",
                "--no-recreate",
                "calibration",
                "connector",
            ],
            env=env,
            cwd="/opt/slice-studio",
            timeout=90,
            check=True,
        )
