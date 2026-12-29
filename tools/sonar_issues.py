"""File critical main-branch findings once, without publishing scanner evidence."""

import os
import re

import requests

from tools.quality import PROJECT, api, latest

REPO = "silvercolt/Slice-Studio"
ISSUES = f"https://api.github.com/repos/{REPO}/issues"
LABELS = {"BUG": "bug", "VULNERABILITY": "security", "CODE_SMELL": "code smell"}
PRIORITIES = {"BLOCKER", "CRITICAL"}
KEY = re.compile(r"[A-Za-z0-9_-]{1,100}")


def findings():
    page = 1
    while True:
        data = api(
            "issues/search",
            componentKeys=PROJECT,
            resolved="false",
            severities="BLOCKER,CRITICAL",
            types="BUG,VULNERABILITY,CODE_SMELL",
            ps=100,
            p=page,
        )
        yield from data["issues"]
        if page * 100 >= data["paging"]["total"]:
            return
        page += 1


def existing(session):
    page = 1
    while True:
        response = session.get(
            ISSUES, params={"state": "all", "per_page": 100, "page": page}, timeout=30
        )
        response.raise_for_status()
        for row in response.json():
            if "pull_request" in row or row["user"]["login"] != "github-actions[bot]":
                continue
            match = re.search(r"<!-- sonar:([A-Za-z0-9_-]{1,100}) -->", row.get("body") or "")
            if match:
                yield match[1]
        if "next" not in response.links:
            return
        page += 1


def ticket(item, revision):
    key = item["key"]
    severity = item["severity"]
    label = LABELS[item["type"]]
    if not KEY.fullmatch(key) or severity not in PRIORITIES:
        raise ValueError("Unexpected Sonar metadata")
    link = f"https://sonarcloud.io/project/issues?id={PROJECT}&issues={key}&open={key}"
    commit = f"https://github.com/{REPO}/commit/{revision}"
    title = f"[Sonar] {severity.title()} {label} finding · {key}"
    if label != "security":
        title = f"[Sonar] {severity.title()} {label} · {item['rule']} · {key}"
    return {
        "title": title,
        "labels": ["sonarqube", label, severity.lower()],
        "body": (
            f"<!-- sonar:{key} -->\n"
            f"SonarQube reported a {severity.lower()} {label} finding on [main]({commit}). "
            f"[Inspect the finding in SonarQube]({link}).\n\n"
            "- [ ] Confirm impact and assign an owner.\n"
            "- [ ] Add a regression test and fix the affected behavior.\n"
            "- [ ] Verify the finding is resolved in a new main analysis before closing.\n\n"
            "Keep sensitive evidence and reproduction details out of public comments."
        ),
    }


def sync(session, revision):
    if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", revision) or latest() != revision:
        raise ValueError("No matching main analysis. No issues created.")
    pending = {item["key"]: ticket(item, revision) for item in findings()}
    if not pending:
        print("No critical or blocker findings.")
        return
    seen = set(existing(session))
    if latest() != revision:
        raise ValueError("Analysis changed during triage")
    for key in sorted(pending.keys() - seen):
        response = session.post(ISSUES, json=pending[key], timeout=30)
        response.raise_for_status()
        print("Created issue", response.json()["number"])


if __name__ == "__main__":
    if os.environ["GITHUB_REPOSITORY"] != REPO or os.environ["GITHUB_REF"] != "refs/heads/main":
        raise SystemExit("Triage runs on the source repository's main branch only")
    with requests.Session() as github:
        github.headers.update(Authorization="Bearer " + os.environ["GH_TOKEN"])
        sync(github, os.environ["GITHUB_SHA"])
