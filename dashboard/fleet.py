"""Operator-approved destinations. Selection follows the authenticated origin, never a global pointer."""

import logging
import json
import os
import requests
import tempfile
from pathlib import Path
from threading import Lock
from dashboard.inventory import label
from dashboard.fleet_registry import directory, registry

from flask import abort, request
import component_install
import setup_checks

LOCK = Lock()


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
            return abort(409, "Printer configuration unavailable. Check the connection and reload.")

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
            logging.debug("Printer registration unavailable. Blocking mutation.")
        abort(409, "Verify and enable this printer in Settings.")
