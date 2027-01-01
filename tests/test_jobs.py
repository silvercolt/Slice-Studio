"""Printer-free tests using synthetic slices and recorded state."""

import hashlib
import json
import struct
import threading

import pytest
from flask import Flask
from werkzeug.exceptions import Conflict

import app
import jobs91
import previews91
import tracking67
from v61.archive91 import retain


def test_dashboard_policy():
    client = app.app.test_client()
    page = client.get("/", base_url=app.ORIGIN)
    assert page.status_code == 200
    policy = page.headers["Content-Security-Policy"]
    assert "form-action 'none'" in policy
    assert "unsafe-inline" not in policy
    assert page.headers["Cross-Origin-Embedder-Policy"] == "require-corp"
    assert "camera=()" in page.headers["Permissions-Policy"]
    assert b"<style" not in page.data and b" style=" not in page.data
    for name in ("layout.css", "monitor.css"):
        css = client.get("/static/" + name, base_url=app.ORIGIN)
        assert css.status_code == 200 and css.mimetype == "text/css"


def test_session_and_origin():
    client = app.app.test_client()
    token = client.get("/api/csrf", base_url=app.ORIGIN, headers={"X-Session": app.KEY}).json[
        "token"
    ]

    def send(key, origin):
        return client.post(
            "/api/not-an-action",
            base_url=app.ORIGIN,
            headers={"X-Session": key, "Origin": origin, "X-CSRFToken": token},
            json={},
        ).status_code

    assert client.get("/api/jobs", base_url=app.ORIGIN).status_code == 403
    assert send("invalid", app.ORIGIN) == 403
    assert send(app.KEY, "https://example.invalid") == 403
    assert send(app.KEY, app.ORIGIN) == 404


@pytest.mark.parametrize("key", ["..", "not-a-job", "0" * 31, "a" * 33])
def test_invalid_job_id(key):
    with pytest.raises(Exception) as err:
        app.job(key)
    assert err.value.code == 400


def test_run_identity():
    row = {"job_id": "8", "start_time": 100, "filename": "test.gcode"}
    assert jobs91.identity(row) != jobs91.identity(dict(row, start_time=101))
    assert jobs91.identity(row) != jobs91.identity(dict(row, job_id="9"))


def test_repeat_guard(monkeypatch):
    monkeypatch.setattr(jobs91.review, "history", lambda: ([{"filename": ".cache/used.gcode"}], {}))
    with pytest.raises(Conflict):
        jobs91.require_new("used.gcode")
    jobs91.require_new("restaged.gcode")


def test_frame_retention(tmp_path):
    key = "a" * 64
    for i in range(2):
        retain(tmp_path, {"job": key, "at": i}, bytes([i]))
    path = tmp_path / "runs91" / key
    assert path.with_suffix(".jpg").read_bytes() == b"\x01"
    assert len(path.with_suffix(".jsonl").read_text().splitlines()) == 2
    retain(tmp_path, {"job": "../bad", "at": 3}, b"bad")
    assert len(list(path.parent.iterdir())) == 2


@pytest.fixture
def model(tmp_path):
    p = tmp_path / "jobs" / ("a" * 32)
    p.mkdir(parents=True)
    stl = struct.pack("<80sI12fH", b"test", 1, 0, 0, 1, 0, 0, 0, 10, 0, 0, 0, 10, 0, 0)
    code = b"; HEADER_BLOCK_END\nG1 X1 E1\n"
    (p / "input.stl").write_bytes(stl)
    (p / "output.gcode").write_bytes(code)
    report = dict(
        input_sha256=hashlib.sha256(stl).hexdigest(),
        sha256=hashlib.sha256(code).hexdigest(),
        bytes=len(code),
        spool={"slot": 1},
        job=p.name,
    )
    (p / "report.json").write_text(json.dumps(report))
    (p / "result.json").write_text(
        json.dumps({"sliced_plates": [dict(total_predication=1, filaments=[])]})
    )
    return p


def test_thumbnail_round_trip(model):
    code = (model / "output.gcode").read_bytes()
    out = previews91.attach(model, code)
    assert set(previews91.extract(out)) == {96, 272}
    assert previews91.attach(model, out) == out
    assert [line for line in out.splitlines() if not line.startswith(b";")] == [b"G1 X1 E1"]


def test_changed_model(model):
    (model / "input.stl").write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        previews91.attach(model, (model / "output.gcode").read_bytes())


def test_history_snapshot_is_bound_to_run(model, monkeypatch):
    root = model.parent.parent
    row = dict(job_id="12", filename="sample.gcode", start_time=10)
    token = jobs91.identity(row)
    (root / "dashboard/v61").mkdir(parents=True)
    retain(root / "dashboard/v61", dict(job=token, at=1), b"image")
    a = Flask("history")
    a.view_functions["history"] = lambda: []
    monkeypatch.setattr(jobs91.review, "history", lambda: ([row], {}))
    monkeypatch.setattr(jobs91.review, "candidate", lambda *_: None)
    monkeypatch.setattr(jobs91.review, "press", lambda _: {})
    monkeypatch.setattr(tracking67, "info", lambda _: None)
    monkeypatch.setattr(
        jobs91.runs,
        "summary",
        lambda _: dict(id="12", name="sample", status="completed", at=50, start=10, duration=40),
    )
    jobs91.install(a, root, lambda _: model, app.summary, threading.Lock(), lambda _: None)
    client = a.test_client()
    assert client.get("/api/jobs91/frame/" + token).data == b"image"
    assert client.get("/api/jobs91/frame/" + ("d" * 64)).status_code == 404
    assert client.get("/api/jobs91/thumb/" + token).status_code == 404


def test_restage_and_delete(model, monkeypatch):
    root = model.parent.parent
    calls = []
    a = Flask("isolated")
    a.view_functions["history"] = lambda: []
    monkeypatch.setattr(jobs91.review, "history", lambda: ([], {}))
    jobs91.install(
        a, root, lambda key: root / "jobs" / key, app.summary, threading.Lock(), calls.append
    )
    c = a.test_client()
    url = "/api/jobs91/" + model.name + "/"
    body = {"hash": app.summary(model)["hash"], "confirmed": True}
    assert c.post(url + "restage", json={}).status_code == 400
    assert c.post(url + "restage", json=dict(body, hash="stale")).status_code == 409
    assert not calls
    (model / "receipt66.json").write_text('{"filename":"original.gcode"}')
    response = c.post(url + "restage", json=body)
    assert response.status_code == 200
    new = model.parent / response.json["id"]
    assert calls == [["--stage", new.name]]
    assert jobs91.origin(new) == model.name
    assert not (new / "receipt66.json").exists()
    assert c.post(url + "delete", json=body).status_code == 409
    assert (model / "receipt66.json").exists()
    assert c.post(url + "delete", json=dict(body, removeLocal=True)).status_code == 200
    assert jobs91.archived(root, model.name)
    assert not model.exists() and (new / "input.stl").is_file()


def test_unique_stage_name(tmp_path, monkeypatch):
    monkeypatch.setattr(tracking67, "STAGE", tmp_path)
    monkeypatch.setattr(tracking67, "INDEX", tmp_path / "index.json")
    key = "plus4-s1-v1-f7-c1-" + "a" * 32 + ".gcode"
    f = tracking67.publish(key, b"sample", "Sample.stl", ["Sample.gcode"])
    assert f.name != "Sample.gcode"
    assert tracking67.lookup(f.name) == key
    with pytest.raises(ValueError, match="Already staged"):
        tracking67.publish(key, b"sample", "Sample.stl", [])
