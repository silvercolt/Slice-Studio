import io
import json
import shutil
import sys

import pytest

from deploy import release


def test_documented_compose_matches_release():
    guide = (release.ROOT / "docs/INSTALL.md").read_text(encoding="utf8")
    example = guide.split("```yaml\n", 1)[1].split("```", 1)[0]
    assert example == (release.ROOT / "compose.prebuilt.yaml").read_text(encoding="utf8")


def test_version_files(tmp_path, monkeypatch, capsys):
    for file in release.FILES:
        target = tmp_path / file
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(release.ROOT / file, target)
    monkeypatch.setattr(release, "ROOT", tmp_path)
    version = release.VERSION
    release.main([])
    assert capsys.readouterr().out.strip() == version
    for invalid in ("01.0.0", "1.2.3-beta", "1.0", "1.0.0+local", version, "0.0.0"):
        with pytest.raises(ValueError):
            release.main(["bump", invalid])
    with pytest.raises(ValueError):
        release.verify_versions(tmp_path, "latest")
    major, minor, patch = release.numbers(version)
    new = f"{major}.{minor}.{patch + 1}"
    release.main(["bump", new])
    assert (tmp_path / "VERSION").read_text().strip() == new
    release.verify_versions(tmp_path, new)
    with pytest.raises(ValueError, match="mismatch"):
        release.verify_versions(tmp_path, version)


def runs():
    return [
        dict(
            head_sha="abc",
            head_branch="main",
            event="push",
            path=name,
            id=i,
            html_url=f"https://example.org/{i}",
            conclusion="success",
        )
        for i, name in enumerate(sorted(release.CHECKS), 1)
    ]


@pytest.mark.parametrize(
    "change",
    [
        {"head_sha": "old"},
        {"head_branch": "other"},
        {"event": "pull_request"},
        {"conclusion": None},
        {"conclusion": "skipped"},
        {"conclusion": "failure"},
        {"path": "other"},
    ],
)
def test_checks_fail_closed(change):
    data = runs()
    data[0].update(change)
    with pytest.raises(ValueError, match="Missing"):
        release.check_runs(data, "abc")


def test_gate(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    for file in [*release.FILES, "VERSION"]:
        target = tmp_path / "source" / file
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(release.ROOT / file, target)
    data = runs()
    assert len(data) == 8
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"workflow_runs": data})))
    release.main(["source", release.VERSION, "abc", "main"])
    assert capsys.readouterr().out.splitlines() == ["- " + r["html_url"] for r in data]
    (tmp_path / "source/VERSION").write_text("invalid")
    with pytest.raises(ValueError):
        release.main(["source", release.VERSION, "abc", "main"])
    with pytest.raises(ValueError):
        release.main(["gate", "wrong", "abc"])
    with pytest.raises(ValueError):
        release.check_runs([dict(data[0], id=100, conclusion="failure"), *data], "abc")


def test_dev_requires_same_repo_pr():
    data = [
        dict(
            r,
            event="pull_request",
            head_branch="feature",
            head_repository={"full_name": "silvercolt/Slice-Studio"},
        )
        for r in runs()
    ]
    assert len(release.check_runs(data, "abc", "feature")) == 8
    data[0]["head_repository"] = {"full_name": "fork/Slice-Studio"}
    with pytest.raises(ValueError):
        release.check_runs(data, "abc", "feature")


def test_only_main_can_publish_official_tags(capsys):
    sha = "a" * 64
    assert release.image_tag(release.VERSION, "main", sha, sha) == release.VERSION
    for branch in ("MAIN", "feature/main", "main2", "dev", "release"):
        release.main(["tag", "1.0.0", branch, sha, sha])
        assert capsys.readouterr().out.strip() == "dev-1.0.0-aaaaaaaaaaaa"
    for version, branch, revision in [
        ("latest", "main", sha),
        (release.VERSION, "main", "b" * 40),
        ("1.2.3", "", sha),
        ("1.0.0", "feature", "short"),
    ]:
        with pytest.raises(ValueError):
            release.image_tag(version, branch, revision, sha)
