import studio_config as config

"""Read-only drill-down on the same ten completed attempts cached by Monitor."""
import hashlib
import json
import re
import time

import v6monitor as v
from v63 import rich


def summary(x):
    meta = x.get("metadata") or {}
    return dict(
        id=str(x.get("job_id", "")),
        name=str(x.get("filename", "")).split("/")[-1][:140],
        status=str(x.get("status", "unknown")),
        at=v.number(x.get("end_time")),
        start=v.number(x.get("start_time")),
        duration=v.number(x.get("print_duration")),
        total=v.number(x.get("total_duration")),
        filament=v.number(x.get("filament_used")),
        estimate=v.number(meta.get("estimated_time")),
        material=str(meta.get("filament_name") or meta.get("filament_type") or "")[:120],
        layer=v.number(meta.get("layer_height")),
        nozzle=v.number(meta.get("nozzle_diameter")),
    )


def belongs(job, event):
    if event.get("jobId"):
        return (
            event["jobId"] == job["id"]
            and event.get("ended") == job["at"]
            and event.get("name") == job["name"]
        )
    t = v.number(event.get("queued"))
    return bool(
        t
        and job.get("start")
        and job["start"] <= t <= job["at"]
        and job["name"]
        and event.get("name") == job["name"]
    )


def details(job, s, lan):
    try:
        spec = rich.model(job["name"])
    except Exception:
        spec = []
    if not spec or spec == [job["name"]] or spec == ["Model details unavailable"]:
        spec = [job["name"] or "Unknown file"]
        if job.get("material"):
            spec.append(job["material"])
        for k, label in [("layer", " mm layer height"), ("nozzle", " mm nozzle")]:
            if job.get(k):
                spec.append(str(job[k]) + label)
    start = job.get("start")
    events = [e for e in s.get("events", []) if start and start <= e["at"] <= job["at"]]
    alerts = []
    for p in rich.EVENTS.glob("*.json"):
        if not re.fullmatch("[0-9a-f]{32}", p.stem):
            continue
        try:
            r = json.loads(p.read_text())
            if time.time() - r["at"] > 604800 or not belongs(job, r):
                continue
            alerts.append(
                dict(
                    title=r["title"],
                    at=r["at"],
                    image=bool(r.get("image")),
                    key=p.stem if lan else None,
                    mail=r.get("mail"),
                    push=r.get("push"),
                )
            )
        except (OSError, ValueError, TypeError, KeyError):
            continue
    # V6.1 text alerts predate snapshot retention. Use only exact event keys.
    keys = ["history:" + job["id"] + ":" + str(job["at"])]
    keys += [
        "alarm:stall:" + str(e["at"]) for e in events if e["text"].startswith("No file progress")
    ]
    for raw in keys:
        file = (
            config.vision_state(rich.D.parent / "v61")
            / "outbox"
            / (hashlib.sha256(raw.encode()).hexdigest() + ".done")
        )
        try:
            old = json.loads(file.read_text())
            if "jobId" in old or time.time() - old["at"] > 604800:
                continue
            if any(a["title"] == old["title"] and abs(a["at"] - old["at"]) < 60 for a in alerts):
                continue
            alerts.append(
                dict(
                    title=old["title"],
                    at=old["at"],
                    image=False,
                    key=None,
                    legacy=True,
                    text=old["text"],
                )
            )
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return dict(
        job=job,
        tracking=v.tracking.info(job["name"]),
        spec=spec,
        events=sorted(events, key=lambda e: e["at"]),
        alerts=sorted(alerts, key=lambda e: e["at"]),
    )


def install(app):
    from flask import abort, jsonify, request

    @app.get("/api/run/<jobid>")
    def report65(jobid):
        s = v.snapshot()
        job = next(
            (
                j
                for j in s.get("history", [])
                if j["id"] == jobid and str(j["at"]) == request.args.get("end")
            ),
            None,
        )
        if not job:
            abort(404, "Print history changed. Refresh Monitor.")
        return jsonify(details(job, s, request.is_secure and request.host == config.HOST))
