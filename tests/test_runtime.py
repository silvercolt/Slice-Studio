"""Check both launch modes without a printer or an installed vendor application."""

import os
from pathlib import Path

import pytest

import slicer_runtime as runtime


def test_container_default_and_invalid_mode(monkeypatch, tmp_path):
    monkeypatch.delenv("STUDIO_SLICER", raising=False)
    cmd = ["docker", "run"]
    assert runtime.command(cmd, tmp_path) is cmd
    monkeypatch.setenv("STUDIO_SLICER", "other")
    with pytest.raises(ValueError):
        runtime.command(cmd, tmp_path)


def test_native_requires_operator_and_tools(monkeypatch, tmp_path):
    monkeypatch.setenv("STUDIO_SLICER", "native")
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    with pytest.raises(PermissionError):
        runtime.command([], tmp_path)
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    monkeypatch.setattr(runtime, "APP", tmp_path / "missing")
    with pytest.raises(FileNotFoundError):
        runtime.command([], tmp_path)


def test_native_job_translation(monkeypatch, tmp_path):
    monkeypatch.setenv("STUDIO_SLICER", "native")
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    monkeypatch.setattr(Path, "is_file", lambda self: True)
    monkeypatch.setattr(os, "access", lambda *_: True)
    job = tmp_path / "test job"
    profiles = job / "presets"
    cmd = ["docker", "run", "/opt/qidi/AppRun", "--outputdir", "/job"]
    multi = runtime.command([*cmd, "/job/source.3mf"], job)
    assert multi[:5] == ["/usr/bin/timeout", "865", "/usr/bin/xvfb-run", "-a", str(runtime.APP)]
    assert multi[-2:] == [str(job), str(job / "source.3mf")]
    stl = [
        *cmd,
        "--load-settings",
        "/profiles/machine.json;/profiles/process.json",
        "--load-filaments",
        "/profiles/filament.json",
        "/job/input.stl",
    ]
    args = runtime.command(stl, job, profiles)
    assert args[1] == "840"
    assert args[-4:] == [
        f"{profiles}/machine.json;{profiles}/process.json",
        "--load-filaments",
        str(profiles / "filament.json"),
        str(job / "input.stl"),
    ]
    with pytest.raises(ValueError):
        runtime.command(stl, job, job / "bad;name")
