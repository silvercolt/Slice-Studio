"""Operator-only cold promotion between two trusted, prepared release directories."""

import argparse
import fcntl
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import time
import uuid

from component_install import idle
from tools import recovery, fleet_maintenance


def quiet(*, include_current=False):
    fleet_maintenance.verify(include_current=include_current)
    if not idle():
        raise RuntimeError("Printer busy or state uncertain")


def acceptable(report, revision, token, now):
    if report.get("schema") != 1 or report.get("ready") is not True:
        return False
    if report.get("deployment") != token or report.get("revision") != revision:
        return False
    observed = report.get("observed")
    return (
        type(observed) in (int, float)
        and 0 <= now - observed < 45
        and bool(re.fullmatch("[0-9a-f]{32}", report.get("generation", "")))
    )


def wait_ready(slot, token, clock=time.monotonic, sleep=time.sleep):
    deadline = clock() + 150
    previous = None
    while clock() < deadline:
        try:
            item = slot.report()
            if acceptable(item, slot.revision, token, clock()):
                sample = (item["generation"], item["observed"])
                if previous and previous[0] == sample[0] and previous[1] < sample[1]:
                    return
                previous = sample
            else:
                previous = None
        except (OSError, ValueError, subprocess.SubprocessError):
            previous = None
        sleep(5)
    raise TimeoutError("Fresh candidate evidence unavailable")


def record(journal, stage, old, new):
    temp = journal.with_suffix(".tmp")
    temp.write_text(
        json.dumps(dict(schema=1, stage=stage, previous=old.revision, candidate=new.revision))
    )
    temp.replace(journal)


def activate(slot):
    quiet()
    token = uuid.uuid4().hex
    slot.command("up", token)
    wait_ready(slot, token)
    quiet()


def switch(old, new, folder):
    journal = folder / "transaction.json"
    if journal.exists():
        raise ValueError("Reconcile the previous transaction first")
    if folder.is_relative_to(old.root) or folder.is_relative_to(new.root):
        raise ValueError("Separate recovery storage required")
    old.active()
    old.verify()
    new.verify()
    new.empty()
    quiet(include_current=True)
    record(journal, "stopping", old, new)
    with old.guard():
        quiet(include_current=True)
        old.command("down")
    attempted = False
    try:
        quiet()
        record(journal, "copying", old, new)
        new.seed(old, folder)
        quiet()
        record(journal, "checking", old, new)
        attempted = True
        activate(new)
    except Exception:
        record(journal, "recovery-required", old, new)
        quiet()
        if attempted:
            with new.guard(allow_absent=True):
                quiet()
                new.command("down")
        activate(old)
        record(journal, "rolled-back", old, new)
        raise
    record(journal, "promoted", old, new)


