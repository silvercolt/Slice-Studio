"""Slice Studio job lineage, retained run evidence and guarded restaging."""

from route_guards import exclusive
import hashlib
import io
import json
import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path
import studio_config as config
from urllib.parse import quote

import learning70
import printer_copy
import multi88
import hardware
from dashboard import identity as devices
import previews91
import v6monitor
from flask import abort, jsonify, request, send_file
from v65 import runs
from v66 import review66 as review

import tracking67


def read(p):
    return json.loads(p.read_text()) if p.is_file() else {}


def identity(x):
    return hashlib.sha256(
        json.dumps([x["job_id"], x["start_time"], x["filename"]]).encode()
    ).hexdigest()


def record_key(key):
    if not isinstance(key, str) or not re.fullmatch(r"[a-f0-9]{32}|s?[a-f0-9]{64}", key):
        abort(404)
    prefix = "s" if key.startswith("s") else ""
    return prefix + bytes.fromhex(key.removeprefix("s")).hex()


def archived(root, key):
    return (root / "deleted91" / record_key(key)).is_file()


def origin(p):
    return read(p / "lineage91.json").get("root", p.name)


def require_new(name):
    log, _ = review.history()
    if any(x["filename"].removeprefix(".cache/") == name for x in log):
        abort(409, "Already used for a print. Restage from Jobs to print again.")


def evidence(x):
    import v61.vision as vision

    token = identity(x)
    j = runs.summary(x)
    end = j["at"] or time.time()
    report = runs.details(dict(j, at=end), v6monitor.snapshot(), request.is_secure)
    events = [dict(at=j["start"], text="Print started", kind="start")]
    for e in report["events"]:
        events.append(dict(at=e["at"], text=e["text"], kind="printer"))
    photos = []
    for a in report["alerts"]:
        events.append(dict(at=a["at"], text=a["title"], kind="alert"))
        if a["image"] and a["key"]:
            photos.append((a["at"], "/alerts/" + a["key"] + "/photo.jpg"))
    checks = {}
    for path in [
        vision.DIR / "checks69.previous",
        vision.DIR / "checks69.jsonl",
        vision.DIR / "runs91" / (token + ".jsonl"),
    ]:
        if not path.is_file():
            continue
        with path.open() as src:
            for line in src:
                try:
                    row = json.loads(line)
                    if row.get("job") == token:
                        checks[row["at"]] = row
                except (ValueError, KeyError):
                    continue
    latest = vision.DIR / "runs91" / (token + ".jpg")
    if latest.is_file():
        photos.append((latest.stat().st_mtime, "/api/jobs91/frame/" + token))
    with learning70.db() as c:
        for row in c.execute(
            "SELECT id,ts,layer,label,reason,pic IS NOT NULL FROM samples WHERE job=?",
            (token,),
        ):
            k, t, layer, label, reason, pic = row
            if pic:
                photos.append((t, "/api/learning/" + str(k) + "/photo"))
            if label or t not in checks:
                events.append(
                    dict(
                        at=t,
                        text=("Reviewed: " + label if label else reason),
                        layer=layer,
                        kind="review" if label else "sample",
                    )
                )
    for t, r in sorted(checks.items()):
        status = r.get("status") or "Monitoring"
        warn = bool(r.get("streak")) or "detection" in status.lower()
        text = status + (" · " + str(r.get("kind") or "possible defect") if warn else "")
        if r.get("score") is not None:
            text += " · score %.2f" % r["score"]
        events.append(
            dict(at=t, text=text, layer=r.get("layer"), kind="detection" if warn else "check")
        )
    events.append(dict(at=end, text=j["status"].replace("_", " ").capitalize(), kind="end"))
    return dict(
        events=sorted(events, key=lambda e: e["at"]), photos=sorted(photos), checks=len(checks)
    )


def source_job(name):
    tracked = tracking67.info(name)
    jid = tracked["job"] if tracked else None
    match = review.JOB.fullmatch(name)
    if match:
        jid = match[5]
    return jid


def verified_source(jobs, jid, info, name):
    if jid:
        p = jobs / jid
        rc = read(p / "receipt66.json")
        size = rc.get("size_bytes") if rc.get("filename") == name else None
        if info.get("size") and info["size"] not in (
            size,
            read(p / "report.json").get("bytes"),
        ):
            jid = None
    return jid


def local_copies(jobs, p, expected):
    if (
        p.parent != jobs
        or jobs.is_symlink()
        or p.is_symlink()
        or not re.fullmatch("[0-9a-f]{32}", p.name)
        or not p.is_dir()
        or review.STAGE.is_symlink()
        or not shutil.rmtree.avoids_symlink_attacks
    ):
        abort(409, "Cannot safely remove this job.")
    files = []
    for f in review.STAGE.glob("*.gcode"):
        if not review.is_gcode(f.name) or source_job(f.name) != p.name:
            continue
        if not review.usable(f) or review.digest(f) != expected:
            abort(409, "Staged copy changed. Check files before deleting.")
        files.append(f)
    return files


