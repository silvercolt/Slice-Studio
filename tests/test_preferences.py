import json
import sqlite3
import subprocess
import time
from contextlib import closing

import pytest

import app
import health
import preferences


@pytest.fixture
def site(tmp_path, monkeypatch):
    for directory in ("dashboard/monitor", "dashboard/v61", "profiles"):
        (tmp_path / directory).mkdir(parents=True)
    monkeypatch.setattr(app, "ROOT", tmp_path)
    client = app.app.test_client()
    client.environ_base.update(HTTP_X_SESSION=app.KEY, HTTP_ORIGIN=app.ORIGIN)
    return client


URL = "/api/preferences"
DATA = {"revision": 1, "label": "  Studio A  ", "refresh": 30}


def test_upgrade_and_conflicts(site, tmp_path):
    machine = tmp_path / "profiles/machine.json"
    machine.write_text(json.dumps({"printer_settings_id": "My Plus4", "token": "private"}))
    marker = tmp_path / "dashboard/v61/manual-only"
    marker.touch()
    client = site
    first = client.get(URL, base_url=app.ORIGIN)
    assert first.json == dict(label="My Plus4", refresh=0, baseline="Alerts only", revision=1)
    assert client.post(URL, json=DATA, base_url=app.ORIGIN).status_code == 400
    token = client.get("/api/csrf", base_url=app.ORIGIN).json["token"]
    headers = {"X-CSRFToken": token}

    def save(payload):
        return client.post(URL, json=payload, base_url=app.ORIGIN, headers=headers)

    for invalid in (
        [],
        None,
        {"refresh": 30},
        dict(DATA, token="bad"),
        dict(DATA, refresh=True),
        dict(DATA, label=" "),
        dict(DATA, revision=-1),
    ):
        assert save(invalid).status_code in (400, 415)
    client.environ_base["HTTP_ORIGIN"] = "https://untrusted.invalid"
    assert save(DATA).status_code == 403
    client.environ_base["HTTP_ORIGIN"] = app.ORIGIN
    saved = save(DATA)
    assert saved.json == dict(label="Studio A", refresh=30, revision=2, baseline="Alerts only")
    assert save(DATA).status_code == 409
    assert marker.exists() and "private" in machine.read_text()
    marker.unlink()
    assert preferences.store(tmp_path) == saved.json
    assert app.app.test_client().get(URL, base_url=app.ORIGIN).status_code == 403


def test_fail_closed(site, tmp_path):
    path = tmp_path / "dashboard/monitor/preferences.sqlite3"
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA user_version=99")
    response = site.get(URL, base_url=app.ORIGIN)
    assert response.status_code == 503 and str(tmp_path) not in response.text
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (99,)
    path.unlink()
    path.symlink_to(tmp_path / "other")
    assert site.get(URL, base_url=app.ORIGIN).status_code == 503
    assert not (tmp_path / "other").exists()


def test_legacy_defaults(site, tmp_path):
    (tmp_path / "profiles/machine.json").write_text("{")
    (tmp_path / "dashboard/v61/.initialized").touch()
    assert preferences.store(tmp_path) == dict(
        label="Plus4", refresh=0, revision=1, baseline="Manual-only marker absent"
    )
    assert site.get("/api/health", base_url=app.ORIGIN).json == {"mode": "Demo"}
    assert app.app.test_client().get("/api/health", base_url=app.ORIGIN).status_code == 403


def test_health_evidence(site, tmp_path, monkeypatch):
    calls = []

    def inspect(args, **kwargs):
        calls.append(args)
        assert kwargs["timeout"] == 2 and args[2] == "inspect"
        return subprocess.CompletedProcess(
            args, 0, "true" if args[1] == "container" else "sha256:abc"
        )

    monkeypatch.setattr(health.subprocess, "run", inspect)
    monkeypatch.setenv("STUDIO_VISION", "0")
    monkeypatch.setenv("STUDIO_SLICER", "docker")
    (tmp_path / "profiles/machine.json").touch()
    current = {"checked": time.time(), "online": True}
    assert health.capabilities(tmp_path, current, True) == dict(
        mode="LAN",
        printer="Online",
        connector="Running",
        slicer="Installed",
        detector="Disabled",
        profile="Present",
    )
    assert len(calls) == 2
    monkeypatch.setenv("STUDIO_VISION", "1")
    path = tmp_path / "dashboard/v61/vision.json"
    assert health.detector(path) == "Unknown"
    for event, expected in [
        ({"at": 0}, "Stale"),
        ({"at": time.time(), "misses": 2}, "Check worker"),
        ({"at": time.time()}, "Reporting"),
    ]:
        path.write_text(json.dumps(event))
        assert health.detector(path) == expected

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("docker", 2)

    monkeypatch.setattr(health.subprocess, "run", timeout)
    degraded = health.capabilities(tmp_path, {"checked": 1, "online": True}, True)
    assert degraded["printer"] == "Check telemetry"
    assert degraded["connector"] == degraded["slicer"] == "Unknown"


def test_setup_progress_is_separate_and_revisioned(site, tmp_path):
    url = "/api/setup"
    assert app.app.test_client().get(url, base_url=app.ORIGIN).status_code == 403
    original = preferences.store(tmp_path)
    first = site.get(url, base_url=app.ORIGIN).json
    assert first["state"] == "new"
    payload = dict(first, target="vision", step=5, state="active")
    assert site.post(url, base_url=app.ORIGIN, json=payload).status_code == 400
    token = site.get("/api/csrf", base_url=app.ORIGIN).json["token"]

    def save(data):
        return site.post(url, base_url=app.ORIGIN, json=data, headers={"X-CSRFToken": token})

    for invalid in (
        dict(payload, secret="no"),
        dict(payload, target=[]),
        dict(payload, step=True),
        dict(payload, state="finished"),
        dict(payload, revision=0),
        dict(payload, state="other"),
    ):
        assert save(invalid).status_code == 400
    saved = save(payload)
    assert saved.json == dict(payload, revision=2)
    assert save(payload).status_code == 409
    assert site.get(url, base_url=app.ORIGIN).json == saved.json
    assert preferences.store(tmp_path) == original
    assert save(dict(saved.json, step=6, state="finished")).json["state"] == "finished"
