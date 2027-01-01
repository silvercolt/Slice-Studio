"""Require complete CodeQL output without findings, including unchanged code."""

import json
from pathlib import Path
import sys


def verify(folder):
    reports = list(folder.glob("*.sarif"))
    if not reports:
        raise ValueError("No SARIF reports were produced")
    findings = 0
    for report in reports:
        runs = json.loads(report.read_bytes())["runs"]
        if not runs:
            raise ValueError("CodeQL did not report a run")
        for run in runs:
            if run["tool"]["driver"]["name"] != "CodeQL" or not isinstance(run["results"], list):
                raise ValueError("Incomplete CodeQL output")
            if any(not item["executionSuccessful"] for item in run.get("invocations", [])):
                raise ValueError("Incomplete CodeQL analysis")
            findings += len(run["results"])
    if findings:
        raise ValueError(f"Resolve all {findings} CodeQL findings before merging")
    print("CodeQL reported zero findings")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
