import json
from types import SimpleNamespace
import os
import pytest
import execution as e


def report():
    return dict(
        ID="private",
        SecurityOptions=["name=rootless"],
        CgroupVersion="2",
        CgroupDriver="systemd",
        MemoryLimit=True,
        PidsLimit=True,
        CpuCfsQuota=True,
    )


def test_engine_pin(monkeypatch):
    data = report()
    e.validate(data, "private")
    for field in data:
        altered = dict(data)
        del altered[field]
        with pytest.raises(ValueError):
            e.validate(altered, "private")
    monkeypatch.delenv("DOCKER_CONTEXT", raising=False)
    monkeypatch.setenv("DOCKER_HOST", e.ENDPOINT)
    monkeypatch.setenv("STUDIO_ENGINE_ID", "private")
    monkeypatch.setattr(e.Path, "exists", lambda _: False)
    monkeypatch.setattr(
        e.subprocess, "run", lambda *a, **kw: SimpleNamespace(stdout=json.dumps(data))
    )
    e.check()
    monkeypatch.setenv("DOCKER_CONTEXT", "default")
    with pytest.raises(ValueError):
        e.check()
    monkeypatch.delenv("DOCKER_CONTEXT")
    monkeypatch.setattr(e.Path, "exists", lambda _: True)
    with pytest.raises(ValueError):
        e.check()


def test_work_permissions(tmp_path, monkeypatch):
    scratch = tmp_path / "tmp"
    scratch.mkdir()
    file = scratch / "input.stl"
    file.touch()
    monkeypatch.setenv("STUDIO_ENGINE_GID", "unknown")
    with pytest.raises(ValueError):
        e.share(scratch)
    monkeypatch.setenv("STUDIO_ENGINE_GID", str(os.getgid() or 1000))
    if not os.getgid():
        monkeypatch.setattr(os, "chown", lambda *_: None)
    e.share(scratch)
    assert scratch.stat().st_mode & 0o777 == 0o770
    assert file.stat().st_mode & 0o777 == 0o640
    (scratch / "bad").symlink_to(tmp_path)
    with pytest.raises(ValueError):
        e.share(scratch)
