import json
import pytest
import app
import fleet
from dashboard import inventory, fleet_registry

A = "a" * 32
B = "b" * 32


@pytest.fixture
def installation(tmp_path, monkeypatch):
    hosts = tmp_path / "bindings.json"
    rows = [
        dict(id=A, revision=1, hostname="a", origin="https://a:8766", label="Alpha"),
        dict(id=B, revision=1, hostname="b", origin="https://b:8766", label="Bravo"),
    ]
    hosts.write_text(json.dumps(dict(schema=1, printers=rows)))
    for key, value in {
        "STUDIO_FLEET": hosts,
        "STUDIO_PRINTER_ID": A,
        "STUDIO_FLEET_STATUS": tmp_path,
        "STUDIO_BINDING_REVISION": 1,
    }.items():
        monkeypatch.setenv(key, str(value))
    for device in (A, B):
        (tmp_path / device).mkdir()
    monkeypatch.setattr(fleet_registry.studio_config, "ORIGIN", rows[0]["origin"])
    monkeypatch.setattr(fleet.setup_checks, "identify", lambda: "A")
    monkeypatch.setattr(fleet.setup_checks, "origin", lambda _: "https://a")
    monkeypatch.setattr(fleet.setup_checks.v6monitor, "fetch", lambda *_: b"\xff\xd8\xff\xd9")
    monkeypatch.setattr(fleet.component_install, "idle", lambda: True)
    return tmp_path, hosts, rows


def test_register(installation, monkeypatch):
    from werkzeug.exceptions import Conflict

    root, _, _ = installation
    monkeypatch.setenv("STUDIO_MANAGED_CALIBRATION", "1")
    assert fleet.registry(root)["core"]
    assert not fleet.local(fleet.registry(root))["enabled"]
    update = dict(id=A, version=0, confirmed=True, label="Press", enabled=True)
    with app.app.test_request_context():
        data = fleet.save(root, update)
        assert fleet.local(data)["label"] == "Press"
        assert data["printers"][1]["version"] == 0
        for body in (update, dict(update, id=B), dict(update, version=True)):
            with pytest.raises(Conflict):
                fleet.save(root, body)
        disable = dict(update, version=1, enabled=False)
        monkeypatch.setattr(fleet.component_install, "idle", lambda: False)
        with pytest.raises(Conflict):
            fleet.save(root, disable)
        monkeypatch.setattr(fleet.component_install, "idle", lambda: True)
        assert not fleet.local(fleet.save(root, disable))["enabled"]
    (root / B / "registration.json").write_text("bad")
    assert fleet.registry(root)["printers"][1]["unavailable"]


def test_inventory(installation, monkeypatch):
    root, hosts, rows = installation
    for key in ("id", "hostname", "origin"):
        hosts.write_text(
            json.dumps(dict(schema=1, printers=[rows[0], dict(rows[1], **{key: rows[0][key]})]))
        )
        with pytest.raises(ValueError):
            fleet.registry(root)
    for invalid in (
        "https://a:0",
        "http://example.org",
        "https://user@site:80",
        "javascript:alert(1)",
    ):
        with pytest.raises(ValueError):
            inventory.origin(invalid)
    with pytest.raises(ValueError):
        fleet.label(" ")
    with pytest.raises(ValueError):
        inventory.member(dict(rows[0], revision=-1))
    monkeypatch.delenv("STUDIO_FLEET")
    assert fleet.registry(root)["managed"] is False


def test_disabled_gate(installation, monkeypatch):
    from flask import Flask
    from werkzeug.exceptions import BadRequest

    root, _, _ = installation
    demo = Flask(__name__)
    fleet.install(demo, root)

    @demo.post("/api/stage")
    def stage():
        return "fixture"

    client = demo.test_client()
    assert client.post("/api/stage").status_code == 409
    assert client.get("/api/fleet").json["current"] == A
    assert client.post("/api/fleet", json={"extra": True}).status_code == 400
    update = dict(id=A, version=0, confirmed=True, label="Main", enabled=True)
    assert client.post("/api/fleet", json=update).status_code == 200
    assert client.post("/api/stage").status_code == 200
    with demo.test_request_context(), pytest.raises(BadRequest):
        fleet.save(root, dict(update, version=1, confirmed=False))
    monkeypatch.setenv("STUDIO_BINDING_REVISION", "3")
    assert client.post("/api/stage").status_code == 409
    assert client.get("/api/fleet").status_code == 409
