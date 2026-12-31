"""Cold promotion safety for a trusted host with one Compose project per printer."""

import json
import os
from pathlib import Path
import re
import subprocess
import time

from tools import recovery


def members(inventory):
    rows = recovery.bounded_record(inventory, 65536)["printers"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("Missing fleet inventory")
    for row in rows:
        if (
            not re.fullmatch("[a-f0-9]{32}", row["id"])
            or type(row["revision"]) is not int
            or row["revision"] < 1
        ):
            raise ValueError("Invalid printer binding")
    for field in ("id", "hostname", "origin"):
        if len({row[field].lower() for row in rows}) != len(rows):
            raise ValueError("Duplicate fleet binding")
    return {row["id"]: row["revision"] for row in rows}


def check_summary(folder, device, revision):
    data = recovery.bounded_record(folder / device / "overview.json")
    if (
        data["printer"] != device
        or type(data["revision"]) is not int
        or data["revision"] != revision
    ):
        raise ValueError("Wrong printer summary")
    if data["mode"] not in {"idle", "standby", "complete", "completed", "cancelled"} or data["job"]:
        raise RuntimeError("Busy or unknown fleet member")
    if not re.fullmatch("[0-9a-f]{32}", data["generation"]):
        raise ValueError("Unknown fleet generation")
    for clock, key in ((time.time, "checked"), (time.monotonic, "observed")):
        if type(data[key]) not in (float, int) or not 0 <= clock() - data[key] < 45:
            raise RuntimeError("Fleet status unavailable or stale")


def peer_idle(device, revision):
    # Run a fixed read-only check in the peer's own broker. No URLs come from
    # dashboard records. Refuse a missing broker, a stale binding or failed telemetry.
    base = Path(__file__).resolve().parents[1]
    output = subprocess.check_output(
        [
            "docker",
            "compose",
            "-f",
            "compose.yaml",
            "--profile",
            "printer",
            "exec",
            "-T",
            "broker",
            "python",
            "-m",
            "target_scope",
        ],
        env=dict(
            os.environ,
            COMPOSE_PROJECT_NAME="slice-studio-" + device,
            STUDIO_ROOT=str(base),
            STUDIO_UID=str(os.getuid()),
            STUDIO_GID=str(os.getgid()),
        ),
        cwd=base,
        timeout=12,
    )
    actual, active_revision, idle = json.loads(output)
    if actual != device or active_revision != str(revision) or idle is not True:
        raise RuntimeError("Peer idle check failed")


def verify(*, include_current=False):
    paths = recovery.fleet_paths()
    if not paths:
        return
    inventory, statuses = paths
    devices = members(inventory)
    current = os.environ["STUDIO_PRINTER_ID"]
    if devices.get(current) != int(os.environ["STUDIO_BINDING_REVISION"]):
        raise ValueError("Wrong current binding")
    for key, revision in devices.items():
        if not recovery.registration(statuses, key, revision)["enabled"]:
            raise RuntimeError("Fleet member disabled or unknown")
        if key != current:
            peer_idle(key, revision)
        if key != current or include_current:
            check_summary(statuses, key, revision)
