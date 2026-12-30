"""Real request guards, isolated launcher and calibration with synthetic images."""

import base64
import hashlib
from io import BytesIO
import json
import os
import runpy
import sys
from pathlib import Path

import pytest
from PIL import Image
from werkzeug.security import generate_password_hash
from werkzeug.test import Client

import app
import initialize
import prepare
import studio_config
from connector import calibrate

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def operator(monkeypatch, tmp_path):
    for name in ("jobs", "library", "slots"):
        (tmp_path / name).mkdir()
    monkeypatch.setattr(app, "ROOT", tmp_path)
    monkeypatch.setattr(app, "jobs", tmp_path / "jobs")
    c = app.app.test_client()
    c.environ_base.update(HTTP_X_SESSION=app.KEY, HTTP_ORIGIN=app.ORIGIN)
    return c


def test_origin_and_session_bound_token(operator):
    url = "/api/assign"

    def send(c, **headers):
        return c.post(url, base_url=app.ORIGIN, json={"slot": 1, "key": "unknown"}, headers=headers)

    assert operator.get("/api/csrf").status_code == 403
    assert app.app.test_client().get("/api/csrf", base_url=app.ORIGIN).status_code == 403
    assert "CSRF" in send(operator).json["error"]
    response = operator.get("/api/csrf", base_url=app.ORIGIN)
    token = response.json["token"]
    assert "no-store" in response.headers["Cache-Control"]
    assert "SameSite=Strict" in response.headers["Set-Cookie"]
    other = app.app.test_client()
    other.environ_base.update(HTTP_X_SESSION=app.KEY, HTTP_ORIGIN=app.ORIGIN)
    headers = {"X-CSRFToken": token}
    assert "CSRF" in send(other, **headers).json["error"]
    assert "CSRF" in send(operator, **{"X-CSRFToken": token + "x"}).json["error"]
    assert send(operator, Origin="https://other.invalid", **headers).status_code == 403
    assert send(operator, **headers).json["error"] == "Unknown profile"


def test_lan_auth_and_rate_limit(monkeypatch, tmp_path):
    # Import an isolated LAN entry point without starting the monitor or touching a real login.
    import v6monitor
    from flask import Flask
    import secrets
    from flask_wtf.csrf import CSRFProtect, generate_csrf
    from flask import jsonify

    demo = Flask(__name__)
    demo.secret_key = secrets.token_bytes(32)
    demo.before_request(app.auth)
    CSRFProtect(demo)
    demo.add_url_rule("/api/csrf", "csrf", lambda: jsonify(token=generate_csrf()))
    demo.add_url_rule("/api/test", "test", lambda: "done", methods=["POST"])
    monkeypatch.setattr(app, "app", demo)
    monkeypatch.setattr(app, "ORIGIN", app.ORIGIN)
    monkeypatch.setattr(v6monitor, "start", lambda: None)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setenv("STUDIO_USER", "tester")
    monkeypatch.setenv("STUDIO_NETWORK", "127.0.0.0/8")
    monkeypatch.setenv("STUDIO_VISION", "0")
    secret = secrets.token_hex(16)
    script = ROOT / "dashboard/lan/studio_lan.py"
    saved_hash = generate_password_hash(secret, method="pbkdf2:sha256:10000")
    original = Path.read_text
    monkeypatch.setattr(
        Path,
        "read_text",
        lambda path, *a, **kw: (
            saved_hash if path == script.with_name("login.hash") else original(path, *a, **kw)
        ),
    )
    module = runpy.run_path(str(script))
    client = Client(module["application"])
    url = studio_config.ORIGIN
    auth = ("tester", secret)

    def get(**kw):
        return client.get(
            "/api/csrf", base_url=url, environ_overrides={"REMOTE_ADDR": "127.0.0.1"}, **kw
        )

    assert get().status_code == 401
    assert (
        client.get(
            "/push-worker.js", base_url=url, environ_overrides={"REMOTE_ADDR": "127.0.0.1"}
        ).data
        == (ROOT / "dashboard/v61/sw.js").read_bytes()
    )
    assert (
        client.get("/", base_url=url, environ_overrides={"REMOTE_ADDR": "192.0.2.1"}).status_code
        == 403
    )
    assert get(auth=auth).status_code == 403
    result = get(auth=auth, headers={"X-Session": "lan"})
    assert result.status_code == 200 and "Secure" in result.headers["Set-Cookie"]
    headers = {
        "X-CSRFToken": result.json["token"],
        "X-Session": "lan",
        "Origin": url,
        "Referer": url + "/",
    }

    def change():
        return client.post(
            "/api/test",
            base_url=url,
            auth=auth,
            headers=headers,
            environ_overrides={"REMOTE_ADDR": "127.0.0.1"},
        )

    assert change().data == b"done"
    headers.pop("X-CSRFToken")
    assert change().status_code == 400
    headers["Origin"] = "https://elsewhere.invalid"
    assert change().status_code == 403
    for _ in range(8):
        assert get(auth=("tester", "invalid")).status_code == 401
    assert get(auth=auth).status_code == 401
    monkeypatch.setattr(module["time"], "monotonic", lambda: 10**11)
    assert get(auth=auth, headers={"X-Session": "lan"}).status_code == 200


