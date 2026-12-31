"""Chat credentials use independent synthetic destinations with no printer calls."""

import hashlib
import json
import secrets
import threading
import time
from types import SimpleNamespace

import pytest
from flask import Flask, abort, request

import chat_access
import chat_routes
import fleet
import hardware
import identity
import studio_config

A = "a" * 32
SOURCE = "b" * 32
DEST = "d" * 32
CHECKSUM = "c" * 64
ORIGIN = "https://studio.test:8844"


@pytest.fixture
def scene(tmp_path, monkeypatch):
    app = Flask(__name__)
    base = tmp_path / A
    base.mkdir()
    calls = []
    monkeypatch.setattr(studio_config, "HOST", "studio.test:8844")
    monkeypatch.setattr(studio_config, "ORIGIN", ORIGIN)
    for key, value in {
        "STUDIO_PRINTER_ID": A,
        "STUDIO_BINDING_REVISION": "1",
        "STUDIO_FLEET": "test",
        "STUDIO_FLEET_STATUS": str(tmp_path),
        "MOONRAKER_URL": "https://printer.test",
        "CAMERA_BASE": "https://camera.test",
    }.items():
        monkeypatch.setenv(key, value)
    registration = dict(schema=1, id=A, revision=1, version=1, enabled=True)
    (base / "registration.json").write_text(json.dumps(registration))
    printer = dict(registration, label="Example")
    monkeypatch.setattr(fleet, "registry", lambda root: dict(current=A, printers=[printer]))
    identity.printer_id(tmp_path)

    def observe(mode="standby", age=0):
        record = dict(
            schema=1,
            revision=1,
            printer=A,
            mode=mode,
            checked=time.time() - age,
            observed=time.monotonic() - age,
            job="f" * 12,
            detector="Idle",
            name="fixture",
            progress=24,
            alerts=0,
            generation="a" * 32,
        )
        (base / "overview.json").write_text(json.dumps(record))

    observe()
    job_dir = tmp_path / "jobs" / SOURCE
    job_dir.mkdir(parents=True)
    model = bytes(84)
    (job_dir / "input.stl").write_bytes(model)
    digest = hashlib.sha256(model).hexdigest()
    (job_dir / "report.json").write_text(json.dumps(dict(input_sha256=digest)))
    item = dict(
        profile="approved", digest=CHECKSUM, revision=2, nozzle=0.4, diameter=1.75, plate="example"
    )
    spool = dict(slot=2, box_material="PLA")
    monkeypatch.setattr(hardware, "current", lambda root: item)
    monkeypatch.setattr(hardware, "describe", lambda root, spools: dict(item, presets={}))

    def job(key):
        if key not in {SOURCE, DEST}:
            abort(404)
        return tmp_path / "jobs" / key

    def run(args):
        calls.append(args)
        if args[0] == "--stage":
            assert args == ["--stage", DEST]
            return "staged"
        assert args[0] == "--stl" and args[2:4] == ["--slot", "2"]
        assert args[-3] == "--delegation"
        path = job(DEST)
        path.mkdir()
        report = dict(
            printer=A,
            job=DEST,
            input_sha256=digest,
            sha256=CHECKSUM,
            spool=spool,
            hardware=dict(item, presets={}),
            delegation=dict(grant=args[-2], request=args[-1], job=DEST, hash=CHECKSUM),
        )
        (path / "report.json").write_text(json.dumps(report))
        return "Job\n" + json.dumps(report)

    studio = SimpleNamespace(
        app=app,
        ROOT=tmp_path,
        guard=threading.Lock(),
        job=job,
        read=lambda path: json.loads(path.read_text()),
        summary=lambda path: dict(name="Part"),
        box=SimpleNamespace(profile=lambda slot: spool),
        run=run,
    )
    chat_routes.install(studio)
    client = app.test_client()

    def settings(data, origin=ORIGIN):
        return client.post(
            "/api/chat/access",
            base_url=ORIGIN,
            json=data,
            headers={"X-Session": "lan", "Origin": origin},
        )

    def send(path, data, token, **headers):
        with app.test_request_context(
            "/chat/" + path,
            base_url=ORIGIN,
            method="POST",
            json=data,
            headers={"Authorization": "Bearer " + token, **headers},
        ):
            return chat_routes.respond(studio, request)

    def pair(scope="read"):
        verifier = secrets.token_hex(32)
        data = dict(code=chat_access.digest(verifier), client="Example", scope=scope, printer=A)
        assert settings(data).status_code == 200
        result = send("pair", {}, verifier)
        assert result.status_code == 200
        token = result.json["token"]
        return dict(printer=A, grant=result.json["grant"]), token

    return SimpleNamespace(
        studio=studio,
        settings=settings,
        send=send,
        observe=observe,
        calls=calls,
        base=base,
        registration=registration,
        pair=pair,
        job=job,
    )


