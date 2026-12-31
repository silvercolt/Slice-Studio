"""Exercise alert retention, private delivery and run-level attribution without external services."""

from pathlib import Path
import hashlib
import io
import json
import os
import runpy
import struct
import sys
import time
from unittest.mock import Mock, MagicMock
import pytest
from flask import Flask
import requests
import pywebpush

import v6monitor as v
from v61 import mailer, notify, push
from v63 import rich
from v65 import runs

HOST = "monitor.invalid"
URL = "https://" + HOST
NAME = "cup.gcode"
PHOTO = b"\xff\xd8" + bytes(2000) + b"\xff\xd9"


@pytest.fixture
def site(tmp_path, monkeypatch):
    root = tmp_path / "dashboard"
    d = root / "v61"
    for module, attr, value in [
        (notify, "D", d),
        (notify, "OUT", d / "outbox"),
        (notify, "SUB", d / "subs"),
        (rich, "ROOT", tmp_path),
        (rich, "D", root / "v63"),
        (rich, "EVENTS", root / "v63/events"),
        (push, "PUB", d / "public.txt"),
        (push, "KEY", d / "key.pem"),
        (rich.config, "HOST", HOST),
        (v.tracking, "info", lambda _: None),
        (v, "snapshot", lambda: dict(name=NAME, layer=13, layers=30)),
        (v, "fetch", lambda *_: PHOTO),
        (mailer, "credential", lambda: None),
    ]:
        monkeypatch.setattr(module, attr, value)
    for p in (notify.OUT, notify.SUB, rich.EVENTS):
        p.mkdir(parents=True)
    app = Flask(__name__)
    notify.routes(app)
    runs.install(app)
    return app.test_client()


def test_event_model_details_and_seven_day_retention(site, monkeypatch):
    monkeypatch.setattr(v.tracking, "info", lambda _: dict(job="abc"))
    assert rich.model(NAME) == ["Model details unavailable"]
    p = rich.ROOT / "jobs/abc"
    p.mkdir(parents=True)
    spool = dict(brand="Test", product="PLA", slot=1, nozzle=210, bed=60, plate="PEI")
    g = b"; total layer number: 20\n; nozzle_diameter = 0.4\n; layer_height = 0.16\n; estimated printing time (normal mode) = 20m\n"
    (p / "output.gcode").write_bytes(g)
    notify.write(
        p / "report.json", dict(spool=spool, bytes=len(g), filaments=[{"total_used_g": 12.5}])
    )
    (p / "fusion.json").touch()
    assert rich.model(NAME)[0] == "Fusion export abc"
    notify.write(p / "dashboard.json", dict(name="<cup>"))
    model = p / "input.stl"
    model.write_bytes(bytes(84))
    assert rich.dimensions(model) == ""
    model.write_bytes(bytes(80) + struct.pack("<I12x9f2x", 1, 0, 0, 0, 12, 0, 1, 4, 6, 8))
    key, summary, image, brief = rich.build(
        dict(title="Finished", at=time.time(), text="Inspect", name=NAME)
    )
    assert "12 × 6 × 8 mm" in summary and "0.4 mm nozzle" in summary
    assert "12.50 g" in summary and "20 layers" in summary and "20m" in summary
    assert image == PHOTO and "Slot 1" in brief
    path = "/alerts/" + key
    assert site.get(path, base_url=URL).status_code == 200
    assert b"&lt;cup&gt;" in site.get(path, base_url=URL).data
    assert site.get(path + "/photo.jpg", base_url=URL).data == PHOTO
    for file in rich.EVENTS.iterdir():
        os.utime(file, (1, 1))
    assert site.get(path, base_url=URL).status_code == 404
    rich.purge()
    assert not list(rich.EVENTS.iterdir())
    monkeypatch.setattr(v, "fetch", lambda *_: b"\xff\xd8\xff\xd9")
    (p / "report.json").write_text("malformed")
    key, summary, image, _ = rich.build(dict(title="Alert", at=100, text="Paused", name=NAME))
    assert (
        image is None and "No previous image" in summary and "Model details unavailable" in summary
    )
    assert site.get("/alerts/" + key + "/photo.jpg", base_url=URL).status_code == 404


