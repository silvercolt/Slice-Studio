import logging
import fcntl
import hashlib
import json
import subprocess
import time
import uuid
from pathlib import Path

from v63 import rich
import fleet_status

import studio_config as config

from . import mailer, push

D = config.vision_state(Path(__file__).resolve().parent)
OUT = D / "outbox"
SUB = D / "devices"
for p in (OUT, SUB):
    p.mkdir(exist_ok=True, mode=0o700)


def write(path, data):
    t = path.with_name("." + uuid.uuid4().hex)
    t.write_text(json.dumps(data))
    t.replace(path)


def read(path, default=None):
    try:
        return json.loads(path.read_text())
    except (ValueError, OSError):
        return default


def queue(key, title, body, job=None):
    # Capture the event identity before the printer returns to standby.
    digest = hashlib.sha256(key.encode()).hexdigest()
    if (OUT / (digest + ".done")).exists() or (OUT / (digest + ".json")).exists():
        return
    s = rich.v.snapshot()
    name = (job if job is not None else s).get("name") or ""
    context = ""
    if job is not None:
        context = (
            "Job " + str(job.get("status", "")) + " · " + rich.stamp(job.get("at") or time.time())
        )
    elif s.get("layer"):
        context = f"Layer {s['layer']} of {s.get('layers') or '?'}"
    write(
        OUT / (digest + ".json"),
        dict(
            title=fleet_status.alert_title(title),
            text=body,
            at=int(time.time()),
            name=name,
            context=context,
            jobId=job.get("id") if job else None,
            ended=job.get("at") if job else None,
        ),
    )


def messages(prev, s, now):
    if prev.get("historyAt") and s.get("historyAt") != prev.get("historyAt"):
        seen = {j["id"] for j in prev.get("history", [])}
        for j in s["history"]:
            if j["id"] in seen or j["status"] in ("cancelled", "in_progress"):
                continue
            key = "history:" + j["id"] + ":" + str(j["at"])
            if j["status"] == "completed":
                queue(
                    key,
                    "Print complete",
                    "The Plus4 reported completion. Check the printer before removing the part.",
                    j,
                )
            else:
                queue(
                    key,
                    "Print failed",
                    "The Plus4 reported " + j["status"] + ". Inspect the printer.",
                    j,
                )
    for k, a in s.get("alerts", {}).items():
        if k in ("pause", "unknown") or k in prev.get("alerts", {}):
            continue
        text = {
            "startup_wait": a["text"],
            "stall": "No file progress for five minutes. Check for a stall or a planned wait.",
            "inactive": "The print file is inactive. Inspect the printer.",
            "connection": "Connection lost. Check the printer in person.",
            "job": "Printer reported a job error.",
            "firmware": "Printer firmware is not ready.",
        }.get(k)
        if text is None and a["level"] != "error":
            continue
        queue(
            "alarm:" + k + ":" + str(now),
            "Printer alert",
            text or "Check temperatures and filament. The Plus4 needs attention.",
        )


def sendpush(sub, title, body, event=None):
    return subprocess.run(
        ["/usr/bin/python3", str(Path(__file__).with_name("push.py"))],
        input=json.dumps([sub, "Plus4 · " + title, body, event]),
        text=True,
        timeout=20,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode


def deliver(path):
    data = read(path)
    if not data:
        return
    result = dict(
        at=int(time.time()), title=data["title"], mail="Not configured", push="No subscribers"
    )
    if result["at"] - data["at"] > 3600:
        result.update(mail="Expired", push="Expired")
    else:
        try:
            event, body, photo, brief = rich.build(data)
            result.update(event=event, photo=bool(photo))
        except Exception:
            event, body, photo, brief = (
                None,
                data["text"] + "\nSnapshot and specs unavailable.",
                None,
                data["text"],
            )
        if mailer.credential() is not None:
            try:
                mailer.send(data["title"], body, photo=photo, event=event)
                result["mail"] = "Accepted by Gmail"
            except Exception:
                result["mail"] = "Delivery unconfirmed"
        total = ok = 0
        for p in SUB.glob("*.json"):
            total += 1
            try:
                rc = sendpush(read(p), data["title"], brief, event)
                if rc == 0:
                    ok += 1
                elif rc == 2:
                    p.unlink(missing_ok=True)
            except Exception:
                logging.debug("Push delivery failed for one device")
        if total:
            result["push"] = f"{ok}/{total} accepted"
    write(D / "last-delivery.json", result)
    if result.get("event"):
        record = rich.EVENTS / (result["event"] + ".json")
        original = read(record)
        if original:
            write(record, dict(original, mail=result["mail"], push=result["push"]))


def dispatch():
    while True:
        try:
            with (D / "delivery.lock").open("a") as f:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                for p in sorted(OUT.glob("*.json"), key=lambda p: p.stat().st_mtime):
                    claimed = p.with_suffix(".done")
                    p.replace(claimed)
                    deliver(claimed)
                if int(time.time()) % 3600 < 10:
                    rich.purge()
                for p in OUT.glob("*.done"):
                    if time.time() - p.stat().st_mtime > 604800:
                        p.unlink()
        except BlockingIOError:
            logging.debug("Notification dispatch lock busy")
        except Exception:
            __import__("logging").exception("Notification processing error")
        time.sleep(5)


def routes(app):
    rich.install(app)
    from flask import abort, jsonify, request, send_file

    @app.get("/push-worker.js")
    def service_worker():
        return send_file(Path(__file__).with_name("sw.js"), mimetype="application/javascript")

    @app.get("/api/channels")
    def channels():
        return jsonify(
            key=push.PUB.read_text() if push.PUB.exists() else "",
            mail=mailer.credential() is not None,
            tested=(D / "smtp-tested").exists(),
            devices=len(list(SUB.glob("*.json"))),
            test=read(D / "push-tested.json"),
            last=read(D / "last-delivery.json"),
            enabled=not (D / "manual-only").exists(),
        )

    @app.post("/api/channels/<action>")
    def configure(action):
        if request.host != config.HOST or not request.is_secure:
            abort(403)
        if not request.content_length or request.content_length > 8192:
            abort(400)
        data = request.get_json()
        if action == "manual":
            (D / "manual-only").touch()
            return jsonify(enabled=False)
        if action == "automatic" and data.get("confirm") is True:
            (D / "manual-only").unlink(missing_ok=True)
            return jsonify(enabled=True)
        if action not in ("subscribe", "unsubscribe"):
            abort(404)
        try:
            sub = push.validate(data)
        except Exception:
            abort(400, "Unsupported subscription. Use Chrome, Edge, Safari or Firefox.")
        p = SUB / (push.sid(sub) + ".json")
        if action == "unsubscribe":
            p.unlink(missing_ok=True)
            return jsonify(status="Unsubscribed")
        if p.exists():
            return jsonify(status="Already subscribed")
        if len(list(SUB.glob("*.json"))) >= 8:
            abort(400, "Device limit reached.")
        try:
            rc = sendpush(
                sub, "Test notification", "Browser alerts enabled. No printer action was taken."
            )
        except Exception:
            rc = 1
        if rc != 0:
            abort(502, "Push service did not accept the test. Check your connection.")
        write(p, sub)
        write(D / "push-tested.json", int(time.time()))
        return jsonify(status="Push service accepted the test notification.")
