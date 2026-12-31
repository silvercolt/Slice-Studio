import asyncio
import json
import ssl
import sys
import time

import httpx
import pytest

import studio_chat as chat

ONE = "a" * 32
TWO = "b" * 32
JOB = "c" * 32
REQUEST = "d" * 32
PROFILE = {
    "profile": "test",
    "revision": 1,
    "digest": "e" * 64,
    "nozzle": 0.4,
    "diameter": 1.75,
    "plate": "test",
}
TOKEN = "f" * 64
SPEC = ONE + "=https://one.test"
BODY = dict(printer=ONE, job=JOB, slot=2, profile=PROFILE["digest"], revision=1, request=REQUEST)


@pytest.fixture
def fleet(tmp_path, monkeypatch):
    codes = tmp_path / "codes"
    clients = chat.configure(
        [SPEC, TWO + "=https://two.test:8443"], codes, ssl.create_default_context()
    )
    events = []

    def route(req):
        data = json.loads(req.content)
        events.append((req.url.path, data))
        if req.url.host == "two.test":
            return httpx.Response(302, headers={"Location": "https://one.test"})
        if req.url.path == "/chat/pair":
            assert data == {}
            return httpx.Response(
                200,
                json=dict(
                    printer=ONE,
                    scope="prepare",
                    grant=JOB,
                    token=TOKEN,
                    expires=int(time.time()) + 900,
                ),
            )
        assert req.headers["authorization"] == "Bearer " + TOKEN
        assert data["printer"] == ONE and data["grant"] == JOB
        if req.url.path == "/chat/status":
            return httpx.Response(
                200,
                json=dict(
                    printer=ONE,
                    label="One",
                    mode="idle",
                    observed=int(time.time()),
                    job=None,
                    name=None,
                    progress=None,
                    hardware=PROFILE,
                    jobs=[dict(id=JOB, name="Model")],
                    secret=TOKEN,
                ),
            )
        assert data["request"] == REQUEST
        return httpx.Response(
            200,
            json=dict(
                printer=ONE,
                hardware=PROFILE,
                job=TWO,
                hash=TOKEN,
                material="PLA",
                review="https://untrusted.test",
            ),
        )

    factory = httpx.AsyncClient
    monkeypatch.setattr(
        chat.httpx, "AsyncClient", lambda **kw: factory(transport=httpx.MockTransport(route), **kw)
    )
    assert TOKEN not in codes.read_text()
    assert json.loads(codes.read_text())[ONE] == clients[ONE].code
    return clients, events


def test_tools(fleet):
    clients, events = fleet
    app = chat.server(clients)

    async def call():
        assert {t.name for t in await app.list_tools()} == {"printer_status", "prepare_saved_model"}

        async def tool(name, args):
            response = await app.call_tool(name, args)
            return response[1] if isinstance(response, tuple) else json.loads(response[0].text)

        assert "error" in await tool("printer_status", dict(printer=JOB))
        assert "error" in await tool("prepare_saved_model", BODY)
        assert not events
        rows = (await tool("printer_status", {}))["printers"]
        assert rows[0]["mode"] == "idle" and rows[1]["mode"] == "unknown"
        assert TOKEN not in json.dumps(rows)
        result = await tool("prepare_saved_model", BODY)
        assert result["review"] == "https://one.test/?review=" + TWO
        assert result["slot"] == 2 and result["material"] == "PLA"
        for bad in [dict(printer=""), dict(slot=0), dict(profile=""), dict(request="")]:
            assert "error" in await tool("prepare_saved_model", BODY | bad)
        clients[ONE].scope = "read"
        assert "error" in await tool("prepare_saved_model", BODY)
        clients[ONE].expires = 0
        assert "error" in (await tool("printer_status", {"printer": ONE}))["printers"][0]
        assert sum(path == "/chat/prepare" for path, _ in events) == 1

    asyncio.run(call())


def test_untrusted_results(fleet, monkeypatch):
    clients, _ = fleet
    client = clients[ONE]
    asyncio.run(client.pair())
    assert client.verifier == "" and TOKEN not in repr(client)
    data = {
        "printer": ONE,
        "label": "One",
        "mode": "idle",
        "observed": 0,
        "job": "old",
        "name": "old",
        "progress": 0,
        "jobs": [],
        "hardware": None,
    }

    async def send(*args):
        return data

    monkeypatch.setattr(client, "post", send)
    assert asyncio.run(client.summary())["mode"] == "unknown"
    assert asyncio.run(client.prepare(BODY))["error"] == chat.UNCERTAIN
    data.update(hash=TOKEN, job=TWO, hardware=PROFILE, material="PLA")
    assert asyncio.run(client.prepare(BODY | dict(revision=2)))["error"] == chat.UNCERTAIN
    data.update(job="wrong")
    assert asyncio.run(client.prepare(BODY))["error"] == chat.UNCERTAIN
    client.token = ""
    assert "error" in asyncio.run(client.summary())
    data.update(scope="admin")
    assert "error" in asyncio.run(client.summary())
    with pytest.raises(ValueError):
        chat.hardware(PROFILE | dict(digest="x"))


def test_private_configuration(tmp_path, monkeypatch):
    path = tmp_path / "codes"
    context = ssl.create_default_context()
    for specs in [
        [],
        [SPEC, SPEC],
        [ONE + "=http://one.test"],
        [SPEC + "/more"],
        ["x=https://one.test"],
        [ONE + "=https://one.test@two.test"],
    ]:
        with pytest.raises(ValueError):
            chat.configure(specs, path, context)
    monkeypatch.setattr(sys, "argv", ["studio_chat", "--destination", SPEC, "--codes", str(path)])

    def run(self, transport):
        assert transport == "stdio" and path.exists()

    configure = chat.configure

    def verified(destinations, codes, context):
        assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
        return configure(destinations, codes, context)

    monkeypatch.setattr(chat, "configure", verified)
    monkeypatch.setattr(chat.FastMCP, "run", run)
    chat.main()
    assert not path.exists()
    path.write_text("existing")
    with pytest.raises(SystemExit):
        chat.main()
    assert path.read_text() == "existing"
