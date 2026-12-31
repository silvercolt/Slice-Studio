"""Check downloaded release inputs against a trusted, matching source checkout."""

import argparse
import subprocess
from pathlib import Path

from deploy import provenance as proof


def check(folder, commit):
    expected = proof.revision(commit)
    if (folder / "compose.prebuilt.yaml").read_bytes() != (
        proof.ROOT / "compose.prebuilt.yaml"
    ).read_bytes():
        raise ValueError("Preview Compose differs from the trusted checkout")
    inventory = (folder / "image-digests.txt").read_text(encoding="utf8").splitlines()
    if inventory[:2] != [f"Slice Studio {proof.VERSION}", f"Commit {expected}"]:
        raise ValueError("Expected matching release version and revision")
    if not (folder / "checks.md").read_bytes().strip():
        raise ValueError("Missing validation evidence")
    images, _ = proof.signed(folder, expected)
    records = [
        f"{repo}:{proof.VERSION} {repo}@{images[role]['manifest']}"
        for role, repo in proof.ROLES.items()
    ]
    if sorted(inventory[2:]) != sorted(records):
        raise ValueError("Inventory differs from the signed image set")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("commit")
    args = parser.parse_args()
    try:
        check(args.folder, args.commit)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        parser.error("Release evidence missing or inconsistent. Stop and verify the release.")
    print("Inputs match. Verify image contents and recovery separately before activation.")


if __name__ == "__main__":
    main()
