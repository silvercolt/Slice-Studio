"""Local only. Run inside qidi-mcp over docker exec. No public tool issues approvals."""

import asyncio
import base64
import hashlib
import json
import os
import re
import secrets
import sys
import tempfile
import time

import server as m


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def validate(name, action):
    require(action in ("start", "resume"), "Invalid action")
    base = name.removeprefix(".cache/") if action == "resume" else name
    registered = m.tracking.record(base)
    if registered:
        return base, base, m.tracking.details(base)["slot"]
    match = re.fullmatch(
        r"(?:[A-Za-z0-9][A-Za-z0-9-]{0,55}__)?mcp-[0-9a-f]{32}-(plus4-s([1-4])-v[01]-f(?:6|7|39)-c[0-9]{1,2}-[0-9a-f]{32}\.gcode)",
        base,
    )
    require(match, "Select a Slice Studio Box upload")
    return base, match[1], int(match[2])


async def review(name, action):
    base, staged, slot = validate(name, action)
    position = None
    if action == "start":
        data = await m.v3b_start_checks(name)
    else:
        job = await m.v3b_job()
        m.v3b_check_job(job, "resume", name)
        await m.v3b_check_filament()
        position = [job["file_position"], job["file_size"]]
        await m.v42_check(base)
        require(all(type(x) is int and x >= 0 for x in position), "Paused position uncertain")
        data = await m.validate_print_file(base)
        require(
            data.get("metadata_available")
            and not data.get("metadata_fields_missing")
            and not data.get("cautions"),
            "Incomplete metadata",
        )
    f, size = m.v3_open_staged(staged)
    with f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    fp = await m.v3b_fingerprint(name)
    require(fp["sha256"] == digest and fp["size"] == size, "File differs from staged export")
    d = data["metadata"]
    result = dict(
        filename=name,
        action=action,
        slot=slot,
        position=position,
        fingerprint=fp,
        material=d.get("filament_name"),
        nozzle=d.get("nozzle_diameter"),
        hotend=d.get("first_layer_extr_temp"),
        bed=d.get("first_layer_bed_temp"),
        seconds=d.get("estimated_time"),
        cautions=data.get("cautions", []),
    )
    tools = (m.tracking.record(base) or {}).get("tools89")
    if tools:
        result.update(tools89=tools)
    return result


LOWER74 = "Print blocked: Lower camera view changed. Inspect the entire bed and remove parts and debris. Do not start."


def sha74(raw):
    return hashlib.sha256(raw).hexdigest()


async def idle74():
    job = await m.v3b_job()
    require(
        job["state"] in ("standby", "complete", "cancelled")
        and not job["active"]
        and not job["paused"]
        and not job["failed_components"]
        and not job["warnings"],
        "Wait for a healthy idle printer.",
    )
    state = (await m.query_objects(["idle_timeout", "box_extras"]))["status"]
    require(
        state["idle_timeout"]["state"] in ("Idle", "Ready")
        and state["box_extras"]["box_button_state"] == 0,
        "Wait for printer motion and filament changes to finish.",
    )
    return job


async def frames74(previous=()):
    a = await m.v3c_frame()
    await asyncio.sleep(0.65)
    b = await m.v3c_frame()
    require(
        a != b and not set(previous).intersection([sha74(a), sha74(b)]),
        "Repeated frame. Check the camera and retry.",
    )
    m.v64_match(m.v3c_decode(a), [m.v3c_decode(a), m.v3c_decode(b)])
    return a, b


async def candidate74():
    job = await idle74()
    old, raw = m.reference74()
    a, b = await frames74([old])
    for x in (a, b):
        try:
            m.v64_match(m.v3c_decode(raw), [m.v3c_decode(x)] * 2)
        except ValueError as exc:
            require(
                "Print blocked: " + str(exc) == LOWER74,
                "Camera changed again. Recheck the printer.",
            )
        else:
            raise ValueError("Camera view changed during inspection. Retry the check.")
    require(job == await idle74(), "Printer changed during review.")
    return dict(old=old, frames=[sha74(a), sha74(b)], image=base64.b64encode(a).decode(), job=job)


