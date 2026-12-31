import hashlib
import re

import eta68
import fleet_status

import studio_config as config
import tracking67 as tracking
import target_scope

"""Read-only monitoring for the QIDI Plus4. No printer commands."""
import fcntl
import json
import logging
import math
import os
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

from flask import Response, jsonify

DIR = Path(__file__).resolve().parent / "monitor"
PATH = DIR / "snapshot.json"
PRINTER = config.PRINTER
CAMERA = config.CAMERA + "/webcam/?action=snapshot"
SENSORS = ["filament_switch_sensor fila", "filament_motion_sensor box_motion_sensor"]
OBJECTS = [
    "toolhead",
    "webhooks",
    "print_stats",
    "virtual_sdcard",
    "pause_resume",
    "extruder",
    "heater_bed",
    "heater_generic chamber",
    *SENSORS,
]


class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(url, limit=1000000):
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), Direct())
    with client.open(url, timeout=5) as r:
        b = r.read(limit + 1)
        if len(b) > limit:
            raise ValueError("Response too large")
        return b


def jpeg(frame):
    # The Plus4 sometimes pads its snapshot after the JPEG end marker.
    end = frame.rfind(b"\xff\xd9")
    if not frame.startswith(b"\xff\xd8") or end < 2 or len(frame) - end - 2 > 3:
        raise ValueError("Invalid camera frame")
    return frame[: end + 2]


def get(path):
    return json.loads(fetch(PRINTER + path))["result"]


def number(v):
    return v if type(v) in (int, float) and math.isfinite(v) else None


def current():
    return get("/printer/objects/query?" + "&".join(urllib.parse.quote(k) for k in OBJECTS))


def recent():
    rows = get("/server/history/list?limit=10&order=desc")["jobs"]
    from v65.runs import summary

    return [summary(x) for x in rows if x.get("end_time")]


def snapshot():
    try:
        return json.loads(PATH.read_text())
    except (OSError, ValueError):
        return {}


def event(state, now, level, msg):
    state["events"] = ([dict(at=now, level=level, text=msg)] + state.get("events", []))[:80]


def history(state, rows, now):
    if state.get("historyAt"):
        seen = {j["id"] for j in state.get("history", [])}
        for row in reversed(rows):
            if row["id"] not in seen and row["status"] not in (
                "completed",
                "cancelled",
                "in_progress",
            ):
                event(state, now, "error", "History: " + row["name"] + " · " + row["status"])
    state.update(historyAt=now, history=rows)


# Plus4 runs PRINT_START synchronously. print_duration and filament_used
# include setup tasks, so neither is evidence that a part is being printed.
from functools import lru_cache

_HEADER_LIMIT = 1024 * 1024
_STAGED = Path("/var/opt/qidi-mcp/staging")


def header_boundary(raw):
    # Use byte offsets, including UTF-8, CRLF and the large object polygon.
    offset = 0
    found = None
    for line in raw.splitlines(keepends=True):
        offset += len(line)
        part = line.lstrip(b"\xef\xbb\xbf \t").strip().upper()
        cmd = part.partition(b";")[0].strip()
        if re.match(rb"^(?:PRINT_START|START_PRINT)(?:\s|$)", cmd):
            if found is not None:
                return None
            found = offset
        elif found is not None and (
            re.match(rb"^SET_PRINT_STATS_INFO\b.*\bCURRENT_LAYER\s*=\s*1\b", cmd)
            or re.match(rb"^;\s*(?:Z_HEIGHT:|LAYER_CHANGE\b|LAYER:0\b)", part)
        ):
            return offset
    return found


@lru_cache(maxsize=16)
def staged_boundary(path, identity):
    with path.open("rb") as f:
        return header_boundary(f.read(_HEADER_LIMIT))


def boundary(name, size):
    if (
        not name
        or not name.endswith(".gcode")
        or "/" in name
        or "\\" in name
        or name.startswith(".")
    ):
        return None
    path = _STAGED / re.sub(r"^(?:[A-Za-z0-9][A-Za-z0-9-]{0,55}__)?mcp-[0-9a-f]{32}-", "", name)
    try:
        a = path.stat()
        if path.is_file() and not path.is_symlink() and size == a.st_size:
            return staged_boundary(path, (a.st_ino, a.st_mtime_ns, a.st_size))
    except OSError:
        logging.debug("Local job metadata unavailable")
    return None


