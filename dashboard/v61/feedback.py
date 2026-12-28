import studio_config as config

"""Slice Studio 8.7.0. Operator review only. Never issue a printer command."""
import base64
import hashlib
import re
import threading
import time
from collections import deque

import learning70 as learn
from flask import abort, jsonify, request

frames = deque(maxlen=24)
lock = threading.Lock()
alerts = ("Confirmed by two scans", "Possible defect", "Unusual for this print", "Detector warning")


def record(s, name, frame):
    if not s.get("layer") or not 0 < len(frame) <= 180000:
        return
    reason = s.get("reason", "Sample")
    if reason == "Sample" and s["status"].startswith("Possible"):
        reason = "Detector warning"
    with lock:
        frames.append(
            dict(
                job=s["job"],
                name=name.split("/")[-1][:160],
                model=learn.family(name),
                phase=learn.phase(s["layer"]),
                layer=s["layer"],
                ts=s["at"],
                score=s["score"],
                tiles=s.get("changes", 0),
                reason=reason,
                pic=frame,
            )
        )


def candidates(job, paused):
    with lock:
        recent = [x for x in frames if x["job"] == job]
    with learn.db() as c:
        rows = c.execute(
            "SELECT * FROM samples WHERE job=? ORDER BY ts DESC LIMIT 60", (job,)
        ).fetchall()
    saved = {x["ts"]: dict(x) for x in rows}
    out = {}
    for x in recent + list(saved.values()):
        if saved.get(x["ts"], {}).get("label") or not x["pic"]:
            continue
        if not paused and time.time() - x["ts"] > 600:
            continue
        token = hashlib.sha256((job + ":" + str(x["ts"])).encode() + x["pic"]).hexdigest()
        out.setdefault(token, dict(x, key=token, warning=x["reason"] in alerts))
    return sorted(out.values(), key=lambda x: x["ts"], reverse=True)


def save(x, kind):
    label = "good" if kind == "false" else kind
    reason = "Operator cleared warning" if kind == "false" else "Operator reported miss"
    if kind == "false" and not x["warning"]:
        abort(409, "Choose a detector warning.")
    with learn.db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(
            "SELECT id,label,pic FROM samples WHERE job=? AND ts=?", (x["job"], x["ts"])
        ).fetchone()
        if row:
            if row["label"] or row["pic"] and row["pic"] != x["pic"]:
                abort(409, "Frame already reviewed or changed.")
            c.execute(
                "UPDATE samples SET reason=?,label=?,pic=? WHERE id=?",
                (reason, label, x["pic"], row["id"]),
            )
        else:
            c.execute(
                "INSERT INTO samples(job,name,model,phase,layer,ts,score,tiles,pic,reason,label) VALUES(:job,:name,:model,:phase,:layer,:ts,:score,:tiles,:pic,:reason,:label)",
                dict(x, reason=reason, label=label),
            )
        c.execute(
            "DELETE FROM samples WHERE id IN (SELECT id FROM samples WHERE label IS NOT NULL ORDER BY id DESC LIMIT -1 OFFSET 120)"
        )


def install(app, live):
    @app.route("/api/detection-feedback", methods=["GET", "POST"])
    def report():
        post = request.method == "POST"
        if (
            not request.is_secure
            or request.host != config.HOST
            or request.headers.get("X-Session") is None
        ):
            abort(403)
        if post:
            if request.headers.get("Origin") != config.ORIGIN:
                abort(403)
            if not request.is_json or not 0 < (request.content_length or 0) <= 512:
                abort(400)
            data = request.get_json()
            if (
                not isinstance(data, dict)
                or set(data) != {"job", "key", "kind"}
                or data["kind"] not in ("lift", "strand", "false")
            ):
                abort(400)
        else:
            data = request.args
        job = data.get("job")
        if not isinstance(job, str) or not re.fullmatch("[0-9a-f]{64}", job):
            abort(400)
        current, paused = live()
        if job != current:
            abort(409, "Print changed or unavailable. Refresh Monitor.")
        items = candidates(job, paused)
        key = data.get("key")
        if not post and not key:
            return jsonify(
                frames=[
                    {k: x[k] for k in ("key", "ts", "layer", "reason", "warning", "name")}
                    for x in items
                ]
            )
        x = next((x for x in items if x["key"] == key), None)
        if x is None:
            abort(409, "Frame expired or already reviewed. Reopen feedback.")
        if not post:
            return jsonify(image=base64.b64encode(x["pic"]).decode())
        save(x, data["kind"])
        return jsonify(saved=True)
