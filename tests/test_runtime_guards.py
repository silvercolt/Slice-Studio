"""Cross-feature invariants for print history and dashboard mutations."""

import hashlib
import json
from threading import Lock

import pytest
from werkzeug.exceptions import Conflict

import v6monitor
from route_guards import exclusive
from v61 import vision


def test_busy_and_failure_leave_lock_ownership_intact():
    lock = Lock()
    try:
        with exclusive(lock, "busy"):
            with pytest.raises(Conflict, match="busy"):
                with exclusive(lock, "busy"):
                    pytest.fail("second mutation acquired a busy lock")
            assert lock.locked()
            raise RuntimeError("interrupted")
    except RuntimeError as error:
        assert str(error) == "interrupted"
    else:
        pytest.fail("exception did not propagate")
    assert not lock.locked()


def test_history_id_consistency_across_print_and_pause(monkeypatch):
    name = "sample.gcode"
    record = dict(status="in_progress", filename=name, job_id="A1", start_time=1.5)
    expected = hashlib.sha256(json.dumps(["A1", 1.5, name]).encode()).hexdigest()
    monkeypatch.setattr(v6monitor, "get", lambda _: {"jobs": [record]})
    state = dict(
        print_stats=dict(state="printing", filename=name),
        webhooks=dict(state="ready"),
        pause_resume=dict(is_paused=False),
        virtual_sdcard=dict(is_active=True),
    )
    assert vision.identify(state) == v6monitor.identity(state) == expected
    state["print_stats"]["state"] = "paused"
    state["pause_resume"]["is_paused"] = True
    assert v6monitor.identity(state) == expected
    assert vision.identify(state) is None
    assert v6monitor.history_job_id([], name) is None
    for change in (
        {"status": "completed"},
        {"end_time": 2},
        {"job_id": None},
        {"start_time": None},
        {"filename": "other"},
    ):
        assert v6monitor.history_job_id([record | change, record], name) is None