def phase(prev, obj):
    p = obj.get("print_stats") or {}
    sd = obj.get("virtual_sdcard") or {}
    name = str(p.get("filename") or "").split("/")[-1][:140]
    info = p.get("info") or {}
    layer = number(info.get("current_layer"))
    pos = number(sd.get("file_position"))
    total = number(p.get("total_duration"))
    size = number(sd.get("file_size"))
    progress = number(sd.get("progress"))
    same = (
        prev.get("mode") in ("printing", "paused")
        and prev.get("name") == name
        and not (total is not None and total + 1 < (prev.get("jobSeconds") or 0))
        and not (size and prev.get("jobSize") and size != prev.get("jobSize"))
        and not (pos is not None and pos < (prev.get("position") or 0))
    )
    if (layer or 0) >= 1 or (same and (prev.get("inLayers") or (prev.get("layer") or 0) >= 1)):
        return "layers"
    end = boundary(name, size)
    if end and pos is not None:
        return "startup" if pos < end else "layers"
    # No retained file. Klipper still supplies layer 0 / null for QIDI setup.
    # Fall back to normal monitoring when layerless G-code is advancing.
    if progress is None and size and pos is not None:
        progress = pos / size
    if progress is not None and progress >= 0.03:
        return "layers"
    if (
        same
        and prev.get("startupAdvance")
        and pos is not None
        and pos > (prev.get("position") or 0)
        and (p.get("print_duration") or 0) >= 60
    ):
        return "layers"
    if (
        layer is not None
        or "current_layer" in info
        or (progress is not None and progress < 0.03 and pos is not None)
        or ((p.get("print_duration") or 0) < 60 and total is not None)
    ):
        return "startup"
    return "unknown"


def setup_motion(prev, obj, pos):
    head = (obj.get("toolhead", {}).get("position") or [])[:3]
    temps = [number(obj.get(k, {}).get("temperature")) for k in ("heater_bed", "extruder")]
    now = [number(x) for x in head] + temps
    old = prev.get("startupProgress")
    meaningful = (
        not old
        or len(now) != len(old)
        or pos != prev.get("position")
        or any(
            abs(a - b) >= (0.1 if i < len(head) else 4)
            for i, (a, b) in enumerate(zip(now, old, strict=False))
            if a is not None and b is not None
        )
    )
    return (now if meaningful else old), meaningful


@lru_cache(maxsize=8)
def changes90(path, identity, digest):
    import mmap

    # Match only complete QIDI sequences, in byte offsets as used by virtual_sdcard.
    rows = []
    with path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as buf:
        if hashlib.sha256(buf).hexdigest() != digest:
            return ()
        for mark in re.finditer(
            rb"(?m)^TOOL_CHANGE_START F=(\d+) T=(\d+)\s*\nDISABLE_ALL_SENSOR[ \t]*\r?$", buf
        ):
            limit = min(len(buf), mark.end() + 65536)
            end = buf.find(b"\nTOOL_CHANGE_END", mark.end(), limit)
            if end < 0 or buf.find(b"\nTOOL_CHANGE_START", mark.end(), end) >= 0:
                continue
            enable = buf.find(b"\nENABLE_ALL_SENSOR", end, min(limit, end + 1024))
            if enable < 0 or buf.find(b"\nTOOL_CHANGE_START", end, enable) >= 0:
                continue
            rows.append(
                (mark.start(), enable + len(b"\nENABLE_ALL_SENSOR"), int(mark[1]), int(mark[2]))
            )
    return tuple(rows)


def identity(q):
    p = q["print_stats"]
    sd = q["virtual_sdcard"]
    mode = p["state"]
    if mode not in ("printing", "paused") or not p["filename"] or q["webhooks"]["state"] != "ready":
        return None
    if q["pause_resume"]["is_paused"] is not (mode == "paused"):
        return None
    if mode == "printing" and sd.get("is_active") is not True:
        return None
    return current_job_id(p["filename"])


def current_job_id(filename):
    """Match the latest in-progress history record after the caller validates state."""
    jobs = get("/server/history/list?limit=1&order=desc")["jobs"]
    return history_job_id(jobs, filename)


