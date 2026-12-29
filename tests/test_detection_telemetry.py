"""Replay print state changes and G-code offsets on a disconnected read-only monitor."""

import base64
import hashlib
import io
import json
import os
import time
from unittest.mock import Mock

import pytest
from flask import Flask
from PIL import Image
import eta68 as eta
import v6monitor as monitor
from v61 import notify

NAME = "cup.gcode"
NOW = 10000


@pytest.fixture
def telemetry(monkeypatch, tmp_path):
    for module, name, value in [
        (monitor, "DIR", tmp_path / "monitor"),
        (monitor, "PATH", tmp_path / "monitor/snapshot.json"),
        (monitor, "_STAGED", tmp_path),
        (monitor.tracking, "STAGE", tmp_path),
        (monitor.tracking, "info", lambda _: None),
        (notify, "messages", Mock()),
    ]:
        monkeypatch.setattr(module, name, value)
    monitor.DIR.mkdir()
    q = dict(
        print_stats=dict(
            filename=NAME,
            state="printing",
            print_duration=120,
            total_duration=200,
            info=dict(current_layer=4, total_layer=24),
        ),
        virtual_sdcard=dict(file_position=100, file_size=2000, is_active=True, progress=0.05),
        webhooks=dict(state="ready"),
        pause_resume=dict(is_paused=False),
        extruder=dict(target=200, temperature=201),
        heater_bed=dict(target=60, temperature=60),
    )
    for key in monitor.SENSORS:
        q[key] = dict(enabled=True, filament_detected=True)
    return q


def tick(q, previous=None, now=NOW):
    return monitor.evaluate(previous or {}, {"status": q}, now)


def test_stall_and_thermal_watchdogs_require_continuity(telemetry):
    q = telemetry
    s = tick(q)
    assert not s["alerts"] and s["progress"] == 5
    q["extruder"]["temperature"] = 179
    q["virtual_sdcard"]["is_active"] = False
    q[monitor.SENSORS[0]]["enabled"] = False
    q.pop(monitor.SENSORS[1])
    for elapsed in range(10, 320, 10):
        s = tick(q, s, NOW + elapsed)
        assert ("stall" in s["alerts"]) == (elapsed >= 310)
        assert ("feed_coverage" in s["alerts"]) == (elapsed >= 30)
        assert ("inactive" in s["alerts"]) == (elapsed >= 70)
        assert ("extruder" in s["alerts"]) == (elapsed >= 100)
    assert s["alerts"]["extruder"]["level"] == "error"
    reset = tick(q, s, NOW + 400)
    assert not reset["alerts"] and reset["events"][0]["text"].startswith("Cleared:")
    restart = tick(q, dict(s, position=110), NOW + 320)
    assert "stall" not in restart["alerts"]


def test_sensor_modes_and_error_recovery(telemetry, monkeypatch):
    q = telemetry
    q[monitor.SENSORS[0]].update(filament_detected=False)
    q[monitor.SENSORS[1]].update(enabled=False)
    q["heater_bed"]["temperature"] = float("nan")
    q["virtual_sdcard"].clear()
    assert set(tick(q)["alerts"]) == {"position", "feed_missing", "heater_bed"}
    q["print_stats"]["state"] = "completed"
    assert tick(q)["sensors"][1]["display"].startswith("Standby")
    q["print_stats"]["state"] = "printing"
    q["pause_resume"]["is_paused"] = True
    s = tick(q)
    assert s["mode"] == "paused" and s["sensors"][1]["display"].startswith("Paused")
    q["pause_resume"]["is_paused"] = False
    q["heater_bed"].update(target=0, temperature=60)
    q["print_stats"]["info"]["current_layer"] = 24
    monkeypatch.setattr(monitor.tracking, "info", lambda _: dict(job="demo"))
    assert tick(q)["sensors"][1]["display"] == "Finishing"
    q["print_stats"]["state"] = "error"
    q["webhooks"].update(state="shutdown", state_message="halt")
    s = tick(q)
    assert {"firmware", "job"} == set(s["alerts"])
    for i in (1, 2, 3):
        s = monitor.evaluate(s, None, NOW + i)
        assert not s["online"] and ("connection" in s["alerts"]) == (i == 3)
    q["print_stats"]["state"] = "unknown"
    s = tick(q, s, NOW + 4)
    assert s["online"] and set(s["alerts"]) == {"firmware", "unknown"}


