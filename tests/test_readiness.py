import json
import time
import pytest
import health
import readiness as r


def test_observation_window(monkeypatch):
    now = [7]
    tracker = r.Observations(lambda: now[0])
    monkeypatch.setattr(r, "observations", tracker)
    state = {"mode": "printing", "controlId": "private-job"}

    def status():
        return tracker.report(state, True, True)["detector"]["status"]

    assert status() == "Unknown"
    assert tracker.report(state, False)["detector"]["status"] == "Disabled"
    tracker.finish("detector", "private-job", "completed", "retired")
    assert status() == "Unknown"
    r.completed(state, {"score": 0, "job": "other"})
    assert status() == "Waiting"
    r.completed(state, {"score": 0, "job": "private-job"})
    assert status() == "Reporting"
    assert "private-job" not in json.dumps(tracker.report(state, True))
    now[0] += 3 * r.INTERVAL
    assert status() == "Stale"
    r.completed(state, {"misses": 1})
    assert status() == "Check worker"
    state["controlId"] = "next"
    assert status() == "Unknown"
    state["mode"] = "paused"
    r.completed(state, {})
    assert status() == "Idle"
    with pytest.raises(ValueError):
        tracker.finish("shell", "next", "completed", tracker.generation)
    for outcome, expected in [
        ("waiting", "Waiting"),
        ("failed", "Check worker"),
        ("completed", "Reporting"),
    ]:
        tracker.finish("advisor", "next", outcome, tracker.generation)
        assert tracker.advisory("next", True)["status"] == expected
        now[0] += 45
        if outcome == "waiting":
            assert tracker.advisory("next", True)["status"] == "Stale"
    assert tracker.advisory("next", True)["status"] == "Idle"


def test_readiness_report(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_PACKAGED", "1")
    monkeypatch.setenv("STUDIO_VISION", "1")
    monkeypatch.setenv("STUDIO_DEPLOYMENT", "fresh")
    monkeypatch.setenv("STUDIO_SLICER", "docker")
    monkeypatch.setattr(health, "REPORT", tmp_path / "state.json")
    monkeypatch.setattr(
        health, "inspect_local", lambda key: {"connector": "Running", "slicer": "Installed"}[key]
    )
    monkeypatch.setattr(r, "observations", r.Observations())
    (tmp_path / "profiles").mkdir()
    (tmp_path / "profiles/machine.json").touch()
    state = dict(mode="idle", online=True, checked=time.time())
    assert not health.capabilities(tmp_path, state, True)["ready"]
    r.completed(state, {})
    health.publish(tmp_path, lambda: state)
    report = json.loads(health.REPORT.read_text())
    assert report["deployment"] == "fresh" and report["ready"]
    state["online"] = False
    assert not health.capabilities(tmp_path, state, True)["ready"]
