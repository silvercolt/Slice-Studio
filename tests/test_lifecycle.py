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
            guard=lambda **kwargs: nullcontext(),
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
    (old.private / "template").mkdir()
    (old.private / "template/multi88.3mf").write_bytes(b"model")
    (new.manager / "ipc").mkdir(parents=True)
    monkeypatch.setattr(life.recovery, "STATE", ("jobs",))
    new.empty()
    with pytest.raises(RuntimeError), new.guard():
        pytest.fail("active manager is missing")
    with new.guard(allow_absent=True):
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
        STUDIO_CONNECTOR_IMAGE="host-connector",
    )
    monkeypatch.setattr(verify_slot.component_catalog, "verified", lambda _: data)
    monkeypatch.setattr(verify_slot, "inspect", lambda ref: ref)
    monkeypatch.setattr(verify_slot, "resolve", lambda ref: ref.removeprefix("host-"))
    monkeypatch.setattr(verify_slot, "run", lambda *args: args[-1])
    verify_slot.verify(env)
    monkeypatch.setattr(verify_slot, "run", lambda *_: "other")
    with pytest.raises(ValueError):
        verify_slot.verify(env)
    with pytest.raises(ValueError):
        verify_slot.verify(dict(env, STUDIO_PROOF="other"))
    with pytest.raises(ValueError):
        verify_slot.verify(dict(env, STUDIO_CONNECTOR_IMAGE="other"))


def test_slot_commands_and_guard(tmp_path, monkeypatch):
    import socket
    import threading

    revision = "b" * 64
    root = tmp_path / "release"
    root.mkdir()
    data = dict(
        revision=revision,
        schema=1,
        ready=True,
        observed=95,
        generation="c" * 32,
        deployment="current",
    )

    def output(args, **kwargs):
        assert kwargs["cwd"] == root
        return revision if args[0] == "git" else json.dumps(data)

    monkeypatch.setattr(life.subprocess, "check_output", output)
    commands = []

    def execute(args, **kwargs):
        commands.append(args)
        assert kwargs["check"]

    monkeypatch.setattr(life.subprocess, "run", execute)
    monkeypatch.setattr(life.time, "monotonic", lambda: 100)
    slot = life.Slot(root)
    slot.active()
    data["observed"] = 50
    with pytest.raises(ValueError):
        slot.active()
    with pytest.raises(ValueError):
        slot.verify()
    (slot.manager / "trusted").mkdir(parents=True)
    (slot.manager / "trusted/catalog.json").touch()
    slot.verify()
    assert commands[-1] == ["bash", "studio", "hub", "verify"]
    (slot.manager / "ipc").mkdir()
    control = slot.manager / "ipc/control"
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(str(control))
        server.listen()

        def serve():
            with server.accept()[0] as client:
                assert client.recv(32) == b"status\n"
                client.sendall(b'OK\n{"busy":true}')

        worker = threading.Thread(target=serve, daemon=True)
        worker.start()
        with pytest.raises(RuntimeError), slot.guard():
            pytest.fail("busy manager allowed")
        worker.join(timeout=3)
    assert not (slot.manager / "ipc/maintenance").exists()


def test_coordinator_requires_separate_higher_release(tmp_path, monkeypatch):
    import sys

    old, new, vault = (tmp_path / name for name in ("old", "new", "vault"))
    for path in (old, new, vault):
        path.mkdir()
    (old / "VERSION").write_text("1.4.0")
    (new / "VERSION").write_text("1.3.0")
    monkeypatch.setattr(
        life.subprocess, "check_output", lambda *args, **kw: ("a" if kw["cwd"] == old else "b") * 64
    )
    monkeypatch.setattr(
        sys, "argv", ["switch", str(old), str(new), str(vault), "--confirm-idle-switch"]
    )
    monkeypatch.setattr(life.os, "umask", lambda _: None)
    monkeypatch.setenv("STUDIO_TRUSTED_ROOT", "trusted")
    with pytest.raises(ValueError):
        life.main()
    (new / "VERSION").write_text("1.5.0")
    calls = []
    monkeypatch.setattr(life, "switch", lambda a, b, f: calls.append((a.root, b.root, f.parent)))
    life.main()
    assert calls == [(old, new, vault)]


def test_model_stream():
    from pathlib import Path
    from tempfile import TemporaryDirectory

    # The isolated validation container mounts /tmp noexec.
    with TemporaryDirectory(dir=Path.cwd()) as work:
        check_model_stream(Path(work))


def check_model_stream(tmp_path):
    import os
    import subprocess
    from pathlib import Path

    def stub(name, body):
        command = tmp_path / name
        command.write_text("#!/bin/sh\nset -eu\n" + body + "\n")
        command.chmod(0o700)

    stub("id", "echo 1001")
    stub("docker", 'while [ "$1" != lan ]; do shift; done; shift; exec "$@"')
    stub("python", 'echo "$@"; if [ "$2" = --stl ]; then cat "$3"; fi')
    model = tmp_path / "case model.stl"
    model.write_bytes(b"solid test")
    env = dict(os.environ, PATH=str(tmp_path) + ":" + os.environ["PATH"])

    def run(*args):
        return subprocess.run(
            ["bash", str(Path("studio").resolve()), "slice", *args], env=env, capture_output=True
        )

    result = run("--slot", "1", "--stl", str(model))
    assert result.returncode == 0, result.stderr
    assert result.stdout.endswith(b"--model-name=case model.stl --slot 1\nsolid test")
    assert run("--slots").stdout == b"slice --slots\n"
    link = tmp_path / "link.stl"
    link.symlink_to(model)
    assert run("--stl=" + str(link)).returncode != 0
