"""Only a private copy of validated input files is exposed to a slicer container."""

import os
import execution
import re
import shutil
import stat
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

LIMIT = 134217728


@contextmanager
def directory(name, parent=None):
    fd = os.open(name, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


def copy_file(source, dest, name):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=source)
    with os.fdopen(fd, "rb") as incoming:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > LIMIT or info.st_nlink != 1:
            raise ValueError("Invalid job file")
        out = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=dest)
        with os.fdopen(out, "wb") as stream:
            shutil.copyfileobj(incoming, stream)


def populate(source, scratch, multi):
    with directory(scratch) as dest:
        if multi:
            copy_file(source, dest, "source.3mf")
            return
        copy_file(source, dest, "input.stl")
        (scratch / "presets").mkdir()
        with directory("presets", source) as settings, directory("presets", dest) as target:
            for kind in ("machine", "process", "filament"):
                copy_file(settings, target, kind + ".json")


def collect(source, scratch, multi):
    with directory(scratch) as output:
        copy_file(output, source, "result.json")
        if multi:
            copy_file(output, source, "project.3mf")
            copy_file(output, source, "plate_1.gcode")
        else:
            (result,) = scratch.glob("*.gcode")
            copy_file(output, source, result.name)


def run_job(action, identifier, root, work, image):
    multi = action == "assembly"
    if action not in ("slice", "assembly"):
        raise ValueError("Unsupported job")
    pattern = r"tmp[a-z0-9_]{8}" if multi else r"[a-f0-9]{32}"
    if not re.fullmatch(pattern, identifier):
        raise ValueError("Invalid job key")
    with directory(root) as jobs, directory(identifier, jobs) as job:
        with directory("assembly" if multi else ".", job) as source:
            with tempfile.TemporaryDirectory(dir=work) as name:
                scratch = Path(name)
                populate(source, scratch, multi)
                if os.getenv("STUDIO_ENGINE_ID"):
                    execution.share(scratch)
                cmd = slicer(scratch, image, multi)
                result = subprocess.run(
                    cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True, timeout=890
                )
                collect(source, scratch, multi)
                return result.stdout


SINGLE_TMP = "/tmp:rw,nosuid,nodev,size=512m"  # nosec B108
MULTI_TMP = "/tmp:rw,nosuid,nodev,size=768m"  # nosec B108


def slicer(job, image, multi):
    args = [
        "docker",
        "run",
        "--rm",
        "--network=none",
        "--pull=never",
        "--read-only",
        "--tmpfs",
        MULTI_TMP if multi else SINGLE_TMP,
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--memory=5g" if multi else "--memory=4g",
        "--cpus=4" if multi else "--cpus=3",
        "--pids-limit=256",
        "--ulimit",
        "fsize=134217728:134217728",
        "--user",
        "0:0" if os.getenv("STUDIO_ENGINE_ID") else f"{os.getuid()}:{os.getgid()}",
        "-v",
        f"{job}:/job",
        "-w",
        "/job",
        "--entrypoint",
        "/usr/bin/timeout",
    ]
    if not multi:
        args += ["-v", f"{job}/presets:/profiles:ro"]
    args += [image, "865" if multi else "840", "xvfb-run", "-a", "/opt/qidi/AppRun"]
    if not multi:
        args += [
            "--load-settings",
            "/profiles/machine.json;/profiles/process.json",
            "--load-filaments",
            "/profiles/filament.json",
        ]
    args += ["--arrange", "0" if multi else "1", "--slice", "0", "--outputdir", "/job"]
    if multi:
        return args + ["--export-3mf", "project.3mf", "/job/source.3mf"]
    return args + ["/job/input.stl"]
