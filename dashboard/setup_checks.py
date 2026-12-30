"""Operator-initiated read-only checks against installation-owned origins."""

import base64
import json
import os
import re
from urllib.parse import urlsplit

from flask import abort, jsonify, request
from werkzeug.exceptions import Conflict

import studio_config
import v6monitor


def origin(source):
    if request.is_secure:
        value = studio_config.PRINTER if source == "printer" else studio_config.CAMERA
    else:
        key = "STUDIO_SETUP_PRINTER" if source == "printer" else "STUDIO_SETUP_CAMERA"
        value = os.getenv(key, "")
    parsed = urlsplit(value)
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.username is not None
        or parsed.port == 0
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or "\\" in value
        or any(c.isspace() for c in value)
    ):
        abort(409, "Set a trusted origin in the host configuration and restart the dashboard.")
    return value.rstrip("/")


def identify():
    result = json.loads(v6monitor.fetch(origin("printer") + "/printer/info", 65536))
    info = result.get("result") if isinstance(result, dict) else None
    if not isinstance(info, dict) or info.get("state") != "ready":
        raise Conflict("Printer is not ready. Check the machine and Moonraker.")
    name = info.get("hostname")
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", name):
        abort(409, "The printer did not report a usable hostname.")
    return name


def install(app):
    @app.post("/api/setup/check")
    def check_setup():
        data = request.get_json()
        if not isinstance(data, dict) or set(data) != {"action", "expected"}:
            abort(400, "Supply a check and the expected printer hostname.")
        action, expected = data["action"], data["expected"]
        if (
            action not in ("printer", "camera")
            or not isinstance(expected, str)
            or not expected.strip()
        ):
            abort(400, "Enter the printer hostname first.")
        try:
            name = identify()
            if name.casefold() != expected.strip().casefold():
                abort(409, "Wrong printer. Inspect the configured device and hostname.")
            if action == "printer":
                return jsonify(verified=True)
            frame = v6monitor.jpeg(
                v6monitor.fetch(origin("camera") + "/webcam/?action=snapshot", 4194304)
            )
            return jsonify(frame=base64.b64encode(frame).decode("ascii"))
        except (OSError, ValueError):
            abort(503, "Check timed out or returned invalid data. Verify the configured services.")
