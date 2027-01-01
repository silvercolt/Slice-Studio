"""Read-only view of configured destinations and registration state."""

import json
import os
from pathlib import Path

from dashboard import identity
from dashboard.inventory import label, load, origin
import studio_config


def bindings(device):
    items = load(Path(os.environ["STUDIO_FLEET"]))
    current = next((item for item in items if item["id"] == device), None)
    if (
        not current
        or current["origin"] != origin(studio_config.ORIGIN)
        or current["revision"] != int(os.environ["STUDIO_BINDING_REVISION"])
        or device != os.environ["STUDIO_PRINTER_ID"]
    ):
        raise ValueError("Unexpected binding")
    return items


def directory(device):
    return Path(os.environ["STUDIO_FLEET_STATUS"]) / device


def state(item):
    path = directory(item["id"]) / "registration.json"
    result = dict(item, enabled=False, version=0)
    if not path.exists():
        return result
    if path.is_symlink() or path.stat().st_size > 2048:
        raise ValueError("Unsafe registration")
    saved = json.loads(path.read_bytes())
    if saved["schema"] != 1 or saved["id"] != item["id"] or saved["revision"] != item["revision"]:
        return result
    if (
        type(saved["enabled"]) is not bool
        or type(saved["version"]) is not int
        or saved["version"] < 1
    ):
        raise ValueError("Invalid registration")
    return dict(
        item, label=label(saved["label"]), enabled=saved["enabled"], version=saved["version"]
    )


def registry(root):
    device = identity.printer_id(root)
    if not os.getenv("STUDIO_FLEET"):
        entry = dict(
            id=device,
            label="Local printer",
            enabled=True,
            revision=1,
            version=0,
            origin=studio_config.ORIGIN,
        )
        return dict(current=device, printers=[entry], managed=False)
    rows = []
    for item in bindings(device):
        try:
            rows.append(state(item))
        except (KeyError, TypeError, ValueError, OSError):
            rows.append(dict(item, enabled=False, version=0, unavailable=True))
    return dict(
        current=device,
        printers=rows,
        managed=True,
        core=os.getenv("STUDIO_MANAGED_CALIBRATION") == "1",
    )
