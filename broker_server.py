"""Host-privileged adapter. No public listener, arbitrary arguments or caller-selected paths."""

from contextlib import contextmanager
import json
import logging
import os
import re
import shutil
import socketserver
import subprocess
import threading
from pathlib import Path

import broker_jobs
import broker_workers
import component_catalog
import core_workers
import component_install
import execution
import target_scope
from broker_transport import ENDPOINT

WORK = Path(os.environ.get("BROKER_WORK", "/work"))
JOBS = Path("/jobs")
TRUST = Path("/trusted")
OPERATIONS = {
    "components",
    "calibration",
    "install-vision",
    "install-advisor",
    "connector",
    "slicer",
    "bridge",
    "detector",
    "advisor",
    "slice",
    "assembly",
    "status",
}
ACCESS = threading.BoundedSemaphore(8)
LIFECYCLE = threading.Lock()
INSTALLER = component_install.Installer(WORK, LIFECYCLE)


def parse(line):
    fields = line.decode("ascii").strip().split(" ")
    binding = target_scope.binding()
    if binding and fields != ["status"]:
        if fields.pop(0) != binding or not fields:
            raise ValueError("Unmatched broker binding")
    action = fields[0]
    count = 2 if action in {"slice", "assembly"} else 1
    if action not in OPERATIONS or len(fields) != count or not line.endswith(b"\n"):
        raise ValueError("Unknown broker request")
    return action, fields[-1]


def connector(images):
    target_scope.require_enabled()
    template = "{{.Id}} {{.Image}} {{.State.Running}}"
    if target_scope.printer():
        template += "\n{{json .Config.Env}}\n{{json .Mounts}}"
    result = subprocess.run(
        [
            "docker",
            "container",
            "inspect",
            "--format",
            template,
            target_scope.connector_name(),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=3,
    )
    identity, _, details = result.stdout.partition("\n")
    if target_scope.printer():
        target_scope.check_connector(details)
    identifier, image, running = identity.split()
    if (
        not re.fullmatch("[0-9a-f]{64}", identifier)
        or image != images["connector"]
        or running != "true"
    ):
        raise ValueError("Untrusted connector")
    return identifier


@contextmanager
def exclusive():
    if Path(ENDPOINT).with_name("maintenance").exists():
        raise ValueError("Maintenance")
    if not LIFECYCLE.acquire(blocking=False):
        raise ValueError("Broker busy")
    try:
        if Path(ENDPOINT).with_name("maintenance").exists():
            raise ValueError("Maintenance")
        yield
    finally:
        LIFECYCLE.release()


def bridge(images, raw):
    data = json.loads(raw)
    if (
        len(raw) > 65536
        or not isinstance(data, dict)
        or data.get("op")
        not in {"list", "plate", "paused", "review", "approve", "approve-start", "send66"}
    ):
        raise ValueError("Invalid bridge operation")
    if data["op"] in {"list", "plate", "paused", "review"}:
        return execute_bridge(images, raw)
    if target_scope.printer() and data.get("source") != "dashboard":
        raise ValueError("Use the selected printer dashboard for approval")
    with exclusive():
        return execute_bridge(images, raw)


def execute_bridge(images, raw):
    return subprocess.run(
        ["docker", "exec", "-i", connector(images), "python", "/app/bridge.py"],
        input=raw,
        capture_output=True,
        check=True,
        timeout=305,
    ).stdout


def connector_status(images):
    identifier = connector(images)
    if target_scope.managed_calibration():
        result = subprocess.run(
            ["docker", "exec", identifier, "python", "/app/managed.py", "ready"],
            capture_output=True,
            check=False,
            timeout=3,
        )
        if result.returncode == 1 and result.stdout.strip() == b"waiting":
            return b"waiting"
        if result.returncode or result.stdout.strip() != b"true":
            raise ValueError("No calibration evidence")
    return b"true"


def one_shot(action, arg, images, source):
    if action == "calibration":
        if not target_scope.printer():
            raise ValueError("Named printer required")
        identifier = connector(images)
        result = subprocess.run(
            [
                "docker",
                "exec",
                identifier,
                "python",
                "-c",
                "from server import reference74; print(reference74()[0])",
            ],
            capture_output=True,
            check=True,
            timeout=8,
        )
        if not re.fullmatch(rb"[a-f0-9]{64}", result.stdout.strip()):
            raise ValueError("Invalid calibration")
        return identifier.encode() + result.stdout.strip()
    if action == "connector":
        return connector_status(images)
    if action == "slicer":
        return subprocess.run(
            ["docker", "image", "inspect", "--format", "{{.Id}}", images["slicer"]],
            capture_output=True,
            check=True,
            timeout=3,
        ).stdout
    if action == "bridge":
        raw = bytearray()
        while len(raw) <= 65536:
            chunk = source.read(65537 - len(raw))
            if not chunk:
                break
            raw.extend(chunk)
        return bridge(images, bytes(raw))
    if action in {"slice", "assembly", "install-vision", "install-advisor"}:
        target_scope.require_enabled()
    if action in {"components", "install-vision", "install-advisor"}:
        if action.startswith("install-"):
            if Path(ENDPOINT).with_name("maintenance").exists():
                raise ValueError("Maintenance")
            INSTALLER.start(action[8:], images)
        return json.dumps(INSTALLER.status(images)).encode()
    if action == "status":
        return json.dumps(
            {"version": component_catalog.VERSION, "busy": LIFECYCLE.locked()}
        ).encode()
    with exclusive():
        return broker_jobs.run_job(action, arg, JOBS, WORK, images["slicer"])


def dispatch(channel, source, action, arg, images):
    if action in {"detector", "advisor"}:
        if images["vision"] == "disabled":
            raise ValueError("Vision was not approved")
        cmd = broker_workers.worker(action, images["vision"], WORK, INSTALLER.model(images, action))
        channel.settimeout(None)
        subprocess.run(cmd, stdin=channel, stdout=channel, check=True, timeout=86400)
        return
    result = one_shot(action, arg, images, source)
    channel.sendall(b"OK\n" + result)


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        if not ACCESS.acquire(blocking=False):
            return
        action = "invalid"
        try:
            self.request.settimeout(10)
            with self.request.makefile("rb", buffering=0) as source:
                action, arg = parse(source.readline(164))
                execution.check()
                images = component_catalog.verified(TRUST)
                logging.info("requested %s", action)
                dispatch(self.request, source, action, arg, images)
                logging.info("completed %s", action)
        except Exception as error:
            logging.warning("denied or failed %s (%s)", action, type(error).__name__)
        finally:
            ACCESS.release()


def serve():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    os.umask(0o077)
    execution.check()
    images = component_catalog.verified(TRUST)
    core_workers.start(images)
    INSTALLER.restore(images)
    for item in ("stream66.py", "model/detect.py"):
        dest = WORK / Path(item).name
        shutil.copyfile(Path("dashboard/v61") / item, dest)
        dest.chmod(0o644)
    target = Path(ENDPOINT)
    target.unlink(missing_ok=True)
    with socketserver.ThreadingUnixStreamServer(ENDPOINT, Handler) as server:
        server.serve_forever()


if __name__ == "__main__":
    serve()
