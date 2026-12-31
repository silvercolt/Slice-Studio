"""Core operator preflight. All daemon, endpoint and credential boundaries are disposable."""

from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import stat
import sys
from types import SimpleNamespace

from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization
import pytest
from tools import core


DEVICE = "1" * 32
OTHER = "2" * 32
CATALOG = {
    key: "sha256:" + str(index) * 64 for index, key in enumerate(core.component_catalog.ROLES, 1)
}


def fields(folder):
    return dict(
        STUDIO_PRINTER_ID=DEVICE,
        STUDIO_FLEET_FILE=str(folder / "inventory.json"),
        STUDIO_FLEET_STATUS_ROOT=str(folder / "exchange"),
        STUDIO_CERT=str(folder / "cert"),
        STUDIO_KEY=str(folder / "key"),
        STUDIO_ENGINE_SOCKET="/run/user/12345/docker.sock",
        STUDIO_ENGINE_ID="dedicated",
        STUDIO_ENGINE_GID="12345",
        STUDIO_NETWORK="192.0.2.0/24",
        MOONRAKER_URL="http://printer.example.test:7125",
        CAMERA_BASE="http://printer.example.test:10088",
    )


def install_certificates(folder):
    private = ed25519.Ed25519PrivateKey.generate()
    key = folder / "key"
    key.write_bytes(
        private.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    key.chmod(0o600)
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "studio.example.test")])
    now = datetime.now(timezone.utc)
    certificate = (
        x509.CertificateBuilder()
        .issuer_name(subject)
        .subject_name(subject)
        .public_key(private.public_key())
        .serial_number(1)
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.DNSName("studio.example.test")]), critical=False
        )
        .sign(private, None)
    )
    (folder / "cert").write_bytes(certificate.public_bytes(serialization.Encoding.PEM))


def test_binding_and_identity(tmp_path):
    values = fields(tmp_path)
    row = dict(
        id=DEVICE,
        label="First",
        hostname="first",
        origin="https://studio.example.test:8766",
        revision=2,
    )
    source = Path(values["STUDIO_FLEET_FILE"])
    source.write_text(json.dumps(dict(schema=1, printers=[row])))
    core.select(values)
    assert values["STUDIO_BINDING_REVISION"] == "2"
    assert values["STUDIO_HOST"] == "studio.example.test:8766"
    source.write_text(json.dumps(dict(schema=1, printers=[row, row])))
    with pytest.raises(ValueError):
        core.select(values)
    core.origins(values)
    with pytest.raises(ValueError):
        core.origins(dict(values, CAMERA_BASE="https://other.example.test"))
    core.check_identity(tmp_path, DEVICE)
    report = tmp_path / "jobs" / "example" / "report.json"
    report.parent.mkdir(parents=True)
    report.touch()
    with pytest.raises(ValueError):
        core.check_identity(tmp_path, DEVICE)
    identity = core.identity.location(tmp_path)
    identity.parent.mkdir(parents=True)
    identity.write_text(json.dumps(dict(schema=1, id=DEVICE)))
    core.check_identity(tmp_path, DEVICE)
    with pytest.raises(ValueError):
        core.check_identity(tmp_path, OTHER)


@pytest.mark.skipif(os.name != "posix", reason="Linux file modes")
def test_private_profile_and_certificate(tmp_path):
    source = tmp_path / "operator.env"
    source.write_text("# trusted\nSTUDIO_USER=reader\n")
    source.chmod(0o600)
    assert core.profile(source) == {"STUDIO_USER": "reader"}
    for bad in (
        "STUDIO_USER=two\nSTUDIO_USER=another",
        "STUDIO_USER=$(id)",
        "DOCKER_HOST=tcp://wrong",
        "COMPOSE_FILE=other",
    ):
        source.write_text(bad)
        with pytest.raises(ValueError):
            core.profile(source)
    source.write_text("STUDIO_USER=reader")
    source.chmod(0o644)
    with pytest.raises(ValueError):
        core.profile(source)
    install_certificates(tmp_path)
    env = fields(tmp_path)
    env["STUDIO_HOST"] = "studio.example.test:8766"
    core.credentials(env)
    with pytest.raises(ValueError):
        core.credentials(dict(env, STUDIO_HOST="other.example.test:8766"))


