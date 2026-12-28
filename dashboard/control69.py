import studio_config as config

"""Authenticated, exact-run pause and cancel only."""
import contextlib
import fcntl
import hashlib
import json
import time
import urllib.request
from pathlib import Path

import v6monitor as v

D = Path(__file__).resolve().parent / "monitor"


@contextlib.contextmanager
def exclusive():
    with (D / "control.lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def identity(q):
    p = q["print_stats"]
    sd = q["virtual_sdcard"]
    mode = p["state"]
    if mode not in ("printing", "paused") or not p["filename"] or q["webhooks"]["state"] != "ready":
        return
    if q["pause_resume"]["is_paused"] is not (mode == "paused"):
        return
    if mode == "printing" and sd.get("is_active") is not True:
        return
    jobs = v.get("/server/history/list?limit=1&order=desc")["jobs"]
    if not jobs:
        return
    j = jobs[0]
    if (
        j.get("status") != "in_progress"
        or j.get("end_time") is not None
        or not j.get("job_id")
        or not j.get("start_time")
        or j.get("filename") != p["filename"]
    ):
        return
    return hashlib.sha256(
        json.dumps([j["job_id"], j["start_time"], p["filename"]]).encode()
    ).hexdigest()


def command(action):
    url = {"pause": "/printer/print/pause", "cancel": "/printer/print/cancel"}[action]
    req = urllib.request.Request(v.PRINTER + url, method="POST", data=b"")
    with urllib.request.build_opener(urllib.request.ProxyHandler({}), v.Direct()).open(
        req, timeout=16
    ) as r:
        return json.load(r).get("result") == "ok"


def apply(action, token, mode):
    if (
        action not in ("pause", "cancel")
        or mode not in ("printing", "paused")
        or (mode == "paused" and action == "pause")
    ):
        return False
    with exclusive():
        s = v.snapshot()
        if (
            not token
            or not s.get("online")
            or not 0 <= time.time() - s["checked"] < 35
            or s.get("controlId") != token
            or mode != s.get("mode")
        ):
            return False
        marker = D / ("request-" + action + "-" + token)
        if marker.exists() and time.time() - marker.stat().st_mtime < 60:
            return False
        start = time.monotonic()
        for _ in range(2):
            q = v.current()["status"]
            p = q["print_stats"]
            if (
                identity(q) != token
                or p["state"] != mode
                or p["filename"].split("/")[-1][:140] != s["name"]
            ):
                return False
            if q["virtual_sdcard"]["file_position"] < (s.get("position") or 0):
                return False
        if time.monotonic() - start > 10:
            return False
        marker.write_text(str(time.time()))
        if not command(action):
            raise RuntimeError("uncertain")
        for _ in range(6):
            time.sleep(0.5)
            q = v.current()["status"]
            p = q["print_stats"]
            if (
                action == "pause"
                and p["state"] == "paused"
                and q["pause_resume"]["is_paused"]
                and identity(q) == token
            ):
                return True
            if (
                action == "cancel"
                and p["state"] in ("standby", "cancelled")
                and not q["virtual_sdcard"]["is_active"]
                and not q["pause_resume"]["is_paused"]
            ):
                return True
        raise RuntimeError("uncertain")


def install(app):
    from flask import abort, jsonify, request

    @app.post("/api/print-control")
    def control():
        if (
            not request.is_secure
            or request.host != config.HOST
            or request.headers.get("Origin") != config.ORIGIN
            or request.headers.get("X-Session") is None
        ):
            abort(403)
        if not request.content_length or request.content_length > 512 or not request.is_json:
            abort(400)
        a = request.get_json()
        if (
            not isinstance(a, dict)
            or set(a) != {"action", "controlId", "mode", "confirmed"}
            or a["confirmed"] is not True
        ):
            abort(400)
        try:
            if apply(a["action"], a["controlId"], a["mode"]):
                return jsonify(
                    message="Pause confirmed."
                    if a["action"] == "pause"
                    else "Cancellation confirmed."
                )
            return jsonify(
                error="Job changed, unavailable or already requested. Refresh and inspect the printer."
            ), 409
        except Exception:
            return jsonify(
                error="Action unconfirmed. Check the printer locally before doing anything else."
            ), 503
