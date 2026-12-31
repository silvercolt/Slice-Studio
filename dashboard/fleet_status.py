"""Per-printer fleet summaries, for display only. No requests to peers or connectors."""

import hashlib
import json
import logging
import os
from pathlib import Path
import re
import stat
import tempfile
from functools import lru_cache
import time

from flask import jsonify, request
import readiness


ROOT = Path(__file__).resolve().parents[1]
LIMIT = 2048
TTL = 3 * readiness.INTERVAL
ACTIVE = ("printing", "paused")
MODES = (
    *ACTIVE,
    "standby",
    "idle",
    "completed",
    "complete",
    "cancelled",
    "failed",
    "error",
    "shutdown",
    "unknown",
    "offline",
)
DETECTOR = ("Disabled", "Idle", "Reporting", "Waiting", "Check worker", "Unknown", "Stale")
UNAVAILABLE = (OSError, ValueError, KeyError, TypeError, RecursionError, OverflowError)


def registry():
    from fleet import registry as load

    return load(ROOT)


def location(base, printer):
    identity = printer["id"]
    if not re.fullmatch("[a-f0-9]{32}", identity):
        raise ValueError("Invalid printer")
    path = Path(base) / identity
    if path.is_symlink():
        raise ValueError("Invalid scope")
    return path


def observation(printer, state):
    mode = state.get("mode") if state.get("online") else "offline"
    job = state.get("controlId")
    valid = mode in ACTIVE and re.fullmatch("[a-f0-9]{64}", job or "")
    evidence = readiness.observations.report(state, os.getenv("STUDIO_VISION") == "1")
    return dict(
        schema=1,
        printer=printer["id"],
        revision=printer["revision"],
        generation=evidence["generation"],
        checked=state["checked"],
        observed=time.monotonic(),
        mode=mode if mode in MODES else "unknown",
        detector=evidence["detector"]["status"] if mode != "offline" else "Unknown",
        alerts=len(state.get("alerts", {})),
        job=hashlib.sha256((printer["id"] + job).encode()).hexdigest()[:12] if valid else "",
        name=state.get("name", "")[:140] if valid else "",
        progress=state.get("progress") if valid else None,
    )


@lru_cache(maxsize=1)
def binding():
    data = registry()
    for printer in data["printers"]:
        if printer["id"] == data["current"] and printer["enabled"]:
            return printer["id"], printer["revision"]
    return None


def current_printer():
    expected = binding()
    data = registry()
    for printer in data["printers"]:
        if (
            (printer["id"], printer["revision"]) == expected
            and printer["id"] == data["current"]
            and printer["enabled"]
        ):
            return printer
    raise ValueError("Binding changed")


def initialize():
    if not os.getenv("STUDIO_FLEET_STATUS"):
        return
    try:
        path = location(os.environ["STUDIO_FLEET_STATUS"], current_printer())
        (path / "overview.json").unlink(missing_ok=True)
    except UNAVAILABLE:
        logging.warning("Fleet binding unavailable")


def publish(state):
    base = os.getenv("STUDIO_FLEET_STATUS")
    if not base:
        return
    try:
        printer = current_printer()
        directory = location(base, printer)
        payload = json.dumps(
            observation(printer, state), ensure_ascii=False, allow_nan=False
        ).encode()
        with tempfile.TemporaryDirectory(dir=directory) as temp:
            staging = Path(temp) / "summary"
            staging.write_bytes(payload)
            staging.replace(directory / "overview.json")
    except UNAVAILABLE:
        logging.warning("Fleet summary unavailable")


def query(path):
    # Treat every peer file as untrusted, including a FIFO, symlink or huge payload.
    if path.is_symlink():
        raise ValueError("Invalid summary")
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > LIMIT:
            raise ValueError("Invalid summary")
        return json.loads(stream.read(LIMIT + 1))


def validate(data, printer):
    if (
        not isinstance(data, dict)
        or type(data["schema"]) is not int
        or data["schema"] != 1
        or data["printer"] != printer["id"]
    ):
        raise ValueError("Mismatched identity")
    if (
        type(data["revision"]) is not int
        or data["revision"] != printer["revision"]
        or not re.fullmatch("[a-f0-9]{32}", data["generation"])
    ):
        raise ValueError("Mismatched binding")
    if data["mode"] not in MODES or data["detector"] not in DETECTOR:
        raise ValueError("Invalid status")
    if type(data["alerts"]) is not int or not 0 <= data["alerts"] <= 999:
        raise ValueError("Invalid alerts")
    checked, observed = data["checked"], data["observed"]
    if type(checked) not in (int, float) or type(observed) not in (int, float):
        raise ValueError("Invalid time")
    return max(age(time.time() - checked), age(time.monotonic() - observed))


def age(seconds):
    if not 0 <= seconds < TTL:
        raise ValueError("Stale telemetry")
    return int(seconds)


def active_job(data):
    if data["mode"] not in ACTIVE or not data["job"]:
        return {}
    if not re.fullmatch("[a-f0-9]{12}", data["job"]):
        raise ValueError("Invalid job")
    name = data["name"]
    if not isinstance(name, str) or not name.isprintable() or len(name) > 140:
        raise ValueError("Invalid job name")
    progress = data["progress"]
    if progress is not None and (type(progress) not in (int, float) or not 0 <= progress <= 100):
        raise ValueError("Invalid progress")
    return dict(job=data["job"], name=name, progress=progress)


def card(base, printer):
    summary = dict(id=printer["id"], label=printer["label"])
    if not printer["enabled"]:
        return dict(summary, mode="disabled")
    try:
        data = query(location(base, printer) / "overview.json")
        seconds = validate(data, printer)
        return dict(
            summary,
            mode=data["mode"],
            age=seconds,
            detector=data["detector"],
            alerts=data["alerts"],
            **active_job(data),
        )
    except UNAVAILABLE:
        return dict(summary, mode="unavailable")


def overview():
    base = os.getenv("STUDIO_FLEET_STATUS")
    if not base or not request.is_secure:
        return jsonify(printers=[])
    try:
        data = registry()
        return jsonify(current=data["current"], printers=[card(base, p) for p in data["printers"]])
    except UNAVAILABLE:
        return jsonify(error="Fleet status unavailable"), 503


def alert_title(title):
    if not os.getenv("STUDIO_FLEET_STATUS"):
        return title
    try:
        printer = current_printer()
        return f"{printer['label']} · {printer['id'][:8]} · {title}"
    except UNAVAILABLE:
        return "Unverified printer · " + title
