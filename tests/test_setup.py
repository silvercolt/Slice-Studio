"""Setup checks use only fixed, private origins. Never contact equipment in tests."""

import pytest

import app
import v6monitor


@pytest.fixture
def probe(monkeypatch):
    monkeypatch.setenv("STUDIO_SETUP_PRINTER", "http://machine:7125")
    monkeypatch.setenv("STUDIO_SETUP_CAMERA", "http://lens:10088")
    client = app.app.test_client()
    client.environ_base.update(HTTP_X_SESSION=app.KEY, HTTP_ORIGIN=app.ORIGIN)
    token = client.get("/api/csrf", base_url=app.ORIGIN).json["token"]

    def check(**kwargs):
        return client.post(
            "/api/setup/check",
            base_url=app.ORIGIN,
            headers={"X-CSRFToken": token},
            json={"action": "printer", "expected": "Plus4", **kwargs},
        )

    return check


def test_match_before_camera(probe, monkeypatch):
    calls = []

    def fetch(url, limit):
        calls.append((url, limit))
        if url.endswith("/printer/info"):
            return b'{"result":{"hostname":"plus4","state":"ready"}}'
        return b"\xff\xd8\xff\xd9"

    monkeypatch.setattr(v6monitor, "fetch", fetch)
    assert probe(url="http://other").status_code == 400
    assert probe(expected="").status_code == 400
    assert not calls
    assert probe(expected="other", action="camera").status_code == 409
    assert calls == [("http://machine:7125/printer/info", 65536)]
    assert probe().json == {"verified": True}
    assert probe(action="camera").json == {"frame": "/9j/2Q=="}
    assert calls[-1] == ("http://lens:10088/webcam/?action=snapshot", 4194304)


@pytest.mark.parametrize(
    "origin",
    [
        "",
        "file:///tmp",
        "http://u@host",
        "http://host/a",
        "http://host?x",
        "http://host:0",
        "https://host#x",
        "http://host name",
    ],
)
def test_untrusted_origin(probe, monkeypatch, origin):
    monkeypatch.setenv("STUDIO_SETUP_PRINTER", origin)
    monkeypatch.setattr(v6monitor, "fetch", lambda *_: pytest.fail("Invalid host contacted"))
    assert probe().status_code == 409


def test_unavailable(probe, monkeypatch):
    def timeout(*_):
        raise TimeoutError("internal endpoint")

    monkeypatch.setattr(v6monitor, "fetch", timeout)
    response = probe()
    assert response.status_code == 503 and "internal" not in response.text
    monkeypatch.setattr(v6monitor, "fetch", lambda *_: b"{}")
    assert probe().status_code == 409
    monkeypatch.setattr(v6monitor, "fetch", lambda *_: b'{"result":{"state":"ready"}}')
    assert probe().status_code == 409

    monkeypatch.setattr(v6monitor, "fetch", lambda *_: b'{"result":null}')
    assert probe().status_code == 409
