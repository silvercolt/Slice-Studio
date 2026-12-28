#!/usr/bin/env bash
# Refresh Linux amd64 dependencies with the same Python version as the dashboard.
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(mktemp)
trap 'rm -f -- "$out"' EXIT
docker run --rm -i --user "$(id -u):$(id -g)" -e HOME=/tmp \
  -v "$PWD/requirements.txt:/requirements.txt:ro" python:3.12-slim python - <<'PY' > "$out"
import json, pathlib, subprocess, sys, tempfile
with tempfile.TemporaryDirectory() as d:
    report = pathlib.Path(d) / "report.json"
    subprocess.run([sys.executable, "-m", "pip", "install", "--dry-run",
                    "--disable-pip-version-check", "--ignore-installed",
                    "--report", str(report), "--only-binary", ":all:",
                    "-r", "/requirements.txt"], check=True, stdout=sys.stderr)
    rows = json.loads(report.read_text())["install"]
    if not rows:
        raise ValueError("Empty dependency resolution")
    for row in sorted(rows, key=lambda r: r["metadata"]["name"].lower()):
        m, info = row["metadata"], row["download_info"]
        if not info["url"].startswith("https://files.pythonhosted.org/") or not info["url"].endswith(".whl"):
            raise ValueError("Expected a PyPI wheel")
        digest = info["archive_info"]["hashes"]["sha256"]
        print(f"{m['name']}=={m['version']} --hash=sha256:{digest}")
PY
install -m 0644 "$out" deploy/requirements.lock
