"""Simulate two independent monitor processes using only the shared summary directory."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import sys
import time

from flask import Flask
import pytest

import fleet_status as fleet


def sample(**kwargs):
    state = dict(
        online=True,
        mode="printing",
        name="part.gcode",
        checked=time.time(),
        progress=25,
        controlId="c" * 64,
    )
    state.update(kwargs)
    return state


@pytest.fixture
def site(tmp_path, monkeypatch):
    a, b = (dict(id=key * 32, label=key.upper(), revision=1, enabled=True) for key in ("a", "b"))
    for p in (a, b):
        (tmp_path / p["id"]).mkdir()
    data = dict(current=a["id"], printers=[a, b])
    module = SimpleNamespace(registry=lambda _: data)
    monkeypatch.setitem(sys.modules, "dashboard.fleet_registry", module)
    monkeypatch.setenv("STUDIO_FLEET_STATUS", str(tmp_path))
    monkeypatch.delenv("STUDIO_VISION", raising=False)
    app = Flask(__name__)
    app.add_url_rule("/api/fleet/status", "overview", fleet.overview)
    fleet.binding.cache_clear()
    yield SimpleNamespace(
        root=tmp_path, a=a, b=b, data=data, client=app.test_client(), module=module
    )
    fleet.binding.cache_clear()


def latest(site):
    return site.client.get("/api/fleet/status", base_url="https://studio.test").json["printers"]


def store(site, printer, /, **extra):
    path = site.root / printer["id"] / "overview.json"
    data = fleet.observation(printer, sample())
    data.update(extra)
    path.write_text(json.dumps(data))
    return path


def test_simultaneous_disconnect_reconnect(site):
    fleet.initialize()
    with ThreadPoolExecutor(2) as pool:
        one = pool.submit(fleet.publish, sample(alerts={"job": {"text": "private"}}))
        two = pool.submit(store, site, site.b, progress=77)
        one.result()
        two.result()
    a, b = latest(site)
    assert a["alerts"] == 1 and b["alerts"] == 0
    assert a["name"] == b["name"] == "part.gcode"
    assert a["job"] != b["job"]
    assert a["progress"] == 25 and b["progress"] == 77
    assert "private" not in str(a)
    fleet.publish(sample(online=False))
    store(site, site.b, progress=80)
    a, b = latest(site)
    assert a["mode"] == "offline" and "name" not in a and "job" not in a
    assert b["progress"] == 80
    fleet.publish(sample(mode="paused", controlId=None))
    a, b = latest(site)
    assert a["mode"] == "paused" and "name" not in a
    fleet.publish(sample(name="new.gcode", controlId="d" * 64))
    a, b = latest(site)
    assert a["name"] == "new.gcode" and b["name"] == "part.gcode"


def test_monitor_starts_before_registration(site):
    site.a["enabled"] = False
    fleet.initialize()
    fleet.publish(sample())
    assert latest(site)[0]["mode"] == "disabled"
    site.a["enabled"] = True
    fleet.publish(sample())
    assert latest(site)[0]["mode"] == "printing"


def test_revision_restart_and_alert_identity(site, monkeypatch):
    fleet.publish(sample())
    assert fleet.alert_title("Printer alert") == "A · aaaaaaaa · Printer alert"
    site.a["revision"] = 2
    fleet.publish(sample())
    assert latest(site)[0]["mode"] == "unavailable"
    assert fleet.alert_title("Printer alert").startswith("Unverified printer")
    fleet.binding.cache_clear()
    fleet.initialize()
    assert not (site.root / site.a["id"] / "overview.json").exists()
    fleet.publish(sample())
    assert latest(site)[0]["name"] == "part.gcode"
    site.a["enabled"] = False
    fleet.binding.cache_clear()
    fleet.initialize()
    assert latest(site)[0]["mode"] == "disabled"
    assert latest(site) == [
        dict(id=site.a["id"], label="A", mode="disabled"),
        dict(id=site.b["id"], label="B", mode="unavailable"),
    ]
    monkeypatch.delenv("STUDIO_FLEET_STATUS")
    fleet.initialize()
    fleet.publish(sample())
    assert fleet.alert_title("title") == "title"
    assert latest(site) == []


@pytest.mark.parametrize(
    "changes",
    [
        dict(printer="a" * 32),
        dict(revision=99),
        dict(generation=""),
        dict(mode="invalid"),
        dict(alerts=-1),
        dict(checked="now"),
        dict(checked=0),
        dict(observed=0),
        dict(job="malformed"),
        dict(name="bad\nname"),
        dict(progress=1234),
    ],
)
def test_bad_scope_stale_and_malformed_never_hide_peer(site, changes):
    fleet.publish(sample())
    store(site, site.b, **changes)
    a, b = latest(site)
    assert a["name"] == "part.gcode"
    assert b == dict(id=site.b["id"], label="B", mode="unavailable")


def test_untrusted_summaries(site):
    assert site.client.get("/api/fleet/status").json["printers"] == []
    path = store(site, site.b)
    path.write_bytes(b" " * 4096)
    assert latest(site)[1]["mode"] == "unavailable"
    path.unlink()
    if hasattr(os, "mkfifo"):
        os.mkfifo(path)
        assert latest(site)[1]["mode"] == "unavailable"
        path.unlink()
    if os.name == "posix":
        path.symlink_to(store(site, site.a))
        assert latest(site)[1]["mode"] == "unavailable"
        path.unlink()
        path.parent.rmdir()
        path.parent.symlink_to(site.root / site.a["id"])
        assert latest(site)[1]["mode"] == "unavailable"
    site.b["id"] = "../escape"
    assert latest(site)[1]["mode"] == "unavailable"


def test_missing_registry_is_nonfatal(site, monkeypatch):
    def broken(_):
        raise ValueError("private")

    monkeypatch.setattr(site.module, "registry", broken)
    fleet.initialize()
    fleet.publish(sample())
    response = site.client.get("/api/fleet/status", base_url="https://studio.test")
    assert response.status_code == 503
    assert b"private" not in response.data