@pytest.fixture
def private_workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    old = os.umask(0o077)
    try:
        yield tmp_path
    finally:
        os.umask(old)


def test_first_run_and_preserved_settings(private_workspace, monkeypatch):
    import shutil

    root = private_workspace
    monkeypatch.setattr(sys, "argv", ["initialize.py"])
    with pytest.raises(SystemExit):
        initialize.main()
    (root / "dashboard/static").mkdir(parents=True)
    (root / "dashboard/v61").mkdir()
    (root / "dashboard/app.py").touch()
    shutil.copyfile(ROOT / "dashboard/sample.py", root / "dashboard/sample.py")
    shutil.copytree(ROOT / "examples", root / "examples")
    initialize.main()
    buf = (root / "dashboard/static/twist.stl").read_bytes()
    assert len(buf) == 84 + 50 * int.from_bytes(buf[80:84], "little") > 1000
    assert len(list((root / "slots").iterdir())) == 4
    (root / "slots/1.json").write_text("custom")
    (root / "dashboard/v61/manual-only").unlink()
    initialize.main()
    assert (root / "slots/1.json").read_text() == "custom"
    assert not (root / "dashboard/v61/manual-only").exists()
    (root / "dashboard/lan").mkdir()
    monkeypatch.setattr(sys, "argv", ["initialize.py", "--password"])
    monkeypatch.setattr(initialize.getpass, "getpass", lambda _: "short")
    with pytest.raises(SystemExit):
        initialize.main()
    import secrets
    from werkzeug.security import check_password_hash

    password = secrets.token_hex(16)
    monkeypatch.setattr(initialize.getpass, "getpass", lambda _: password)
    initialize.main()
    saved = root / "dashboard/lan/login.hash"
    assert saved.stat().st_mode & 0o077 == 0 and check_password_hash(saved.read_text(), password)


