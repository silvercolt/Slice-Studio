from pathlib import Path
import pytest
import studio_config
from tools import layout, recovery


def test_migrate(tmp_path, monkeypatch):
    root = tmp_path / "site"
    src = root / "dashboard/v61"
    src.mkdir(parents=True)
    private = tmp_path / "private"
    for name in ("manual-only", "pause-test", "push.py", "smtp.secret", "vapid.pem"):
        (src / name).write_text(name)
    (root / "multi88.3mf").write_bytes(b"model")
    layout.provision(root, private)
    state = private / "vision"
    assert {p.name for p in state.iterdir()} == {"manual-only", "pause-test", "vapid.pem"}
    assert (private / "template/multi88.3mf").read_bytes() == b"model"
    (state / "manual-only").unlink()
    layout.provision(root, private)
    assert not (state / "manual-only").exists()
    snapshot = tmp_path / "backup"
    restore = tmp_path / "restore"
    token = recovery.snapshot(root, snapshot, private=private)
    recovery.restore(snapshot, restore, token)
    assert not (restore / "dashboard/v61/manual-only").exists()
    assert (restore / "dashboard/v61/pause-test").is_file()
    monkeypatch.setenv("STUDIO_PACKAGED", "1")
    assert studio_config.vision_state(src) == Path("/state/vision")
    (private / "schema").write_text("2")
    with pytest.raises(ValueError):
        layout.provision(root, private)


def test_no_escape(tmp_path, monkeypatch):
    root = tmp_path / "site"
    src = root / "dashboard/v61"
    src.mkdir(parents=True)
    private = tmp_path / "private"
    with pytest.raises(ValueError):
        layout.provision(root, root / "data")
    (src / "devices").symlink_to(tmp_path)
    with pytest.raises(ValueError):
        layout.provision(root, private)
    assert not private.exists()
    (src / "devices").unlink()
    (src / "vision.json").write_text("{}")
    monkeypatch.setattr(layout.shutil, "copyfile", lambda a, b: b.write_bytes(b"changed"))
    with pytest.raises(ValueError):
        layout.provision(root, private)
    assert not private.exists()
    assert (src / "vision.json").read_text() == "{}"
