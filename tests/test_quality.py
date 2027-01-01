"""Fail closed on stale scans, incomplete reports and goal regressions."""

from unittest.mock import Mock

import pytest

from tools import quality


@pytest.fixture
def passing(tmp_path):
    classes = "".join(
        f'<class filename="{name}.py"><lines><line number="1" hits="1"/></lines></class>'
        for name in (
            "dashboard/app",
            "dashboard/jobs91",
            "connector/server",
            "dashboard/v61/vision",
            "dashboard/multi88",
            "dashboard/v62/bridge",
        )
    )
    (tmp_path / "coverage.xml").write_text(
        '<coverage lines-valid="90" branches-valid="10" lines-covered="78" branches-covered="9">'
        + classes
        + "</coverage>"
    )
    scripts = [
        f"dashboard/static/{name}.js"
        for name in ("app", "jobs91", "viewer", "center79", "toolmodel66", "pathreview66")
    ] + ["dashboard/v61/sw.js"]
    (tmp_path / "lcov.info").write_text(
        "".join(f"SF:{name}\nLF:9\nLH:8\nBRF:1\nBRH:1\nend_of_record\n" for name in scripts)
    )
    return tmp_path


def test_complete_reports(passing):
    quality.check_reports(passing)


@pytest.mark.parametrize(
    ("file", "before", "after"),
    [
        ("coverage.xml", "dashboard/app.py", "unrelated.py"),
        ("coverage.xml", 'lines-covered="78"', 'lines-covered="71"'),
        ("lcov.info", "LH:8", "LH:7"),
        ("lcov.info", "jobs91", "missing"),
        ("lcov.info", "viewer.js", "app.js"),
    ],
)
def test_incomplete_reports(passing, file, before, after):
    report = passing / file
    report.write_text(report.read_text().replace(before, after))
    with pytest.raises(ValueError):
        quality.check_reports(passing)


@pytest.fixture
def metrics(monkeypatch):
    values = (
        dict.fromkeys(quality.COUNTS, 0)
        | dict.fromkeys(quality.RATINGS, 1)
        | dict(coverage=84, security_hotspots_reviewed=100, duplicated_lines_density=0)
    )

    def request(url, params, timeout):
        assert params["branch"] == "main" and timeout > 0
        response = Mock()
        if url.endswith("analyses/search"):
            response.json.return_value = {"analyses": [{"revision": "tested"}]}
        else:
            assert set(params["metricKeys"].split(",")) == set(quality.METRICS)
            response.json.return_value = {
                "component": {
                    "measures": [{"metric": k, "value": str(v)} for k, v in values.items()]
                }
            }
        return response

    monkeypatch.setattr(quality.requests, "get", request)
    return values


def test_confirm_current_revision(metrics):
    quality.check_main("tested")
    with pytest.raises(ValueError):
        quality.check_main("stale")
    del metrics["security_rating"]
    with pytest.raises(ValueError):
        quality.check_main("tested")


@pytest.mark.parametrize(
    ("metric", "value"),
    [
        ("security_rating", 2),
        ("bugs", 1),
        ("code_smells", 1),
        ("coverage", 80),
        ("security_hotspots_reviewed", 99),
        ("duplicated_lines_density", 3.1),
    ],
)
def test_regression(metrics, metric, value):
    metrics[metric] = value
    with pytest.raises(ValueError, match=metric):
        quality.check_main("tested")


def test_candidate_requires_matching_clean_revision(monkeypatch):
    status = dict(bugs=0, vulnerabilities=0, codeSmells=0, qualityGateStatus="OK")
    row = dict(key="9", commit=dict(sha="tested"), status=status)
    monkeypatch.setattr(quality, "api", lambda *a, **kw: dict(pullRequests=[row]))
    quality.check_candidate("9", "tested")
    with pytest.raises(ValueError):
        quality.check_candidate("9", "older")
    with pytest.raises(ValueError):
        quality.check_candidate("10", "tested")
    for metric in status:
        row["status"] = dict(status, **{metric: 1})
        with pytest.raises(ValueError):
            quality.check_candidate("9", "tested")
