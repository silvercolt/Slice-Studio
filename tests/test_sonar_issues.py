"""Critical findings become minimal, deduplicated issues only after a matching scan."""

from unittest.mock import Mock

import pytest
from tools import sonar_issues as bot

REV = "a" * 64


def finding(key, kind="BUG", severity="CRITICAL"):
    return dict(
        key=key,
        type=kind,
        severity=severity,
        rule="python:S100",
        message="scanner-private-fixture-782",
    )


def page(data, more=False):
    response = Mock()
    response.json.return_value = data
    response.links = {"next": {}} if more else {}
    return response


def previous(key, user="github-actions[bot]", **extra):
    return dict(user={"login": user}, body=f"<!-- sonar:{key} -->", **extra)


def test_triage_pages_retry_and_redaction(monkeypatch):
    monkeypatch.setattr(bot, "latest", lambda: REV)
    groups = [
        [finding("seen"), finding("other"), finding("secret", "VULNERABILITY", "BLOCKER")],
        [finding("other"), finding("tidy", "CODE_SMELL")],
    ]

    def scan(resource, **params):
        assert resource == "issues/search" and params["resolved"] == "false"
        assert params["severities"] == "BLOCKER,CRITICAL"
        return {"issues": groups[params["p"] - 1], "paging": {"total": 101}}

    monkeypatch.setattr(bot, "api", scan)
    client = Mock()
    client.get.side_effect = [
        page([previous("other", user="external"), previous("secret", pull_request={})], True),
        page([previous("seen", state="closed")]),
        page([previous(k) for k in ("seen", "other", "secret", "tidy")]),
    ]
    client.post.return_value = page({"number": 123})
    bot.sync(client, REV)
    assert client.get.call_args.kwargs["params"]["state"] == "all"
    created = [call.kwargs["json"] for call in client.post.call_args_list]
    assert [issue["labels"][1] for issue in created] == ["bug", "security", "code smell"]
    assert created[1]["labels"] == ["sonarqube", "security", "blocker"]
    assert "scanner-private-fixture-782" not in str(created)
    assert "python:S100" not in str(created[1])
    assert all(REV in issue["body"] for issue in created)
    bot.sync(client, REV)
    assert client.post.call_count == 3


def test_stale_or_empty_analysis(monkeypatch):
    client = Mock()
    monkeypatch.setattr(bot, "latest", Mock(side_effect=["old", REV, REV, "new"]))
    monkeypatch.setattr(bot, "findings", Mock(side_effect=[[], [finding("new")]]))
    with pytest.raises(ValueError):
        bot.sync(client, REV)
    bot.sync(client, REV)
    client.get.assert_not_called()
    client.get.return_value = page([])
    with pytest.raises(ValueError):
        bot.sync(client, REV)
    client.post.assert_not_called()


@pytest.mark.parametrize("issue", [finding("a", "BUG", "MINOR"), finding("malformed key")])
def test_invalid_scanner_metadata(issue):
    with pytest.raises(ValueError):
        bot.ticket(issue, REV)


def test_write_failure_visible(monkeypatch):
    monkeypatch.setattr(bot, "latest", lambda: REV)
    monkeypatch.setattr(bot, "findings", lambda: [finding("new")])
    client = Mock()
    client.get.return_value = page([])
    client.post.return_value.raise_for_status.side_effect = RuntimeError("issues disabled")
    with pytest.raises(RuntimeError, match="disabled"):
        bot.sync(client, REV)
    client.post.assert_called_once()