def save74(path, data):
    with tempfile.NamedTemporaryFile(dir=m.PLATE74, delete=False) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


async def refresh74(c, until):
    require(await idle74() == c["job"], "Printer changed. Review again.")
    prior, raw = m.reference74()
    require(prior == c["old"], "Reference changed. Review again.")
    approved = base64.b64decode(c["image"], validate=True)
    key = sha74(approved)
    require(key == c["frames"][0], "Inspection image changed.")
    a, b = await frames74(c["frames"] + [prior])
    m.v64_match(m.v3c_decode(approved), [m.v3c_decode(a), m.v3c_decode(b)])
    require(
        await idle74() == c["job"] and time.time() < until, "Printer changed or inspection expired."
    )
    with m.v3b_local_lock() as grant:
        require(m.reference74()[0] == prior, "Reference changed. Review again.")
        require(
            not grant.exists() or json.loads(grant.read_text())["expires"] < time.time(),
            "An approval is pending. Wait for it to expire.",
        )
        save74(m.PLATE74 / prior, raw)
        save74(m.PLATE74 / key, approved)
        save74(m.PLATE74 / "previous", prior.encode())
        save74(m.PLATE74 / "current", key.encode())
    return key


async def send_export(a):
    staged = a["staged"]
    name = "mcp-" + "0" * 32 + "-" + staged
    if m.tracking.record(staged):
        name = staged
    validate(name, "start")
    require(
        re.fullmatch("[a-f0-9]{64}", a["hash"]) and a["confirmed"] is True,
        "Confirm the staged export first.",
    )
    await m.v42_check(name)
    remote = await m.moonraker_get("/server/files/list?root=gcodes")
    require(
        not any(
            (r.get("path") == staged or r.get("path", "").endswith("-" + staged)) for r in remote
        ),
        "Upload already exists. Check Monitor before another upload.",
    )
    if a.get("tools89") is not None:
        require(
            (m.tracking.record(staged) or {}).get("tools89") == a["tools89"],
            "Tool registration differs. Refresh the staged slice.",
        )
    result = await m.upload_checked66(staged, a["hash"])
    require(
        result.get("verified") is True
        and result["sha256"] == a["hash"]
        and not result["print_queued"]
        and not result["print_started"],
        "Upload outcome uncertain. Inspect files before retrying.",
    )
    fp = await m.v3b_fingerprint(result["filename"])
    require(
        fp["sha256"] == a["hash"] and fp["size"] == result["size_bytes"],
        "Uploaded file verification failed. Inspect the printer.",
    )
    return result


async def inspect_plate():
    job = await m.v3b_job()
    require(
        job["state"] in ("standby", "complete", "cancelled")
        and not job["active"]
        and not job["paused"],
        "Plate checks require an idle printer.",
    )
    plate = await m.check_build_plate()
    require(await m.v3b_job() == job, "Printer changed state during the check.")
    ok = plate.get("version") == "6.4" and plate.get("matches_reference") is True
    return dict(
        at=int(time.time()),
        match=ok,
        reason="" if ok else plate.get("blocker", "V6.4 camera check unavailable."),
    )


async def paused_file():
    job = await m.v3b_job()
    m.v3b_check_job(job, "resume", job["filename"])
    validate(job["filename"], "resume")
    return dict(filename=job["filename"])


async def recent_files():
    rows = await m.moonraker_get("/server/files/list?root=gcodes")
    out = []
    for row in sorted(rows, key=lambda r: r.get("modified") or 0, reverse=True):
        try:
            validate(row["path"], "start")
        except ValueError:
            continue
        out.append(row["path"])
    return dict(files=out[:10])


async def prepare_review(a):
    candidate = None
    if a["action"] == "start":
        validate(a["filename"], "start")
        try:
            await m.v3c_require()
        except ValueError as exc:
            if (
                str(exc) != LOWER74
                or a.get("source") != "dashboard"
                or a.get("allowInspection") is not True
            ):
                raise
            candidate = await candidate74()
    r = await review(a["filename"], a["action"])
    if candidate:
        r["inspection74"] = candidate
    r.update(token=secrets.token_hex(24), until=int(time.time()) + (120 if candidate else 300))
    with m.v3b_local_lock() as grant:
        p = grant.parent / ("review-" + r["token"])
        for old in grant.parent.glob("review-*"):
            if old.stat().st_mtime < time.time() - 300:
                old.unlink(missing_ok=True)
        with p.open("x") as f:
            json.dump(r, f)
    if candidate:
        r["inspection74"] = {"image": candidate["image"], "digest": candidate["frames"][0]}
    return r


