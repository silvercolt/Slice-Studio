"""Run from the checkout root before starting Slice Studio on Linux."""

import argparse
import getpass
import os
import runpy
import shutil
from pathlib import Path

from werkzeug.security import generate_password_hash


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--password", action="store_true", help="Create or rotate the LAN login")
    parser.add_argument("--push", action="store_true", help="Initialize local Web Push keys")
    args = parser.parse_args()
    os.umask(0o077)
    if not Path("dashboard/app.py").is_file():
        parser.error("Run in the repository root.")
    for name in ("jobs", "slots", "profiles", "bases", "library", "smoke", "dashboard/monitor"):
        Path(name).mkdir(exist_ok=True)
    for source in Path("examples/slots").glob("*.json"):
        dest = Path("slots") / source.name
        if not dest.exists():
            shutil.copyfile(source, dest)
    if not Path("dashboard/static/twist.stl").exists():
        runpy.run_path("dashboard/sample.py")
    if not Path("dashboard/static/experience85.json").exists():
        Path("dashboard/static/experience85.json").write_text("{}")
    if args.password:
        pw = getpass.getpass("Choose a unique password (16+ characters): ")
        if len(pw) < 16 or getpass.getpass("Repeat password: ") != pw:
            parser.error("Short or mismatched password.")
        path = Path("dashboard/lan/login.hash")
        tmp = path.with_suffix(".tmp")
        with tmp.open("x") as out:
            out.write(generate_password_hash(pw))
        tmp.replace(path)
    if args.push:
        from dashboard.v61 import push

        push.init()
    manual = Path("dashboard/v61/manual-only")
    if not Path("dashboard/v61/.initialized").exists():
        manual.touch()
        Path("dashboard/v61/.initialized").touch()
    print("Initialized local storage. Check the four example slots before slicing.")


if __name__ == "__main__":
    main()
