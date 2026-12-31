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


def test_transfer_identity(monkeypatch):
    from deploy import resolve_worker as worker

    source = dict(
        Id="sha256:" + "0" * 64,
        Architecture="amd64",
        Os="linux",
        RootFS=dict(Layers=["a", "b"]),
        Config=dict(User="worker"),
    )
    target = dict(source, Id="sha256:" + "f" * 64)
    monkeypatch.setattr(worker, "inspect", lambda ref, remote=False: target if remote else source)
    assert worker.resolve("version") == target["Id"]
    for key in ("Architecture", "RootFS", "Config", "Id"):
        with pytest.raises(ValueError):
            worker.compare(source, dict(target, **{key: "changed"}))
    with pytest.raises(ValueError):
        worker.compare(dict(source, Config={}), dict(target, Config={}))


def test_inspect_reference(monkeypatch):
    from deploy import resolve_worker as worker

    for ref in ("--help", "-f", "name two", "name\n"):
        with pytest.raises(ValueError):
            worker.inspect(ref)
    calls = []

    def capture(command, timeout):
        calls.append(command)
        return b'[{"Os":"linux"}]'

    monkeypatch.setattr(worker.subprocess, "check_output", capture)
    assert worker.inspect("silvercolt/example:dev-1")["Os"] == "linux"
    assert calls[0][-2:] == ["--", "silvercolt/example:dev-1"]
