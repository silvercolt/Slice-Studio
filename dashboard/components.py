"""A small authenticated dashboard adapter for the local broker."""

import json
import os
import subprocess
import threading
import time
from pathlib import Path
import studio_config as config

from flask import abort, jsonify, request

import broker_client
import broker_transport
from route_guards import require_lan_session


def call(action):
    try:
        reply = subprocess.run(
            broker_client.command(action, []), capture_output=True, timeout=6, check=True
        )
        return json.loads(reply.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return abort(503, "Manager unavailable. Check the broker and signed catalog.")


def install(app):
    @app.route("/api/components", methods=["GET", "POST"])
    def components():
        if not broker_client.managed() or not request.is_secure:
            if request.method == "POST":
                abort(403)
            return jsonify(vision="unmanaged")
        if request.method == "GET":
            return jsonify(call("components"))
        require_lan_session()
        data = request.get_json()
        if (
            not isinstance(data, dict)
            or set(data) != {"component", "confirm"}
            or data["confirm"] is not True
        ):
            abort(400, "Confirm the selected component.")
        if data["component"] == "advisor":
            return jsonify(call("install-advisor")), 202
        if data["component"] != "vision":
            abort(400, "Unknown component.")
        if not (config.vision_state(Path(__file__).parent / "v61") / "manual-only").is_file():
            abort(409, "Select alerts only before enabling managed detection.")
        return jsonify(call("install-vision")), 202


def watch(start):
    def activate():
        marker = Path(broker_transport.ENDPOINT).with_name("vision.ready")
        while not marker.is_file():
            time.sleep(5)
        os.environ["STUDIO_VISION"] = "1"
        start()

    threading.Thread(target=activate, name="managed-vision", daemon=True).start()
