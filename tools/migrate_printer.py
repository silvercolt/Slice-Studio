"""Dry-run or adopt a verified, offline recovery bundle into a fresh printer root."""

import argparse
import json
import os
import tempfile
from pathlib import Path

from dashboard import identity
from tools import recovery


def adopt(root, device):
    if not identity.valid(device):
        raise ValueError("Invalid printer ID")
    path = identity.location(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    identity.create(path, device)
    if identity.read(path) != device:
        raise ValueError("Backup belongs to another printer")
    counts = dict(adopted=0, quarantined=0, retired=0)
    for job in sorted((root / "jobs").glob("*")):
        if not job.is_dir():
            continue
        marker = job / "printer.json"
        if not identity.valid(job.name) or (marker.exists() and not identity.owns(job, device)):
            quarantine = root / "quarantine"
            quarantine.mkdir(exist_ok=True)
            job.rename(quarantine / job.name)
            counts["quarantined"] += 1
            continue
        identity.create(marker, device)
        counts["adopted"] += 1
        pending = job / "workspace-stage.json"
        if pending.exists():
            pending.rename(job / "stage-before-migration.json")
            counts["retired"] += 1
    if (root / "staging").exists():
        (root / "staging").rename(root / "retired-staging")
    return counts


def migrate(bundle, digest, device, target=None):
    parent = bundle.parent
    if target:
        if target.resolve() != target or os.path.lexists(target):
            raise ValueError("A fresh absolute destination is required")
        recovery.check_destination(target, [bundle])
        parent = target.parent
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        root = Path(tmp) / "data"
        recovery.restore(bundle, root, digest)
        counts = adopt(root, device)
        recovery.verify_store(root)
        if target:
            root.rename(target)
        return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("digest")
    parser.add_argument("device")
    parser.add_argument("--adopt", action="store_true")
    parser.add_argument("--verified-owner", action="store_true")
    args = parser.parse_args()
    if args.adopt and not args.verified_owner:
        parser.error("Confirm the printer, camera and ownership first")
    os.umask(0o077)
    target = Path.cwd() / "adopted-printer" if args.adopt else None
    print(json.dumps(migrate(args.bundle.resolve(strict=True), args.digest, args.device, target)))


if __name__ == "__main__":
    main()
