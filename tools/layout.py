"""Stage a clean, non-executable vision state tree before the first packaged LAN startup."""

import os
import shutil
import sys
import tempfile
from pathlib import Path

from tools.recovery import VISION, files, checksum

DATA = (
    "jobs",
    "profiles",
    "slots",
    "bases",
    "library",
    "deleted91",
    "previews91",
    "dashboard/monitor",
    "dashboard/v63/events",
)


def regular(path):
    if path.is_symlink() or path.resolve() != path:
        raise ValueError("Linked state path")
    return path


def provision(root, private):
    if private.is_relative_to(root) or private.resolve() != private:
        raise ValueError("Select a separate private state directory")
    for name in DATA:
        path = regular(root / name)
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not path.is_dir():
            raise ValueError("Missing private directory")
    if private.exists():
        for name in ("vision", "template"):
            if not regular(private / name).is_dir():
                raise ValueError("Incomplete migration")
        if (private / "schema").read_text() != "1":
            raise ValueError("Unknown layout")
        return
    with tempfile.TemporaryDirectory(dir=private.parent) as scratch:
        dest = Path(scratch) / "layout"
        vision = dest / "vision"
        vision.mkdir(parents=True, mode=0o700)
        dest.chmod(0o700)
        origin = regular(root / "dashboard/v61")
        for name in (*VISION, *(p.name for p in origin.glob("pause-*"))):
            if name != "smtp.secret":
                migrate(origin / name, vision / name)
        (dest / "template").mkdir()
        migrate(root / "multi88.3mf", dest / "template/multi88.3mf")
        (dest / "schema").write_text("1")
        dest.rename(private)


def migrate(path, target):
    if not regular(path).exists():
        return
    for source in files(path):
        out = target / source.relative_to(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, out)
        out.chmod(0o600)
        if checksum(out) != checksum(source):
            raise ValueError("State changed during migration")


if __name__ == "__main__":
    os.umask(0o077)
    provision(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).absolute())
