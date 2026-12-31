import json
import sqlite3
from contextlib import closing
import pytest
from tools import recovery as r


def put(path, data=b"private"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def test_split_recovery(tmp_path):
    root = tmp_path / "live"
    manager = tmp_path / "manager"
    connector = tmp_path / "bridge"
    staging = tmp_path / "staging"
    bundle = tmp_path / "backup"
    dest = tmp_path / "restored"
    for path in (
        manager / "keys/signer",
        manager / "trusted/catalog.json",
        connector / "calibration/empty.jpg",
        staging / "job.gcode",
        root / "jobs/x/result.json",
        root / "dashboard/v61/pause-x",
        root / "dashboard/v61/runs91/frame.jpg",
        root / "dashboard/v61/push.py",
    ):
        put(path)
    db = root / "dashboard/monitor/preferences.sqlite3"
    db.parent.mkdir()
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("CREATE TABLE prefs AS SELECT 12 AS revision")
    digest = r.snapshot(root, bundle, connector=connector, staging=staging, manager=manager)
    r.restore(bundle, dest, digest)
    with closing(sqlite3.connect(dest / db.relative_to(root))) as conn:
        assert conn.execute("SELECT revision FROM prefs").fetchone() == (12,)
    assert not (dest / "manager/keys").exists()
    assert not (dest / "dashboard/v61/push.py").exists()
    for path in (
        "manager/trusted/catalog.json",
        "connector/calibration/empty.jpg",
        "staging/job.gcode",
        "jobs/x/result.json",
        "dashboard/v61/pause-x",
        "dashboard/v61/runs91/frame.jpg",
    ):
        assert (dest / path).read_bytes() == b"private"
    with pytest.raises(ValueError):
        r.restore(bundle, dest, digest)


def test_bad_snapshot(tmp_path):
    root = tmp_path / "root"
    dest = tmp_path / "copy"
    bundle = tmp_path / "backup"
    with pytest.raises(ValueError):
        r.snapshot(root, bundle)
    with pytest.raises(ValueError):
        r.snapshot(root, root / "jobs")
    put(root / "jobs/job")
    digest = r.snapshot(root, bundle)
    with pytest.raises(ValueError):
        r.restore(bundle, dest, "wrong")
    path = bundle / "data/jobs/job"
    path.write_bytes(b"modified")
    with pytest.raises(ValueError):
        r.restore(bundle, dest, digest)
    path.write_bytes(b"private")
    manifest = bundle / "manifest.json"
    manifest.write_text(json.dumps(dict(json.loads(manifest.read_text()), schema=2)))
    with pytest.raises(ValueError):
        r.restore(bundle, dest, r.checksum(manifest))
    assert not dest.exists()


def test_interrupted(tmp_path, monkeypatch):
    root = tmp_path / "root"
    dest = tmp_path / "backup"
    put(root / "jobs/file")
    (root / "jobs/link").symlink_to(root / "jobs/file")
    with pytest.raises(ValueError):
        r.snapshot(root, dest)
    (root / "jobs/link").unlink()
    monkeypatch.setattr(r.shutil, "copyfile", lambda a, b: b.write_bytes(b"wrong"))
    with pytest.raises(ValueError):
        r.snapshot(root, dest)
    assert not dest.exists()
