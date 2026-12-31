"""Validate a dedicated Docker endpoint before granting execution."""

import json
import os
import re
import subprocess
from pathlib import Path

ENDPOINT = "unix:///run/studio-engine.sock"


def validate(data, expected):
    if not expected or data.get("ID") != expected:
        raise ValueError("Wrong engine identity")
    if "name=rootless" not in data.get("SecurityOptions", []):
        raise ValueError("Rootless engine required")
    if str(data.get("CgroupVersion")) != "2" or data.get("CgroupDriver") != "systemd":
        raise ValueError("Resource delegation required")
    for limit in ("MemoryLimit", "PidsLimit", "CpuCfsQuota"):
        if data.get(limit) is not True:
            raise ValueError("Missing resource limit")


def check():
    if os.environ.get("DOCKER_HOST") != ENDPOINT or os.environ.get("DOCKER_CONTEXT"):
        raise ValueError("Unapproved execution endpoint")
    if Path("/var/run/docker.sock").exists():
        raise ValueError("Host Docker mount refused")
    result = subprocess.run(
        ["docker", "info", "--format", "{{json .}}"], capture_output=True, timeout=5, check=True
    )
    validate(json.loads(result.stdout), os.environ["STUDIO_ENGINE_ID"])


def share(path):
    gid = os.environ.get("STUDIO_ENGINE_GID", "")
    if not re.fullmatch("[1-9][0-9]{0,8}", gid):
        raise ValueError("Invalid execution group")
    for item in (path, *path.rglob("*")):
        if item.is_symlink():
            raise ValueError("Unexpected link")
        os.chown(item, -1, int(gid))
        item.chmod(0o770 if item == path else 0o750 if item.is_dir() else 0o640)
