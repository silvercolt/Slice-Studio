"""Audit every resolved runtime component, including the pinned upstream Pillow build."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path


def audit(requirements, output):
    with tempfile.TemporaryDirectory() as tmp:
        resolved = Path(tmp) / "resolution.json"
        pins = Path(tmp) / "resolved.txt"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--ignore-installed",
                "--dry-run",
                "--report",
                str(resolved),
                "-r",
                requirements,
            ],
            check=True,
        )
        packages = json.loads(resolved.read_text(encoding="utf-8"))["install"]
        if not packages:
            raise RuntimeError("No packages resolved")
        pins.write_text(
            "".join(f"{p['metadata']['name']}=={p['metadata']['version']}\n" for p in packages)
        )
        # OSV accepts exact upstream development versions unavailable in the PyPI index.
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pip_audit",
                "--vulnerability-service",
                "osv",
                "--disable-pip",
                "--no-deps",
                "--strict",
                "-r",
                str(pins),
                "-f",
                "json",
                "-o",
                output,
            ],
            check=False,
        )
        data = json.loads(Path(output).read_text(encoding="utf-8"))["dependencies"]
        if len(data) != len(packages) or any("skip_reason" in p for p in data):
            raise RuntimeError("Incomplete dependency audit")
        for p in data:
            for issue in p["vulns"]:
                print(p["name"], p["version"], issue["id"], issue["fix_versions"])
        result.check_returncode()


if __name__ == "__main__":
    for requirements, report in (
        ("requirements.txt", "reports/dashboard.json"),
        ("connector/requirements.txt", "reports/connector.json"),
        ("dashboard/v61/model/requirements.txt", "reports/vision.json"),
    ):
        if sys.argv[1:] == [requirements, report]:
            audit(requirements, report)
            break
    else:
        raise SystemExit("Choose a documented requirements and report pair.")
