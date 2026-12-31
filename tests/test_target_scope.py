"""P54. Exercise scoped requests without opening a socket to a printer."""

import json
import os
import re
import secrets
import subprocess
import threading
from types import SimpleNamespace

from flask import Flask, jsonify
import pytest

import broker_client
import broker_server
import target_guard
import target_scope
import tracking67
import v6monitor

A = "a" * 32
B = "b" * 32
JOB = "e" * 32
HASH = "d" * 64
FILENAME = "model.gcode"


@pytest.fixture
def named(monkeypatch):
    for key, value in {
        "STUDIO_PRINTER_ID": A,
        "STUDIO_BINDING_REVISION": "1",
        "STUDIO_BROKER": "1",
        "MOONRAKER_URL": "http://192.0.2.1:7125",
        "CAMERA_BASE": "http://192.0.2.1:10088",
        "STUDIO_EXECUTION": "/store/" + A,
    }.items():
        monkeypatch.setenv(key, value)


def test_registration_revocation(named, tmp_path, monkeypatch):
    path = tmp_path / "registration.json"
    monkeypatch.setattr(target_scope, "REGISTRATION", path)
    monkeypatch.setenv("STUDIO_FLEET", "1")
    active = dict(schema=1, id=A, revision=1, version=1, enabled=True)
    path.write_text(json.dumps(active))
    target_scope.require_enabled()
    for delta in [
        dict(schema=2),
        dict(id=B),
        dict(enabled=False),
        dict(revision=2),
        dict(version=0),
        dict(version=True),
    ]:
        path.write_text(json.dumps(dict(active, **delta)))
        with pytest.raises(ValueError):
            broker_server.connector({})
        with pytest.raises(ValueError):
            broker_server.one_shot("slice", JOB, {}, None)
    path.unlink()
    with pytest.raises(ValueError):
        target_scope.require_enabled()


def test_broker_envelope(named, monkeypatch):
    binding = target_scope.binding()
    assert broker_server.parse(f"{binding} slice {JOB}\n".encode()) == ("slice", JOB)
    monkeypatch.setenv("STUDIO_BINDING_REVISION", "2")
    for command in [f"{binding} bridge", "bridge", target_scope.binding()]:
        with pytest.raises(ValueError):
            broker_server.parse((command + "\n").encode())
    assert broker_server.parse(b"status\n") == ("status", "status")
    with pytest.raises(ValueError):
        broker_server.bridge({}, b'{"op":"approve","source":"codex"}')
    monkeypatch.delenv("STUDIO_BROKER")
    with pytest.raises(ValueError):
        broker_client.command("bridge", ["docker"])
    for key in ("", "-q", A + "\n", "a" * 33):
        monkeypatch.setenv("STUDIO_PRINTER_ID", key)
        with pytest.raises(ValueError):
            target_scope.connector_name()


def test_connector_inspection(named, monkeypatch):
    images = {"connector": "sha256:" + HASH}
    instance = "b" * 64
    env = target_scope.expected()
    root = os.environ["STUDIO_EXECUTION"]
    mounts = [
        dict(Type="bind", Source=root + source, Destination=dest, RW=rw)
        for source, dest, rw in [
            ("/staging", "/staging", False),
            ("/plate74", "/app/plate74", True),
            ("/calibration/empty.jpg", "/app/empty.jpg", False),
            ("/calibration/chain.rgb", "/app/chain.rgb", False),
        ]
    ]
    reply = b"a" * 64

    def respond(command, **_):
        if command[1] == "exec":
            assert command[2] == instance
            return SimpleNamespace(stdout=reply, returncode=int(reply == b"waiting"))
        assert command[-1] == "qidi-mcp-" + A
        values = json.dumps([f"{k}={v}" for k, v in env.items()])
        return SimpleNamespace(
            stdout=f"{instance} {images['connector']} true\n{values}\n{json.dumps(mounts)}"
        )

    monkeypatch.setattr(subprocess, "run", respond)
    assert broker_server.one_shot("calibration", None, images, None) == instance.encode() + reply
    reply = b"missing"
    with pytest.raises(ValueError):
        broker_server.one_shot("calibration", None, images, None)
    env["STUDIO_PRINTER_ID"] = B
    with pytest.raises(ValueError):
        broker_server.connector(images)
    env["STUDIO_PRINTER_ID"] = A
    mounts[0]["RW"] = True
    with pytest.raises(ValueError):
        broker_server.connector(images)
    mounts[0]["RW"] = False
    mounts[2:] = [
        dict(Type="bind", Source=root + "/references", Destination="/app/references", RW=False)
    ]
    monkeypatch.setenv("STUDIO_MANAGED_CALIBRATION", "1")
    with pytest.raises(ValueError):
        broker_server.connector_status(images)
    env["STUDIO_MANAGED_CALIBRATION"] = "1"
    with pytest.raises(ValueError):
        broker_server.connector_status(images)
    reply = b"waiting"
    assert broker_server.connector_status(images) == b"waiting"
    reply = b"true"
    assert broker_server.connector_status(images) == b"true"
    monkeypatch.setenv("STUDIO_EXECUTION", "/store/" + B)
    with pytest.raises(ValueError):
        broker_server.connector(images)


