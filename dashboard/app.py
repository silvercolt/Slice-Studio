#!/usr/bin/python3
from route_guards import exclusive
import logging
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
os.umask(0o077)
(HERE / "monitor").mkdir(exist_ok=True)
sys.path[:0] = [str(HERE / "deps"), str(ROOT)]
from flask import Flask, abort, jsonify, request, send_file
from flask_wtf.csrf import CSRFProtect, generate_csrf
from waitress import create_server

import box42 as box

app = Flask(__name__)
app.config.update(
    SECRET_KEY=secrets.token_bytes(32),
    SESSION_COOKIE_NAME="slice_session",
    SESSION_COOKIE_SAMESITE="Strict",
)
KEY = secrets.token_hex(32)
limit = 64 * 1024 * 1024
app.config["MAX_CONTENT_LENGTH"] = limit
guard = threading.Lock()
ORIGIN = "http://127.0.0.1:8766"
jobs = ROOT / "jobs"


def check(x, msg="Invalid request"):
    if not x:
        abort(400, msg)


@app.before_request
def auth():
    if request.host != "127.0.0.1:8766":
        abort(403)
    if request.path.startswith("/api/"):
        if not hmac.compare_digest(request.headers.get("X-Session", "").encode(), KEY.encode()):
            abort(403)
        if (
            request.method not in ("GET", "HEAD", "OPTIONS")
            and request.headers.get("Origin") != ORIGIN
        ):
            abort(403)


csrf = CSRFProtect(app)


@app.get("/api/csrf")
def csrf_token():
    return jsonify(token=generate_csrf())


@app.after_request
def secure(r):
    r.headers.update(
        {
            "Cache-Control": "no-store",
            "Referrer-Policy": "same-origin",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
            "Cross-Origin-Embedder-Policy": "require-corp",
            "Cross-Origin-Resource-Policy": "same-origin",
            "Cross-Origin-Opener-Policy": "same-origin",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'self'; img-src 'self' blob:; style-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'",
        }
    )
    return r


@app.errorhandler(Exception)
def fail(e):
    code = getattr(e, "code", 500)
    return jsonify(
        error={
            403: "Session unavailable. Reopen the launcher.",
            413: "Choose an STL smaller than 64 MiB.",
            500: "Operation unavailable. Check the printer connection or profile.",
        }.get(code, getattr(e, "description", "Request failed"))
    ), code


@app.get("/")
def home():
    return app.send_static_file("index.html")


import jobs91
import identity

identity.install(app, ROOT)
import fleet

fleet.install(app, ROOT)


def job(j):
    if not isinstance(j, str) or not re.fullmatch("[0-9a-f]{32}", j):
        abort(400, "Invalid job identifier.")
    j = uuid.UUID(hex=j).hex
    p = jobs / j
    check(not jobs91.archived(ROOT, j), "Job deleted.")
    check(not p.is_symlink() and (p / "report.json").is_file(), "Job not found.")
    check(identity.owns(p, identity.printer_id(p.parent.parent)), "Printer ownership mismatch.")
    return p


def read(p):
    check(not p.is_symlink(), "Invalid metadata file.")
    return json.loads(p.read_text())


def summary(p):
    report = read(p / "report.json")
    result = read(p / "result.json")["sliced_plates"][0]
    name = (
        read(p / "dashboard.json")["name"]
        if (p / "dashboard.json").exists()
        else (
            "Fusion export.stl" if (p / "fusion.json").exists() else "Model " + p.name[:6] + ".stl"
        )
    )
    return dict(
        printer=report.get("printer"),
        hardware=report.get("hardware"),
        multi=report.get("multi"),
        id=p.name,
        name=name,
        at=int((p / "report.json").stat().st_mtime),
        seconds=round(result["total_predication"]),
        grams=round(sum(f["total_used_g"] for f in result["filaments"]), 2),
        spool=report.get("spool"),
        warnings=report.get("slicer_log_errors", []),
        hash=report["sha256"],
        bytes=report["bytes"],
    )


@app.get("/api/jobs")
def history():
    items = []
    for p in sorted(jobs.glob("*/report.json"), key=lambda k: k.stat().st_mtime, reverse=True)[:40]:
        try:
            items.append(summary(job(p.parent.name)))
        except Exception:
            continue
    return jsonify(items)


@app.get("/api/file/<j>/<kind>")
def getfile(j, kind):
    p = job(j)
    check(kind in ("input.stl", "output.gcode"))
    f = p / kind
    check(f.is_file() and not f.is_symlink() and f.stat().st_size <= limit * 2)
    report = read(p / "report.json")
    check(
        hashlib.file_digest(f.open("rb"), "sha256").hexdigest()
        == report["input_sha256" if kind == "input.stl" else "sha256"],
        "Checksum mismatch.",
    )
    return send_file(f, as_attachment=True, mimetype="application/octet-stream")


@app.get("/api/box")
def status():
    local = [box.profile(n) for n in range(1, 5)]
    library = {p.stem: read(p) for p in sorted((ROOT / "library").glob("*.json"))}
    live = None
    palette = {}
    try:
        state = box.read()
        palette = dict(state[0]["colordict"])
        for s in local:
            n = s["slot"]
            state[2][n]["match"] = state[2][n]["configured"] and not box.plan(s, state)
        live = state[2]
    except Exception:
        logging.debug("Box unavailable. Showing local profiles.")
    return jsonify(
        hardware=hardware.preview(ROOT),
        slots=local,
        library=library,
        live=live,
        palette=palette,
        free=shutil.disk_usage(ROOT).free,
    )


