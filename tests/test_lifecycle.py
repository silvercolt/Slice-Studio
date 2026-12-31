from contextlib import nullcontext
from types import SimpleNamespace
import json
import pytest
from tools import lifecycle as life, verify_slot


@pytest.fixture
def slots(tmp_path, monkeypatch):
    calls = []

    def slot(name):
        root = tmp_path / name
        root.mkdir()
        return SimpleNamespace(
            root=root,
            revision=name,
            active=lambda: None,
            verify=lambda: calls.append(name + " verify"),
            empty=lambda: None,
            guard=nullcontext,
            seed=lambda *_: calls.append("seed"),
            command=lambda op, *_: calls.append(name + " " + op),
        )

    monkeypatch.setattr(life, "idle", lambda: True)
    monkeypatch.setattr(life, "wait_ready", lambda *_: None)
    vault = tmp_path / "vault"
    vault.mkdir()
    return slot("old"), slot("new"), vault, calls


def test_promotion(slots):
    old, new, folder, calls = slots
    life.switch(old, new, folder)
    assert calls == ["old verify", "new verify", "old down", "seed", "new up"]
    assert json.loads((folder / "transaction.json").read_text())["stage"] == "promoted"
    with pytest.raises(ValueError):
        life.switch(old, new, folder)


@pytest.mark.parametrize("busy", [True, False])
def test_rollback(slots, monkeypatch, busy):
    old, new, folder, calls = slots

    def fail(slot, _):
        if slot == new:
            monkeypatch.setattr(life, "idle", lambda: not busy)
            raise TimeoutError

    monkeypatch.setattr(life, "wait_ready", fail)
    with pytest.raises((TimeoutError, RuntimeError)):
        life.switch(old, new, folder)
    stage = json.loads((folder / "transaction.json").read_text())["stage"]
    if busy:
        assert stage == "recovery-required"
        assert calls[-1] == "new up"
    else:
        assert stage == "rolled-back"
        assert calls[-2:] == ["new down", "old up"]


def test_unknown(slots, monkeypatch):
    old, new, folder, calls = slots
    monkeypatch.setattr(life, "idle", lambda: False)
    with pytest.raises(RuntimeError):
        life.switch(old, new, folder)
    assert calls == ["old verify", "new verify"]


def test_generation_and_age():
    now = [100]

    def tick(n):
        now[0] += n

    report = dict(
        schema=1,
        ready=True,
        revision="new",
        deployment="attempt",
        generation="a" * 32,
        observed=100,
    )
    for field, value in [
        ("revision", "wrong"),
        ("schema", 0),
        ("observed", 55),
        ("deployment", "old"),
        ("generation", ""),
        ("ready", False),
    ]:
        assert not life.acceptable(dict(report, **{field: value}), "new", "attempt", 100)
    slot = SimpleNamespace(revision="new", report=lambda: report)
    with pytest.raises(TimeoutError):
        life.wait_ready(slot, "attempt", lambda: now[0], tick)
    slot.report = lambda: dict(report, observed=now[0])
    life.wait_ready(slot, "attempt", lambda: now[0], tick)


def test_seed(tmp_path, monkeypatch):
    monkeypatch.setattr(life.subprocess, "check_output", lambda *a, **kw: "a" * 64)
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
    old, new = [life.Slot(tmp_path / name) for name in ("a", "b")]
    vault = tmp_path / "vault"
    vault.mkdir()
    (old.root / "jobs").mkdir()
    (old.root / "jobs/record").write_text("job")
    (old.private / "vision").mkdir(parents=True)
    (old.private / "vision/manual-only").touch()
    (old.root / "multi88.3mf").write_bytes(b"model")
    (new.manager / "ipc").mkdir(parents=True)
    monkeypatch.setattr(life.recovery, "STATE", ("jobs",))
    new.empty()
    with new.guard():
        assert (new.manager / "ipc/maintenance").exists()
    assert not (new.manager / "ipc/maintenance").exists()
    new.seed(old, vault)
    assert (new.private / "vision/manual-only").is_file()
    assert (new.private / "template/multi88.3mf").read_bytes() == b"model"
    assert (new.root / "jobs/record").read_text() == "job"
    assert new.environment("demo")["STUDIO_DEPLOYMENT"] == "demo"
    with pytest.raises(ValueError):
        new.empty()


def test_release_binding(monkeypatch):
    data = dict(
        publisher=dict(manifest="proof", roles=["dashboard", "connector"]),
        dashboard="dashboard",
        connector="connector",
        slicer="slicer",
        vision="disabled",
    )
    env = dict(
        STUDIO_MANAGER="manager",
        STUDIO_ENGINE_SOCKET="engine",
        STUDIO_PROOF="proof",
        STUDIO_DASHBOARD_IMAGE="dashboard",
        STUDIO_CONNECTOR_IMAGE="connector",
    )
    monkeypatch.setattr(verify_slot.component_catalog, "verified", lambda _: data)
    monkeypatch.setattr(verify_slot, "inspect", lambda ref: ref)
    monkeypatch.setattr(verify_slot, "run", lambda *args: args[-1])
    verify_slot.verify(env)
    monkeypatch.setattr(verify_slot, "run", lambda *_: "other")
    with pytest.raises(ValueError):
        verify_slot.verify(env)
    with pytest.raises(ValueError):
        verify_slot.verify(dict(env, STUDIO_PROOF="other"))
    with pytest.raises(ValueError):
        verify_slot.verify(dict(env, STUDIO_CONNECTOR_IMAGE="other"))
