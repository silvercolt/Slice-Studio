"""Regression checks for credential, path, and telemetry boundaries."""

from pathlib import Path

import pytest
from werkzeug.exceptions import NotFound

import box42
import control69
import jobs91
import v6monitor
from v61 import mailer


@pytest.mark.parametrize("invalid", ["abc", "../item", "0" * 31, "s" + "1" * 32, None])
def test_invalid_record_key(invalid):
    with pytest.raises(NotFound):
        jobs91.record_key(invalid)


@pytest.mark.parametrize("key", ["a" * 32, "f" * 64, "s" + "b" * 64])
def test_canonical_record_key(key):
    assert jobs91.record_key(key) == key


@pytest.mark.parametrize("slot", [0, 5, True, "2", None])
def test_slot_numbers_only(slot):
    with pytest.raises(ValueError):
        box42.profile(slot)


def test_mail_credentials_require_private_service_file(monkeypatch, tmp_path):
    monkeypatch.delenv("CREDENTIALS_DIRECTORY", raising=False)
    assert mailer.credential() is None
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))
    f = tmp_path / "studio-smtp"
    f.touch()
    f.chmod(0o644)
    assert mailer.credential() is None
    f.chmod(0o400)
    if f.stat().st_mode & 0o077:
        pytest.skip("Filesystem cannot represent private POSIX permissions")
    assert mailer.credential() == f
    (tmp_path / "other").mkdir()
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path / "other"))
    Path(tmp_path / "other" / "studio-smtp").symlink_to(f)
    assert mailer.credential() is None


def test_control_and_detector_identity_agree(monkeypatch):
    row = dict(
        filename="sample.gcode", start_time=10, job_id="01", status="in_progress", end_time=None
    )
    monkeypatch.setattr(v6monitor, "get", lambda _path: {"jobs": [row]})
    state = dict(
        print_stats=dict(state="printing", filename=row["filename"]),
        virtual_sdcard=dict(is_active=True),
        webhooks=dict(state="ready"),
        pause_resume=dict(is_paused=False),
    )
    assert control69.identity(state) == jobs91.identity(row)
    state["print_stats"]["filename"] = "other.gcode"
    assert control69.identity(state) is None
