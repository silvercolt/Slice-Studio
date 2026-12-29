"""Validate the release version and the exact main-branch workflow results."""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = (ROOT / "VERSION").read_text().strip()
NUMBER = r"(?:0|[1-9][0-9]*)"
SEMVER = rf"{NUMBER}\.{NUMBER}\.{NUMBER}"
CHECKS = {
    f".github/workflows/{name}.yml"
    for name in (
        "tests",
        "security",
        "quality",
        "containers",
        "dependencies",
        "sonar",
        "owasp",
        "codeql",
    )
}
# Each match starts with a product-specific prefix, leaving vendor versions alone.
FILES = {
    "package.json": r'"version":"',
    "compose.prebuilt.yaml": r"silvercolt/slice-studio:",
    "sonar-project.properties": r"sonar\.projectVersion=",
    "dashboard/static/index.html": r"(?: / &nbsp; v|\?v=)",
    "dashboard/static/app.js": r"(?:Studio  /  v|\?v=)",
    "README.md": r"(?:silvercolt/slice-studio(?:-connector|-vision)?:|releases/download/v|/tree/v|--branch v)",
}


def verify_versions(root, version, update=None):
    if not re.fullmatch(SEMVER, version):
        raise ValueError("Expected a stable MAJOR.MINOR.PATCH version")
    if update is not None:
        if not re.fullmatch(SEMVER, update) or numbers(update) <= numbers(version):
            raise ValueError("Choose a higher stable version")
    edits = {}
    for name, prefix in FILES.items():
        path = root / name
        text = path.read_text(encoding="utf8")
        pattern = re.compile(f"({prefix})({SEMVER})(?![0-9A-Za-z.+-])")
        found = {match[1] for match in pattern.findall(text)}
        if found != {version}:
            raise ValueError(f"Version mismatch in {name}: {found}")
        if update:
            edits[path] = pattern.sub(lambda m: m[1] + update, text)
    if update:
        edits[root / "VERSION"] = update + "\n"
        for path, text in edits.items():
            path.write_bytes(text.encode("utf8"))


def numbers(value):
    return tuple(map(int, value.split(".")))


def check_runs(runs, sha):
    latest = {}
    for run in runs:
        if (run["head_sha"], run["head_branch"], run["event"]) != (sha, "main", "push"):
            continue
        name = run["path"]
        if name in CHECKS and run["id"] > latest.get(name, {}).get("id", 0):
            latest[name] = run
    blocked = sorted(name for name in CHECKS if latest.get(name, {}).get("conclusion") != "success")
    if blocked:
        raise ValueError("Missing, pending or unsuccessful checks: " + ", ".join(blocked))
    return sorted(run["html_url"] for run in latest.values())


def main(args):
    if args[:1] == ["bump"] and len(args) == 2:
        verify_versions(ROOT, VERSION, args[1])
        return
    verify_versions(ROOT, VERSION)
    if not args:
        print(VERSION)
    elif len(args) == 3 and args[:2] == ["gate", VERSION]:
        for url in check_runs(json.load(sys.stdin)["workflow_runs"], args[2]):
            print("- " + url)
    else:
        raise ValueError("Expected the version in VERSION and the selected main commit")


if __name__ == "__main__":
    main(sys.argv[1:])
