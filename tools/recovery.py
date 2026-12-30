"""Cold, portable private state snapshots. Run on a trusted host with writers stopped."""

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import stat
import tempfile
from contextlib import closing
from pathlib import Path

STATE = (
    "jobs",
    "profiles",
    "slots",
    "bases",
    "library",
    "deleted91",
    "previews91",
    "frames",
    "dashboard/monitor",
    "dashboard/v63/events",
    "dashboard/static/experience85.json",
    "dashboard/lan/login.hash",
    "connector/calibration",
    "connector/plate74",
    "staging",
)
VISION = (
    "manual-only",
    ".initialized",
    "runs91",
    "devices",
    "outbox",
    "vision.json",
    "checks69.jsonl",
    "checks69.previous",
    "incident.jpg",
    "smtp.secret",
    "vapid.pem",
    "public.txt",
    "smtp-tested",
    "push-tested.json",
    "last-delivery.json",
)
FORMAT = 1


def files(path):
    mode = path.lstat().st_mode
    if stat.S_ISDIR(mode):
        for child in sorted(path.iterdir()):
            yield from files(child)
    elif stat.S_ISREG(mode):
        yield path
    else:
        raise ValueError("Unsupported state entry")


def selections(root, connector, staging, manager, private):
    for name in STATE:
        path = root / name
        if name.startswith("connector/"):
            path = connector / Path(name).name
        if name == "staging":
            path = staging
        yield name, path
    yield "multi88.3mf", (private / "template" if private else root) / "multi88.3mf"
    vision = private / "vision" if private else root / "dashboard/v61"
    for name in VISION:
        yield (
            "dashboard/v61/" + name,
            (root / "dashboard/v61" if name == "smtp.secret" else vision) / name,
        )
    for flag in vision.glob("pause-*"):
        yield "dashboard/v61/" + flag.name, flag
    if manager:
        for name in (
            "trusted",
            "ipc/vision.ready",
            "ipc/advisor.ready",
            "work/advisor",
            "work/failure.onnx",
        ):
            yield "manager/" + name, manager / name


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(data):
    return {p.relative_to(data).as_posix(): checksum(p) for p in files(data)}


def copy_state(root, dest, connector, staging, manager, private):
    result = {}
    for name, path in selections(root, connector, staging, manager, private):
        if not os.path.lexists(path):
            continue
        if path.resolve() != path:
            raise ValueError("Linked state")
        for item in files(path):
            key = (Path(name) / item.relative_to(path)).as_posix()
            target = dest / key
            target.parent.mkdir(parents=True, exist_ok=True)
            result[key] = checksum(item)
            shutil.copyfile(item, target)
            target.chmod(0o700 if item.name == "llama-cli" else 0o600)
    if not result:
        raise ValueError("No private state")
    return result


def verify_store(root):
    database = root / "dashboard/monitor/preferences.sqlite3"
    if database.exists():
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as conn:
            if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Invalid preferences store")


def check_destination(target, sources):
    if os.path.lexists(target) or any(target.is_relative_to(p) for p in sources):
        raise ValueError("Choose an unused destination outside the source")


def snapshot(root, target, *, connector=None, staging=None, manager=None, private=None):
    connector = connector or root / "connector"
    staging = staging or root / "staging"
    default = root.with_name(root.name + ".state")
    if private is None and default.exists():
        private = default
    if private and not (private / "vision").is_dir():
        raise ValueError("Missing migrated vision state")
    check_destination(target, [root, connector, staging, manager or root, private or root])
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        bundle = Path(temp) / "snapshot"
        data = bundle / "data"
        data.mkdir(mode=0o700, parents=True)
        bundle.chmod(0o700)
        items = copy_state(root, data, connector, staging, manager, private)
        if inventory(data) != items:
            raise ValueError("Copy changed")
        manifest = bundle / "manifest.json"
        manifest.write_text(json.dumps(dict(schema=FORMAT, files=items), sort_keys=True))
        digest = checksum(manifest)
        bundle.rename(target)
        return digest


def restore(bundle, target, digest):
    check_destination(target, [bundle])
    manifest = bundle / "manifest.json"
    if manifest.is_symlink() or checksum(manifest) != digest:
        raise ValueError("Manifest mismatch")
    doc = json.loads(manifest.read_text())
    data = bundle / "data"
    if doc["schema"] != FORMAT or not doc["files"] or inventory(data) != doc["files"]:
        raise ValueError("Invalid snapshot")
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        restored = Path(temp) / "state"
        shutil.copytree(data, restored, symlinks=True)
        if inventory(restored) != doc["files"]:
            raise ValueError("Restore changed")
        verify_store(restored)
        restored.rename(target)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["backup", "restore"])
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--digest")
    for flag in ("connector", "staging", "manager", "private"):
        parser.add_argument("--" + flag, type=Path)
    parser.add_argument("--stopped", action="store_true", required=True)
    args = parser.parse_args()
    dest = args.destination.absolute()
    if dest.resolve() != dest:
        parser.error("Choose a real destination")
    if args.action == "backup":
        locations = {
            k: v.resolve()
            for k, v in vars(args).items()
            if k in {"connector", "staging", "manager", "private"} and v
        }
        print(snapshot(args.source.resolve(), dest, **locations))
    else:
        restore(args.source.resolve(), dest, args.digest)
        print("Verified private restore into a new directory")


if __name__ == "__main__":
    main()
