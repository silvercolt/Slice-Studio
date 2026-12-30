"""Validate versioned design references and topological backlog order."""

import re
import subprocess
import sys
from pathlib import Path


def validate(plan, requirements, decisions):
    seen = set()
    previous = (0, 0, 0)
    for line in plan.splitlines():
        if not line.startswith("|") or line.startswith(("| ID ", "| ---")):
            continue
        key, version, parent, asr, adr, work, acceptance = map(
            str.strip, line.strip("|").split("|")
        )
        if not re.fullmatch(r"[A-Z][0-9]{2}", key) or key in seen:
            raise ValueError(f"Invalid or duplicate work ID {key}")
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
            raise ValueError(f"Invalid version for {key}")
        release = tuple(map(int, version.split(".")))
        if release < previous or (parent != "-" and parent not in seen):
            raise ValueError(f"Out of order prerequisite or release for {key}")
        if f"| {asr} |" not in requirements or f"## {adr} ·" not in decisions:
            raise ValueError(f"Missing design reference for {key}")
        if not work or not acceptance:
            raise ValueError(f"Missing scope or acceptance for {key}")
        previous = release
        seen.add(key)
    if not seen:
        raise ValueError("No backlog entries")


def read(name):
    path = f"docs/architecture/{name}.md"
    if "--staged" in sys.argv:
        return subprocess.check_output(["git", "show", ":" + path]).decode()
    return Path(path).read_text(encoding="utf8")


if __name__ == "__main__":
    validate(read("backlog"), read("ASR"), read("ADR"))