def test_startup_watchdog_ignores_small_temperature_noise(telemetry):
    q = telemetry
    q["print_stats"]["info"].update(current_layer=0)
    q["virtual_sdcard"].update(file_position=1, progress=0.001)
    q[monitor.SENSORS[0]]["enabled"] = False
    q.pop(monitor.SENSORS[1])
    s = tick(q)
    assert s["phase"] == "startup"
    for t in range(20, 940, 20):
        q["heater_bed"]["temperature"] = 60 + t % 3
        s = tick(q, s, NOW + t)
        assert ("startup_wait" in s["alerts"]) == (t >= 920)
        assert "stall" not in s["alerts"] and "feed_coverage" not in s["alerts"]
    q["heater_bed"]["temperature"] = 65
    assert not tick(q, s, NOW + 940)["alerts"]
    q["virtual_sdcard"]["file_position"] += 1
    s = tick(q, s, NOW + 940)
    q["virtual_sdcard"]["file_position"] += 1
    assert tick(q, s, NOW + 960)["phase"] == "layers"
    assert monitor.phase({}, {}) == "unknown"
    assert monitor.phase({}, dict(virtual_sdcard=dict(file_position=4, file_size=100))) == "layers"


def test_print_boundary_uses_exact_bytes_and_invalidates_on_size_change(telemetry, tmp_path):
    header = "; cup × 2\r\nPRINT_START TEMP=200\r\n; LAYER_CHANGE\r\n".encode()
    file = tmp_path / NAME
    file.write_bytes(header + b"G1 X90\n")
    size = file.stat().st_size
    assert monitor.header_boundary(b"START_PRINT\nPRINT_START\n") is None
    assert monitor.boundary(NAME, size) == len(header)
    assert monitor.boundary(NAME, size + 1) is None and monitor.boundary("../" + NAME, size) is None
    telemetry["print_stats"]["info"].clear()
    sd = telemetry["virtual_sdcard"]
    sd.update(file_size=size, file_position=len(header) - 1)
    assert monitor.phase({}, telemetry) == "startup"
    sd["file_position"] += 1
    assert monitor.phase({}, telemetry) == "layers"


def test_detects_exact_tool_switch_and_escalates_after_five_minutes(
    telemetry, tmp_path, monkeypatch
):
    raw = b"; demo\nTOOL_CHANGE_START F=0 T=1\nDISABLE_ALL_SENSOR\nT1\nTOOL_CHANGE_END\nENABLE_ALL_SENSOR\nG1 X100\n"
    file = tmp_path / NAME
    file.write_bytes(raw)
    meta = dict(tools89=[dict(slot=2), dict(slot=4)], sha256=hashlib.sha256(raw).hexdigest())
    assert monitor.changes90(file, 1, "wrong") == ()
    assert monitor.switch90(NAME, len(raw), 1, meta) is None
    assert monitor.switch90(NAME, len(raw), len(raw), meta) is None
    monkeypatch.setattr(monitor.tracking, "info", lambda _: meta)
    telemetry["virtual_sdcard"].update(file_size=len(raw), file_position=55)
    for key in monitor.SENSORS:
        telemetry[key]["enabled"] = False
    s = tick(telemetry)
    assert s["filamentChange"] == dict(start=7, source=2, target=4)
    assert s["sensors"][0]["display"] == "Switching filament"
    for t in range(30, 301, 30):
        s = tick(telemetry, s, NOW + t)
    assert s["filamentChange"] is None and set(s["alerts"]) == {"switch_timeout"}
    assert s["sensors"][0]["severity"] == "error"
    for i, ending in enumerate([b"TOOL_CHANGE_START F=2 T=1\n", b"TOOL_CHANGE_END\n"]):
        bad = raw.split(b"T1\n")[0] + ending
        file.write_bytes(bad)
        assert monitor.changes90(file, i, hashlib.sha256(bad).hexdigest()) == ()


