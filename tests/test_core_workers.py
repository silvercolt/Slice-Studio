from pathlib import Path

import pytest
import core_workers as core


def test_rootless_boot(monkeypatch):
    calls = []

    def run(cmd, **kw):
        assert Path(kw["env"]["HOME"]).stat().st_mode & 0o077 == 0
        calls.append((cmd, kw))

    monkeypatch.setattr(core.subprocess, "run", run)
    monkeypatch.delenv("STUDIO_MANAGED_CALIBRATION", raising=False)
    core.start({})
    assert not calls
    device = "a" * 32
    values = dict(
        STUDIO_MANAGED_CALIBRATION="1",
        STUDIO_PRINTER_ID=device,
        STUDIO_BINDING_REVISION="2",
        STUDIO_PRINTER_HOSTNAME="Plus4",
        MOONRAKER_URL="http://machine:7125",
        CAMERA_BASE="http://machine:10088",
        STUDIO_EXECUTION="/tmp",
        STUDIO_FLEET="0",
        DOCKER_HOST="tcp://wrong:2375",
    )
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    with pytest.raises(ValueError):
        core.start({})
    monkeypatch.setenv("STUDIO_FLEET", "1")
    with pytest.raises(ValueError):
        core.start({})
    monkeypatch.setenv("STUDIO_EXECUTION", "/var/opt/slice-execution/" + device)
    monkeypatch.setenv("BROKER_WORK", "/var/opt/slice-execution/" + device + "/work")
    pin = "sha256:" + "5" * 64
    core.start({"connector": pin})
    ((cmd, opts),) = calls
    assert not Path(opts["env"]["HOME"]).exists()
    assert cmd[-3:] == ["--no-recreate", "calibration", "connector"]
    assert opts["env"]["DOCKER_HOST"] == "unix:///run/studio-engine.sock"
    assert opts["env"]["STUDIO_EXECUTION_IMAGE"] == pin
    assert opts["env"]["STUDIO_STAGING"].endswith(device + "/staging")
    monkeypatch.setenv("CAMERA_BASE", "http://wrong:10088")
    with pytest.raises(ValueError):
        core.start({"connector": pin})
