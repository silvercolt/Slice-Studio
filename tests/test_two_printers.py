"""Process-isolated printer rehearsal. Only synthetic files and local queues are used."""

from concurrent.futures import ProcessPoolExecutor
import json
import multiprocessing
import os
import time

from dashboard import identity
import fleet_status
import hardware
import target_scope
import tracking67

PRINTERS = ("1" * 32, "2" * 32)
JOB = "c" * 32


def verify_chat(root, device, mode, progress):
    """Use actual per-process registration, grant and summary readers in the simulator."""
    import secrets
    from types import SimpleNamespace
    import chat_routes
    import chat_access
    from flask import Flask
    from werkzeug.wrappers import Request
    import studio_config

    app = Flask(__name__)
    local = SimpleNamespace(app=app, ROOT=root)
    chat_routes.install(local)
    grants = app.extensions["chat_access"]
    code = secrets.token_hex(32)
    grants.add(
        dict(printer=device, client="Rehearsal", scope="read", code=chat_access.digest(code)),
        chat_access.binding(root),
    )
    grant = grants.pair(code)

    def status(target):
        req = Request.from_values(
            path="/chat/status",
            base_url=studio_config.ORIGIN,
            method="POST",
            json={"printer": target, "grant": grant["grant"]},
            headers={"Authorization": "Bearer " + grant["token"]},
        )
        return chat_routes.respond(local, req)

    other = PRINTERS[1 - PRINTERS.index(device)]
    assert status(other).status_code == 403
    result = status(device)
    assert result.status_code == 200
    assert result.json["printer"] == device
    assert result.json["label"] == "Printer " + device[0]
    assert result.json["mode"] == mode
    assert result.json["progress"] == progress
    local.app = Flask(__name__)
    chat_routes.install(local)
    assert status(device).status_code == 403
    return result.json["job"]


def simulate(site, device, mode, progress):
    import studio_config

    root = site / device
    os.environ.update(
        STUDIO_FLEET=str(site / "fleet.json"),
        STUDIO_FLEET_STATUS=str(site / "exchange"),
        STUDIO_PRINTER_ID=device,
        STUDIO_BINDING_REVISION="1",
        MOONRAKER_URL=f"http://p{device[0]}:7125",
        CAMERA_BASE=f"http://p{device[0]}:10088",
    )
    studio_config.ORIGIN = f"https://p{device[0]}:8766"
    fleet_status.ROOT = root
    fleet_status.binding.cache_clear()
    assert identity.printer_id(root) == device
    assert target_scope.require_enabled() == 1
    job = root / "jobs" / JOB
    job.mkdir(parents=True, exist_ok=True)
    identity.create(job / "printer.json", device)
    if mode == "printing" and not (job / "hardware.json").exists():
        (job / "hardware.json").write_text(json.dumps(hardware.current(root)))
    assert identity.owns(job, device)
    assert not identity.owns(job, PRINTERS[1 - PRINTERS.index(device)])
    tracking67.STAGE = root / "staging"
    tracking67.INDEX = tracking67.STAGE / ".print-details.json"
    if mode == "printing" and not tracking67.INDEX.exists():
        tracking67.publish(f"plus4-s1-v0-f7-c2-{JOB}.gcode", device.encode(), "Shared model", [])
    fleet_status.publish(
        dict(
            online=mode != "offline",
            mode=mode,
            progress=progress,
            checked=time.time(),
            controlId="3" * 64,
            name="Shared model",
            alerts={},
        )
    )
    chat_job = verify_chat(root, device, mode, progress)
    return fleet_status.alert_title("Fixture"), target_scope.binding(), chat_job


def test_simultaneous_printers(tmp_path):
    rows = []
    for device in PRINTERS:
        row = dict(
            id=device,
            label="Printer " + device[0],
            hostname="p" + device[0],
            revision=1,
            origin=f"https://p{device[0]}:8766",
        )
        rows.append(row)
        path = tmp_path / "exchange" / device
        path.mkdir(parents=True)
        (path / "registration.json").write_text(
            json.dumps(dict(row, schema=1, enabled=True, version=1))
        )
        (tmp_path / device / "staging").mkdir(parents=True)
    (tmp_path / "fleet.json").write_text(json.dumps(dict(schema=1, printers=rows)))

    def cards():
        return [fleet_status.card(tmp_path / "exchange", dict(row, enabled=True)) for row in rows]

    with ProcessPoolExecutor(
        max_workers=2, mp_context=multiprocessing.get_context("spawn")
    ) as pool:
        pending = [
            pool.submit(simulate, tmp_path, d, "printing", n)
            for d, n in zip(PRINTERS, (12, 64), strict=True)
        ]
        first, second = [result.result(timeout=30) for result in pending]
        assert first[0] != second[0] and first[1] != second[1]
        a, b = cards()
        assert a["job"] != b["job"]
        assert (first[2], second[2]) == (a["job"], b["job"])
        assert [a["progress"], b["progress"]] == [12, 64]
        pool.submit(simulate, tmp_path, PRINTERS[0], "offline", None).result(timeout=30)
        pool.submit(simulate, tmp_path, PRINTERS[1], "printing", 71).result(timeout=30)
        lost, active = cards()
        assert lost["mode"] == "offline" and "job" not in lost
        assert active["job"] == b["job"] and active["progress"] == 71
    for device in PRINTERS:
        staged = list((tmp_path / device / "staging").glob("*.gcode"))
        assert len(staged) == 1 and staged[0].read_text() == device