def history_job_id(jobs, filename):
    if not jobs:
        return None
    j = jobs[0]
    if (
        j.get("status") != "in_progress"
        or j.get("end_time") is not None
        or not j.get("job_id")
        or not j.get("start_time")
        or j.get("filename") != filename
    ):
        return None
    fields = [j["job_id"], j["start_time"], filename]
    if target_scope.printer():
        fields.append(target_scope.binding())
    return hashlib.sha256(json.dumps(fields).encode()).hexdigest()


def switch90(name, size, pos, meta):
    if not meta or not meta.get("tools89") or pos is None:
        return None
    path = _STAGED / name
    try:
        if path.is_symlink() or not path.is_file():
            return None
        a = path.stat()
        if a.st_size != size:
            return None
        for start, end, old, new in changes90(
            path, (a.st_ino, a.st_mtime_ns, a.st_size), meta["sha256"]
        ):
            if start > pos:
                break
            if pos <= end:
                slots = meta["tools89"]
                return dict(start=start, source=slots[old]["slot"], target=slots[new]["slot"])
    except (OSError, ValueError, IndexError, KeyError, TypeError, OverflowError):
        return None
    return None


def reported_mode(obj, wh, p, mode, prev, warn):
    if wh.get("state") != "ready":
        warn(
            "firmware",
            "Klipper "
            + str(wh.get("state", "unknown"))
            + ": "
            + str(wh.get("state_message") or "Check printer")[:200],
            "error",
        )
    if mode in ("error", "shutdown", "failed"):
        warn("job", "Print error: " + str(p.get("message") or "Inspect the printer")[:200], "error")
    elif mode not in ("standby", "printing", "paused", "complete", "completed", "cancelled"):
        warn("unknown", "Print state unavailable. Check the printer.")
    if mode == "printing" and obj.get("pause_resume", {}).get("is_paused") is True:
        mode = "paused"
    if mode == "paused":
        warn(
            "pause",
            "Print paused. "
            + (
                (prev.get("pauseInfo") or {}).get("reason")
                or "No cause reported yet. Check the printer screen and inspect the part."
            ),
        )
    return mode


def same_print(prev, mode, name, elapsed, p, sd):
    same = (
        prev.get("mode") == mode
        and prev.get("name") == name
        and not (elapsed is not None and elapsed < (prev.get("elapsed") or 0) - 1)
    )
    if (
        same
        and mode == "printing"
        and (
            (
                number(p.get("total_duration")) is not None
                and p["total_duration"] + 1 < (prev.get("jobSeconds") or 0)
            )
            or (
                number(sd.get("file_position")) is not None
                and sd["file_position"] < (prev.get("position") or 0)
            )
        )
    ):
        same = False
    return same


def temperatures(obj, active, continuous, prev, timers, since, warn):
    temps = []
    for key, label in [
        ("extruder", "Nozzle"),
        ("heater_bed", "Bed"),
        ("heater_generic chamber", "Chamber"),
    ]:
        x = obj.get(key, {})
        temp = number(x.get("temperature"))
        target = number(x.get("target"))
        temps.append(dict(label=label, value=temp, target=target))
        if active and key != "heater_generic chamber":
            if temp is None or target is None:
                warn(key, label + " telemetry missing.")
            elif target > 0:
                stable = continuous and prev.get("timers", {}).get(key + "-stable") == target
                if abs(temp - target) <= 4 or stable:
                    timers[key + "-stable"] = target
                if stable and abs(temp - target) >= 15 and since(key + "-drift") >= 90:
                    warn(
                        key,
                        label
                        + " is at least 15 °C off its settled target for 90 seconds. Inspect the printer.",
                        "error",
                    )
    return temps