def test_completed_history_and_alert_filters(site):
    prev = dict(historyAt=1, history=[dict(id="known")], alerts={"job": {}})
    records = [
        dict(id=k, status=k, name=NAME, at=10)
        for k in ["completed", "in_progress", "cancelled", "error", "known"]
    ]
    alerts = {
        k: dict(level="warning", text=k) for k in ("pause", "unknown", "job", "stall", "other")
    }
    alerts["overheat"] = dict(level="error", text="Too hot")
    current = dict(historyAt=10, history=records, alerts=alerts)
    for _ in range(2):
        notify.messages(prev, current, 10)
    items = [notify.read(p) for p in notify.OUT.glob("*.json")]
    assert sorted(item["title"] for item in items) == [
        "Print complete",
        "Print failed",
        "Printer alert",
        "Printer alert",
    ]
    assert {i["jobId"] for i in items} == {None, "completed", "error"}
    assert {i["context"] for i in items if not i["jobId"]} == {"Layer 13 of 30"}


def test_dispatch_claims_once_even_if_delivery_uncertain(site, monkeypatch):
    notify.queue("once", "Check plate", "Inspect")
    for code in (0, 1, 2):
        notify.write(notify.SUB / f"{code}.json", dict(code=code))
    monkeypatch.setattr(mailer, "credential", lambda: True)
    send = Mock(side_effect=TimeoutError)
    monkeypatch.setattr(mailer, "send", send)
    monkeypatch.setattr(notify, "sendpush", lambda sub, *_: sub["code"])

    class StopWorker(Exception):
        pass

    monkeypatch.setattr(notify.time, "sleep", Mock(side_effect=StopWorker))
    for _ in range(2):
        with pytest.raises(StopWorker):
            notify.dispatch()
        notify.queue("once", "again", "Inspect")
    send.assert_called_once()
    report = notify.read(notify.D / "last-delivery.json")
    assert report["mail"] == "Delivery unconfirmed" and report["push"] == "1/3 accepted"
    assert not (notify.SUB / "2.json").exists()
    assert notify.read(rich.EVENTS / (report["event"] + ".json"))["push"] == report["push"]
    assert not list(notify.OUT.glob("*.json"))
    f = notify.OUT / "forced.done"
    notify.write(f, dict(at=0, title="Expired", text="Done"))
    notify.deliver(f)
    assert notify.read(notify.D / "last-delivery.json")["mail"] == "Expired"
    send.assert_called_once()


def subscription():
    return dict(
        endpoint="https://fcm.googleapis.com/fixture",
        keys=dict(p256dh=push.code(bytes(65)), auth=push.code(bytes(16))),
    )


def test_subscription_requires_test_and_manual_mode_confirmation(site, monkeypatch):
    push.init()
    before = push.PUB.read_text()
    push.init()
    assert before == site.get("/api/channels").json["key"]
    (notify.D / "sw.js").write_bytes(b"worker")
    from pathlib import Path

    response = site.get("/push-worker.js")
    assert response.data == Path(notify.__file__).with_name("sw.js").read_bytes()
    assert response.data != b"worker"

    def post(action, data):
        return site.post("/api/channels/" + action, json=data, base_url=URL)

    assert site.post("/api/channels/manual", json={}).status_code == 403
    assert post("manual", {}).json == {"enabled": False}
    assert post("automatic", {}).status_code == 404
    assert not site.get("/api/channels").json["enabled"]
    assert post("automatic", dict(confirm=True)).json == {"enabled": True}
    assert post("subscribe", {}).status_code == 400
    launch = Mock(side_effect=[TimeoutError, Mock(returncode=0)])
    monkeypatch.setattr(notify.subprocess, "run", launch)
    sub = subscription()
    assert post("subscribe", sub).status_code == 502
    assert site.get("/api/channels").json["devices"] == 0
    assert post("subscribe", sub).status_code == 200
    assert "Already" in post("subscribe", sub).json["status"]
    assert launch.call_count == 2
    assert json.loads(launch.call_args.kwargs["input"])[0] == sub
    assert site.get("/api/channels").json["devices"] == 1
    assert post("unsubscribe", sub).json["status"] == "Unsubscribed"
    assert site.get("/api/channels").json["devices"] == 0


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/x",
        "https://fcm.googleapis.com:999/x",
        "https://other.invalid/x",
        "https://fcm.googleapis.com/x#fragment",
    ],
)
def test_untrusted_destinations_rejected(endpoint):
    with pytest.raises(ValueError):
        push.validate(dict(subscription(), endpoint=endpoint))
    sub = subscription()
    sub["keys"]["auth"] = "bad"
    with pytest.raises(ValueError):
        push.validate(sub)