def consume_review(a, direct):
    """Consume the one-use token under lock before rechecking the printer."""
    token = a["token"]
    require(re.fullmatch("[a-f0-9]{48}", token), "Invalid review")
    with m.v3b_local_lock() as grant:
        p = grant.parent / ("review-" + token)
        require(p.is_file(), "Review expired or consumed")
        r = json.loads(p.read_text())
        p.unlink()
    until = r.pop("until")
    r.pop("token")
    require(
        time.time() < until
        and a["sha256"] == r["fingerprint"]["sha256"]
        and a["filename"] == r["filename"]
        and a["action"] == r["action"],
        "Review expired or changed",
    )
    candidate = r.pop("inspection74", None)
    if candidate:
        require(
            direct
            and a.get("replaceReference") is True
            and a.get("imageDigest") == candidate["frames"][0]
            and a.get("removedDebris") is True
            and a.get("checkedFile") is True,
            "Confirm the inspection and the exact reference image.",
        )
    else:
        require(not a.get("replaceReference"), "New inspection required.")
    return r, until, candidate


async def run(a):
    op = a["op"]
    if op == "send66":
        return await send_export(a)
    if op == "plate":
        return await inspect_plate()
    if op == "paused":
        return await paused_file()
    if op == "list":
        return await recent_files()
    if op == "review":
        return await prepare_review(a)
    direct = op == "approve-start"
    if direct:
        require(
            a.get("source") == "dashboard"
            and a.get("action") == "start"
            and a.get("startNow") is True,
            "Click Approve & Start Print in the local dashboard.",
        )
    require(
        (op == "approve" or direct)
        and a.get("inspected") is True
        and a.get("supervising") is True
        and a.get("source") in ["dashboard", "codex"],
        "Explicit supervised approval required",
    )
    r, until, candidate = consume_review(a, direct)
    name, act = r["filename"], r["action"]
    key = None
    require(await review(name, act) == r, "File or printer changed. Inspect again.")
    if candidate:
        import fcntl

        with (m.V3B_DIR / "dashboard-start.lock").open("a") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("Start already in progress.") from None
            key = await refresh74(candidate, until)
    plate = await m.v3c_require() if act == "start" else None
    if candidate:
        require(
            plate["reference_sha256"] == key
            and not set(plate["frame_sha256"]).intersection(candidate["frames"]),
            "Reference or camera changed. Recheck before starting.",
        )
    await m.v42_check(name.removeprefix(".cache/"))
    require(time.time() < until, "Review expired")
    expires = time.time() + m.V3B_TTL
    grant67 = dict(
        plate=plate,
        action=act,
        filename=name,
        fingerprint=r["fingerprint"],
        position=r["position"],
        expires=expires,
        nonce=secrets.token_hex(16),
        source=a["source"],
    )
    if direct:
        grant67.update(direct67=True, expires=min(until, expires))
        # A token is consumed once above. Only this explicit local click can use its grant.
        import fcntl

        with (m.V3B_DIR / "dashboard-start.lock").open("a") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("A start is already in progress. Check Monitor.") from None
            m.v3b_store_grant(grant67)
            try:
                return await m.guarded_start67(name, grant67["nonce"])
            finally:
                with m.v3b_local_lock() as f:
                    if f.exists() and json.loads(f.read_text()).get("nonce") == grant67["nonce"]:
                        f.unlink()
    m.v3b_store_grant(grant67)
    return dict(armed=True, expires=expires, filename=name, action=act)


if __name__ == "__main__":
    try:
        print(json.dumps(asyncio.run(run(json.load(sys.stdin)))))
    except ValueError as exc:
        print(json.dumps(dict(error=str(exc)[:250])))
    except Exception as exc:
        print(json.dumps(dict(error="Check printer and review again. " + type(exc).__name__)))
