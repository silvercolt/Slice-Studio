"""Operator-bound routing. A request may prove the configured target but never select one."""

import hashlib
import json
import os
import re
from pathlib import Path


def printer():
    key = os.getenv("STUDIO_PRINTER_ID", "")
    revision = os.getenv("STUDIO_BINDING_REVISION", "")
    if not key and not revision:
        return ""
    if not re.fullmatch("[0-9a-f]{32}", key) or not re.fullmatch("[1-9][0-9]{0,17}", revision):
        raise ValueError("Invalid printer binding")
    return key


REGISTRATION = Path("/run/registration/registration.json")


def require_enabled():
    fleet = os.getenv("STUDIO_FLEET")
    if not fleet:
        return None
    machine = printer()
    path = (
        REGISTRATION
        if fleet == "1"
        else Path(os.environ["STUDIO_FLEET_STATUS"]) / machine / "registration.json"
    )
    if not machine or path.is_symlink() or not path.is_file() or path.stat().st_size > 2048:
        raise ValueError("Invalid printer registration")
    record = json.loads(path.read_bytes())
    revision = int(os.environ["STUDIO_BINDING_REVISION"])
    if (
        not isinstance(record, dict)
        or type(record.get("schema")) is not int
        or record["schema"] != 1
        or record.get("id") != machine
        or type(record.get("revision")) is not int
        or record["revision"] != revision
        or type(record.get("version")) is not int
        or record["version"] < 1
        or record.get("enabled") is not True
    ):
        raise ValueError("Printer disabled or registration changed")
    return record["version"]


def managed_calibration():
    return os.getenv("STUDIO_MANAGED_CALIBRATION") == "1"


def expected():
    values = {
        k: os.environ[k]
        for k in ("STUDIO_PRINTER_ID", "STUDIO_BINDING_REVISION", "MOONRAKER_URL", "CAMERA_BASE")
    }
    if managed_calibration():
        values["STUDIO_MANAGED_CALIBRATION"] = "1"
    return values


def binding():
    if not printer():
        return ""
    return hashlib.sha256(json.dumps(expected(), sort_keys=True).encode()).hexdigest()


def connector_name():
    key = printer()
    return "qidi-mcp-" + key if key else "qidi-mcp"


def check_connector(raw):
    """Compare the running connector's environment and actual mounts to the broker configuration."""
    values, mounts = raw.split("\n", 1)
    env = dict(item.split("=", 1) for item in json.loads(values))
    if not expected().items() <= env.items():
        raise ValueError("Connector binding changed")
    root = os.environ["STUDIO_EXECUTION"]
    if not root.endswith("/" + printer()):
        raise ValueError("Wrong execution directory")
    required = {
        "/staging": (root + "/staging", False),
        "/app/plate74": (root + "/plate74", True),
    }
    if managed_calibration():
        required["/app/references"] = (root + "/references", False)
    else:
        required["/app/empty.jpg"] = (root + "/calibration/empty.jpg", False)
        required["/app/chain.rgb"] = (root + "/calibration/chain.rgb", False)
    observed = {
        item["Destination"]: (item["Source"], item["RW"])
        for item in json.loads(mounts)
        if item["Type"] == "bind"
    }
    if required != observed:
        raise ValueError("Unexpected connector storage")


def idle_report():
    import component_install
    import broker_transport
    from io import BytesIO

    if os.getenv("STUDIO_FLEET") != "1":
        raise ValueError("Fleet broker required")
    require_enabled()
    output = BytesIO()
    broker_transport.connect(["status"], None, output, binding())
    quiet = json.loads(output.getvalue())["busy"] is False and component_install.idle()
    return [printer(), os.environ["STUDIO_BINDING_REVISION"], quiet]


if __name__ == "__main__":
    print(json.dumps(idle_report()))
