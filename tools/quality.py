"""Check imported coverage and the overall Sonar result for an exact main revision."""

import sys
from pathlib import Path

import requests
from defusedxml import ElementTree

PROJECT = "silvercolt_Slice-Studio"
RATINGS = ("security_rating", "reliability_rating", "sqale_rating")
COUNTS = ("vulnerabilities", "bugs", "code_smells")
METRICS = (*RATINGS, *COUNTS, "coverage", "security_hotspots_reviewed", "duplicated_lines_density")


def check_reports(directory):
    xml = ElementTree.parse(directory / "coverage.xml").getroot()
    classes = {entry.attrib["filename"]: entry for entry in xml.iter("class")}
    for path in (
        "dashboard/app.py",
        "dashboard/jobs91.py",
        "connector/server.py",
        "dashboard/v61/vision.py",
        "dashboard/multi88.py",
        "dashboard/v62/bridge.py",
    ):
        if path not in classes or not any(
            int(line.get("hits", "0")) for line in classes[path].iter("line")
        ):
            raise ValueError(f"Missing Python execution evidence for {path}")
    lines = int(xml.attrib["lines-valid"])
    branches = int(xml.attrib["branches-valid"])
    covered = int(xml.attrib["lines-covered"]) + int(xml.attrib["branches-covered"])
    if not branches or not lines or covered <= 0.80 * (lines + branches):
        raise ValueError("Python line and branch coverage must exceed 80%")
    print(f"Python including branches: {covered / (lines + branches):.2%}")
    records = (directory / "lcov.info").read_text(encoding="utf8").split("end_of_record")
    files = {}
    for record in records:
        fields = dict(
            line.split(":", 1)
            for line in record.splitlines()
            if line.startswith(("SF:", "LH:", "LF:", "BRH:", "BRF:"))
        )
        if not fields:
            continue
        path = fields["SF"]
        if path in files or not int(fields["LH"]):
            raise ValueError(f"Duplicate or untested script: {path}")
        files[path] = (
            int(fields["LH"]) + int(fields["BRH"]),
            int(fields["LF"]) + int(fields["BRF"]),
        )
    required = {
        "dashboard/static/" + name + ".js"
        for name in ("app", "jobs91", "viewer", "center79", "toolmodel66", "pathreview66")
    }
    required.add("dashboard/v61/sw.js")
    if not required.issubset(files):
        raise ValueError(f"Missing JavaScript reports for {required.difference(files)}")
    hits = sum(pair[0] for pair in files.values())
    total = sum(pair[1] for pair in files.values())
    if hits <= 0.80 * total:
        raise ValueError("JavaScript line and branch coverage must exceed 80%")
    print(f"JavaScript including branches: {hits / total:.2%}")


def api(resource, **params):
    r = requests.get(
        f"https://sonarcloud.io/api/{resource}", params={"branch": "main", **params}, timeout=30
    )
    r.raise_for_status()
    return r.json()


def check_candidate(number, revision):
    data = api("project_pull_requests/list", branch=None, project=PROJECT)
    row = next((item for item in data["pullRequests"] if item["key"] == number), None)
    if not row or row["commit"]["sha"] != revision:
        raise ValueError("Missing or stale Sonar analysis for this pull request")
    status = row["status"]
    if status.get("qualityGateStatus") != "OK" or any(
        status.get(metric) != 0 for metric in ("bugs", "vulnerabilities", "codeSmells")
    ):
        raise ValueError("Resolve all Sonar findings on this revision before merging")
    print("Sonar reported zero findings on the pull request revision")


def latest():
    rows = api("project_analyses/search", project=PROJECT, ps=1)["analyses"]
    return rows[0]["revision"] if rows else None


def check_main(revision):
    if latest() != revision:
        raise ValueError("No current Sonar analysis for this commit")
    data = api("measures/component", component=PROJECT, metricKeys=",".join(METRICS))
    measures = {m["metric"]: float(m["value"]) for m in data["component"]["measures"]}
    print(revision, measures)
    failed = [k for k in RATINGS if measures.get(k) != 1]
    failed.extend(k for k in COUNTS if measures.get(k) != 0)
    if not measures.get("coverage", 0) > 80:
        failed.append("coverage")
    if measures.get("security_hotspots_reviewed") != 100:
        failed.append("security_hotspots_reviewed")
    if not measures.get("duplicated_lines_density", 100) <= 3:
        failed.append("duplicated_lines_density")
    if failed or latest() != revision:
        raise ValueError(f"Stale or unsatisfactory whole-project analysis: {failed}")


if __name__ == "__main__":
    check_reports(Path("reports"))
    if len(sys.argv) == 3:
        check_candidate(sys.argv[1], sys.argv[2])
    elif len(sys.argv) > 1:
        check_main(sys.argv[1])
