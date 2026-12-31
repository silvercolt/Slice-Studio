"""Verify immutable image contents across classic and containerd image stores."""

import json
import os
import re
import subprocess
import sys


def pin(value):
    if not isinstance(value, str) or not re.fullmatch("sha256:[0-9a-f]{64}", value):
        raise ValueError("Invalid image identity")
    return "sha256:" + format(int(value[7:], 16), "064x")


def compare(source, target):
    for key in ("Architecture", "Os", "Variant", "RootFS", "Config"):
        if source.get(key) != target.get(key):
            raise ValueError("Transferred image content mismatch")
    if not source["RootFS"]["Layers"] or not source["Config"] or source["Os"] != "linux":
        raise ValueError("Incomplete image")
    return pin(target["Id"])


def inspect(ref, remote=False):
    match = re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_./:@-]{0,511}", ref)
    if not match:
        raise ValueError("Invalid image reference")
    endpoint = ["--host", "unix://" + os.environ["STUDIO_ENGINE_SOCKET"]] if remote else []
    rows = json.loads(
        subprocess.check_output(
            ["docker", *endpoint, "image", "inspect", "--", match.group()], timeout=30
        )
    )
    (image,) = rows
    return image


def resolve(ref):
    source = inspect(ref)
    name = "slice-studio-transfer:" + pin(source["Id"])[7:]
    return compare(source, inspect(name, True))


if __name__ == "__main__":
    print(resolve(sys.argv[1]))