def test_presets(private_workspace):
    folder = Path("build/squashfs-root/resources/profiles/X 4 Series")
    for kind, names in {
        "machine": ["X-Plus 4 0.4 nozzle"],
        "process": ["0.16mm Optimal @XPlus4"],
        "filament": [
            f"{s} @Qidi X-Plus 4 0.4 nozzle"
            for s in ("QIDI PLA Basic", "QIDI PETG Basic", "Generic PLA", "Generic PETG")
        ],
    }.items():
        p = folder / kind
        p.mkdir(parents=True)
        (p / "base.json").write_text(json.dumps(dict(name="base", speed=3, value=2)))
        for i, name in enumerate(names):
            (p / f"{i}.json").write_text(json.dumps(dict(name=name, inherits="base", speed=4)))
    Path("profiles").mkdir()
    Path("bases").mkdir()
    prepare.main()
    assert len(list(Path("bases").glob("*.json"))) == 4
    d = json.loads(Path("profiles/process.json").read_text())
    assert (d["speed"], d["value"], d["print_settings_id"]) == (4, 2, "0.16mm Optimal @XPlus4")
    (p / "cycle.json").write_text(json.dumps(dict(name="loop", inherits="loop")))
    for name in ("loop", "missing"):
        with pytest.raises(ValueError):
            prepare.resolve(p, name)


def test_calibrate(private_workspace, monkeypatch):
    Path("connector").mkdir()
    Path("frames").mkdir()
    a, b = Path("frames/empty.jpg"), Path("frames/alternate.jpg")
    im = Image.linear_gradient("L").resize((640, 480))
    im.save(a)
    b.write_bytes(a.read_bytes())
    monkeypatch.setattr(sys, "argv", ["calibrate.py", "--verified-empty"])
    with pytest.raises(SystemExit):
        calibrate.main()
    Image.new("L", (640, 480), 80).save(b)
    with pytest.raises(ValueError, match="contrast"):
        calibrate.main()
    b.unlink()
    b.symlink_to(a.resolve())
    with pytest.raises(ValueError, match="regular"):
        calibrate.main()
    b.unlink()
    im.transpose(Image.Transpose.FLIP_TOP_BOTTOM).save(b)
    calibrate.main()
    out = Path("connector/calibration")
    assert (out / "empty.jpg").read_bytes() == a.read_bytes()
    assert (out / "chain.rgb").stat().st_size == 216 * 80 * 3
    assert hashlib.sha256(a.read_bytes()).hexdigest() in (out / "checksums.env").read_text()
    with pytest.raises(FileExistsError):
        calibrate.main()
    monkeypatch.setattr(sys, "argv", ["calibrate.py", "/other", "--verified-empty"])
    with pytest.raises(SystemExit):
        calibrate.main()
    b.write_bytes(b"short")
    with pytest.raises(ValueError):
        calibrate.frame(b)


@pytest.mark.parametrize(
    "value", ["file:///tmp", "https://u@printer", "http://printer?a=1", "http://printer/#fragment"]
)
def test_reject_non_origins(monkeypatch, value):
    monkeypatch.setenv("CAMERA_BASE", value)
    with pytest.raises(ValueError):
        studio_config.endpoint("CAMERA_BASE", 10088)


def test_wizard_pair_is_validated_before_install(private_workspace, monkeypatch):
    Path("connector").mkdir()
    Path("frames").mkdir()
    path = Path("frames/pair.json")
    monkeypatch.setattr(sys, "argv", ["calibrate.py", "--pair", "--verified-empty"])
    output = Path("connector/calibration")

    def encoded(image):
        buffer = BytesIO()
        image.save(buffer, "JPEG")
        return base64.b64encode(buffer.getvalue()).decode()

    image = Image.linear_gradient("L").resize((640, 480))
    first = encoded(image)
    alternate = encoded(image.transpose(Image.Transpose.FLIP_TOP_BOTTOM))

    def submit(confirmed, second):
        path.write_text(json.dumps(dict(empty=first, alternate=second, confirmed=confirmed)))
        calibrate.main()

    for flag, second in ((False, alternate), (True, first), (True, "invalid data")):
        with pytest.raises(ValueError):
            submit(flag, second)
        assert not output.exists()
    submit(True, alternate)
    before = {item.name: item.read_bytes() for item in output.iterdir()}
    assert before["empty.jpg"] == base64.b64decode(first)
    with pytest.raises(FileExistsError):
        submit(True, alternate)
    assert before == {item.name: item.read_bytes() for item in output.iterdir()}
