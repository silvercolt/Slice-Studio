import hashlib
import io
import json
import threading
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from flask import Flask

import advisor_bundle as bundle
import broker_server as broker
import component_install as install
import components
import studio_config as config


@pytest.fixture
def manager(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_VISION", "0")
    monkeypatch.setattr(install, "MODEL", hashlib.sha256(b"model").hexdigest())
    return install.Installer(tmp_path, threading.Lock(), tmp_path / "vision.ready")


def test_download(manager, monkeypatch):
    response = MagicMock()
    get = MagicMock(return_value=response)
    monkeypatch.setattr(install.requests, "get", get)
    reply = response.__enter__.return_value
    reply.status_code = 200

    def broken():
        yield b"mo"
        raise OSError

    reply.iter_content.return_value = broken()
    with pytest.raises(OSError):
        install.acquire(manager.work)
    assert manager.status({"vision": "enabled"})["vision"] == "interrupted"
    reply.status_code = 206
    reply.headers = {"Content-Range": "bytes 2-4/5"}
    reply.iter_content.return_value = [b"del"]
    model = install.acquire(manager.work)
    assert get.call_args.kwargs["headers"] == {"Range": "bytes=2-"}
    assert install.acquire(manager.work).read_bytes() == b"model"
    model.unlink()
    reply.iter_content.return_value = [b"wrong"]
    with pytest.raises(ValueError, match="checksum"):
        install.acquire(manager.work)
    part = manager.work / "download.partial"
    assert not part.exists()
    part.write_bytes(b"m")
    with pytest.raises(ValueError, match="range"):
        install.acquire(manager.work)
    monkeypatch.setattr(install, "MAX_BYTES", 1)
    with pytest.raises(ValueError, match="large"):
        install.acquire(manager.work)


def test_idle(monkeypatch):
    client = MagicMock()
    monkeypatch.setenv("MOONRAKER_URL", "http://printer")
    monkeypatch.setattr(install.requests, "Session", client)
    reply = client.return_value.__enter__.return_value.get.return_value.__enter__.return_value
    reply.status_code = 302
    assert not install.idle()
    reply.status_code = 200
    for state in ["printing", "paused", "standby"]:
        status = dict(
            print_stats=dict(state=state),
            idle_timeout=dict(state="Idle"),
            virtual_sdcard=dict(is_active=False),
            pause_resume=dict(is_paused=False),
        )
        reply.raw.read.return_value = json.dumps({"result": {"status": status}})
        assert install.idle() == (state == "standby")


def test_managed(manager, monkeypatch):
    root = manager.work
    files = root / "source"
    files.mkdir()
    monkeypatch.setattr(bundle, "SOURCE", files)
    with pytest.raises(ValueError):
        bundle.fingerprint(files)
    for name in ("llama-cli", "qwen.gguf", "liba.so.1"):
        (files / name).write_bytes(b"x")
    images = {"vision": "approved", "advisor": bundle.fingerprint(files)}
    commands = []

    def run(cmd, **kwargs):
        assert "--network=none" in cmd and "--read-only" in cmd
        commands.append(cmd)

    monkeypatch.setattr(install.subprocess, "run", run)
    monkeypatch.setattr(broker, "INSTALLER", manager)
    monkeypatch.setattr(install, "idle", lambda: True)
    monkeypatch.setattr(threading.Thread, "start", lambda self: self.run())
    with pytest.raises(ValueError):
        manager.model(images, "detector")
    with pytest.raises(ValueError):
        manager.start("advisor", images)
    manager.lock.acquire()
    with pytest.raises(ValueError):
        manager.start("vision", images)
    manager.lock.release()
    (root / "download.partial").write_bytes(b"model")
    for key in ("vision", "advisor"):
        result = json.loads(broker.one_shot("install-" + key, None, images, io.BytesIO()))
        assert result[key] == "installed"
    assert len(commands) == 2
    assert manager.model(images, "advisor").read_bytes() == b"model"
    manager.restore(images)
    assert manager.review.exists()
    (root / "advisor/qwen.gguf").write_bytes(b"modified")
    manager.restore(images)
    assert manager.status(images)["advisor"] == "failed"
    (root / "failure.onnx").unlink()
    manager.restore(images)
    assert manager.status(images)["vision"] == "failed"
    manager.manual = True
    manager.restore(images)
    assert manager.status(images)["vision"] == "external"
    assert manager.model(images, "detector") is None


def test_recheck(manager, monkeypatch):
    images = {"vision": "approved", "advisor": ""}
    assert manager.status({"vision": "disabled"})["vision"] == "unapproved"
    monkeypatch.setattr(install, "idle", MagicMock(side_effect=[False, True, False, OSError]))
    monkeypatch.setattr(install, "smoke", lambda *_: None)
    (manager.work / "failure.onnx").write_bytes(b"model")
    for phase in ["blocked", "blocked", "failed"]:
        assert manager.lock.acquire(False)
        manager.run("vision", images)
        assert manager.status(images)["vision"] == phase
        assert not manager.active.exists()


def test_adapter(tmp_path, monkeypatch):
    app = Flask(__name__)
    components.install(app)
    client = app.test_client()
    route = "/api/components"
    assert client.get(route).json["vision"] == "unmanaged"
    assert client.post(route).status_code == 403
    monkeypatch.setenv("STUDIO_BROKER", "1")
    monkeypatch.setattr(components, "__file__", str(tmp_path / "components.py"))
    client.environ_base.update(HTTP_X_SESSION="key", HTTP_ORIGIN=config.ORIGIN)

    def send(key, confirm=True):
        return client.post(
            route, base_url=config.ORIGIN, json={"confirm": confirm, "component": key}
        )

    assert send("vision", False).status_code == 400
    assert send("unknown").status_code == 400
    assert send("vision").status_code == 409
    (tmp_path / "v61").mkdir()
    (tmp_path / "v61/manual-only").touch()
    runner = MagicMock(return_value=SimpleNamespace(stdout=b'{"vision":"checking"}'))
    monkeypatch.setattr(components.subprocess, "run", runner)
    assert client.get(route, base_url=config.ORIGIN).json["vision"] == "checking"
    for key in ("vision", "advisor"):
        assert send(key).status_code == 202
        assert runner.call_args.args[0][-1] == "install-" + key
    runner.side_effect = OSError
    assert send("vision").status_code == 503
