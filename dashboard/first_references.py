"""Authenticated first calibration using fresh live frame receipts and an isolated receiver."""

import base64
import hashlib
import json
import os
from pathlib import Path
import socket
import time

from flask import abort, current_app, jsonify, request
from itsdangerous import BadData, URLSafeTimedSerializer

import reference_scope

PAIR = Path("/app/pair")
LIMIT = 12_000_000


def enabled():
    return request.is_secure and os.getenv("STUDIO_MANAGED_CALIBRATION") == "1"


def receipt(target, frame):
    return [target, hashlib.sha256(frame).hexdigest()]


def signer():
    return URLSafeTimedSerializer(current_app.secret_key, salt="studio/initial-calibration")


def capture(hostname, frame):
    result = {"frame": base64.b64encode(frame).decode("ascii")}
    if enabled():
        result["proof"] = signer().dumps(receipt(reference_scope.binding(hostname), frame))
    return jsonify(result)


def review(target, data):
    if (
        not isinstance(data, dict)
        or set(data) != {"confirmed", "expected", "empty", "alternate"}
        or data["confirmed"] is not True
    ):
        raise ValueError("Explicit confirmation required")
    if reference_scope.binding(data["expected"]) != target:
        raise ValueError("Different device")
    pair = {"confirmed": True}
    for key in ("empty", "alternate"):
        item = data[key]
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("proof"), str)
            or len(item["proof"]) > 512
        ):
            raise ValueError("Missing proof")
        raw = base64.b64decode(item["frame"], validate=True)
        if signer().loads(item["proof"], max_age=300) != receipt(target, raw):
            raise ValueError("Unverified capture")
        pair[key] = item["frame"]
    if pair["empty"] == pair["alternate"]:
        raise ValueError("Duplicate frame")
    return pair


def exchange(target, pair):
    import fcntl

    path = PAIR / "review.sock"
    with (PAIR / "calibration.lock").open("a") as lock, socket.socket(socket.AF_UNIX) as channel:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path.unlink(missing_ok=True)
        channel.bind(str(path))
        try:
            path.chmod(0o660)
            channel.settimeout(3)
            channel.listen(1)
            peer, _ = channel.accept()
            with peer:
                peer.settimeout(10)
                packet = dict(binding=target, pair=pair, issued=time.monotonic())
                peer.sendall(json.dumps(packet).encode())
                peer.shutdown(socket.SHUT_WR)
                with peer.makefile("rb") as reply:
                    return reply.read(10) == b"installed"
        finally:
            path.unlink(missing_ok=True)


def submit(identify):
    if not enabled():
        abort(403)
    if not request.content_length or request.content_length > LIMIT:
        abort(400, "Expected a verified camera pair.")
    try:
        target = reference_scope.binding(identify())
        pair = review(target, request.get_json())
        accepted = exchange(target, pair)
    except (ValueError, TypeError, KeyError, BadData, RecursionError):
        abort(409, "Check the printer and camera. Recapture both views within five minutes.")
    except OSError:
        abort(503, "First calibration unavailable. Check connector readiness before retrying.")
    if not accepted:
        abort(409, "Verify the printer is idle and check the empty bed and chain positions.")
    return jsonify(installed=True)