def test_dedicated_socket(monkeypatch, tmp_path):
    uid = 12345
    monkeypatch.setattr(core.os, "getuid", lambda: 123, raising=False)
    metadata = SimpleNamespace(st_uid=uid, st_gid=99, st_mode=stat.S_IFSOCK | 0o660)
    monkeypatch.setattr(core, "regular", lambda _: SimpleNamespace(stat=lambda: metadata))
    env = fields(tmp_path)
    core.socket_group(env)
    assert env["STUDIO_SOCKET_GID"] == "99"
    metadata.st_uid = 123
    with pytest.raises(ValueError):
        core.socket_group(env)
    with pytest.raises(ValueError):
        core.socket_group(dict(env, STUDIO_ENGINE_SOCKET="/var/run/docker.sock"))


def test_connector_conflicts(monkeypatch, tmp_path):
    env = dict(
        fields(tmp_path),
        STUDIO_MANAGED_CALIBRATION="1",
        STUDIO_PRINTER_HOSTNAME="first",
        STUDIO_BINDING_REVISION="1",
        STUDIO_DASHBOARD_IMAGE=CATALOG["dashboard"],
    )
    config = {
        "Env": [f"{k}={v}" for k, v in env.items()],
        "Labels": {
            "com.docker.compose.project": "slice-workers-" + DEVICE,
            "com.docker.compose.service": "connector",
            "com.docker.compose.project.working_dir": str(core.ROOT),
        },
    }
    record = {"Image": CATALOG["connector"], "Config": config}
    name = "qidi-mcp-" + DEVICE

    def inspect(_env, *args, worker=False):
        if "ls" in args:
            return name if worker else "other"
        return json.dumps(record)

    monkeypatch.setattr(core, "docker", inspect)
    core.connectors(env, CATALOG)
    for wrong in ("qidi-mcp", "qidi-mcp-" + OTHER):
        with pytest.raises(ValueError):
            core.check_worker(env, True, wrong, CATALOG["connector"])
    with pytest.raises(ValueError):
        core.check_worker(env, False, name, CATALOG["connector"])
    with pytest.raises(ValueError):
        core.connectors(dict(env, STUDIO_BINDING_REVISION="2"), CATALOG)
    with pytest.raises(ValueError):
        core.existing_project(env)
    record["Image"] = CATALOG["dashboard"]
    core.existing_project(env)
    alternate = dict(
        env, MOONRAKER_URL="http://second.example.test", STUDIO_PRINTER_HOSTNAME="second"
    )
    core.check_worker(alternate, True, "qidi-mcp-" + OTHER, CATALOG["connector"])