def filament_sensors(obj, mode, printing_layers, preparing, finishing, change_age, since, warn):
    active = mode == "printing"
    idle = (
        mode in ("standby", "cancelled", "complete", "completed")
        and obj.get("webhooks", {}).get("state") == "ready"
    )
    sensor = []
    for key, label in zip(SENSORS, ["Filament switch", "Box motion"], strict=False):
        s = obj.get(key, {})
        status = (
            "Disabled"
            if s.get("enabled") is False
            else "Unknown"
            if s.get("enabled") is not True or type(s.get("filament_detected")) is not bool
            else ("Detected" if s["filament_detected"] else "Not detected")
        )
        display = status
        severity = "normal"
        if change_age is not None and status == "Disabled":
            display = "Switching filament" if change_age < 300 else "Change delayed"
            if change_age >= 300:
                severity = "error"
        elif status in ("Disabled", "Unknown"):
            if printing_layers:
                if since("coverage:" + key) >= 20:
                    severity = "warning"
                    warn(
                        "feed_coverage",
                        "Filament monitoring disabled or unavailable during printing. Check the sensors and feed path.",
                    )
                else:
                    display = "Checking activation" if status == "Disabled" else "Checking status"
            elif status == "Disabled" and (idle or mode == "paused"):
                display = ("Paused" if mode == "paused" else "Standby") + " — expected"
            elif status == "Disabled" and active:
                display = "Finishing" if finishing else "Starting up"
            elif status == "Unknown" and preparing:
                display = "Starting up"
            elif status == "Unknown":
                severity = "warning"
        elif status == "Not detected" and active:
            severity = "error"
        sensor.append(dict(label=label, status=status, display=display, severity=severity))
        if active and status == "Not detected":
            warn("feed_missing", "No filament detected. Check the spool and feed path.", "error")
    return sensor


def check_progress(state, prev, obj, progress, since, warn):
    sd = obj.get("virtual_sdcard", {})
    pos = number(sd.get("file_position"))
    preparing = state["phase"] == "startup"
    if pos is None and progress is None:
        warn("position", "Progress telemetry unavailable.")
    if preparing:
        # No coverage or five-minute file stall timers during setup. A separate
        # watchdog still catches a stationary or excessively long startup.
        state["startupProgress"], moving = setup_motion(prev, obj, pos)
        overall = since("setup")
        quiet = since("setupQuiet") if not moving else 0
        if quiet >= 900 or overall >= 1800:
            warn(
                "startup_wait",
                "Startup is taking unusually long. Inspect heating, leveling and the feed path.",
            )
    elif (
        (pos is not None or progress is not None)
        and (pos, progress) == (prev.get("position"), prev.get("progress"))
        and since("stall") >= 300
    ):
        warn(
            "stall",
            "No file progress for 5 minutes. Heating, a dwell or a filament change can also cause this.",
        )
    if sd.get("is_active") is False and since("inactive") >= 60:
        warn("inactive", "Print reports running but the file has been inactive for a minute.")


def apply_filament_change(change, state, alerts, since, warn):
    if not change:
        return None
    age = since("switch:" + str(change["start"]))
    if age >= 300:
        alerts.pop("stall", None)
        warn(
            "switch_timeout",
            "Filament change to slot %d has taken 5 minutes. Check the Box and feed path."
            % change["target"],
            "error",
        )
    else:
        state["filamentChange"] = change
    return age