class Slot:
    def __init__(self, root):
        self.root = root.resolve(strict=True)
        self.manager = self.root.with_name(self.root.name + ".manager")
        self.private = self.root.with_name(self.root.name + ".state")
        self.evidence = self.root.with_name(self.root.name + ".evidence")
        self.revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=self.root, text=True
        ).strip()
        if not re.fullmatch("[0-9a-f]{40}(?:[0-9a-f]{24})?", self.revision):
            raise ValueError("Expected a release checkout")

    def environment(self, token=""):
        env = os.environ.copy()
        if os.getenv("STUDIO_PRINTER_ID"):
            env["COMPOSE_PROJECT_NAME"] = "slice-studio-" + os.environ["STUDIO_PRINTER_ID"]
        return dict(
            env,
            STUDIO_MANAGER=str(self.manager),
            STUDIO_PRIVATE=str(self.private),
            STUDIO_EVIDENCE=str(self.evidence),
            STUDIO_COMMIT=self.revision,
            STUDIO_REVISION=self.revision,
            STUDIO_DEPLOYMENT=token,
        )

    def command(self, action, token=""):
        subprocess.run(
            ["bash", "studio", "hub", action],
            env=self.environment(token),
            cwd=self.root,
            check=True,
            timeout=900,
        )

    def report(self):
        output = subprocess.check_output(
            [
                "docker",
                "compose",
                "-f",
                "compose.yaml",
                "--profile",
                "printer",
                "exec",
                "-T",
                "lan",
                "cat",
                "/run/slice-health/state.json",
            ],
            cwd=self.root,
            timeout=8,
            env=dict(
                self.environment(),
                STUDIO_ROOT=str(self.root),
                STUDIO_UID=str(os.getuid()),
                STUDIO_GID=str(os.getgid()),
            ),
        )
        return json.loads(output)

    def active(self):
        if os.getenv("STUDIO_PRINTER_ID"):
            record = recovery.bounded_record(self.root / "dashboard/monitor/printer.json")
            if record["id"] != os.environ["STUDIO_PRINTER_ID"]:
                raise ValueError("Wrong release directory")
        data = self.report()
        if not acceptable(data, self.revision, data.get("deployment", ""), time.monotonic()):
            raise ValueError("Unexpected current deployment")

    @contextmanager
    def guard(self, *, allow_absent=False):
        marker = self.manager / "ipc/maintenance"
        marker.touch(exist_ok=False)
        try:
            status = self.manager / "ipc/control"
            if not status.is_socket() and not allow_absent:
                raise RuntimeError("Active manager unavailable")
            if status.is_socket():
                import socket

                with socket.socket(socket.AF_UNIX) as client:
                    client.settimeout(5)
                    client.connect(str(status))
                    client.sendall(b"status\n")
                    client.shutdown(socket.SHUT_WR)
                    with client.makefile("rb") as stream:
                        if (
                            stream.readline(16) != b"OK\n"
                            or json.loads(stream.read(512)).get("busy") is not False
                        ):
                            raise RuntimeError("Manager unavailable or busy")
            yield
        finally:
            marker.unlink(missing_ok=True)

    def verify(self):
        subprocess.run(["git", "diff", "--exit-code", "--quiet", "HEAD"], cwd=self.root, check=True)
        if not (self.manager / "trusted/catalog.json").is_file():
            raise ValueError("Prepare each trusted release first")
        self.command("verify")

    def empty(self):
        for name in (*recovery.STATE, "multi88.3mf"):
            if name in {"connector/calibration", "connector/plate74", "staging"}:
                continue
            if os.path.lexists(self.root / name):
                raise ValueError("Candidate already holds private state")
        if os.path.lexists(self.private):
            raise ValueError("Private directory exists")

    def seed(self, old, folder):
        digest = recovery.snapshot(
            old.root,
            folder / "snapshot",
            manager=old.manager,
            private=old.private,
            staging=recovery.staging_path(Path("/var/opt/qidi-mcp")),
        )
        (folder / "digest").write_text(digest)
        restored = folder / "checked"
        recovery.restore(folder / "snapshot", restored, digest)
        names = [
            "jobs",
            "slots",
            "profiles",
            "bases",
            "library",
            "previews91",
            "deleted91",
            "frames",
            "dashboard/monitor",
            "dashboard/v63/events",
            "dashboard/lan/login.hash",
            "multi88.3mf",
        ]
        for name in names:
            source = restored / name
            target = self.root / name
            if source.exists():
                if target.exists() or target.is_symlink() or target.resolve() != target:
                    raise ValueError("Use a fresh destination")
                target.parent.mkdir(parents=True, exist_ok=True)
                source.rename(target)
        if self.private.exists():
            raise ValueError("Private destination in use")
        v = restored / "dashboard/v61"
        if not v.is_dir():
            raise ValueError("Private policy missing")
        self.private.mkdir(mode=0o700)
        (v / "smtp.secret").unlink(missing_ok=True)
        v.rename(self.private / "vision")
        template = self.private / "template"
        template.mkdir()
        if (self.root / "multi88.3mf").exists():
            (self.root / "multi88.3mf").rename(template / "multi88.3mf")
        (self.private / "schema").write_text("1")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("current", "candidate", "vault"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--confirm-idle-switch", required=True, action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    old, new = Slot(args.current), Slot(args.candidate)

    def version(slot):
        number = (slot.root / "VERSION").read_text().strip()
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", number):
            raise ValueError("Stable versions required")
        return tuple(map(int, number.split(".")))

    if version(old) < (1, 4, 0) or version(new) <= version(old) or old.revision == new.revision:
        raise ValueError("Select a different release")
    if not os.getenv("STUDIO_TRUSTED_ROOT"):
        raise ValueError("Use offline evidence for deterministic rollback")
    with (args.vault / "upgrade.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        folder = args.vault.resolve() / uuid.uuid4().hex
        folder.mkdir(mode=0o700)
        switch(old, new, folder)


if __name__ == "__main__":
    main()
