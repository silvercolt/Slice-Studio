"""First references use a local, simulated printer and synthetic frames only."""

import base64
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

from flask import Flask
from PIL import Image
import pytest

from connector import managed
import first_references as first
import reference_scope as scope

EXPECTED = "Plus4"


def jpeg(alternate=False):
    image = Image.linear_gradient("L").resize((640, 480))
    if alternate:
        image = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    buffer = BytesIO()
    image.save(buffer, "JPEG")
    return buffer.getvalue()


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    env = {
        "STUDIO_MANAGED_CALIBRATION": "1",
        "STUDIO_PRINTER_ID": "a" * 32,
        "STUDIO_BINDING_REVISION": "7",
        "STUDIO_PRINTER_HOSTNAME": EXPECTED,
        "MOONRAKER_URL": "http://fixture:7125",
        "CAMERA_BASE": "http://fixture:10088",
    }
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(managed, "FOLDER", tmp_path / "calibration")
    monkeypatch.setattr(managed, "SOCKET", "review.sock")
    monkeypatch.setattr(first, "PAIR", Path("."))
    app = Flask(__name__)
    app.secret_key = os.urandom(32)
    app.add_url_rule(
        "/calibrate", "fixture_calibrate", lambda: first.submit(lambda: EXPECTED), methods=["POST"]
    )
    client = app.test_client()
    with app.test_request_context(base_url="https://studio.invalid"):
        data = dict(
            confirmed=True,
            expected=EXPECTED,
            empty=first.capture(EXPECTED, jpeg()).json,
            alternate=first.capture(EXPECTED, jpeg(True)).json,
        )
        pair = first.review(scope.binding(EXPECTED), data)
    state = dict(
        webhooks=dict(state="ready"),
        print_stats=dict(state="standby"),
        idle_timeout=dict(state="Idle"),
        pause_resume=dict(is_paused=False),
        virtual_sdcard=dict(is_active=False),
    )
    info = dict(state="ready", hostname=EXPECTED)

    def simulate(path):
        return info if path == "/printer/info" else dict(status=state)

    def submit(value):
        return client.post("/calibrate", base_url="https://studio.invalid", json=value)

    return SimpleNamespace(
        app=app,
        data=data,
        pair=pair,
        info=info,
        simulate=simulate,
        state=state,
        submit=submit,
        client=client,
        scope=scope.binding(EXPECTED),
    )


def test_browser_review_requires_fresh_evidence(site, monkeypatch):
    exchange = MagicMock(return_value=True)
    monkeypatch.setattr(first, "exchange", exchange)
    assert site.client.post("/calibrate", json=site.data).status_code == 403
    assert site.client.post("/calibrate", base_url="https://studio.invalid").status_code == 400
    for update in [
        dict(confirmed=False),
        dict(expected="Other"),
        dict(empty=site.data["alternate"]),
        dict(extra="arbitrary"),
        dict(empty=dict(site.data["empty"], proof="forged")),
        dict(empty=dict(site.data["empty"], frame="YWJj")),
    ]:
        assert site.submit(dict(site.data, **update)).status_code == 409
    monkeypatch.setenv("CAMERA_BASE", "http://other")
    assert site.submit(site.data).status_code == 409
    monkeypatch.setenv("CAMERA_BASE", "http://fixture:10088")
    exchange.assert_not_called()
    assert site.submit(site.data).json == {"installed": True}
    exchange.assert_called_once_with(site.scope, site.pair)
    exchange.return_value = False
    assert site.submit(site.data).status_code == 409
    exchange.side_effect = TimeoutError
    assert site.submit(site.data).status_code == 503
    monkeypatch.setenv("STUDIO_MANAGED_CALIBRATION", "0")
    assert site.submit(site.data).status_code == 403


def test_legacy_demo_keeps_export_only(site):
    with site.app.test_request_context():
        assert set(first.capture(EXPECTED, jpeg()).json) == {"frame"}


