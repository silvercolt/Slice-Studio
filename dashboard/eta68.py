"""Estimate completion from the current job only, without making printer requests."""

import bisect
import math
import re
import statistics
from functools import lru_cache

import tracking67 as tracking


@lru_cache(maxsize=10)
def timeline(path, stamp):
    points = []
    offset = 0
    with path.open("rb") as f:
        # Bound memory for large plates. Read the file once per revision.
        tail = b""
        while data := f.read(1024 * 1024):
            block = tail + data
            for m in re.finditer(rb"(?m)^M73[ \t]+(?:P\d+[ \t]+)?R(\d{1,5})[ \t]*\r?\n", block):
                at = offset - len(tail) + m.end()
                if at <= offset:
                    continue
                left = 60 * int(m[1])
                if not points or left < points[-1][1]:
                    points.append((at, left))
            tail = block[-96:]
            offset += len(data)
    return points


def plan(name, size):
    if (
        not name
        or "/" in name
        or "\\" in name
        or name.startswith(".")
        or not name.endswith(".gcode")
    ):
        return []
    base = tracking.lookup(name) if tracking.OLD.fullmatch(name) else name
    path = tracking.STAGE / base
    if not path.is_file() or path.is_symlink():
        return []
    st = path.stat()
    if st.st_size != size or size > 128 * 1024 * 1024:
        return []
    return timeline(path, (st.st_ino, st.st_mtime_ns, size))


def marker(points, offset):
    if not points:
        return None
    i = bisect.bisect_right(points, (offset, math.inf)) - 1
    if i < 0:
        return points[0][1]
    x, v = points[i]
    if i + 1 == len(points):
        return v
    y, w = points[i + 1]
    return v + (w - v) * (offset - x) / max(1, y - x)


def estimate(s, prev, now):
    s["eta"] = None
    s["etaAnchor"] = None
    if s["mode"] not in ("printing", "paused") or not s.get("online"):
        return
    elapsed = s.get("elapsed") or 0
    pos = s.get("position") or 0
    same = (
        prev.get("name") == s["name"]
        and prev.get("mode") in ("printing", "paused")
        and pos >= (prev.get("position") or 0)
        and elapsed >= (prev.get("elapsed") or 0)
        and s.get("jobSize") == prev.get("jobSize")
        and (s.get("jobSeconds") or 0) >= (prev.get("jobSeconds") or 0)
    )
    anchor = prev.get("etaAnchor") if same else None
    s["etaAnchor"] = anchor
    if s["mode"] == "paused" or "stall" in s.get("alerts", {}):
        return
    points = plan(s["name"], s.get("jobSize"))
    planned = marker(points, pos)
    fraction = (s.get("progress") or 0) / 100
    if s.get("phase") == "startup":
        if not points:
            return
        # Use the median non-print overhead from recent successful, unpaused jobs.
        samples = [
            j["total"] - j["duration"]
            for j in s.get("history", [])
            if j.get("status") == "completed"
            and j.get("total")
            and j.get("duration")
            and 0 <= j["total"] - j["duration"] <= 600
        ]
        overhead = statistics.median(samples) if samples else 0
        remain = points[0][1] + max(0, overhead - (s.get("jobSeconds") or 0))
        source = "Preparing · slicer estimate"
    else:
        if not anchor:
            anchor = [elapsed, planned, fraction]
            s["etaAnchor"] = anchor
        spent = max(0, elapsed - anchor[0])
        if planned is not None and points[0][1] > 0:
            remain = planned
            source = "Slicer estimate"
            if anchor[1] is not None and anchor[1] - planned >= 180 and spent >= 90:
                # Smooth the observed pace toward the slicer when little data exists.
                ratio = (spent + 300) / (anchor[1] - planned + 300)
                remain *= max(0.55, min(2.5, ratio))
                source = "Adjusted for print speed"
        elif spent >= 90 and fraction - anchor[2] > 0.025:
            remain = spent * (1 - fraction) / (fraction - anchor[2])
            source = "Approximate · file progress"
        else:
            return
    if math.isfinite(remain) and 0 <= remain <= 60 * 86400:
        s["eta"] = dict(finish=now + round(remain), remaining=round(remain), basis=source)