def evaluate(prev, data, now):
    state = dict(prev)
    state["filamentChange"] = None
    alerts = {}

    def warn(k, msg, level="warning"):
        alerts[k] = {"level": level, "text": msg}

    def done():
        before = prev.get("alerts", {})
        for k, a in alerts.items():
            if before.get(k) != a:
                event(state, now, a["level"], a["text"])
        for k in before:
            if k not in alerts and (data is not None or k == "connection"):
                event(state, now, "info", "Cleared: " + before[k]["text"])
        state.update(alerts=alerts, checked=now)
        return state

    if data is None:
        count = prev.get("misses", 0) + 1
        alerts.update(prev.get("alerts", {}))
        if count >= 3:
            warn(
                "connection",
                "Printer unreachable for three or more checks. Inspect locally.",
                "error",
            )
        state.update(misses=count, online=False)
        return done()
    obj = data["status"]
    p = obj.get("print_stats", {})
    sd = obj.get("virtual_sdcard", {})
    wh = obj.get("webhooks", {})
    mode = p.get("state", "unknown")
    mode = reported_mode(obj, wh, p, mode, prev, warn)
    name = str(p.get("filename") or "").split("/")[-1][:140]
    active = mode == "printing"
    elapsed = number(p.get("print_duration"))
    same = same_print(prev, mode, name, elapsed, p, sd)
    if not same:
        event(state, now, "info", "Printer: " + mode + (" · " + name if name else ""))
    continuous = same and prev.get("online") and 0 <= now - prev.get("checked", 0) < 50
    pos = number(sd.get("file_position"))
    progress = number(sd.get("progress"))
    if progress is not None:
        progress = round(max(0, min(1, progress)) * 100, 2)
    timers = {}

    def since(k):
        timers[k] = prev.get("timers", {}).get(k, now) if continuous else now
        return now - timers[k]

    layer = number((p.get("info") or {}).get("current_layer"))
    segment = phase(prev, obj) if mode in ("printing", "paused") else "idle"
    preparing = active and segment == "startup"
    state.update(
        phase=segment if active else mode,
        inLayers=segment == "layers",
        jobSeconds=number(p.get("total_duration")),
        jobSize=number(sd.get("file_size")),
        startupProgress=None,
        startupAdvance=bool(
            continuous and preparing and pos is not None and pos > (prev.get("position") or 0)
        ),
    )
    if active:
        check_progress(state, prev, obj, progress, since, warn)

    # PRINT_START sets CURRENT_LAYER=1 immediately before ENABLE_ALL_SENSOR.

    meta = tracking.info(name) if active else None
    finishing = (
        active
        and bool(meta)
        and layer
        and layer == (p.get("info") or {}).get("total_layer")
        and obj.get("heater_bed", {}).get("target") == 0
        and since("unload") < 90
    )
    printing_layers = (
        active
        and not preparing
        and not finishing
        and (segment == "layers" or (elapsed or 0) >= 60 or since("startup") >= 300)
    )
    change = switch90(name, state["jobSize"], pos, meta) if printing_layers else None
    age = apply_filament_change(change, state, alerts, since, warn)
    sensor = filament_sensors(obj, mode, printing_layers, preparing, finishing, age, since, warn)
    temps = temperatures(obj, active, continuous, prev, timers, since, warn)
    info = p.get("info") or {}
    state.update(
        online=True,
        misses=0,
        good=now,
        mode=mode,
        name=name,
        elapsed=elapsed,
        progress=progress,
        position=pos,
        temps=temps,
        sensors=sensor,
        timers=timers,
        layer=number(info.get("current_layer")),
        layers=number(info.get("total_layer")),
    )
    try:
        eta68.estimate(state, prev, now)
    except Exception:
        state["eta"] = None
        logging.exception("ETA unavailable")
    return done()


def save(s):
    tmp = DIR / "snapshot.tmp"
    tmp.write_text(json.dumps(s, allow_nan=False))
    tmp.replace(PATH)


def console_pause_reason(stamp):
    try:
        for item in reversed(get("/server/gcode_store?count=200")["gcode_store"]):
            if item.get("type") != "response" or not stamp - 20 <= item["time"] <= stamp + 45:
                continue
            msg = item["message"].lower()
            if "filament tangle detected" in msg:
                return "Filament tangle detected. Check the spool and feed path for binding."
            if "filament runout" in msg or "out of filament" in msg:
                return "Filament runout reported. Check the spool and reload before resuming."
            if "filament clog" in msg:
                return "Filament clog reported. Check the extruder before resuming."
    except Exception:
        logging.debug("No console pause reason available")
    return None


def camera_pause_reason(token, stamp):
    try:
        with (config.vision_state(DIR.parent / "v61") / "checks69.jsonl").open("rb") as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - 65536))
            for line in reversed(f.readlines()):
                row = json.loads(line)
                if (
                    row.get("job") == token
                    and abs(row["at"] - stamp) < 30
                    and row.get("status") == "Automatic pause confirmed"
                ):
                    return (
                        "Camera detected "
                        + {
                            "lift": "possible lifting",
                            "shift": "possible part movement",
                            "strand": "possible loose filament",
                        }.get(row.get("kind"), "a possible defect")
                        + ". Inspect the print."
                    )
    except Exception:
        logging.debug("No recent pause evidence available")
    return None


def pause75(prev, s, data, now):
    saved = prev.get("pauseInfo") or {}
    s.pop("pauseInfo", None)
    if s.get("mode") != "paused" or not s.get("online"):
        return
    token = s.get("controlId")
    if not token:
        return
    stamp = now
    if prev.get("mode") == "paused" and prev.get("controlId") == token:
        stamp = saved.get("at") or next(
            (
                e["at"]
                for e in prev.get("events", [])
                if e.get("text") == "Printer: paused · " + s["name"]
            ),
            now,
        )
    reason = saved.get("reason") if saved.get("at") == stamp and saved.get("id") == token else None
    if not reason or now - stamp < 60:
        reason = console_pause_reason(stamp) or reason
        if not reason:
            marker = DIR / ("request-pause-" + token)
            if marker.exists() and abs(marker.stat().st_mtime - stamp) < 25:
                reason = "Pause requested in Slice Studio."
        if not reason:
            reason = camera_pause_reason(token, stamp)
        if not reason and data["status"]["print_stats"].get("message"):
            reason = "Printer reported: " + str(data["status"]["print_stats"]["message"])[:140]
    s["pauseInfo"] = dict(id=token, at=stamp, reason=reason)
    msg = "Print paused. " + (
        reason or "No cause reported yet. Check the printer screen and inspect the part."
    )
    s["alerts"]["pause"] = dict(level="warning", text=msg)
    if reason and saved.get("reason") != reason:
        event(s, now, "warning", msg)


