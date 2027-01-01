"""Offline two-printer maintenance and recovery rehearsals."""

import json
from pathlib import Path
import time

import pytest

import broker_transport
import component_install
import target_scope
from tools import fleet_maintenance as safety, lifecycle, recovery

A = "a" * 32
B = "b" * 32


def write(path, **data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(schema=1, **data)))


@pytest.fixture
def fleet(tmp_path, monkeypatch):
    exchange = tmp_path / "exchange"
    inventory = tmp_path / "inventory.json"
    rows = []
    for printer in (A, B):
        path = exchange / printer
        rows.append(
            dict(id=printer, revision=3, hostname=printer, origin=f"https://{printer}:8766")
        )
        write(
            path / "registration.json",
            id=printer,
            revision=3,
            version=4,
            label="Machine " + printer[0],
            enabled=True,
        )
        write(
            path / "overview.json",
            printer=printer,
            revision=3,
            mode="standby",
            job="",
            generation="f" * 32,
            checked=time.time(),
            observed=time.monotonic(),
        )
    write(inventory, printers=rows)
    execution = tmp_path / "execution" / A
    (execution / "staging").mkdir(parents=True)
    for key, value in dict(
        STUDIO_PRINTER_ID=A,
        STUDIO_BINDING_REVISION=3,
        STUDIO_EXECUTION=execution,
        STUDIO_STAGING=execution / "staging",
        STUDIO_FLEET_FILE=inventory,
        STUDIO_FLEET_STATUS_ROOT=exchange,
    ).items():
        monkeypatch.setenv(key, str(value))
    return exchange


def change(path, **values):
    path.write_text(json.dumps(dict(json.loads(path.read_text()), **values)))


def test_fleet_backup(fleet, tmp_path):
    root, bundle, restored = (tmp_path / p for p in ("root", "backup", "restored"))
    marker = root / "dashboard/monitor/printer.json"
    write(marker, id=A)
    staged = recovery.staging_path(root) / "test.gcode"
    staged.write_text("inert")
    with pytest.raises(ValueError):
        recovery.snapshot(root, bundle, staging=root / "staging")
    digest = recovery.snapshot(root, bundle)
    recovery.restore(bundle, restored, digest)
    assert (restored / "staging/test.gcode").read_text() == "inert"
    record = recovery.registration(restored / "fleet", A, 3)
    assert record["enabled"] is False and record["label"] == "Machine a" and record["version"] == 5
    assert not (restored / "fleet" / B).exists()
    assert not (restored / "fleet" / A / "overview.json").exists()
    assert recovery.registration(fleet, A, 3)["enabled"] is True
    write(marker, id=B)
    with pytest.raises(ValueError):
        recovery.snapshot(root, tmp_path / "foreign")


def test_direct_peer_probe(fleet, monkeypatch):
    def peer(cmd, env, **kwargs):
        assert cmd[-3:] == ["python", "-m", "target_scope"]
        assert env["COMPOSE_PROJECT_NAME"] == "slice-studio-" + B
        return json.dumps([B, "3", True])

    monkeypatch.setattr(safety.subprocess, "check_output", peer)
    monkeypatch.setattr(lifecycle, "idle", lambda: True)
    lifecycle.quiet(include_current=True)
    monkeypatch.setattr(
        safety.subprocess, "check_output", lambda *args, **kw: json.dumps([B, "3", False])
    )
    with pytest.raises(RuntimeError):
        lifecycle.quiet()
    change(fleet / B / "registration.json", enabled=False)
    with pytest.raises(RuntimeError, match="disabled"):
        lifecycle.quiet()


@pytest.mark.parametrize(
    "delta",
    [
        dict(mode="printing"),
        dict(mode="paused"),
        dict(mode="unknown"),
        dict(job="active"),
        dict(checked=0),
        dict(observed=-100),
        dict(generation=""),
        dict(revision=4),
        dict(printer=A),
    ],
)
def test_stale_or_busy_peer(fleet, monkeypatch, delta):
    change(fleet / B / "overview.json", **delta)
    monkeypatch.setattr(safety, "peer_idle", lambda *_: None)
    with pytest.raises((RuntimeError, ValueError)):
        safety.verify()


def test_missing_telemetry_and_binding(fleet, monkeypatch):
    monkeypatch.setattr(safety, "peer_idle", lambda *_: None)
    (fleet / A / "overview.json").unlink()
    safety.verify()
    with pytest.raises(OSError):
        safety.verify(include_current=True)
    monkeypatch.setenv("STUDIO_BINDING_REVISION", "2")
    with pytest.raises(ValueError):
        safety.verify()
    monkeypatch.delenv("STUDIO_FLEET_FILE")
    with pytest.raises(ValueError):
        safety.verify()


def test_invalid_members_and_paths(fleet, monkeypatch):
    inventory = fleet.parent / "inventory.json"
    rows = json.loads(inventory.read_text())["printers"]
    for items in ([], [rows[0]] * 2, [dict(rows[1], id="../")]):
        write(inventory, printers=items)
        with pytest.raises(ValueError):
            safety.members(inventory)
    reg = fleet / B / "registration.json"
    for delta in (dict(version=-1), dict(version=1, label=""), dict(revision=4)):
        change(reg, **delta)
        with pytest.raises(ValueError):
            recovery.registration(fleet, B, 3)
    reg.unlink()
    reg.symlink_to(fleet / A / "registration.json")
    with pytest.raises(ValueError):
        recovery.registration(fleet, B, 3)
    monkeypatch.setenv("STUDIO_STAGING", str(fleet / B))
    with pytest.raises(ValueError):
        recovery.staging_path(Path.cwd())


def test_broker_probe_and_native_cli(fleet, monkeypatch):
    monkeypatch.setenv("STUDIO_FLEET", "/run/fleet.json")
    monkeypatch.setenv("STUDIO_FLEET_STATUS", str(fleet))
    target_scope.require_enabled()
    change(fleet / A / "registration.json", enabled=False)
    with pytest.raises(ValueError):
        target_scope.require_enabled()
    with pytest.raises(ValueError):
        target_scope.idle_report()
    monkeypatch.setenv("MOONRAKER_URL", "https://printer.test")
    monkeypatch.setenv("CAMERA_BASE", "https://camera.test")
    monkeypatch.setenv("STUDIO_FLEET", "1")
    monkeypatch.setattr(target_scope, "REGISTRATION", fleet / A / "registration.json")
    change(fleet / A / "registration.json", enabled=True)
    monkeypatch.setattr(component_install, "idle", lambda: True)
    for busy in (True, False):

        def status(_args, _source, sink, _binding, value=busy):
            sink.write(json.dumps(dict(busy=value)).encode())

        monkeypatch.setattr(broker_transport, "connect", status)
        assert target_scope.idle_report() == [A, "3", not busy]