def test_timeline_cross_chunk_markers_and_progress_fallback(telemetry, tmp_path):
    body = b"M73 R10\n" + b";" * (1024 * 1024 - 13) + b"\nM73 P50 R5\r\nM73 R6\nM73 R0\n"
    file = tmp_path / NAME
    file.write_bytes(body)
    points = eta.plan(NAME, len(body))
    assert [p[1] for p in points] == [600, 300, 0]
    assert eta.marker(points, 0) == 600
    assert eta.marker(points, len(body)) == 0
    assert eta.marker(points, (points[0][0] + points[1][0]) / 2) == 450
    assert eta.plan(NAME, 1) == eta.plan("../bad.gcode", 1) == []
    s = dict(
        mode="printing",
        online=True,
        name=NAME,
        jobSize=len(body),
        jobSeconds=30,
        elapsed=10,
        phase="startup",
        history=[
            dict(status="completed", total=800, duration=700),
            dict(status="cancelled", total=600, duration=10),
        ],
    )
    eta.estimate(s, {}, NOW)
    assert s["eta"]["remaining"] == 670
    s.update(phase="layers", position=0, progress=0)
    eta.estimate(s, {}, NOW)
    assert s["eta"]["remaining"] == 600
    later = dict(s, position=points[1][0], elapsed=190, progress=50)
    eta.estimate(later, s, NOW + 180)
    assert later["eta"]["remaining"] == 240 and "Adjusted" in later["eta"]["basis"]
    for mode, alerts in [("paused", {}), ("printing", {"stall": {}})]:
        halted = dict(later, mode=mode, alerts=alerts)
        eta.estimate(halted, later, NOW + 200)
        assert halted["eta"] is None
    file.unlink()
    s.update(progress=10)
    eta.estimate(s, {}, NOW)
    assert s["eta"] is None
    eta.estimate(later, s, NOW + 180)
    assert later["eta"]["remaining"] == 225
    later["position"] = 0
    later["name"] = "other.gcode"
    eta.estimate(later, s, NOW + 220)
    assert later["eta"] is None


@pytest.mark.parametrize(
    "source,reason",
    [
        ("filament tangle detected", "tangle"),
        ("Filament runout", "runout"),
        ("filament clog", "clog"),
        ("camera", "lifting"),
        ("local", "Slice Studio"),
        ("message", "Printer reported"),
    ],
)
def test_pause_attribution_is_time_and_job_scoped(telemetry, source, reason, monkeypatch):
    q = telemetry
    q["print_stats"].update(state="paused", message="inspect")
    s = dict(tick(q), controlId="job")
    items = [
        dict(type="response", time=NOW, message=source),
        dict(type="response", time=NOW - 100, message="filament clog"),
    ]
    monkeypatch.setattr(monitor, "get", lambda _: dict(gcode_store=items))
    if source == "camera":
        d = monitor.DIR.parent / "v61"
        d.mkdir()
        (d / "checks69.jsonl").write_text(
            json.dumps(dict(job="job", at=NOW, status="Automatic pause confirmed", kind="lift"))
            + "\n"
        )
    if source == "local":
        marker = monitor.DIR / "request-pause-job"
        marker.touch()
        os.utime(marker, (NOW, NOW))
    monitor.pause75({}, s, dict(status=q), NOW)
    assert reason in s["pauseInfo"]["reason"]
    next_state = dict(s)
    monitor.pause75(s, next_state, dict(status=q), NOW + 120)
    assert next_state["pauseInfo"] == s["pauseInfo"]
    assert next_state["events"] == s["events"]