@pytest.mark.parametrize(
    "key,value",
    [
        ("STUDIO_PRINTER_ID", ""),
        ("STUDIO_BINDING_REVISION", "01"),
        ("MOONRAKER_URL", "http://user@fixture"),
        ("CAMERA_BASE", "https://fixture/video"),
        ("STUDIO_PRINTER_HOSTNAME", "other"),
    ],
)
def test_reject_untrusted_origin(site, monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    with pytest.raises(ValueError):
        scope.binding(EXPECTED)


def test_receiver_reads_only_bounded_results(site, monkeypatch):
    factory = MagicMock()
    monkeypatch.setattr(managed, "HTTPConnection", factory)
    response = factory.return_value.getresponse.return_value.__enter__.return_value
    response.status = 200
    response.read.return_value = b'{"result":{"state":"ready"}}'
    assert managed.probe("/printer/info") == dict(state="ready")
    factory.return_value.request.assert_called_once_with("GET", "/printer/info")
    for status, content in [(302, b""), (200, b"x" * 65537)]:
        response.status = status
        response.read.return_value = content
        with pytest.raises(ValueError):
            managed.probe("/printer/info")
    assert factory.return_value.close.call_count == 3


def test_receiver_rejects_invalid_pair_scope_and_busy(site, monkeypatch):
    monkeypatch.setattr(managed, "probe", site.simulate)
    message = dict(binding=site.scope, pair=site.pair, issued=time.monotonic())
    for update in [
        dict(issued=0),
        dict(issued=time.monotonic() + 1000),
        dict(binding="other"),
        dict(pair=dict(site.pair, alternate=site.pair["empty"])),
    ]:
        with pytest.raises(ValueError):
            managed.install(json.dumps(dict(message, **update)).encode())
    site.info["state"] = "paused"
    with pytest.raises(ValueError, match="Printer mismatch"):
        managed.verify_target(site.scope)
    site.info["state"] = "ready"
    site.state["print_stats"]["state"] = "printing"
    with pytest.raises(ValueError, match="Printer busy"):
        managed.install(json.dumps(message).encode())
    assert not managed.FOLDER.exists()
    assert managed.main(["ready"]) == 1
    with pytest.raises(ValueError):
        managed.main(["invalid"])
    client = MagicMock()
    client.makefile.return_value.__enter__.return_value.read.return_value = b"invalid"
    managed.receive(client)
    client.sendall.assert_called_once_with(b"rejected")


@pytest.mark.skipif(sys.platform != "linux", reason="Rootless Linux UNIX socket contract")
def test_one_shot_install_and_integrity(site, monkeypatch):
    monkeypatch.setattr(managed, "probe", site.simulate)
    monkeypatch.setattr(managed.os, "umask", lambda _: None)
    real_sleep = time.sleep
    until = time.monotonic() + 5

    def wait(_):
        if time.monotonic() >= until:
            raise AssertionError("No bounded request received")
        real_sleep(0.01)

    monkeypatch.setattr(managed.time, "sleep", wait)
    with ThreadPoolExecutor(1) as pool:
        receiver = pool.submit(managed.main, ["receive"])
        assert site.submit(site.data).json == {"installed": True}
        assert receiver.result(timeout=6) == 0
    assert not Path(managed.SOCKET).exists()
    assert managed.main(["ready"]) == 0
    assert (managed.FOLDER / "empty.jpg").read_bytes() == base64.b64decode(site.pair["empty"])
    with pytest.raises(ValueError):
        managed.install(b"{}")
    monkeypatch.setenv("STUDIO_BINDING_REVISION", "8")
    assert not managed.ready()
    monkeypatch.setenv("STUDIO_BINDING_REVISION", "7")
    (managed.FOLDER / "chain.rgb").write_bytes(b"tampered")
    assert not managed.ready()


@pytest.mark.skipif(sys.platform != "linux", reason="Printer integration runs on Linux")
def test_secure_setup_issues_receipts_after_hostname_check(site, monkeypatch):
    import setup_checks
    import studio_config
    import v6monitor

    monkeypatch.setattr(studio_config, "PRINTER", scope.origin("MOONRAKER_URL").geturl())
    monkeypatch.setattr(studio_config, "CAMERA", scope.origin("CAMERA_BASE").geturl())

    def fetch(url, limit):
        if url.endswith("/printer/info"):
            return json.dumps({"result": site.info}).encode()
        assert url == "http://fixture:10088/webcam/?action=snapshot"
        return jpeg()

    monkeypatch.setattr(v6monitor, "fetch", fetch)
    setup_checks.install(site.app)

    def check(action):
        return site.client.post(
            "/api/setup/check",
            base_url="https://studio.invalid",
            json=dict(action=action, expected=EXPECTED),
        )

    assert check("printer").json == {"verified": True, "managed": True}
    assert check("camera").json["proof"]
    monkeypatch.setenv("CAMERA_BASE", "http://other")
    assert check("camera").status_code == 409