def test_target_bound_staging_and_controls(named, tmp_path, monkeypatch):
    monkeypatch.setattr(tracking67, "STAGE", tmp_path)
    monkeypatch.setattr(tracking67, "INDEX", tmp_path / ".print-details.json")
    key = f"plus4-s1-v0-f7-c2-{JOB}.gcode"
    assert tracking67.publish(key, b"inert", "model", []).name == FILENAME
    assert tracking67.details(FILENAME)["job"] == JOB
    job = [dict(job_id="same", status="in_progress", start_time=1, filename=FILENAME)]
    first = v6monitor.history_job_id(job, FILENAME)
    monkeypatch.setenv("STUDIO_PRINTER_ID", B)
    assert v6monitor.history_job_id(job, FILENAME) != first
    assert tracking67.details(FILENAME) is None
    assert tracking67.lookup(FILENAME) == ""
    with pytest.raises(ValueError):
        tracking67.confirm(FILENAME, HASH)
    monkeypatch.setenv("STUDIO_PRINTER_ID", A)
    monkeypatch.setenv("STUDIO_BINDING_REVISION", "2")
    assert tracking67.details(FILENAME) is None


@pytest.fixture
def lab(named, tmp_path, monkeypatch):
    root = tmp_path
    assert target_guard.identity.printer_id(root) == A
    (root / "dashboard/static").mkdir(parents=True)
    (root / "dashboard/static/index.html").write_text("<head></head>")
    (root / "slots").mkdir()
    for i in range(1, 5):
        (root / "slots" / f"{i}.json").write_text("{}")
    job = root / "jobs" / JOB
    job.mkdir(parents=True)
    (job / "printer.json").write_text(json.dumps(dict(schema=1, id=A)))
    (job / "report.json").write_text("{}")
    monkeypatch.setattr(target_guard, "calibration", lambda: b"verified")
    monkeypatch.setattr(
        tracking67, "details", lambda name: dict(job=JOB, sha256=HASH) if name == FILENAME else None
    )
    app = Flask(__name__)
    app.secret_key = secrets.token_bytes(32)
    calls = []

    @app.get("/")
    def home():
        return "unscoped"

    @app.get("/review")
    def staged84():
        return jsonify(rows=[dict(id=JOB, hash=HASH), dict(blocked="unavailable")])

    @app.post("/transfer/<jid>")
    def send66(jid):
        calls.append(jid)
        return jsonify(verified=True)

    @app.post("/approval/<op>")
    def approval(op):
        if op == "review":
            return jsonify(token=secrets.token_hex(24), fingerprint=dict(sha256=HASH)), 200
        calls.append(op)
        return jsonify(accepted=True), 200

    target_guard.install(app, root)
    client = app.test_client()
    generation = re.search('content="([a-f0-9]+)"', client.get("/").text)[1]
    return SimpleNamespace(
        root=root, client=client, app=app, calls=calls, headers={"X-Studio-Target": generation}
    )


def review(lab):
    rows = lab.client.get("/review").json["rows"]
    assert "reviewScope" not in rows[1]
    return dict(lab.headers, **{"X-Review": rows[0]["reviewScope"]})


