"""Offline integration tests for missing telemetry, snapshots and delivery services."""

import json
import time
import runpy
import sys
from unittest.mock import Mock
import pytest
from flask import Flask
import app
import box42
import v6monitor as m
from v61 import vision, notify, mailer, infer66
from v63 import rich
from v66 import review66


def offline(*args, **kwargs):
    raise OSError("offline")


@pytest.fixture
def client():
    c = app.app.test_client()
    c.environ_base.update(HTTP_X_SESSION=app.KEY, HTTP_ORIGIN=app.ORIGIN)
    c.environ_base["HTTP_X_CSRFTOKEN"] = c.get("/api/csrf", base_url=app.ORIGIN).json["token"]
    return c


def test_switch_requires_matching_job(monkeypatch, tmp_path):
    monkeypatch.setattr(m, "_STAGED", tmp_path)
    name = "demo.gcode"
    meta = {"tools89": [{"slot": 1}, {"slot": 4}], "sha256": "fixture"}
    assert m.boundary(name, 10) is None
    assert m.switch90(name, 10, 4, None) is None
    assert m.switch90(name, 10, 4, meta) is None
    (tmp_path / name).write_bytes(bytes(10))
    assert m.switch90(name, 11, 4, meta) is None
    assert m.switch90(name, 10, 4, {"tools89": [1]}) is None
    monkeypatch.setattr(m, "changes90", lambda *_: [(2, 6, 0, 1)])
    assert m.switch90(name, 10, 4, meta) == dict(start=2, source=1, target=4)
    assert m.switch90(name, 10, 7, meta) is None


def test_no_identity_without_live_evidence(monkeypatch):
    monkeypatch.setattr(m, "get", lambda _: {"jobs": []})
    q = dict(
        print_stats=dict(state="idle", filename="a"),
        webhooks=dict(state="ready"),
        virtual_sdcard=dict(is_active=False),
        pause_resume=dict(is_paused=False),
    )
    assert m.identity(q) is None
    q["print_stats"]["state"] = "paused"
    assert m.identity(q) is None
    q["print_stats"]["state"] = "printing"
    assert m.identity(q) is None
    q["virtual_sdcard"]["is_active"] = True
    assert m.identity(q) is None


def test_pause_without_console_or_history(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "DIR", tmp_path / "monitor")
    monkeypatch.setattr(m, "get", offline)
    monkeypatch.setattr(m, "snapshot", lambda: {})
    monkeypatch.setattr(m, "current", lambda: {"status": {"print_stats": {}}})
    monkeypatch.setattr(m, "evaluate", lambda *_: dict(online=True, mode="paused", alerts={}))
    monkeypatch.setattr(m, "identity", lambda _: "f" * 64)
    monkeypatch.setattr(m, "recent", offline)
    monkeypatch.setattr(notify, "messages", Mock())
    state = {}
    monkeypatch.setattr(m, "save", state.update)
    m.cycle()
    assert state["pauseInfo"]["reason"] is None
    assert "inspect" in state["alerts"]["pause"]["text"]


def test_missing_images(client, monkeypatch, tmp_path):
    monkeypatch.setattr(m, "fetch", offline)
    assert client.get("/api/snapshot", base_url=app.ORIGIN).status_code == 503
    monkeypatch.setattr(m, "_STAGED", tmp_path)
    p = tmp_path / "empty.gcode"
    p.write_bytes(b"; no image")
    monkeypatch.setattr(
        m, "snapshot", lambda: dict(name=p.name, mode="paused", jobSize=p.stat().st_size)
    )
    monkeypatch.setattr(m.tracking, "info", lambda _: {"id": "a"})
    monkeypatch.setattr(m.tracking, "record", lambda _: True)
    assert (
        client.get("/api/active-thumbnail?name=" + p.name, base_url=app.ORIGIN).status_code == 404
    )


