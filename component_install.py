"""Single approved optional runtime. Persist only a verified, smoke-tested model."""

import hashlib
import json
import logging
import os
import subprocess
import threading
from pathlib import Path

import requests
import advisor_bundle

from component_catalog import MODEL, VERSION

URL = "https://github.com/TheSpaghettiDetective/obico-server/releases/download/ml-models-2026-11-23/model-weights-5a6b1be1fa.onnx"
MAX_BYTES = 512 * 1024 * 1024
ACTIVE = Path("/run/slice-broker/vision.ready")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def acquire(work):
    target = work / "failure.onnx"
    if target.exists() and digest(target) == MODEL:
        return target
    part = work / "download.partial"
    size = part.stat().st_size if part.exists() else 0
    if size and digest(part) == MODEL:
        part.replace(target)
        return target
    headers = {"Range": f"bytes={size}-"} if size else {}
    with requests.get(URL, headers=headers, stream=True, timeout=(5, 30)) as response:
        if response.status_code == 416:
            part.unlink(missing_ok=True)
        response.raise_for_status()
        append = response.status_code == 206 and size > 0
        if append and not response.headers.get("Content-Range", "").startswith(f"bytes {size}-"):
            part.unlink(missing_ok=True)
            raise ValueError("Bad range")
        with part.open("ab" if append else "wb") as output:
            for chunk in response.iter_content(1024 * 256):
                if output.tell() + len(chunk) > MAX_BYTES:
                    raise ValueError("Model too large")
                output.write(chunk)
    if digest(part) != MODEL:
        part.unlink()
        raise ValueError("Model checksum mismatch")
    part.replace(target)
    return target


def idle():
    origin = os.environ["MOONRAKER_URL"].rstrip("/")
    with requests.Session() as session:
        session.trust_env = False
        with session.get(
            origin + "/printer/objects/query?print_stats&idle_timeout&virtual_sdcard&pause_resume",
            timeout=3,
            allow_redirects=False,
            stream=True,
        ) as response:
            if response.status_code != 200:
                return False
            state = json.loads(response.raw.read(65536))["result"]["status"]
    return (
        state["print_stats"]["state"] in {"standby", "complete", "cancelled"}
        and state["idle_timeout"]["state"] in {"Idle", "Ready"}
        and state["virtual_sdcard"]["is_active"] is False
        and state["pause_resume"]["is_paused"] is False
    )


def smoke(image, model):
    model.chmod(0o644)
    subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network=none",
            "--read-only",
            "--pull=never",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--user=65534:65534",
            "--memory=1500m",
            "--cpus=2",
            "--pids-limit=48",
            "-v",
            f"{model}:/failure.onnx:ro",
            "--entrypoint=python",
            image,
            "-B",
            "-c",
            "import sys;sys.path.insert(0,'/');import detect;detect.create_session()",
        ],
        check=True,
        timeout=120,
        capture_output=True,
    )


class Installer:
    def __init__(self, work, lock, active=ACTIVE):
        self.work = work
        self.lock = lock
        self.active = active
        self.review = active.with_name("advisor.ready")
        self.phase = {"vision": "available", "advisor": "available"}
        self.manual = os.getenv("STUDIO_VISION") == "1"

    def restore(self, images):
        if self.manual or images["vision"] == "disabled":
            self.active.unlink(missing_ok=True)
            self.review.unlink(missing_ok=True)
            return
        if self.active.exists():
            model = self.work / "failure.onnx"
            if (
                self.active.read_text() != images["vision"]
                or not model.is_file()
                or digest(model) != MODEL
            ):
                self.active.unlink()
                self.phase["vision"] = "failed"
        if self.review.exists():
            self.restore_advisor(images)

    def restore_advisor(self, images):
        try:
            if self.active.exists() and self.review.read_text() == images[
                "advisor"
            ] == advisor_bundle.fingerprint(self.work / "advisor"):
                return
        except (OSError, ValueError):
            logging.warning("Advisor bundle unavailable")
        self.review.unlink()
        self.phase["advisor"] = "failed"

    def status(self, images):
        values = {k: "failed" if v == "installed" else v for k, v in self.phase.items()}
        if self.manual:
            values.update(vision="external", advisor="external")
        elif images["vision"] == "disabled":
            values.update(vision="unapproved", advisor="pending")
        elif not self.active.exists():
            values["advisor"] = "pending"
            if values["vision"] == "available" and (self.work / "download.partial").exists():
                values["vision"] = "interrupted"
        else:
            if self.active.read_text() != images["vision"]:
                return dict(version=VERSION, vision="unapproved", advisor="pending")
            values["vision"] = "installed"
            if not images["advisor"]:
                values["advisor"] = "unapproved"
            elif self.review.exists() and self.review.read_text() == images["advisor"]:
                values["advisor"] = "installed"
        return dict(version=VERSION, **values)

    def model(self, images, action):
        if self.manual:
            return None
        key = "vision" if action == "detector" else "advisor"
        if self.status(images)[key] != "installed":
            raise ValueError("No approved model")
        return self.work / "failure.onnx"

    def start(self, key, images):
        if self.status(images)[key] not in {"available", "interrupted", "failed", "blocked"}:
            raise ValueError("Not eligible")
        if not self.lock.acquire(blocking=False):
            raise ValueError("Busy")
        if self.active.with_name("maintenance").exists():
            self.lock.release()
            raise ValueError("Maintenance")
        self.phase[key] = "checking"
        try:
            threading.Thread(target=self.run, args=(key, images), daemon=True).start()
        except RuntimeError:
            self.phase[key] = "failed"
            self.lock.release()
            raise

    def prepare(self, key, images):
        if key == "advisor":
            self.phase[key] = "verifying"
            advisor_bundle.activate(self.work, images["vision"], images["advisor"])
            return self.review
        self.phase[key] = "downloading"
        model = acquire(self.work)
        self.phase[key] = "verifying"
        smoke(images["vision"], model)
        return self.active

    def run(self, key, images):
        try:
            if not idle():
                self.phase[key] = "blocked"
                return
            marker = self.prepare(key, images)
            if not idle():
                self.phase[key] = "blocked"
                return
            temp = marker.with_suffix(".tmp")
            temp.write_text(images[key])
            temp.replace(marker)
            self.phase[key] = "installed"
        except Exception as error:
            logging.warning("Installation stopped (%s)", type(error).__name__)
            self.phase[key] = "failed"
        finally:
            logging.info("Component %s install %s", key, self.phase[key])
            self.lock.release()
