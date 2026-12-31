"""Cold, portable private state snapshots. Run on a trusted host with writers stopped."""

import argparse
import hashlib
import json
import os
import re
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


def bounded_record(path, limit=2048):
    if path.resolve() != path:
        raise ValueError("Linked fleet metadata")
    flags = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
    with os.fdopen(os.open(path, flags), "rb") as stream:
        meta = os.fstat(stream.fileno())
        if not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1 or meta.st_size > limit:
            raise ValueError("Invalid fleet metadata")
        data = json.loads(stream.read(limit + 1))
    if not isinstance(data, dict) or type(data.get("schema")) is not int or data["schema"] != 1:
        raise ValueError("Invalid fleet schema")
    return data


def fleet_paths():
    inventory = os.getenv("STUDIO_FLEET_FILE")
    statuses = os.getenv("STUDIO_FLEET_STATUS_ROOT")
    if not inventory and not statuses:
        return None
    if (
        not inventory
        or not statuses
        or not Path(inventory).is_absolute()
        or not Path(statuses).is_absolute()
    ):
        raise ValueError("Set both absolute fleet paths")
    return Path(inventory), Path(statuses)


def registration(statuses, device, revision):
    if not re.fullmatch("[a-f0-9]{32}", device):
        raise ValueError("Invalid printer identity")
    data = bounded_record(statuses / device / "registration.json")
    if (
        data.get("id") != device
        or type(data.get("revision")) is not int
        or data["revision"] != revision
        or revision < 1
    ):
        raise ValueError("Wrong printer registration")
    if (
        type(data.get("version")) is not int
        or data["version"] < 1
        or type(data.get("enabled")) is not bool
    ):
        raise ValueError("Invalid registration version")
    label = data.get("label")
    if not isinstance(label, str) or not label.isprintable() or not 1 <= len(label.strip()) <= 32:
        raise ValueError("Invalid printer label")
    return data


def save_registration(data, items):
    paths = fleet_paths()
    if not paths:
        return
    device = os.environ["STUDIO_PRINTER_ID"]
    if bounded_record(data / "dashboard/monitor/printer.json").get("id") != device:
        raise ValueError("Wrong recovery source")
    revision = int(os.environ["STUDIO_BINDING_REVISION"])
    saved = registration(paths[1], device, revision)
    disabled = dict(
        schema=1,
        id=device,
        revision=revision,
        version=saved["version"] + 1,
        label=saved["label"],
        enabled=False,
    )
    key = f"fleet/{device}/registration.json"
    path = data / key
    path.parent.mkdir(parents=True, mode=0o700)
    path.write_text(json.dumps(disabled))
    path.chmod(0o600)
    items[key] = checksum(path)


def staging_path(root):
    device = os.getenv("STUDIO_PRINTER_ID")
    if not device:
        return Path(os.getenv("STUDIO_STAGING", root / "staging"))
    if not re.fullmatch("[a-f0-9]{32}", device):
        raise ValueError("Invalid printer identity")
    execution = Path(os.getenv("STUDIO_EXECUTION", "/var/opt/slice-execution/" + device))
    staging = Path(os.getenv("STUDIO_STAGING", execution / "staging"))
    if execution.name != device or staging != execution / "staging" or not staging.is_dir():
        raise ValueError("Missing printer-specific staging")
    return staging


def snapshot(root, target, *, connector=None, staging=None, manager=None, private=None):
    connector = connector or root / "connector"
    if os.getenv("STUDIO_PRINTER_ID") and staging and staging != staging_path(root):
        raise ValueError("Wrong printer staging")
    staging = staging or staging_path(root)
    default = root.with_name(root.name + ".state")
    if private is None and default.exists():
        private = default
    if private and not (private / "vision").is_dir():
        raise ValueError("Missing migrated vision state")
    paths = fleet_paths()
    check_destination(
        target, [root, connector, staging, manager or root, private or root, *(paths or ())]
    )
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        bundle = Path(temp) / "snapshot"
        data = bundle / "data"
        data.mkdir(mode=0o700, parents=True)
        bundle.chmod(0o700)
        items = copy_state(root, data, connector, staging, manager, private)
        save_registration(data, items)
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