def test_vision_timeout(monkeypatch):
    process = Mock()
    process.poll.return_value = None
    monkeypatch.setattr(vision, "_reviewer83", process)
    monkeypatch.setattr(vision, "Path", Mock())
    monkeypatch.setattr("select.select", lambda *_: ([], [], []))
    with pytest.raises(TimeoutError):
        vision.query83("image status")
    process.terminate.assert_called_once()
    process.wait.assert_called_once_with(timeout=5)
    detector = infer66.Detector()
    detector.process = process
    process.wait.side_effect = OSError()
    process.terminate.side_effect = OSError()
    detector.close()
    process.stdout.close.assert_called_once()


def test_local_profile_and_offline_box(tmp_path, monkeypatch, client):
    monkeypatch.setattr(app, "ROOT", tmp_path)
    monkeypatch.setattr(box42, "ROOT", tmp_path)
    (tmp_path / "slots").mkdir()
    (tmp_path / "library").mkdir()
    for slot in range(1, 5):
        (tmp_path / f"slots/{slot}.json").write_text(json.dumps({"slot": slot}))
    monkeypatch.setattr(box42, "validate", lambda s, _, **kwargs: s)
    monkeypatch.setattr(box42, "read", lambda: ({"colordict": {"1": "#333333"}},))
    monkeypatch.setattr(box42, "get", offline)
    response = client.post(
        "/api/save",
        base_url=app.ORIGIN,
        json=dict(material="PLA", brand="Test", product="Grey", color=1, nozzle=210, bed=60),
    )
    assert (tmp_path / "library" / (response.json["key"] + ".json")).is_file()
    assert client.get("/api/box", base_url=app.ORIGIN).status_code == 200
    assert client.post("/api/multi88/stage", base_url=app.ORIGIN, json={}).status_code == 400


def test_delivery_failure_does_not_retry(tmp_path, monkeypatch):
    monkeypatch.setattr(notify, "D", tmp_path)
    monkeypatch.setattr(notify, "SUB", tmp_path)
    monkeypatch.setattr(rich, "build", offline)
    monkeypatch.setattr(mailer, "credential", lambda: None)
    monkeypatch.setattr(notify, "sendpush", offline)
    notify.write(tmp_path / "device.json", {"enabled": True})
    notify.write(
        tmp_path / "alert.done", dict(at=time.time(), title="Offline", text="Check printer")
    )
    notify.deliver(tmp_path / "alert.done")
    assert notify.read(tmp_path / "last-delivery.json")["push"] == "0/1 accepted"


def test_private_alert_page(tmp_path, monkeypatch):
    site = Flask("alerts")
    rich.install(site)
    monkeypatch.setattr(rich, "EVENTS", tmp_path)
    monkeypatch.setattr(rich.config, "HOST", "example.invalid")
    key = "e" * 32
    notify.write(tmp_path / (key + ".json"), dict(title="<alert>", image=False, summary="Paused"))
    with site.test_client() as c:
        response = c.get("/alerts/" + key, base_url="https://example.invalid")
        assert b"&lt;alert&gt;" in response.data
        assert c.get("/alerts/" + key, base_url="http://example.invalid").status_code == 403


def test_mail_setup_terminal(monkeypatch):
    monkeypatch.setattr(sys, "stdin", Mock(isatty=lambda: False))
    with pytest.raises(SystemExit, match="Interactive terminal"):
        runpy.run_path(mailer.__file__, run_name="__main__")
    monkeypatch.setattr(sys, "stdin", Mock(isatty=lambda: True))
    monkeypatch.setattr(mailer.config, "EMAIL", "")
    with pytest.raises(SystemExit, match="STUDIO_EMAIL"):
        runpy.run_path(mailer.__file__, run_name="__main__")


def test_job_details_without_stage(monkeypatch, tmp_path, client):
    key = "a" * 32
    p = tmp_path / key
    p.mkdir()
    notify.write(p / "report.json", {"sha256": "a" * 64, "bytes": 1})
    notify.write(p / "result.json", {"sliced_plates": [dict(total_predication=1, filaments=[])]})
    monkeypatch.setattr(app, "jobs", tmp_path)
    monkeypatch.setattr(review66, "stagefiles", lambda: [])
    assert app.job(key) == p
    assert client.get("/api/review-job/" + key, base_url=app.ORIGIN).status_code == 200