def run(args):
    if os.getenv("STUDIO_FLEET"):
        args = ["--printer", identity.printer_id(ROOT), *args]
    proc = subprocess.run(
        [str(ROOT / "slice"), *args], cwd=ROOT, capture_output=True, text=True, timeout=930
    )
    if proc.returncode:
        msg = proc.stderr.strip().splitlines()[-1:] or ["Slicing failed."]
        abort(400, msg[0][:230])
    return proc.stdout


@app.post("/api/<action>")
def handle(action):
    with exclusive(guard, "Another operation is running."), hardware.lock(ROOT):
        hardware.require_revision(ROOT)
        if action == "slice":
            slot = request.args.get("slot", "")
            check(slot in ("1", "2", "3", "4"))
            name = request.args.get("name", "")
            check(
                4 < len(name) <= 150
                and name.lower().endswith(".stl")
                and not re.search(r"[/\\\x00-\x1f]", name)
            )
            check(
                request.content_type == "application/octet-stream"
                and request.content_length
                and 84 <= request.content_length <= limit
            )
            check(
                shutil.disk_usage(ROOT).free > 1300 * 1024 * 1024,
                "Low server storage. Review saved jobs.",
            )
            check(hardware.preview(ROOT) is not None, "Review printer hardware before slicing.")
            s = box.profile(int(slot))
            check(
                json.loads(request.headers.get("X-Profile", "null")) == s,
                "Profile changed. Refresh the Box.",
            )
            raw = request.get_data()
            check(
                len(raw) == 84 + 50 * int.from_bytes(raw[80:84], "little")
                or raw.lstrip().lower().startswith(b"solid"),
                "Invalid STL.",
            )
            check(
                hashlib.sha256(raw).hexdigest() == request.headers.get("X-Digest"),
                "Transfer checksum mismatch.",
            )
            with tempfile.TemporaryDirectory(dir=jobs) as tmp:
                f = Path(tmp) / "in.stl"
                f.write_bytes(raw)
                output = run(["--stl", str(f), "--slot", slot, "--model-name=" + name])
            report = json.loads(output.split("\n", 1)[1])
            check(
                report["spool"] == s and report["input_sha256"] == hashlib.sha256(raw).hexdigest(),
                "Job details changed. Verify again.",
            )
            p = job(report["job"])
            (p / "dashboard.json").write_text(json.dumps(dict(name=name)))
            return jsonify(summary(p))
        data = request.get_json()
        if action == "stage":
            p = job(data["id"])
            check(
                data.get("reviewed") is True and data["hash"] == read(p / "report.json")["sha256"]
            )
            return jsonify(result=run(["--stage", p.name]).split()[0].split("/")[-1])
        if action == "assign":
            check(
                type(data["slot"]) is int
                and data["slot"] in range(1, 5)
                and re.fullmatch("[A-Za-z0-9_][A-Za-z0-9_-]{0,59}", data["key"])
            )
            profiles = {
                p.stem: p.stem
                for p in (ROOT / "library").glob("*.json")
                if p.is_file() and not p.is_symlink()
            }
            check(data["key"] in profiles, "Unknown profile")
            selected = profiles[data["key"]]
            slot_arg = {1: "1", 2: "2", 3: "3", 4: "4"}[data["slot"]]
            return jsonify(result=run(["--assign=" + selected, "--slot", slot_arg]))
        if action == "save":
            check(data["material"] in ["PLA", "PETG"] and type(data["color"]) is int)
            brand = data["brand"].strip()
            rgb = box.read()[0]["colordict"][str(data["color"])]
            item = hardware.preview(ROOT)
            check(item is not None, "Review printer hardware before saving a material.")
            s = dict(
                slot=1,
                brand=brand,
                product=data["product"].strip(),
                box_vendor="QIDI" if brand.casefold() == "qidi" else "Generic",
                box_material=data["material"] + " Basic",
                diameter_mm=item["diameter"],
                plate=item["plate"],
                color_id=data["color"],
                rgb=rgb,
            )
            for field in ("nozzle", "bed"):
                s[field] = data[field]
                s[field + "_range"] = [data[field], data[field]]
            try:
                box.validate(s, 1)
            except Exception:
                abort(400, "Check brand, product name and temperature limits.")
            key = uuid.uuid4().hex
            with (ROOT / "library" / (key + ".json")).open("x") as out:
                json.dump(s, out, indent=2)
            return jsonify(key=key)
        return abort(404)


import multi88

multi88.install(app, job, summary, guard)
import v6monitor

v6monitor.install(app)
import hardware
import preferences
import setup_checks
import setup_state
import components
import health

hardware.install(app, lambda: ROOT, guard)
preferences.install(app, lambda: ROOT)
setup_state.install(app, lambda: ROOT)
components.install(app)
setup_checks.install(app)
health.install(app, lambda: ROOT, v6monitor.snapshot)
from v61 import vision

vision.routes(app)
import control69

control69.install(app)
from v62 import local as approvals

approvals.install(app)
from v65 import runs

runs.install(app)
from v66 import review66

review66.install(app, ROOT, job, summary, guard)
jobs91.install(app, ROOT, job, summary, guard, run)
if __name__ == "__main__":
    server = create_server(
        app,
        host="127.0.0.1",
        port=8766,
        threads=5,
        max_request_body_size=limit + 1024,
        channel_timeout=960,
    )
    print(f"Open {ORIGIN}/#{KEY} in a local browser. Keep this temporary URL private.", flush=True)

    def watch():
        sys.stdin.buffer.read()
        with guard:
            os._exit(0)

    threading.Thread(target=watch, daemon=True).start()
    server.run()
