import logging
import html
import json
import math
import re
import secrets
import struct
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import v6monitor as v

import studio_config as config
import tracking67 as tracking

D = Path(__file__).resolve().parent
ROOT = D.parent.parent
EVENTS = D / "events"
EVENTS.mkdir(mode=0o700, exist_ok=True)


def stamp(t):
    return datetime.fromtimestamp(t, ZoneInfo("America/Chicago")).strftime(
        "%b %d, %Y %I:%M:%S %p %Z"
    )


def dimensions(path):
    with path.open("rb") as f:
        f.seek(80)
        count = struct.unpack("<I", f.read(4))[0]
        if not 0 < count <= 250000 or path.stat().st_size != 84 + 50 * count:
            return ""
        lo = [math.inf] * 3
        hi = [-math.inf] * 3
        for tri in struct.iter_unpack("<12x9f2x", f.read()):
            for i in range(3):
                lo[i] = min(lo[i], *tri[i::3])
                hi[i] = max(hi[i], *tri[i::3])
        spans = [hi[i] - lo[i] for i in range(3)]
        return (
            " × ".join(f"{x:.4g}" for x in spans) + " mm"
            if all(0 < x < 1000 for x in spans)
            else ""
        )


def model(name):
    item = tracking.info(name)
    if not item:
        return [name[:100] or "No identified model"]
    match = (name, item["job"])

    p = ROOT / "jobs" / match[1]
    if p.is_symlink() or not p.is_dir():
        return ["Model details unavailable"]
    report = json.loads((p / "report.json").read_text())
    spool = report["spool"]
    title = "Model " + match[1][:8]
    if (p / "dashboard.json").exists():
        title = json.loads((p / "dashboard.json").read_text())["name"]
    elif (p / "fusion.json").exists():
        title = "Fusion export " + match[1][:8]
    rows = [title]
    try:
        size = dimensions(p / "input.stl")
        if size:
            rows.append(size)
    except Exception:
        logging.debug("Model dimensions unavailable")
    rows.append(f"{spool['brand']} {spool['product']} · Slot {spool['slot']}")
    rows.append(f"Nozzle {spool['nozzle']} °C · Bed {spool['bed']} °C · {spool['plate']}")
    with (p / "output.gcode").open("rb") as f:
        head = f.read(2048)
        f.seek(max(0, report["bytes"] - 65536))
        tail = f.read()
    vals = dict(
        re.findall(
            rb"(?m)^; (layer_height|nozzle_diameter|sparse_infill_density|wall_loops) = ([\d.%]+)\s*$",
            tail,
        )
    )
    layers = re.search(rb"; total layer number: (\d+)", head)
    vals = {k.decode(): val.decode() for k, val in vals.items()}
    rows.append(
        " · ".join(
            ([layers[1].decode() + " layers"] if layers else [])
            + [
                vals[k] + suffix
                for k, suffix in [
                    ("layer_height", " mm layer height"),
                    ("nozzle_diameter", " mm nozzle"),
                    ("sparse_infill_density", " infill"),
                    ("wall_loops", " walls"),
                ]
                if k in vals
            ]
        )
    )
    grams = sum(x["total_used_g"] for x in report["filaments"])
    estimate = re.search(rb"; estimated printing time \(normal mode\) = ([\ddhms ]+)", tail)
    rows.append(f"Estimated {grams:.2f} g" + (" · " + estimate[1].decode() if estimate else ""))
    return [row for row in rows if row]


def capture():
    raw = v.jpeg(v.fetch(v.CAMERA + "&alert=" + str(time.time_ns()), 4194304))
    if len(raw) < 1000:
        raise ValueError()
    return raw


def build(data):
    photo = None
    try:
        photo = capture()
        caption = "Printer camera · " + stamp(time.time())
    except Exception:
        caption = "Camera unavailable. No previous image substituted."
    name = data.get("name", "")
    try:
        rows = model(name)
    except Exception:
        rows = ["Model details unavailable"]
    context = data.get("context", "")
    summary = "\n".join([data["text"], stamp(data["at"]), context, "", *rows, "", caption])
    short = " · ".join(rows[:3])[:170] if len(rows) >= 3 else rows[0][:80]
    key = secrets.token_hex(16)
    record = dict(title=data["title"], summary=summary, at=int(time.time()), image=bool(photo))
    record.update(
        name=name, jobId=data.get("jobId"), ended=data.get("ended"), queued=data.get("at")
    )
    if photo:
        (EVENTS / (key + ".jpg")).write_bytes(photo)
    (EVENTS / (key + ".json")).write_text(json.dumps(record))
    return key, summary, photo, data["text"] + "\n" + short


def purge():
    for p in EVENTS.iterdir():
        if p.suffix in (".jpg", ".json") and time.time() - p.stat().st_mtime > 7 * 86400:
            p.unlink(missing_ok=True)


def install(app):
    from flask import abort, request, send_file

    @app.get("/alerts/<key>")
    @app.get("/alerts/<key>/photo.jpg")
    def event63(key):
        if (
            not request.is_secure
            or request.host != config.HOST
            or not re.fullmatch("[a-f0-9]{32}", key)
        ):
            abort(403)
        p = EVENTS / (key + ".json")
        if not p.is_file() or time.time() - p.stat().st_mtime > 604800:
            abort(404)
        r = json.loads(p.read_text())
        if request.path.endswith(".jpg"):
            if not r["image"]:
                abort(404)
            return send_file(EVENTS / (key + ".jpg"), mimetype="image/jpeg")
        picture = (
            f'<img style="width:100%" src="/alerts/{key}/photo.jpg" alt="Printer at alert time">'
            if r["image"]
            else ""
        )
        return f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Slice Studio alert</title><main style="margin:2rem auto;max-width:640px;padding:1rem;font:16px/1.5 system-ui;color:#183344"><a href="/?monitor">Slice Studio · Monitor</a><h1>{html.escape(r["title"])}</h1>{picture}<p style="white-space:pre-line;overflow-wrap:anywhere">{html.escape(r["summary"])}</p></main>'
