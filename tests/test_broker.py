import io
import json
import socketserver
import subprocess
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography.exceptions import InvalidSignature

import broker_client as client
import broker_transport
import broker_jobs as jobs
import broker_server as server
import broker_workers as workers
import component_catalog as catalog


@pytest.fixture
def approved(tmp_path, monkeypatch):
    keys = tmp_path / "keys"
    trust = tmp_path / "trust"
    keys.mkdir()
    trust.mkdir()
    monkeypatch.setattr(server, "TRUST", trust)
    monkeypatch.setattr(server.execution, "check", lambda: None)
    ids = ["sha256:" + str(i) * 64 for i in range(4)]
    catalog.approve(ids, keys, trust)
    return catalog.verified(trust)


def test_catalog_rejects_changes(approved, tmp_path):
    trust = tmp_path / "trust"
    assert approved["slicer"] == "sha256:" + "2" * 64
    path = trust / "catalog.json"
    data, signature = json.loads(path.read_text())
    path.write_text(json.dumps([data + " ", signature]))
    with pytest.raises(InvalidSignature):
        catalog.verified(trust)
    doc = json.loads(data)
    for valid in ("", "ab" * 32):
        assert catalog.check(dict(doc, advisor=valid))["advisor"] == valid
    for invalid in (None, False, [], "A" * 64, "g" * 64, "a" * 63, "a" * 65):
        with pytest.raises(ValueError, match="engine fingerprint"):
            catalog.check(dict(doc, advisor=invalid))
    with pytest.raises(ValueError):
        catalog.check(dict(doc, version="0.0.0"))
    with pytest.raises(ValueError):
        catalog.check(dict(doc, images={"shell": "bad"}))
    with pytest.raises(ValueError):
        catalog.check(dict(doc, images=dict(approved, vision="registry/image:latest")))


@pytest.mark.parametrize(
    "value",
    [
        b"run alpine\n",
        b"bridge /bin/sh\n",
        b"slice\n",
        b"status",
        b"advisor -v /:/mnt\n",
        b"detector custom\n",
    ],
)
def test_forbidden(value):
    with pytest.raises(ValueError):
        server.parse(value)


def test_broker_round_trip(approved, tmp_path, monkeypatch):
    endpoint = str(tmp_path / "control")
    monkeypatch.setattr(broker_transport, "ENDPOINT", endpoint)
    monkeypatch.setattr(server.INSTALLER, "manual", True)
    monkeypatch.setenv("STUDIO_BROKER", "1")
    assert client.command("slice", ["docker"], tmp_path / "abc")[-2:] == ["slice", "abc"]
    assert (
        client.command("assembly", [], tmp_path / "tmp12345678" / "assembly")[-1] == "tmp12345678"
    )
    with socketserver.ThreadingUnixStreamServer(endpoint, server.Handler) as service:
        thread = threading.Thread(target=service.serve_forever)
        thread.start()
        try:
            result = io.BytesIO()
            client.connect(["status"], None, result)
            assert json.loads(result.getvalue())["version"] == catalog.VERSION
            with pytest.raises((RuntimeError, OSError)):
                client.connect(["shell"], None, result)
            with pytest.raises((RuntimeError, OSError)):
                client.connect(["bridge"], io.BytesIO(b'{"op":"run"}'), result)
        finally:
            service.shutdown()
            thread.join()


def test_fixed_connector(approved, monkeypatch):
    calls = []
    response = SimpleNamespace(stdout="a" * 64 + " " + approved["connector"] + " true")

    def run(args, **options):
        calls.append(args)
        if args[1] == "exec":
            assert options["input"] == b'{"op":"list"}'
            return SimpleNamespace(stdout=b"{}")
        return response

    monkeypatch.setattr(subprocess, "run", run)
    assert server.one_shot("connector", None, approved, None) == b"true"
    assert server.bridge(approved, b'{"op":"list"}') == b"{}"
    assert calls[-1] == ["docker", "exec", "-i", "a" * 64, "python", "/app/bridge.py"]
    response.stdout = "b" * 64 + " " + approved["slicer"] + " true"
    with pytest.raises(ValueError):
        server.connector(approved)


@pytest.mark.parametrize("action", ["slice", "assembly"])
def test_private_job(approved, tmp_path, monkeypatch, action):
    multi = action == "assembly"
    key = "tmp12345678" if multi else "a" * 32
    job = tmp_path / key
    if multi:
        job = job / "assembly"
    job.mkdir(parents=True)
    work = tmp_path / "work"
    work.mkdir()
    if not multi:
        (job / "presets").mkdir()
        for kind in ("machine", "process", "filament"):
            (job / "presets" / (kind + ".json")).write_text("{}")
    raw = job / ("source.3mf" if multi else "input.stl")
    raw.write_bytes(b"model")

    def run(cmd, **options):
        assert approved["slicer"] in cmd
        assert {"--pull=never", "--network=none", "--read-only"}.issubset(cmd)
        scratch = next(work.iterdir())
        assert str(scratch) + ":/job" in cmd and str(job) not in str(cmd)
        assert (scratch / raw.name).read_bytes() == b"model"
        for name in ("result.json", "project.3mf", "plate_1.gcode"):
            (scratch / name).write_bytes(b"new")
        return SimpleNamespace(stdout=b"done")

    monkeypatch.setattr(subprocess, "run", run)

    def launch(identifier):
        return jobs.run_job(action, identifier, tmp_path, work, approved["slicer"])

    assert launch(key) == b"done"
    assert (job / "plate_1.gcode").read_bytes() == b"new"
    assert not list(work.iterdir())
    with pytest.raises(ValueError):
        launch("../" + key)
    raw.unlink()
    raw.symlink_to(tmp_path / "trust/catalog.json")
    with pytest.raises(OSError):
        launch(key)


def test_worker_templates(tmp_path):
    for key in ("detector", "advisor"):
        cmd = workers.worker(key, "pinned", tmp_path)
        assert "pinned" in cmd
        assert {"--pull=never", "--network=none", "--read-only", "--user=65534:65534"}.issubset(cmd)
    with pytest.raises(ValueError):
        workers.worker("exec", "pinned", Path("/"))


def test_broker_stream(monkeypatch, approved, tmp_path):
    import os
    import sys

    endpoint = str(tmp_path / "broker")
    monkeypatch.setattr(broker_transport, "ENDPOINT", endpoint)
    monkeypatch.setattr(server.INSTALLER, "manual", True)
    monkeypatch.setattr(
        workers, "worker", lambda *args: [sys.executable, "-uc", "print(input().upper())"]
    )
    with socketserver.ThreadingUnixStreamServer(endpoint, server.Handler) as service:
        thread = threading.Thread(target=service.serve_forever)
        thread.start()
        try:
            read, send = os.pipe()
            os.write(send, b"ping\n")
            os.close(send)
            with os.fdopen(read, "rb") as source:
                result = io.BytesIO()
                client.connect(["advisor"], source, result)
                assert result.getvalue() == b"PING\n"
        finally:
            service.shutdown()
            thread.join()


def test_canonical_content_ids():
    identifier = "sha256:" + "0" * 63 + "f"
    assert catalog.content_id("slicer", identifier) == identifier
    assert catalog.content_id("vision", "disabled") == "disabled"
    for invalid in (
        None,
        "disabled",
        identifier + " --privileged",
        "sha256:abc",
        "-" * 64,
        identifier + "\n",
    ):
        with pytest.raises(ValueError):
            catalog.content_id("slicer", invalid)