def test_push_disables_redirects_and_preserves_event(monkeypatch):
    monkeypatch.setattr(sys, "path", sys.path.copy())
    post = Mock(return_value=Mock(status_code=201))
    monkeypatch.setattr(requests.Session, "request", post)

    def outgoing(**kw):
        assert json.loads(kw["data"])["event"] == "report"
        return kw["requests_session"].post(kw["subscription_info"]["endpoint"])

    monkeypatch.setattr(pywebpush, "webpush", outgoing)
    assert push.deliver(subscription(), "Test", "Inspect", "report")
    assert not post.call_args.kwargs["allow_redirects"]
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(json.dumps([subscription(), "Test", "Inspect", "report"])),
    )
    with pytest.raises(SystemExit) as result:
        runpy.run_path(push.__file__, run_name="__main__")
    assert result.value.code == 0


def test_multipart_email_escapes_content_and_loads_private_credential(tmp_path, monkeypatch):
    monkeypatch.setattr(mailer, "ACCOUNT", "alerts@example.invalid")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))
    with pytest.raises(RuntimeError):
        mailer.password_from_service()
    f = tmp_path / "studio-smtp"
    f.write_text("fixture")
    f.chmod(0o600)
    transport = MagicMock()
    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", transport)
    mailer.send("<pause>", "<check>", photo=PHOTO, event="abc")
    smtp = transport.return_value.__enter__.return_value
    smtp.login.assert_called_once_with(mailer.ACCOUNT, "fixture")
    msg = smtp.send_message.call_args.args[0]
    html = msg.get_body(("html",)).get_content()
    assert "&lt;pause&gt;" in html and "&lt;check&gt;" in html and "/alerts/abc" in html
    assert [
        part.get_payload(decode=True)
        for part in msg.walk()
        if part.get_content_type() == "image/jpeg"
    ] == [PHOTO]


def test_mail_setup_uses_terminal_only_and_never_saves_password(tmp_path, monkeypatch):
    import getpass

    source = Path(mailer.__file__)
    original = Path.resolve
    monkeypatch.setattr(
        Path,
        "resolve",
        lambda self, *a, **kw: (
            tmp_path / "mailer.py" if self == source else original(self, *a, **kw)
        ),
    )
    monkeypatch.setattr(mailer.config, "EMAIL", "alerts@example.invalid")
    monkeypatch.setattr(sys, "stdin", Mock(isatty=lambda: True))
    monkeypatch.setattr(getpass, "getpass", Mock(side_effect=["short", "z" * 16]))
    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", MagicMock())
    runpy.run_path(str(source), run_name="__main__")
    assert (tmp_path / "smtp-tested").read_text().isdigit()
    assert {p.name for p in tmp_path.iterdir()} == {"smtp-tested"}


def test_run_details_require_exact_job_and_end_and_limit_links_to_lan(site, monkeypatch):
    now = int(time.time())
    row = dict(
        job_id=4,
        filename="folder/" + NAME,
        status="completed",
        start_time=now - 300,
        end_time=now,
        metadata=dict(filament_name="Test PLA", nozzle_diameter=0.4, layer_height=0.16),
    )
    job = runs.summary(row)
    assert job["name"] == NAME and job["id"] == "4"
    history = dict(
        history=[job],
        events=[dict(at=now - 5, text="No file progress"), dict(at=now - 350, text="other")],
    )
    monkeypatch.setattr(v, "snapshot", lambda: history)
    rec = dict(name=NAME, title="Test", at=now, jobId="4", ended=now, image=True)
    notify.write(rich.EVENTS / ("a" * 32 + ".json"), rec)
    notify.write(rich.EVENTS / ("b" * 32 + ".json"), dict(rec, ended=now - 1))
    (rich.EVENTS / ("c" * 32 + ".json")).write_text("{")
    assert runs.belongs(job, dict(name=NAME, queued=now - 100))
    assert not runs.belongs(job, dict(name=NAME, queued=now - 500))
    digest = hashlib.sha256(f"history:4:{now}".encode()).hexdigest()
    notify.write(
        notify.OUT / (digest + ".done"), dict(at=now - 100, title="Legacy", text="inspect")
    )
    path = f"/api/run/4?end={now}"
    assert site.get(path + "0").status_code == 404
    public = site.get(path).json
    assert [a["title"] for a in public["alerts"]] == ["Legacy", "Test"]
    assert all(row["key"] is None for row in public["alerts"])
    assert len(public["events"]) == 1 and "Test PLA" in public["spec"]
    assert site.get(path, base_url=URL).json["alerts"][-1]["key"] == "a" * 32