def remove_local(root, key, files, job=None):
    folder = root / "deleted91"
    folder.mkdir(exist_ok=True)
    if folder.is_symlink():
        abort(409, "Invalid history directory.")
    # Keep an empty marker for printer history, never a copy of the payload.
    marker = folder / record_key(key)
    with marker.open("xb"):
        pass
    try:
        for f in files:
            f.unlink()
        if job is not None:
            shutil.rmtree(job)
    except OSError:
        marker.unlink()
        raise
    return jsonify(deleted=True)


class JobRoutes:
    """Job history, evidence and mutations with a cache scoped to one dashboard."""

    def __init__(self, root, job, summary, guard, run, original):
        self.root = root
        self.job = job
        self.summary = summary
        self.guard = guard
        self.run = run
        self.original = original
        self.jobs = root / "jobs"
        self.cache = {}
        self.copies = printer_copy.Reviews()

    def library(self):
        rows = []
        for j in self.original().get_json():
            if archived(self.root, j["id"]):
                continue
            if re.fullmatch("[a-f0-9]{32}", j["id"]):
                p = self.jobs / j["id"]
                rc = read(p / "receipt66.json")
                j.update(
                    family=origin(p),
                    upload=rc.get("filename"),
                    pending=bool(rc.get("pending")),
                    restaged=(p / "lineage91.json").exists(),
                    model=review.usable(p / "input.stl"),
                )
            rows.append(j)
        return jsonify(rows)

    def past(self):
        log, names = review.history()
        items = []
        for x in log:
            name = x["filename"].removeprefix(".cache/")
            key = identity(x)
            if archived(self.root, key):
                continue
            info = review.press(x)
            r = runs.summary(x)
            jid = source_job(name)
            if jid and archived(self.root, jid):
                continue
            jid = verified_source(self.jobs, jid, info, name)
            file = review.candidate(x, names)
            self.cache[key] = x
            items.append(
                dict(
                    key91=key,
                    source=jid,
                    printed=r["id"],
                    name=r["name"],
                    original=name,
                    originalSize=info.get("size"),
                    status=r["status"],
                    at=r["at"] or r["start"],
                    start=r["start"],
                    seconds=round(r["duration"] or 0),
                    meta={
                        k: info.get(k)
                        for k in (
                            "slicer",
                            "slicer_version",
                            "object_height",
                            "layer_height",
                            "nozzle_diameter",
                            "filament_type",
                            "preset_colours",
                            "filament_weight_total",
                            "estimated_time",
                        )
                    },
                    raw="r" + r["id"] if file else None,
                    unavailable=not file,
                )
            )
        return jsonify(items)

    def history_row(self, token):
        if token not in self.cache:
            self.past()
        if token not in self.cache or archived(self.root, token):
            abort(404)
        return self.cache[token]

    def run91(self, token):
        return jsonify(evidence(self.history_row(token)))

    def frame91(self, token):
        token = identity(self.history_row(token))
        return send_file(
            config.vision_state(self.root / "dashboard/v61") / "runs91" / (token + ".jpg"),
            mimetype="image/jpeg",
        )

    def thumb91(self, key):
        if re.fullmatch("[a-f0-9]{32}", key):
            p = self.job(key)
            with review.rawfile(p / "output.gcode") as src:
                images = previews91.pictures(p, src.read(524288))
            return send_file(io.BytesIO(images[272]), mimetype="image/png")
        if re.fullmatch("s[a-f0-9]{64}", key):
            for f in review.stagefiles():
                if review.tag(f) == key:
                    with review.rawfile(f) as src:
                        imgs = previews91.extract(src.read(524288))
                    if imgs:
                        return send_file(io.BytesIO(imgs[max(imgs)]), mimetype="image/png")
            abort(404)
        x = self.history_row(key)
        for t in sorted(
            review.press(x).get("thumbnails") or [], key=lambda t: abs(t["width"] - 272)
        ):
            path = t.get("relative_path", "").split("/gcodes/")[-1]
            if ".." in path.split("/") or not re.fullmatch(
                r"(?:\.cache/)?\.thumbs/[^/]+\.png", path
            ):
                continue
            try:
                with review.box.client.open(
                    review.box.BASE + "/server/files/gcodes/" + quote(path, safe="/"), timeout=4
                ) as src:
                    data = src.read(1048577)
                if data.startswith(b"\x89PNG") and len(data) <= 1048576:
                    return send_file(io.BytesIO(data), mimetype="image/png")
            except OSError:
                continue
        return abort(404)

    def change91(self, key, action):
        key = record_key(key)
        if action not in ("restage", "delete", "review-delete"):
            abort(404)
        data = request.get_json()
        if not isinstance(data, dict) or data.get("confirmed") is not True:
            abort(400)
        with exclusive(self.guard, "Another operation is running."), hardware.lock(self.root):
            try:
                log, _ = review.history()
                return self.apply_change(key, action, data, log)
            except (ValueError, KeyError, OSError, TypeError):
                return abort(
                    409,
                    "Could not confirm removal or staging. Refresh Jobs and check files before retrying.",
                )

    def apply_change(self, key, action, data, log):
        if action == "delete" and data.get("removeLocal") is not True:
            abort(409, "Reload Jobs to confirm permanent deletion.")
        if len(key) == 32:
            p, j = self.checked_source(key, data.get("hash"), log)
            if action == "restage":
                return self.restage(p, j, key)
            if action == "review-delete":
                return self.copies.preview(p, j)
            files = local_copies(self.jobs, p, read(p / "receipt66.json").get("sha256", j["hash"]))
            if data.get("printer") is not None:
                self.copies.remove(p, j, data["printer"])
            return remove_local(self.root, key, files, p)
        if action != "delete" or data.get("printer") is not None:
            abort(409, "Reimport the model to create a verified slice.")
        if key.startswith("s"):
            return self.remove_raw(key, data.get("hash"), log)
        if self.history_row(key)["status"] == "in_progress":
            abort(409, "Print in progress.")
        return remove_local(self.root, key, [])

    def remove_raw(self, key, expected, log):
        f = next((f for f in review.stagefiles() if review.tag(f) == key), None)
        if not f:
            abort(404)
        if (
            review.STAGE.is_symlink()
            or review.digest(f) != expected
            or any(
                x["status"] == "in_progress" and x["filename"].removeprefix(".cache/") == f.name
                for x in log
            )
        ):
            abort(409, "Staged file changed or in use.")
        jid = source_job(f.name)
        if jid and (self.jobs / jid).exists():
            abort(409, "Remove the verified source job instead.")
        f.unlink()
        return jsonify(deleted=True)

    def restage(self, p, j, key):
        device = devices.printer_id(self.root)
        if not devices.owns(p, device):
            abort(409, "Printer ownership mismatch.")
        hardware.require_match(self.root, p)
        if not (j["multi"] or j["spool"]):
            abort(409, "Slice again with a Box slot selected.")
        if shutil.disk_usage(self.root).free < 1300 * 1024**2:
            abort(409, "Insufficient storage.")
        target = self.jobs / uuid.uuid4().hex
        report = read(p / "report.json")
        multi88.checked(p / "input.stl", report["input_sha256"])
        multi88.checked(p / "output.gcode", j["hash"])
        with tempfile.TemporaryDirectory(dir=self.root) as tmp:
            d = Path(tmp) / target.name
            d.mkdir()
            for name in [
                "input.stl",
                "output.gcode",
                "result.json",
                "dashboard.json",
                "source.3mf",
                "project.3mf",
                "presets/process.json",
                "hardware.json",
            ]:
                f = p / name
                if f.is_file() and not f.is_symlink():
                    (d / name).parent.mkdir(exist_ok=True)
                    shutil.copyfile(f, d / name)
            if not j["multi"]:
                f = d / "output.gcode"
                raw = previews91.attach(p, f.read_bytes())
                f.write_bytes(raw)
                report.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
            devices.create(d / "printer.json", device)
            report["printer"] = device
            report["job"] = target.name
            multi88.write(d / "report.json", report)
            multi88.write(d / "lineage91.json", dict(root=origin(p), parent=key, at=time.time()))
            if j["multi"]:
                multi88.stage(d, j["hash"])
            d.rename(target)
            if not j["multi"]:
                try:
                    self.run(["--stage", target.name])
                except Exception:
                    target.rename(d)
                    raise
        return jsonify(id=target.name)

    def checked_source(self, key, expected, log):
        p = self.job(key)
        j = self.summary(p)
        if expected != j["hash"]:
            abort(409, "Slice changed. Refresh Jobs.")
        if read(p / "receipt66.json").get("pending"):
            abort(409, "Resolve the pending upload first.")
        for x in log:
            if (
                x["status"] == "in_progress"
                and source_job(x["filename"].removeprefix(".cache/")) == key
            ):
                abort(409, "Print in progress.")
        return p, j


def install(app, root, job, summary, guard, run):
    routes = JobRoutes(root, job, summary, guard, run, app.view_functions["history"])
    app.view_functions["history"] = routes.library
    app.view_functions["past66"] = routes.past
    app.get("/api/jobs91/run/<token>")(routes.run91)
    app.get("/api/jobs91/frame/<token>")(routes.frame91)
    app.get("/api/jobs91/thumb/<key>")(routes.thumb91)
    app.post("/api/jobs91/<key>/<action>")(routes.change91)