def test_missing_grouped_and_redacted(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(core, "ROOT", tmp_path)
    monkeypatch.setattr(core.os, "getuid", lambda: 0, raising=False)
    monkeypatch.setattr(core.os, "getgid", lambda: 0, raising=False)

    def fail(env, *args):
        assert "up" not in args
        raise OSError("sensitive diagnostics")

    monkeypatch.setattr(core, "docker", fail)
    assert core.Preflight().launch(tmp_path / "private", False) == 1
    messages = capsys.readouterr().out
    assert all(key in messages for key in core.REQUIRED)
    assert "password hash" in messages and "catalog" in messages and "engine" in messages
    assert str(tmp_path) not in messages and "sensitive diagnostics" not in messages
    assert not list(tmp_path.iterdir())


@pytest.fixture
def deployment(tmp_path, monkeypatch):
    root = tmp_path / "app"
    root.mkdir()
    monkeypatch.setattr(core, "ROOT", root)
    monkeypatch.setattr(core, "WORKERS", tmp_path / "executor")
    monkeypatch.setattr(core.os, "getuid", lambda: 123, raising=False)
    monkeypatch.setattr(core.os, "getgid", lambda: 321, raising=False)
    for name in core.DATA:
        (root / name).mkdir(parents=True)
    for name in ("dashboard/lan/login.hash", "profiles/machine.json"):
        item = root / name
        item.parent.mkdir(parents=True, exist_ok=True)
        item.write_text("fixture")
    for name in ("app.state/template", "app.state/vision", "app.manager/ipc"):
        (tmp_path / name).mkdir(parents=True)
    (tmp_path / "app.state/schema").write_text("1")
    row = dict(
        id=DEVICE,
        label="First",
        hostname="first",
        origin="https://studio.example.test:8766",
        revision=2,
    )
    (tmp_path / "inventory.json").write_text(json.dumps(dict(schema=1, printers=[row])))
    monkeypatch.setattr(core, "profile", fields)
    monkeypatch.setattr(core, "socket_group", lambda env: env.update(STUDIO_SOCKET_GID="100"))
    monkeypatch.setattr(core, "credentials", lambda *_: None)
    monkeypatch.setattr(core, "workspace", lambda *_: None)
    monkeypatch.setattr(core.Preflight, "status_folder", lambda *_: None)
    monkeypatch.setattr(core.component_catalog, "verified", lambda _: dict(CATALOG))
    if os.name != "posix":
        monkeypatch.setattr(core, "locked_inventory", lambda _: nullcontext())
    calls = []

    def run(args, **kwargs):
        calls.append((args, kwargs["env"]))
        assert args[:2] == ["docker", "--host"]
        result = ""
        if "info" in args:
            result = json.dumps(
                dict(
                    ID="dedicated",
                    SecurityOptions=["name=rootless"],
                    CgroupVersion="2",
                    CgroupDriver="systemd",
                    MemoryLimit=True,
                    PidsLimit=True,
                    CpuCfsQuota=True,
                )
            )
        elif "image" in args:
            result = args[-1]
        return SimpleNamespace(stdout=result)

    monkeypatch.setattr(core.subprocess, "run", run)
    return tmp_path, calls


def test_single_launch_and_recheck(deployment, monkeypatch, capsys):
    folder, calls = deployment
    monkeypatch.setenv("DOCKER_CONTEXT", "wrong")
    monkeypatch.setenv("COMPOSE_FILE", "wrong")
    assert core.Preflight().launch(folder, True) == 0
    assert not any("up" in args for args, _ in calls)
    for _ in range(2):
        assert core.Preflight().launch(folder, False) == 0
    starts = [(args, env) for args, env in calls if "up" in args]
    assert len(starts) == 2 and starts[0] == starts[1]
    args, env = starts[0]
    assert "compose.core.yaml" in args and "compose.fleet.yaml" in args
    assert args[-8:] == [
        "up",
        "-d",
        "--no-build",
        "--no-recreate",
        "--pull",
        "never",
        "broker",
        "lan",
    ]
    assert env["STUDIO_DASHBOARD_IMAGE"] == CATALOG["dashboard"]
    assert env["STUDIO_WORK"] == str(folder / "executor" / DEVICE / "work")
    assert "DOCKER_CONTEXT" not in env and "COMPOSE_FILE" not in env
    assert str(folder) not in capsys.readouterr().out


def test_unapproved_catalog_or_wrong_engine_cannot_start(deployment, monkeypatch, capsys):
    folder, calls = deployment

    def untrusted(_):
        raise core.InvalidSignature

    monkeypatch.setattr(core.component_catalog, "verified", untrusted)
    monkeypatch.setattr(core, "profile", lambda _: dict(fields(folder), STUDIO_ENGINE_ID="wrong"))
    assert core.Preflight().launch(folder, False) == 1
    output = capsys.readouterr().out
    assert "catalog" in output and "engine" in output
    assert not any("up" in args for args, _ in calls)


@pytest.mark.skipif(os.name != "posix", reason="Linux directory ownership")
def test_permissions_and_status(tmp_path):
    env = fields(tmp_path)
    env.update(
        STUDIO_ENGINE_SOCKET=f"/run/user/{os.getuid()}/docker.sock",
        STUDIO_ENGINE_GID=str(os.getgid()),
        STUDIO_EXECUTION=str(tmp_path),
    )
    for name in ("references", "plate74", "work", "pair", "staging"):
        item = tmp_path / name
        item.mkdir()
        item.chmod(0o2710 if name in ("work", "pair") else 0o700)
    core.workspace(env)
    (tmp_path / "work").chmod(0o700)
    with pytest.raises(ValueError):
        core.workspace(env)
    state = core.Preflight()
    state.env.update(env)
    status = tmp_path / "exchange" / DEVICE
    status.mkdir(parents=True, mode=0o700)
    state.status_folder()
    status.chmod(0o755)
    with pytest.raises(ValueError):
        state.status_folder()


def test_locked_inventory_prevents_launch(deployment, monkeypatch, capsys):
    folder, calls = deployment

    def busy(_):
        raise BlockingIOError("private location")

    monkeypatch.setattr(core, "locked_inventory", busy)
    assert core.Preflight().launch(folder, False) == 1
    assert not calls
    output = capsys.readouterr().out
    assert "concurrent" in output and "private location" not in output


def test_skips_optional_disabled_image(deployment, monkeypatch):
    folder, calls = deployment
    monkeypatch.setattr(
        core.component_catalog, "verified", lambda _: dict(CATALOG, vision="disabled")
    )
    monkeypatch.setattr(sys, "argv", ["core", str(folder), "--check"])
    assert core.main() == 0
    assert not any("disabled" in args or "up" in args for args, _ in calls)
