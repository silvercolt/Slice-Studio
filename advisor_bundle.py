"""Optional private CPU engine. Only operator-supplied, signed files are eligible."""

import hashlib
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

SOURCE = Path("/var/opt/slice-studio/engine")


def fingerprint(folder):
    names = sorted(path.name for path in folder.iterdir())
    if not {"llama-cli", "qwen.gguf"}.issubset(names):
        raise ValueError("Missing local engine or model")
    result = hashlib.sha256()
    for name in names:
        if not re.fullmatch(r"(?:llama-cli|qwen\.gguf|lib[\w.+-]+\.so[.\d]*)", name):
            raise ValueError("Unexpected file in local bundle")
        path = folder / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("Expected regular engine files")
        with path.open("rb") as stream:
            result.update(name.encode() + b"\0" + hashlib.file_digest(stream, "sha256").digest())
    return result.hexdigest()


def activate(work, image, approved):
    if not re.fullmatch("[a-f0-9]{64}", approved):
        raise ValueError("No approved engine")
    target = work / "advisor"
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=work) as scratch:
            bundle = Path(scratch) / "bundle"
            if fingerprint(SOURCE) != approved:
                raise ValueError("Local files changed")
            shutil.copytree(SOURCE, bundle, symlinks=True)
            if fingerprint(bundle) != approved:
                raise ValueError("Invalid copy")
            bundle.chmod(0o755)
            for path in bundle.iterdir():
                path.chmod(0o755 if path.name == "llama-cli" else 0o644)
            bundle.rename(target)
    if fingerprint(target) != approved:
        raise ValueError("Restore the approved engine")
    subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network=none",
            "--read-only",
            "--pull=never",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--user=65534:65534",
            "--memory=1100m",
            "--cpus=1.5",
            "--pids-limit=32",
            "-v",
            f"{target}:/engine:ro",
            "-e",
            "LD_LIBRARY_PATH=/engine",
            "--entrypoint=/engine/llama-cli",
            image,
            "-m",
            "/engine/qwen.gguf",
            "-c",
            "512",
            "-n",
            "1",
            "-t",
            "2",
            "-p",
            "test",
            "-cnv",
            "-st",
        ],
        stdin=subprocess.DEVNULL,
        check=True,
        timeout=120,
        capture_output=True,
    )
