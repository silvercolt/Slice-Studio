"""Operator-approved destinations. Selection follows the authenticated origin, never a global pointer."""

import json
import os
import requests
import tempfile
from pathlib import Path
from threading import Lock
from dashboard.inventory import label, load, member as member, origin

from flask import abort, request
import component_install
import identity
import setup_checks
import studio_config

LOCK = Lock()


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


def local(data):
    return next(row for row in data["printers"] if row["id"] == data["current"])


def save(root, body):
    data = registry(root)
    current = local(data)
    if not isinstance(body, dict) or set(body) != {
        "label",
        "id",
        "version",
        "enabled",
        "confirmed",
    }:
        abort(400, "Supply the expected registration fields.")
    if not data["managed"] or current.get("unavailable") or body["id"] != current["id"]:
        abort(409, "Open the correct printer first.")
    if type(body["version"]) is not int or body["version"] != current["version"]:
        abort(409, "Configuration changed. Reload first.")
    if type(body["enabled"]) is not bool or body.get("confirmed") is not True:
        abort(400, "Confirm the physical printer and camera.")
    name = label(body["label"])
    if setup_checks.identify().lower() != current["hostname"] or not component_install.idle():
        abort(409, "Check the printer identity and wait for idle.")
    setup_checks.v6monitor.jpeg(
        setup_checks.v6monitor.fetch(
            setup_checks.origin("camera") + "/webcam/?action=snapshot", 4194304
        )
    )
    folder = directory(current["id"])
    record = dict(
        schema=1,
        id=current["id"],
        revision=current["revision"],
        version=current["version"] + 1,
        label=name,
        enabled=body["enabled"],
    )
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        path = Path(tmp) / "registration.json"
        path.write_text(json.dumps(record))
        path.replace(folder / "registration.json")
    return registry(root)


def install(app, root):
    @app.route("/api/fleet", methods=["GET", "POST"])
    def fleet():
        try:
            if request.method != "POST":
                return registry(root)
            with LOCK:
                return save(root, request.get_json())
        except (OSError, KeyError, ValueError, TypeError, RuntimeError, requests.RequestException):
            abort(409, "Printer configuration unavailable. Check the connection and reload.")

    @app.before_request
    def require_active():
        if not os.getenv("STUDIO_FLEET") or request.method != "POST":
            return
        if request.path in {
            "/api/fleet",
            "/api/setup",
            "/api/setup/check",
            "/api/setup/calibrate",
            "/api/preferences",
            "/api/hardware",
        }:
            return
        try:
            if local(registry(root))["enabled"]:
                return
        except (OSError, KeyError, TypeError, ValueError):
            pass
        abort(409, "Verify and enable this printer in Settings.")
