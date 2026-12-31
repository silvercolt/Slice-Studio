from route_guards import exclusive, require_lan_session
import logging
import dispatch89


"""Read-only job browser and a distinct, user-confirmed upload route. No start action."""
import hashlib
import io
import json
import hardware
import os
import re
import stat
import time
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

import multi88
from werkzeug.exceptions import BadRequest
from flask import abort, jsonify, request, send_file
from v62 import local

import box42 as box
import tracking67 as tracking

STAGE = Path("/var/opt/qidi-mcp/staging")
MAX = 128 * 1024 * 1024
JOB = re.compile(r"plus4-s([1-4])-v([01])-f(6|7|39)-c([1-9]|1[0-9]|2[0-4])-([0-9a-f]{32})\.gcode")


def usable(f):
    try:
        a = f.lstat()
        return stat.S_ISREG(a.st_mode) and 0 < a.st_size <= MAX
    except OSError:
        return False


def rawfile(f):
    return os.fdopen(os.open(f, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb")


@lru_cache(maxsize=256)
def checked(f, key):
    with rawfile(f) as fp:
        if not stat.S_ISREG(os.fstat(fp.fileno()).st_mode):
            raise ValueError("Not a file")
        return hashlib.file_digest(fp, "sha256").hexdigest()


def digest(f):
    a = f.lstat()
    return checked(f, (a.st_ino, a.st_ctime_ns, a.st_size))


def tag(p):
    return "s" + hashlib.sha256(p.name.encode()).hexdigest()


def is_gcode(name):
    return bool(
        name
        and len(name) <= 380
        and name.lower().endswith(".gcode")
        and not any(ord(c) < 32 or c in "\\/" for c in name)
        and not name.startswith(".")
    )


def visible91(f):
    folder = Path(__file__).resolve().parents[2] / "deleted91"
    if (folder / tag(f)).exists():
        return False
    m = JOB.fullmatch(tracking.lookup(f.name))
    return not m or not (folder / m[5]).exists()


def stagefiles():
    return sorted(
        (f for f in STAGE.glob("*.gcode") if is_gcode(f.name) and usable(f) and visible91(f)),
        key=lambda f: f.stat().st_mtime_ns,
        reverse=True,
    )


def press(j):
    return j.get("metadata") or {}


def history():
    log = []
    while True:
        a = json.loads(box.get("/server/history/list?order=desc&limit=100&start=" + str(len(log))))[
            "result"
        ]
        rows = a["jobs"]
        if not rows or (log and rows[0]["job_id"] == log[0]["job_id"]):
            break
        log.extend(rows)
        if len(rows) < 100:
            break
    files = json.loads(box.get("/server/files/list?root=gcodes"))["result"]
    names = {f["path"]: f for f in files}
    return log, names


def candidate(j, names):
    n = j["filename"]
    base = n.removeprefix(".cache/")
    if not is_gcode(base):
        return None
    for f in (n, base):
        meta = names.get(f)
        if meta and 0 < meta["size"] <= MAX and meta["size"] == press(j).get("size"):
            return meta
    return None


def require_hardware(root, p):
    try:
        hardware.require_match(root, p)
    except (ValueError, TypeError, KeyError, OSError):
        abort(409, "Check hardware and slice again before upload.")


def info(p):
    q = (
        json.loads((p / "presets/process.json").read_text())
        if (p / "presets/process.json").is_file()
        else {}
    )
    return dict(
        brim=q.get("brim_type"),
        width=q.get("brim_width"),
        infill=q.get("sparse_infill_density"),
        pattern=q.get("sparse_infill_pattern"),
        height=q.get("layer_height"),
        walls=q.get("wall_loops"),
    )


def staged_for(p, ref, files):
    for f in files:
        m = JOB.fullmatch(tracking.lookup(f.name))
        if m and m[5] == p.name and digest(f) == ref:
            return f
    return None


def upload_blocker(p, j, state, receipt):
    s = j["spool"]
    block = ""
    if receipt.exists():
        block = "An upload is pending or unconfirmed. Check the printer files before retrying."
    elif not usable(p / "output.gcode") or digest(p / "output.gcode") != j["hash"]:
        block = "Saved G-code changed. Review a new slice."
    elif state is None:
        block = "The Box is unavailable. Check the connection and select Staged to refresh."
    elif not state[2][s["slot"]]["configured"]:
        block = (
            "Check the spool and feeder in slot " + str(s["slot"]) + ". Select Staged to refresh."
        )
    elif (
        not state[2][s["slot"]]["assigned_T0"]
        or state[1]["save_variables"]["variables"].get("enable_box") != 1
    ):
        block = (
            "Enable the Box and map T0 to slot " + str(s["slot"]) + ". Select Staged to refresh."
        )
    elif s != box.profile(s["slot"]) or box.plan(s, state):
        block = "The saved material differs from the current slot preset. Restore the correct preset or slice again."
    elif s.get("net_g") and j["grams"] > s["net_g"]:
        block = "This slice exceeds the reel weight."
    return block


class ReviewRoutes:
    """Staged jobs and reviewed transfers for one dashboard installation."""

    def __init__(self, root, job, summary, guard):
        self.job = job
        self.summary = summary
        self.guard = guard
        self.jobs = root / "jobs"

    def describe(self, p, files):
        j = self.summary(p)
        f = staged_for(p, j["hash"], files)
        ws = multi88.staged(p, j)
        j.update(
            staged=bool(f or ws), settings=info(p), stageAt=ws or (f.stat().st_mtime if f else None)
        )
        return j

    def by_file(self, f):
        m = JOB.fullmatch(tracking.lookup(f.name))
        if m:
            try:
                p = self.job(m[5])
                j = self.describe(p, [f])
                if j["staged"] and usable(p / "input.stl"):
                    return j
            except Exception:
                logging.debug("No matching source for the staged item")
        t = f.stat().st_mtime
        return dict(
            id=tag(f), raw=tag(f), hash=digest(f), staged=True, name=f.name, at=t, stageAt=t
        )

    def specific66(self, jid):
        return jsonify(job=self.describe(self.job(jid), stagefiles()))

    def staged84(self):
        # Use the full printer directory, including files uploaded outside the UI.
        paths = {
            x["path"].removeprefix(".cache/")
            for x in json.loads(box.get("/server/files/list?root=gcodes"))["result"]
        }
        rows = []
        try:
            state = box.read()
        except Exception:
            state = None
        rows.extend(dispatch89.pending(self.jobs, self.job, self.describe, state, paths))
        for f in stagefiles():
            if f.name.startswith("MC89-"):
                continue
            m = JOB.fullmatch(tracking.lookup(f.name))
            if not m or f.name in paths or any(n.endswith("-" + f.name) for n in paths):
                continue
            p = self.jobs / m[5]
            if p.is_symlink() or not usable(p / "report.json"):
                continue
            try:
                j = self.describe(p, [f])
                s = j.get("spool")
                if not s or not j["staged"]:
                    continue
                receipt = p / "receipt66.json"
                if receipt.exists() and json.loads(receipt.read_text()).get("filename"):
                    continue
                tracking.confirm(f.name, j["hash"])
                block = upload_blocker(p, j, state, receipt)
                j.update(filename=f.name, blocked=block)
                rows.append(j)
            except (OSError, ValueError, TypeError, KeyError, IndexError):
                rows.append(
                    dict(
                        id=p.name,
                        filename=f.name,
                        settings={},
                        spool=dict(slot=int(m[1])),
                        blocked="Slice details could not be verified. Check the source job and profile.",
                    )
                )
        return jsonify(rows=rows)

    def latest66(self):
        files = stagefiles()
        files = [f for f in files if not f.name.startswith("MC89-")]
        latest = self.by_file(files[0]) if files else None
        cutoff = files[0].stat().st_mtime if files else 0
        for marker in sorted(
            self.jobs.glob("*/workspace-stage.json"), key=lambda f: f.stat().st_mtime, reverse=True
        ):
            if not re.fullmatch("[0-9a-f]{32}", marker.parent.name):
                continue
            try:
                j = self.describe(self.job(marker.parent.name), [])
                if j.get("multi") and (j.get("stageAt") or 0) > cutoff:
                    return jsonify(job=j)
            except (BadRequest, KeyError, ValueError, OSError):
                continue
        return jsonify(job=latest)

    def library66(self):
        fs = stagefiles()
        items = []
        for f in self.jobs.glob("*/report.json"):
            if not re.fullmatch("[0-9a-f]{32}", f.parent.name):
                continue
            try:
                p = self.job(f.parent.name)
                j = self.describe(p, fs)
                if not usable(p / "input.stl"):
                    if not usable(p / "output.gcode"):
                        continue
                    j["raw"] = "j" + j["id"]
                items.append(j)
            except (BadRequest, OSError, ValueError, KeyError, TypeError, IndexError):
                continue
        seen = {j["id"] for j in items if j.get("staged")}
        for f in fs:
            m = JOB.fullmatch(tracking.lookup(f.name))
            if f.name.startswith("MC89-") and m and (self.jobs / m[5] / "report.json").exists():
                continue
            if not m or m[5] not in seen:
                items.append(self.by_file(f))
        return jsonify(sorted(items, key=lambda j: j.get("stageAt") or j["at"], reverse=True))

    def past66(self):
        log, names = history()
        items = []
        for x in log:
            name = x["filename"].removeprefix(".cache/")
            old = dict(
                originalSize=press(x).get("size"),
                name=name.split("/")[-1],
                original=name,
                printed=str(x["job_id"]),
                status=str(x["status"]),
                at=x.get("end_time") or x.get("start_time") or 0,
                seconds=round(x.get("print_duration") or 0),
            )
            m = JOB.fullmatch(tracking.lookup(name))
            if m:
                try:
                    p = self.job(m[5])
                    j = self.describe(p, [])
                    if usable(p / "input.stl") and j["bytes"] == press(x).get("size"):
                        old["name"] = j["name"]
                        items.append(dict(j, **old))
                        continue
                except Exception:
                    logging.debug("Printer history has no retained matching slice")
            file = candidate(x, names)
            if file:
                old["raw"] = "r" + str(x["job_id"])
            else:
                old["unavailable"] = True
            items.append(old)
        return jsonify(items)

    def raw66(self, key):
        data = None
        if re.fullmatch("s[0-9a-f]{64}", key):
            p = next((f for f in stagefiles() if tag(f) == key), None)
            if p:
                with rawfile(p) as fp:
                    data = fp.read(MAX + 1)
        elif re.fullmatch("j[0-9a-f]{32}", key):
            p = self.job(key[1:])
            f = p / "output.gcode"
            if usable(f) and digest(f) == self.summary(p)["hash"]:
                with rawfile(f) as fp:
                    data = fp.read(MAX + 1)
        elif re.fullmatch("r[0-9a-fA-F]{1,16}", key):
            rows, names = history()
            x = next((j for j in rows if str(j["job_id"]) == key[1:]), None)
            target = candidate(x, names) if x else None
            if target:
                with box.client.open(
                    box.BASE + "/server/files/gcodes/" + quote(target["path"], safe="/"), timeout=45
                ) as src:
                    data = src.read(target["size"] + 1)
                if len(data) != target["size"]:
                    abort(409, "Printer file changed size.")
        if not data or len(data) > MAX or b"\x00" in data:
            abort(404, "No readable G-code was retained for this job.")
        return send_file(
            io.BytesIO(data),
            mimetype="application/octet-stream",
            as_attachment=True,
            download_name="view.gcode",
        )

    def status66(self, jid):
        p = self.job(jid)
        j = self.describe(p, stagefiles())
        f = p / "receipt66.json"
        receipt = json.loads(f.read_text()) if f.is_file() else None
        return jsonify(staged=j["staged"], settings=j["settings"], hash=j["hash"], receipt=receipt)

    def map89(self, jid):
        require_lan_session()
        if not request.content_length or request.content_length > 1024:
            abort(400)
        a = request.get_json()
        if not isinstance(a, dict) or a.get("confirmMapping") is not True:
            abort(400)
        with exclusive(self.guard, "Slice Studio is busy."), hardware.lock(self.jobs.parent):
            try:
                p = self.job(jid)
                j = self.summary(p)
                if not j.get("multi") or j["hash"] != a.get("hash"):
                    abort(409, "Reopen the staged project.")
                dispatch89.map_confirmed(p, j, a.get("observed"))
                return jsonify(verified=True)
            except (ValueError, KeyError, TypeError, OSError) as exc:
                return abort(409, str(exc)[:170])

    def send66(self, jid):
        require_lan_session()
        if not request.content_length or request.content_length > 1024:
            abort(400)
        a = request.get_json()
        if not isinstance(a, dict) or a.get("confirmed") is not True:
            abort(400, "Confirm this upload first.")
        with exclusive(self.guard, "Slice Studio is busy."), hardware.lock(self.jobs.parent):
            p = self.job(jid)
            j = self.summary(p)
            require_hardware(self.jobs.parent, p)
            if j["hash"] != a.get("hash"):
                abort(409, "Slice changed. Inspect again.")
            if j.get("multi"):
                try:
                    return jsonify(dispatch89.send(p, j, local.call))
                except (ValueError, KeyError, TypeError, OSError) as exc:
                    abort(409, str(exc)[:170])
            f = staged_for(p, j["hash"], stagefiles())
            if not f:
                abort(409, "A matching staged file is required.")
            import previews91

            with rawfile(f) as src:
                if len(previews91.extract(src.read(524288))) != 2:
                    abort(409, "Restage from Jobs to include a model preview.")
            s = j.get("spool")
            if not s or s != box.profile(s["slot"]):
                abort(409, "Slot settings have changed.")
            if s.get("net_g") and j["grams"] > s["net_g"]:
                abort(409, "Insufficient filament on this reel.")
            ids = box.ids(s)
            if tuple(map(int, JOB.fullmatch(tracking.lookup(f.name)).groups()[:4])) != (
                s["slot"],
                ids["vendor"],
                ids["filament"],
                ids["color"],
            ):
                abort(409, "Staged profile mismatch.")
            try:
                box.verify_slot(s, False)
            except ValueError:
                abort(409, "Check the Box profile and selected tool.")
            state = box.read()[1]
            if (
                state["print_stats"]["state"] not in ("standby", "complete", "cancelled")
                or state["pause_resume"]["is_paused"]
                or state["virtual_sdcard"]["is_active"]
                or state["webhooks"]["state"] != "ready"
            ):
                abort(409, "Wait for the Plus4 to be idle before uploading.")
            dst = p / "receipt66.json"
            try:
                with dst.open("x") as fp:
                    json.dump(dict(pending=True, at=int(time.time())), fp)
            except FileExistsError:
                abort(409, "Check existing upload in Monitor before retrying.")
            result = local.call(dict(op="send66", staged=f.name, hash=j["hash"], confirmed=True))
            if (
                not result.get("verified")
                or result.get("sha256") != j["hash"]
                or result.get("print_started") is not False
                or result.get("print_queued") is not False
            ):
                abort(409, "Upload unconfirmed. Check printer files in Monitor.")
            tmp = dst.with_suffix(".tmp")
            tmp.write_text(json.dumps(result))
            os.replace(tmp, dst)
            return jsonify(result)


def install(app, root, job, summary, guard):
    routes = ReviewRoutes(root, job, summary, guard)
    app.get("/api/review-job/<jid>")(routes.specific66)
    app.get("/api/staged-review")(routes.staged84)
    app.get("/api/staged/latest")(routes.latest66)
    app.view_functions["history"] = routes.library66
    app.get("/api/past66")(routes.past66)
    app.get("/api/toolpath66/<key>")(routes.raw66)
    app.get("/api/staged/<jid>")(routes.status66)
    app.post("/api/staged/<jid>/map-tools")(routes.map89)
    app.post("/api/staged/<jid>/upload")(routes.send66)