def command(target, **fields):
    return (
        dict(
            target, job=SOURCE, request=secrets.token_hex(16), slot=2, profile=CHECKSUM, revision=2
        )
        | fields
    )


def test_pair_once_and_expire(scene):
    verifier = secrets.token_hex(32)
    data = dict(client="Desktop", printer=A, scope="read", code=chat_access.digest(verifier))
    assert scene.settings(data, "https://other.test").status_code == 403
    assert scene.settings(data | dict(client="")).status_code == 400
    assert scene.settings(data | dict(scope="admin")).status_code == 409
    assert scene.settings(data | dict(code="bad")).status_code == 400
    assert scene.settings(data | dict(printer=SOURCE)).status_code == 400
    assert scene.settings(["pair"]).status_code == 400
    assert scene.settings(data).json["clients"][0]["paired"] is False
    assert scene.settings(data).status_code == 409
    assert scene.send("pair", {}, data["code"]).status_code == 403
    assert scene.send("pair", {}, verifier).json["scope"] == "read"
    assert scene.send("pair", {}, verifier).status_code == 403
    listing = scene.settings({})
    assert listing.json["clients"][0]["paired"] and "token" not in listing.text
    assert data["code"] not in listing.text
    entry = next(iter(scene.studio.app.extensions["chat_access"].entries.values()))
    entry.until = time.monotonic() - 1
    assert not scene.settings({}).json["clients"]


def test_independent_grants_and_stale_state(scene):
    target, token = scene.pair()
    other, foreign = scene.pair()
    scene.observe("printing")
    state = scene.send("status", target, token).json
    assert state["printer"] == A and state["mode"] == "printing" and state["progress"] == 24
    assert state["jobs"] == [dict(id=SOURCE, name="Part")]
    assert state["hardware"]["digest"] == CHECKSUM
    scene.observe(age=900)
    state = scene.send("status", target, token).json
    assert state["mode"] == "unknown" and state["observed"] is None and not state["job"]
    assert scene.send("status", target, foreign).status_code == 403
    assert scene.send("status", other, token).status_code == 403
    assert scene.send("status", target | dict(printer=DEST), token).status_code == 403
    assert scene.send("status", target, token, Origin=ORIGIN).status_code == 403
    assert scene.send("status", target, token, Cookie="session=test").status_code == 403
    assert scene.send("status", target, "short").status_code == 403
    assert scene.send("prepare", command(target), token).status_code == 403
    assert scene.send("start", target, token).status_code == 400
    assert not scene.calls
    scene.settings(dict(revoke=target["grant"]))
    assert scene.send("status", target, token).status_code == 403
    assert scene.send("status", other, foreign).status_code == 200
    (scene.base / "registration.json").write_text(json.dumps(dict(scene.registration, version=3)))
    assert scene.send("status", other, foreign).status_code == 403


def test_preparation_and_revocation(scene):
    target, token = scene.pair("prepare")
    data = command(target)
    for change in (
        {"slot": False},
        {"revision": "2"},
        {"revision": 4},
        {"profile": "stale"},
        {"other": "start"},
        {"request": "not valid"},
    ):
        assert scene.send("prepare", data | change, token).status_code in {400, 409}
    scene.observe("printing")
    assert scene.send("prepare", data, token).status_code == 409
    scene.observe()
    assert not scene.calls
    result = scene.send("prepare", data, token)
    assert result.status_code == 200
    assert result.json["review"] == "/?review=" + DEST and result.json["hash"] == CHECKSUM
    assert scene.send("prepare", data, token).status_code == 409
    assert len(scene.calls) == 2
    from werkzeug.exceptions import Conflict

    with scene.studio.app.app_context():
        assert chat_access.delegated(scene.studio.ROOT, DEST, CHECKSUM) == "Example"
        with pytest.raises(Conflict):
            chat_access.delegated(scene.studio.ROOT, DEST, "wrong")
        scene.settings(dict(revoke=target["grant"]))
        with pytest.raises(Conflict):
            chat_access.delegated(scene.studio.ROOT, DEST, CHECKSUM)


