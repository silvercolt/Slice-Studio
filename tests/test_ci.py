"""Exercise CI report handling and service boundaries without network access."""

import json
import runpy
import ssl
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

import app
from tools import audit
from v61 import mailer


@pytest.mark.parametrize("result", ["ok", "skip", "vulnerable", "empty"])
def test_audit(monkeypatch, tmp_path, result):
    def run(argv, check):
        if "--report" in argv:
            assert check and argv[-1] == "requirements.txt"
            packages = [{"metadata": {"name": "fixture", "version": "1.0"}}]
            if result == "empty":
                packages.clear()
            Path(argv[argv.index("--report") + 1]).write_text(json.dumps({"install": packages}))
            return subprocess.CompletedProcess(argv, 0)
        assert Path(argv[argv.index("-r") + 1]).read_text() == "fixture==1.0\n"
        package = {"name": "fixture", "version": "1.0", "vulns": []}
        if result == "skip":
            package["skip_reason"] = "unavailable"
        if result == "vulnerable":
            package["vulns"].append({"id": "test", "fix_versions": ["1.1"]})
        Path(argv[-1]).write_text(json.dumps({"dependencies": [package]}))
        return subprocess.CompletedProcess(argv, int(result == "vulnerable"))

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.chdir(tmp_path)
    Path("reports").mkdir()
    monkeypatch.setattr(sys, "argv", ["audit.py", "requirements.txt", "reports/dashboard.json"])
    if result == "ok":
        runpy.run_path(audit.__file__, run_name="__main__")
    else:
        error = subprocess.CalledProcessError if result == "vulnerable" else RuntimeError
        with pytest.raises(error):
            runpy.run_path(audit.__file__, run_name="__main__")


def test_reject_unknown_report(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["audit.py", "requirements.txt", "../other"])
    with pytest.raises(SystemExit):
        runpy.run_path(audit.__file__, run_name="__main__")


def test_smtp_verifies_hostname(monkeypatch, tmp_path):
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))
    with pytest.raises(RuntimeError):
        mailer.password_from_service()
    credential = tmp_path / "studio-smtp"
    credential.write_text("fixture")
    credential.chmod(0o400)
    if credential.stat().st_mode & 0o077:
        pytest.skip("Requires POSIX permissions")
    client = MagicMock()
    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", client)
    monkeypatch.setattr(mailer, "ACCOUNT", "test@example.invalid")
    mailer.send("Test", "Printer offline")
    context = client.call_args.kwargs["context"]
    assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
    client.return_value.__enter__.return_value.login.assert_called_once_with(
        mailer.ACCOUNT, "fixture"
    )


def test_assignment_disallows_options(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "ROOT", tmp_path)
    folder = tmp_path / "library"
    folder.mkdir()
    (folder / "PLA-1.json").write_text("{}")
    cli = MagicMock(return_value="ok")
    monkeypatch.setattr(app, "run", cli)
    client = app.app.test_client()
    token = client.get("/api/csrf", base_url=app.ORIGIN, headers={"X-Session": app.KEY}).json[
        "token"
    ]

    def assign(key):
        return client.post(
            "/api/assign",
            base_url=app.ORIGIN,
            headers={"Origin": app.ORIGIN, "X-Session": app.KEY, "X-CSRFToken": token},
            json={"key": key, "slot": 1},
        )

    assert assign("--stage").status_code == 400
    assert assign("unknown").status_code == 400
    cli.assert_not_called()
    assert assign("PLA-1").status_code == 200
    cli.assert_called_once_with(["--assign=PLA-1", "--slot", "1"])
