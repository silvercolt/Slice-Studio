"""Choose a local vendor installation only when the operator explicitly opts in."""

import broker_client
import os
from pathlib import Path

APP = Path(__file__).resolve().parent / "build/squashfs-root/AppRun"


def command(container, job, profiles=None):
    mode = os.environ.get("STUDIO_SLICER", "docker")
    if mode == "docker":
        return broker_client.command("slice" if profiles else "assembly", container, job)
    if mode != "native":
        raise ValueError("STUDIO_SLICER must be docker or native")
    if os.geteuid() == 0:
        raise PermissionError("Run native slicing as a non-root operator")
    for program in (APP, Path("/usr/bin/xvfb-run"), Path("/usr/bin/timeout")):
        if not program.is_file() or not os.access(program, os.X_OK):
            raise FileNotFoundError(f"Native slicer dependency unavailable: {program}")

    # Only translate fixed CLI arguments constructed by Slice Studio.
    # The command remains an argv list, with no shell interpolation.
    args = container[container.index("/opt/qidi/AppRun") + 1 :]
    paths = {
        "/job": str(job),
        "/job/input.stl": str(job / "input.stl"),
        "/job/source.3mf": str(job / "source.3mf"),
    }
    if profiles is not None:
        if ";" in str(profiles):
            raise ValueError("QIDI settings paths cannot contain semicolons")
        paths["/profiles/machine.json;/profiles/process.json"] = (
            f"{profiles}/machine.json;{profiles}/process.json"
        )
        paths["/profiles/filament.json"] = str(profiles / "filament.json")
    return [
        "/usr/bin/timeout",
        "840" if profiles is not None else "865",
        "/usr/bin/xvfb-run",
        "-a",
        str(APP),
        *(paths.get(arg, arg) for arg in args),
    ]
