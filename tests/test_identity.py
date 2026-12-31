import json
import pytest
from dashboard import identity
from tools import recovery, migrate_printer

A = "a" * 32
B = "b" * 32


def test_identity(tmp_path, monkeypatch):
    device = identity.printer_id(tmp_path)
    assert identity.valid(device)
    assert identity.printer_id(tmp_path) == device
    path = identity.location(tmp_path)
    identity.create(path, B)
    assert identity.read(path) == device
    for invalid in (A, "bad"):
        monkeypatch.setenv("STUDIO_PRINTER_ID", invalid)
        with pytest.raises(ValueError):
            identity.printer_id(tmp_path)
    path.write_text("{}")
    with pytest.raises(ValueError):
        identity.read(path)
    path.unlink()
    path.symlink_to(tmp_path)
    with pytest.raises(ValueError):
        identity.location(tmp_path)


def test_named(tmp_path, monkeypatch):
    job = tmp_path / "jobs" / A
    job.mkdir(parents=True)
    (job / "report.json").touch()
    monkeypatch.setenv("STUDIO_PRINTER_ID", A)
    assert not identity.owns(job, A)
    with pytest.raises(ValueError):
        identity.printer_id(tmp_path)
    (job / "report.json").unlink()
    assert identity.printer_id(tmp_path) == A
    marker = job / "printer.json"
    marker.write_text("[]")
    assert not identity.owns(job, A)
    marker.unlink()
    marker.symlink_to(tmp_path)
    assert not identity.owns(job, A)


def test_cold_migration(tmp_path):
    old = tmp_path / "old"
    job = old / "jobs" / A
    job.mkdir(parents=True)
    (job / "report.json").write_text("history")
    (job / "workspace-stage.json").touch()
    (old / "staging").mkdir()
    (old / "staging/old.gcode").touch()
    foreign = old / "jobs" / B
    foreign.mkdir()
    identity.create(foreign / "printer.json", B)
    bundle = tmp_path / "backup"
    digest = recovery.snapshot(old, bundle)
    counts = migrate_printer.migrate(bundle, digest, A)
    assert counts == dict(adopted=1, quarantined=1, retired=1)
    target = tmp_path / "out"
    assert migrate_printer.migrate(bundle, digest, A, target) == counts
    assert (target / "quarantine" / B / "printer.json").is_file()
    assert (target / "jobs" / A / "report.json").read_text() == "history"
    assert (job / "workspace-stage.json").exists()
    assert not (target / "jobs" / A / "workspace-stage.json").exists()
    assert identity.printer_id(target) == A
    assert json.loads((target / "jobs" / A / "printer.json").read_text())["id"] == A
    with pytest.raises(ValueError):
        migrate_printer.migrate(bundle, digest, A, target)
    for wrong in (B, "bad"):
        with pytest.raises(ValueError):
            migrate_printer.adopt(target, wrong)
    with pytest.raises(ValueError):
        migrate_printer.migrate(bundle, "bad", A, tmp_path / "interrupted")
    assert not (tmp_path / "interrupted").exists()


def test_fixed_destination(tmp_path, monkeypatch):
    import sys

    monkeypatch.chdir(tmp_path)
    bundle = tmp_path / "snapshot"
    bundle.mkdir()
    args = ["migrate", str(bundle), "digest", A, "--adopt"]
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(SystemExit):
        migrate_printer.main()
    args.append("--verified-owner")
    calls = []
    monkeypatch.setattr(migrate_printer, "migrate", lambda *a: calls.append(a))
    monkeypatch.setattr(migrate_printer.os, "umask", lambda _: None)
    migrate_printer.main()
    assert calls[0][-1] == tmp_path / "adopted-printer"