def cycle():
    DIR.mkdir(mode=0o700, exist_ok=True)
    with (DIR / "poll.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        now = int(time.time())
        state = snapshot()
        if 0 <= now - state.get("checked", 0) < 9:
            return
        try:
            data = current()
            updated = evaluate(state, data, now)
        except Exception:
            updated = evaluate(state, None, now)
        updated.pop("controlId", None)
        if updated.get("online") and updated.get("mode") in ("printing", "paused"):
            try:
                updated["controlId"] = identity(data["status"])
            except Exception:
                logging.warning("Live job identity unavailable")
        if updated.get("online"):
            try:
                pause75(state, updated, data, now)
            except Exception:
                logging.exception("Pause detail unavailable")
        if updated.get("online") and (
            now - state.get("historyAt", 0) >= 60 or updated.get("mode") != state.get("mode")
        ):
            try:
                history(updated, recent(), now)
            except Exception:
                logging.debug("Printer history unavailable")
        save(updated)
        fleet_status.publish(updated)
        from v61 import notify

        try:
            notify.messages(state, updated, now)
        except Exception:
            logging.exception("Failed to queue notification")


def worker():
    while True:
        try:
            cycle()
        except Exception:
            logging.exception("Monitor failed")
        time.sleep(10)


def install(app):
    app.add_url_rule("/api/fleet/status", "fleet_status", fleet_status.overview)

    @app.get("/api/monitor")
    def monitor():
        state = snapshot()
        state.pop("timers", None)
        state.pop("etaAnchor", None)
        if not state.get("online"):
            state["eta"] = None
        state["tracking"] = tracking.info(state.get("name") or "")
        state["stale"] = time.time() - state.get("checked", 0) > 45
        return jsonify(state)

    @app.get("/api/active-thumbnail")
    def thumbnail67():
        import base64
        import struct

        from flask import abort, request

        s = snapshot()
        name = s.get("name") or ""
        if (
            not name
            or name != request.args.get("name")
            or s.get("mode") not in ("printing", "paused")
        ):
            abort(404)
        t = tracking.info(name)
        if not t:
            abort(404)
        path = _STAGED / (name if tracking.record(name) else tracking.lookup(name))
        if not path.is_file() or path.is_symlink() or path.stat().st_size != s.get("jobSize"):
            abort(404)
        with path.open("rb") as f:
            head = f.read(524288)
        for n in (272, 96):
            m = re.search(
                rb"(?m)^; thumbnail begin "
                + str(n).encode()
                + b"x"
                + str(n).encode()
                + rb" (\d+)\r?\n((?:; [A-Za-z0-9+/=]+\r?\n)+); thumbnail end",
                head,
            )
            if not m:
                continue
            raw = b"".join(x[2:] for x in m[2].splitlines())
            if len(raw) != int(m[1]):
                abort(404)
            img = base64.b64decode(raw, validate=True)
            if img[:8] != b"\x89PNG\r\n\x1a\n" or img[16:24] != struct.pack(">II", n, n):
                abort(404)
            return Response(img, mimetype="image/png")
        return abort(404)

    @app.get("/api/snapshot")
    def camera():
        try:
            b = jpeg(fetch(CAMERA + "&v6=" + str(time.time_ns()), 4194304))
            if b.startswith(b"\xff\xd8") and b.endswith(b"\xff\xd9"):
                return Response(b, mimetype="image/jpeg")
        except Exception:
            logging.debug("Snapshot unavailable")
        return jsonify(error="Camera unavailable"), 503


def start():
    fleet_status.initialize()
    threading.Thread(target=worker, name="plus4-monitor", daemon=True).start()
