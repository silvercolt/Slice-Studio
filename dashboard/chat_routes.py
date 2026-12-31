"""Per-origin authenticated chat boundary. No printer command or arbitrary proxy endpoint."""

import hashlib
import json
import os

from flask import Response, abort
from werkzeug.exceptions import HTTPException

import fleet
import fleet_status
import hardware
import identity
import target_scope
from chat_access import DENIED, Grants
from route_guards import exclusive

TARGET = {"printer", "grant"}
PREPARATION = TARGET | {"request", "job", "slot", "profile", "revision"}
LIMIT = 64 * 1024 * 1024


def saved_models(studio):
    files = studio.ROOT.joinpath("jobs").glob("*/report.json")
    jobs = []
    for path in sorted(files, key=lambda p: p.lstat().st_mtime, reverse=True)[:40]:
        try:
            job = studio.job(path.parent.name)
            item = studio.summary(job)
            if (
                not item.get("multi")
                and (job / "input.stl").is_file()
                and not (job / "input.stl").is_symlink()
            ):
                jobs.append(dict(id=job.name, name=str(item["name"])[:150]))
        except (HTTPException, OSError, ValueError, TypeError, KeyError, IndexError):
            continue
    return jobs


def profile(item):
    if item is None:
        return None
    return {k: item[k] for k in ("digest", "revision", "profile", "nozzle", "diameter", "plate")}


def status(studio):
    printer = fleet.local(fleet.registry(studio.ROOT))
    base = os.environ["STUDIO_FLEET_STATUS"]
    try:
        data = fleet_status.query(fleet_status.location(base, printer) / "overview.json")
        fleet_status.validate(data, printer)
        active = fleet_status.active_job(data)
        observed, mode = int(data["checked"]), data["mode"]
    except fleet_status.UNAVAILABLE:
        observed, mode, active = None, "unknown", {}
    return dict(
        printer=printer["id"],
        label=printer["label"],
        mode=mode,
        observed=observed,
        job=active.get("job"),
        name=active.get("name"),
        progress=active.get("progress"),
        hardware=profile(hardware.preview(studio.ROOT)),
        jobs=saved_models(studio),
    )


def source(studio, data):
    path = studio.job(data["job"])
    report = studio.read(path / "report.json")
    model = path / "input.stl"
    if (
        report.get("multi")
        or model.is_symlink()
        or not model.is_file()
        or not 84 <= model.stat().st_size <= LIMIT
    ):
        abort(409)
    with model.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    if report.get("input_sha256") != checksum:
        abort(409)
    return model, checksum


def verify_result(studio, result, checksum, spool, item):
    output = json.loads(result.split("\n", 1)[1])
    job = studio.job(output["job"])
    report = studio.read(job / "report.json")
    if report != output or report["printer"] != identity.printer_id(studio.ROOT):
        abort(409)
    if report["input_sha256"] != checksum or report["spool"] != spool or report["hardware"] != item:
        abort(409)
    return job, report


def require_idle(studio):
    printer = fleet.local(fleet.registry(studio.ROOT))
    state = fleet_status.card(os.environ["STUDIO_FLEET_STATUS"], printer)
    if state["mode"] not in {"standby", "idle", "complete", "completed", "cancelled"}:
        abort(409)


def prepare(studio, grants, data, token):
    slot = data["slot"]
    if type(slot) is not int or slot not in range(1, 5) or type(data["revision"]) is not int:
        abort(400)
    entry = grants.authorize(data, token, True)
    with exclusive(studio.guard, "Busy"), hardware.lock(studio.ROOT):
        item = hardware.current(studio.ROOT)
        if data["profile"] != item["digest"] or data["revision"] != item["revision"]:
            abort(409)
        model, checksum = source(studio, data)
        spool = studio.box.profile(slot)
        item = hardware.describe(studio.ROOT, [spool])
        require_idle(studio)
        grants.reserve(entry, data["request"])
        result = studio.run(
            [
                "--stl",
                str(model),
                "--slot",
                str(slot),
                "--model-name=Chat preparation",
                "--delegation",
                entry.grant,
                data["request"],
            ]
        )
        job, report = verify_result(studio, result, checksum, spool, item)
        record = dict(
            grant=entry.grant, request=data["request"], job=job.name, hash=report["sha256"]
        )
        if report.get("delegation") != record:
            abort(409)
        grants.authorize(data, token, True)
        require_idle(studio)
        studio.run(["--stage", job.name])
        grants.complete(entry, record)
        return dict(
            printer=data["printer"],
            job=job.name,
            hash=report["sha256"],
            hardware=profile(item),
            review="/?review=" + job.name,
            material=spool["box_material"],
        )


def validate(req):
    if not req.is_secure or req.method != "POST" or req.query_string:
        abort(403)
    if any(name in req.headers for name in ("Origin", "Cookie", "X-Session", "Sec-Fetch-Site")):
        abort(403)
    if (
        req.content_type != "application/json"
        or not req.content_length
        or req.content_length > 2048
    ):
        abort(400)
    auth = req.authorization
    if not auth or auth.type != "bearer" or not auth.token:
        abort(403)
    data = req.get_json()
    if not isinstance(data, dict):
        abort(400)
    return data, auth.token


def dispatch(studio, grants, req):
    data, token = validate(req)
    if req.path == "/chat/pair" and not data:
        return grants.pair(token)
    if req.path == "/chat/status" and set(data) == TARGET:
        grants.authorize(data, token)
        result = status(studio)
        grants.authorize(data, token)
        return result
    if req.path == "/chat/prepare" and set(data) == PREPARATION:
        result = prepare(studio, grants, data, token)
        grants.authorize(data, token, True)
        return result
    return abort(400)


def respond(studio, req):
    code = 200
    try:
        grants = studio.app.extensions.get("chat_access")
        if not grants:
            abort(403)
        result = dispatch(studio, grants, req)
    except HTTPException as exc:
        code = exc.code
        result = dict(
            error=DENIED if code == 403 else "Check destination, saved jobs and request details."
        )
    except Exception:
        code = 503
        result = dict(error="Chat service unavailable. Reconcile in Studio before retrying.")
    return Response(
        json.dumps(result),
        status=code,
        mimetype="application/json",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


def install(studio):
    if target_scope.printer() and os.getenv("STUDIO_FLEET"):
        grants = Grants(studio.ROOT)
        studio.app.extensions["chat_access"] = grants
        studio.app.post("/api/chat/access")(grants.manage)