def upload(client, headers, job=JOB):
    return client.post("/transfer/" + job, json=dict(hash=HASH), headers=headers).status_code


def test_transfer_receipt(lab, monkeypatch):
    assert upload(lab.client, {}) == 409
    assert upload(lab.client, review(lab), B) == 409
    assert upload(lab.app.test_client(), review(lab)) == 409
    headers = review(lab)
    (lab.root / "slots/1.json").write_text('{"new":true}')
    assert upload(lab.client, headers) == 409
    headers = review(lab)
    monkeypatch.setenv("STUDIO_BINDING_REVISION", "2")
    assert upload(lab.client, headers) == 409
    assert lab.calls == []
    headers = review(lab)
    assert upload(lab.client, headers) == 200
    assert upload(lab.client, headers) == 409
    assert lab.calls == [JOB]


def test_reregister_requires_review(lab, monkeypatch, tmp_path):
    folder = tmp_path / A
    folder.mkdir()
    marker = folder / "registration.json"
    monkeypatch.setenv("STUDIO_FLEET", "/run/fleet.json")
    monkeypatch.setenv("STUDIO_FLEET_STATUS", str(tmp_path))
    record = dict(schema=1, id=A, revision=1, enabled=True, version=1)
    marker.write_text(json.dumps(record))
    headers = review(lab)
    marker.write_text(json.dumps(dict(record, version=3)))
    assert upload(lab.client, headers) == 409
    assert not lab.calls


def test_preview_and_approval(lab, monkeypatch):
    def post(op, **changes):
        return lab.client.post(
            "/approval/" + op,
            json={"filename": FILENAME, "action": "start", **changes},
            headers=lab.headers,
        )

    assert post("review", filename="foreign").status_code == 409
    token = post("review").json["token"]
    monkeypatch.setattr(target_guard, "calibration", lambda: b"changed")
    assert post("approve-start", token=token).status_code == 409
    token = post("review").json["token"]
    assert post("approve", action="resume", token=token).status_code == 409
    assert not lab.calls
    token = post("review").json["token"]
    assert post("approve-start", token=token).status_code == 200
    assert post("approve-start", token=token).status_code == 409
    assert lab.calls == ["approve-start"]


def test_concurrent_dispatch(lab):
    entered = threading.Event()
    finish = threading.Event()

    def held(jid):
        entered.set()
        assert finish.wait(5)
        return jsonify(verified=True)

    lab.app.view_functions["send66"] = held
    headers = review(lab)
    results = []
    worker = threading.Thread(target=lambda: results.append(upload(lab.client, headers)))
    worker.start()
    try:
        assert entered.wait(5)
        assert upload(lab.app.test_client(), headers) == 409
    finally:
        finish.set()
        worker.join(timeout=6)
    assert results == [200]


def test_chat_revocation_blocks_pending_upload_and_start(lab, monkeypatch):
    import chat_access

    monkeypatch.setattr(chat_access, "binding", lambda root: (A, "fixture", 1, "operator"))
    grants = chat_access.Grants(lab.root)
    lab.app.extensions["chat_access"] = grants
    secret = secrets.token_hex(32)
    grant = chat_access.Grant("Example", "prepare", chat_access.binding(lab.root))
    grants.entries[chat_access.digest(secret)] = grant
    grants.pair(secret)
    record = dict(grant=grant.grant, request=B, job=JOB, hash=HASH)
    grants.reserve(grant, B)
    grants.complete(grant, record)
    (lab.root / "jobs" / JOB / "report.json").write_text(json.dumps(dict(delegation=record)))
    headers = review(lab)
    payload = dict(filename=FILENAME, action="start")
    checked = lab.client.post("/approval/review", json=payload, headers=lab.headers).json
    assert checked["preparedBy"] == "Example"
    grants.entries.clear()
    assert upload(lab.client, headers) == 409
    assert (
        lab.client.post(
            "/approval/approve-start",
            json=dict(payload, token=checked["token"]),
            headers=lab.headers,
        ).status_code
        == 409
    )
    blocked = lab.client.get("/review").json["rows"][0]
    assert blocked["blocked"] == chat_access.STALE and "reviewScope" not in blocked
    assert not lab.calls