def test_failed_preparation_cannot_authorize(scene):
    from werkzeug.exceptions import Conflict

    target, token = scene.pair("prepare")
    run = scene.studio.run

    def stale(args):
        scene.observe(age=999)
        return run(args)

    scene.studio.run = stale
    assert scene.send("prepare", command(target), token).status_code == 409
    assert len(scene.calls) == 1
    with scene.studio.app.app_context(), pytest.raises(Conflict):
        chat_access.delegated(scene.studio.ROOT, DEST, CHECKSUM)


def test_malformed_transport_and_legacy(scene, monkeypatch):
    app = scene.studio.app
    for options in (
        dict(method="GET"),
        dict(method="POST", data="x"),
        dict(method="POST", json={}),
        dict(method="POST", json=[1], headers={"Authorization": "Bearer bad"}),
    ):
        with app.test_request_context("/chat/status", base_url=ORIGIN, **options):
            assert chat_routes.respond(scene.studio, request).status_code in {400, 403}
    app.extensions.pop("chat_access")
    monkeypatch.delenv("STUDIO_FLEET")
    chat_routes.install(scene.studio)
    assert scene.send("pair", {}, secrets.token_hex(32)).status_code == 403


def test_adapter_against_destination(scene, monkeypatch, tmp_path):
    """Drive the local MCP tools through the real transport contract, without a device."""
    import asyncio
    import ssl
    import httpx
    import studio_chat as adapter
    from werkzeug.wrappers import Request

    clients = adapter.configure(
        [A + "=" + ORIGIN, SOURCE + "=https://peer.test"],
        tmp_path / "codes",
        ssl.create_default_context(),
    )
    code = clients[A].code
    pairing = dict(code=code, client="Test operator", scope="prepare", printer=A)
    assert scene.settings(pairing).status_code == 200
    calls = []

    def dispatch(req):
        if req.url.host == "peer.test":
            raise httpx.ConnectError("offline")
        calls.append(req.url.path)
        envelope = Request.from_values(
            path=req.url.path,
            base_url=ORIGIN,
            method="POST",
            data=req.content,
            headers=dict(req.headers),
        )
        reply = chat_routes.respond(scene.studio, envelope)
        return httpx.Response(
            reply.status_code, content=reply.data, headers={"Content-Type": "application/json"}
        )

    factory = httpx.AsyncClient
    monkeypatch.setattr(
        adapter.httpx,
        "AsyncClient",
        lambda **opts: factory(transport=httpx.MockTransport(dispatch), **opts),
    )
    app = adapter.server(clients)

    async def invoke(name, body):
        response = await app.call_tool(name, body)
        return response[1] if isinstance(response, tuple) else json.loads(response[0].text)

    async def exercise():
        first, peer = (await invoke("printer_status", {}))["printers"]
        assert first["mode"] == "standby" and peer["mode"] == "unknown"
        assert first["jobs"][0]["id"] == SOURCE
        data = command({"printer": first["printer"]})
        result = await invoke("prepare_saved_model", data)
        assert result["review"] == ORIGIN + "/?review=" + DEST
        assert result["material"] == "PLA"
        assert "error" in await invoke("prepare_saved_model", data)
        with scene.studio.app.app_context():
            assert chat_access.delegated(scene.studio.ROOT, DEST, CHECKSUM) == "Test operator"
        scene.settings(dict(revoke=clients[A].grant))
        assert (await invoke("printer_status", dict(printer=A)))["printers"][0]["mode"] == "unknown"
        assert "error" in await invoke("prepare_saved_model", command({"printer": A}))
        assert len(scene.calls) == 2
        assert set(calls) == {"/chat/pair", "/chat/status", "/chat/prepare"}

    asyncio.run(exercise())