def test_poll_cycle_caches_and_drops_control_identity_when_offline(telemetry, monkeypatch):
    job = dict(job_id="new", start_time=1234, filename=NAME, status="in_progress")
    failed = dict(job, job_id="old", end_time=1500, status="failed")

    def read(url, timeout):
        if "objects/query?" in url:
            assert "heater_generic%20chamber" in url
            result = {"status": telemetry}
        else:
            result = {"jobs": [job, failed]}
        return io.BytesIO(json.dumps(dict(result=result)).encode())

    opener = Mock()
    opener.open.side_effect = read
    monkeypatch.setattr(monitor.urllib.request, "build_opener", lambda *_: opener)
    assert monitor.Direct().redirect_request() is None
    with pytest.raises(ValueError, match="large"):
        monitor.fetch("test", 5)
    monitor.save(dict(historyAt=1, history=[]))
    monitor.cycle()
    s = monitor.snapshot()
    assert len(s["controlId"]) == 64 and s["history"][0]["id"] == "old"
    assert any("History" in e["text"] for e in s["events"])
    monitor.cycle()
    notify.messages.assert_called_once()
    job["filename"] = "other"
    assert monitor.identity(telemetry) is None
    opener.open.side_effect = OSError
    monitor.save(dict(s, checked=1))
    monitor.cycle()
    assert not monitor.snapshot()["online"] and "controlId" not in monitor.snapshot()


def test_monitor_routes_never_reuse_stale_image(telemetry, monkeypatch, tmp_path):
    app = Flask(__name__)
    monitor.install(app)
    client = app.test_client()
    img = io.BytesIO()
    Image.new("RGB", (96, 96), "teal").save(img, format="PNG")
    encoded = base64.b64encode(img.getvalue())
    path = tmp_path / NAME
    path.write_bytes(
        b"; thumbnail begin 96x96 %d\n; " % len(encoded) + encoded + b"\n; thumbnail end\n"
    )
    state = dict(
        name=NAME,
        jobSize=path.stat().st_size,
        mode="printing",
        eta={"remaining": 10},
        timers={},
        etaAnchor=[],
        online=False,
        checked=time.time() - 60,
    )
    monitor.save(state)
    report = client.get("/api/monitor").json
    assert (
        report["stale"]
        and report["eta"] is None
        and "etaAnchor" not in report
        and "timers" not in report
    )
    thumb = "/api/active-thumbnail?name="
    assert client.get(thumb + NAME).status_code == 404
    monkeypatch.setattr(monitor.tracking, "info", lambda _: {"id": "a"})
    monkeypatch.setattr(monitor.tracking, "record", lambda _: True)
    assert client.get(thumb + NAME).data == img.getvalue()
    assert client.get(thumb + "other").status_code == 404
    path.write_bytes(path.read_bytes().replace(b"96x96", b"97x97"))
    assert client.get(thumb + NAME).status_code == 404
    path.write_bytes(b"changed")
    assert client.get(thumb + NAME).status_code == 404
    frame = b"\xff\xd8test\xff\xd9"
    monkeypatch.setattr(monitor, "fetch", lambda *_: frame + b"123")
    assert client.get("/api/snapshot").data == frame
    monkeypatch.setattr(monitor, "fetch", lambda *_: frame + b"1234")
    assert client.get("/api/snapshot").status_code == 503


def test_console_pause_priority_and_saved_reason(telemetry, monkeypatch):
    telemetry["print_stats"].update(state="paused", message="generic")
    marker = monitor.DIR / "request-pause-job"
    marker.touch()
    os.utime(marker, (NOW, NOW))
    entries = [
        dict(type="response", time=NOW - 1, message="filament clog"),
        dict(type="response", time=NOW, message="out of filament"),
        dict(type="response", time=NOW + 46, message="filament tangle detected"),
    ]
    monkeypatch.setattr(monitor, "get", lambda _: dict(gcode_store=entries))
    state = dict(tick(telemetry), controlId="job")
    monitor.pause75({}, state, dict(status=telemetry), NOW)
    assert "runout" in state["pauseInfo"]["reason"]
    entries.clear()
    later = dict(state)
    monitor.pause75(state, later, dict(status=telemetry), NOW + 10)
    assert later["pauseInfo"] == state["pauseInfo"]
