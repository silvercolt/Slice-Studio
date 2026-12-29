"""Evidence accumulation, guarded decisions and operator feedback, with no network."""

import base64
from collections import deque
from contextlib import nullcontext
import hashlib
from io import BytesIO
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from flask import Flask

import learning70 as learn
import tracking67
import v6monitor as v
from v61 import feedback, graph86 as graph, notify, vision as vis

BOX = [0.3, 0.5, 0.6, 0.8]
NAME = "cup.gcode"
JOB = "a" * 64
NOW = 10000


@pytest.fixture
def scene(tmp_path, monkeypatch):
    for module, attr, value in [
        (vis, "DIR", tmp_path),
        (vis, "FILE", tmp_path / "vision.json"),
        (learn, "DB", tmp_path / "history.sqlite"),
        (feedback, "frames", deque(maxlen=24)),
        (graph, "INDEX", tmp_path / "index.json"),
        (graph, "_cache", (None, None)),
        (notify, "D", tmp_path),
        (notify, "OUT", tmp_path / "alerts"),
        (notify, "SUB", tmp_path / "subs"),
        (vis, "_cache83", {}),
        (vis, "worker", Mock()),
        (vis, "pause", Mock(return_value=False)),
        (vis.control69, "exclusive", nullcontext),
        (vis, "advise83", Mock()),
        (vis.config, "HOST", "studio.invalid"),
        (vis.config, "ORIGIN", "https://studio.invalid"),
    ]:
        monkeypatch.setattr(module, attr, value)
    notify.OUT.mkdir()
    notify.SUB.mkdir()
    learn.init()
    job = dict(status="in_progress", job_id="10", start_time=100, filename=NAME)
    info = dict(klippy_connected=True, klippy_state="ready", failed_components=[])
    q = dict(
        print_stats=dict(
            state="printing", filename=NAME, print_duration=80, info=dict(current_layer=2)
        ),
        virtual_sdcard=dict(is_active=True, file_position=300),
        webhooks=dict(state="ready"),
        pause_resume=dict(is_paused=False),
    )
    clock = SimpleNamespace(now=NOW, monotonic=lambda: 100, sleep=lambda n: None, time_ns=lambda: 0)
    clock.time = lambda: clock.now
    monkeypatch.setattr(vis, "time", clock)
    monkeypatch.setattr(feedback, "time", clock)
    monkeypatch.setattr(v, "get", lambda path: info if path == "/server/info" else {"jobs": [job]})
    monkeypatch.setattr(v, "current", lambda: {"status": q})
    state = dict(online=True, mode="printing", checked=NOW, name=NAME, layer=2)
    monkeypatch.setattr(v, "snapshot", lambda: state)
    monkeypatch.setattr(
        v, "fetch", lambda *_: b"\xff\xd8" + bytes(1200) + str(clock.now).encode() + b"\xff\xd9"
    )
    monkeypatch.setattr(v, "phase", lambda *_: "printing")
    vis.worker.predict.return_value = dict(box=BOX, score=0.84)

    def scan():
        vis.scan()
        clock.now += 4
        return notify.read(vis.FILE)

    return SimpleNamespace(q=q, history=job, info=info, state=state, clock=clock, scan=scan)


def test_stream_to_incident_and_archive(scene, tmp_path):
    (tmp_path / "manual-only").touch()
    jid = vis.identify(scene.q)
    first = scene.scan()
    assert first["streak"] == 1 and "incident" not in first
    second = scene.scan()
    assert (
        second["job"] == jid and second["streak"] == 2 and "manual inspection" in second["status"]
    )
    assert second["incident"]["box"] == BOX
    assert (tmp_path / "incident.jpg").read_bytes().endswith(b"10004\xff\xd9")
    assert len((tmp_path / "checks69.jsonl").read_text().splitlines()) == 2
    assert len(list(notify.OUT.glob("*.json"))) == 1
    third = scene.scan()
    assert third["streak"] == 2
    assert len(list(notify.OUT.glob("*.json"))) == 1
    vis.pause.assert_not_called()
    scene.state["online"] = False
    stopped = scene.scan()
    assert stopped["incident"] == third["incident"] and stopped["streak"] == 0
    vis.worker.close.assert_called_once()


@pytest.mark.parametrize("bad", ["job", "position", "firmware", "stale", "manual", "idle"])
def test_block_pause_if_evidence_changes(scene, tmp_path, bad):
    job = vis.identify(scene.q)
    if bad == "job":
        scene.history.update(job_id="new")
    if bad == "position":
        scene.q["virtual_sdcard"]["file_position"] = 20
    if bad == "firmware":
        scene.info.update(failed_components=["printer"])
    if bad == "manual":
        (tmp_path / "manual-only").touch()
    if bad == "idle":
        scene.q["print_stats"]["state"] = "idle"
    s = dict(streak=2, at=NOW)
    vis.decide(s, job, 300, NAME, 70 if bad == "stale" else 90)
    assert "blocked" in s["status"] or "manual inspection" in s["status"]
    assert not (tmp_path / ("pause-" + job)).exists()
    vis.pause.assert_not_called()


@pytest.mark.parametrize("outcome", ["confirmed", "timeout", "uncertain", "rejected"])
def test_at_most_one_pause_even_when_unconfirmed(scene, tmp_path, outcome):
    job = vis.identify(scene.q)

    def simulate():
        if outcome == "timeout":
            raise TimeoutError
        if outcome == "confirmed":
            scene.q["pause_resume"]["is_paused"] = True
            scene.q["print_stats"]["state"] = "paused"
        return outcome != "rejected"

    vis.pause.side_effect = simulate
    s = dict(at=NOW, streak=1, kind="shift")
    vis.decide(s, job, 300, NAME, 90)
    vis.pause.assert_not_called()
    s["streak"] = 2
    vis.decide(s, job, 300, NAME, 90)
    assert ("Automatic pause confirmed" == s["action"]["text"]) == (outcome == "confirmed")
    assert (tmp_path / ("pause-" + job)).read_text() == str(NOW)
    vis.decide(s, job, 300, NAME, 90)
    assert "Already handled" in s["status"]
    vis.pause.assert_called_once()


def test_pause_http_contract(monkeypatch):
    opener = Mock()
    opener.open.return_value = BytesIO(b'{"result":"ok"}')
    monkeypatch.setattr(vis.urllib.request, "build_opener", lambda *_: opener)
    assert vis.pause()
    req = opener.open.call_args.args[0]
    assert req.method == "POST" and req.full_url.endswith("/printer/print/pause")


def test_no_decision_on_startup_or_failed_scans(scene, monkeypatch):
    scene.q["print_stats"]["state"] = "paused"
    assert "Waiting" in scene.scan()["status"]
    scene.q["print_stats"]["state"] = "printing"
    monkeypatch.setattr(v, "phase", lambda *_: "startup")
    assert scene.scan()["status"] == "Waiting for first layer"
    vis.worker.predict.assert_not_called()
    monkeypatch.setattr(v, "phase", lambda *_: "unknown")
    vis.worker.warm.return_value = False
    assert scene.scan()["misses"] == 1
    vis.worker.warm.return_value = True
    monkeypatch.setattr(v, "fetch", lambda *_: b"broken")
    assert scene.scan()["misses"] == 2
    assert scene.scan()["misses"] == 3
    assert len(list(notify.OUT.glob("*.json"))) == 1
    vis.pause.assert_not_called()


def test_no_history_and_adaptive_failure(scene, monkeypatch):
    scene.history["status"] = "completed"
    assert vis.identify(scene.q) is None
    monkeypatch.setattr(learn, "profile", Mock(side_effect=OSError))
    first = scene.scan()
    assert first["adaptive"]["offline"] and "unverified" in first["status"]
    assert "manual inspection" in scene.scan()["status"]
    vis.pause.assert_not_called()


def test_sustained_unusual_is_advisory_only(scene, monkeypatch):
    vis.worker.predict.return_value = dict(box=[], score=0.2)
    monkeypatch.setattr(learn, "profile", lambda *_: dict(unusual=True, minimum=3))
    assert "Unusual" in scene.scan()["status"]
    assert scene.scan()["streak"] == 0
    assert len(list(notify.OUT.glob("*.json"))) == 1
    vis.pause.assert_not_called()


def test_adjacent_surface_changes_require_stable_anchors():
    def surface(raw):
        return dict(surface=base64.b64encode(raw).decode())

    smooth = surface(bytes([170]) * 600)
    assert vis.motion({}, surface(b"short"), JOB, NOW, 1) == {}
    assert vis.motion({}, smooth, JOB, NOW, 6) == {}
    prev = {}
    for t in range(0, 12, 4):
        prev = dict(vis.motion(prev, smooth, JOB, t, 2), job=JOB, at=t)
    assert len(prev["anchors"]) == 2400
    changed = surface(bytes([85]) + bytes([170]) * 19 + bytes([85]) + bytes([170]) * 579)
    result = vis.motion(prev, changed, JOB, 12, 2)
    assert result["changes"] == 8 and len(result["area"]) == 4
    assert not vis.motion(prev, changed, JOB, 34, 2)["changes"]


def test_repeat_requires_overlapping_fresh_independent_evidence():
    r = dict(box=BOX, score=0.55)
    prev = vis.assess({}, r, JOB, "a", 1)
    with pytest.raises(ValueError, match="Repeated"):
        vis.assess(prev, r, JOB, "a", 5)
    assert vis.assess(prev, r, JOB, "b", 5)["streak"] == 2
    assert vis.assess(prev, r, JOB, "b", 25)["streak"] == 1
    assert vis.assess(prev, dict(r, box=[0, 0, 0.1, 0.1]), JOB, "b", 5)["streak"] == 1
    assert vis.assess(prev, dict(r, box=[0, 0, 2, 1]), JOB, "b", 5)["streak"] == 0


@pytest.mark.parametrize(
    "cue,kind",
    [
        (dict(track=dict(state="shift", matches=4, dx=5, dy=1, box=BOX)), "shift"),
        (dict(crop=dict(score=0.8, box=BOX)), "detail"),
    ],
)
def test_independent_views_require_consistency(cue, kind):
    first = dict(streak=0, job=JOB, at=1)
    vis.enrich71(first, {}, cue, JOB, 1, 3)
    assert first["kind"] == kind and first["streak"] == 1
    second = dict(streak=0)
    vis.enrich71(second, first, cue, JOB, 5, 3)
    assert second["streak"] == 2
    third = dict(streak=2, kind="strand")
    vis.enrich71(third, first, cue, JOB, 5, 3)
    assert third["kind"] == "strand"
    stale = dict(streak=0)
    vis.enrich71(stale, first, cue, JOB, 50, 6)
    assert stale["streak"] == (0 if kind == "shift" else 1)


def test_texture_consensus_and_limited_visibility():
    def combine(prev, dense, area, t, **kw):
        s = dict(streak=0, job=JOB, at=t, layer=7, track=kw)
        vis.combine83(s, prev, dict(texture=dict(box=BOX, dense=dense, area=area)), JOB, t, 7)
        return s

    prev = combine({}, 0, 0, 1)
    assert prev["status"] == "Limited visibility"
    prev = combine(prev, 9, 14, 4, state="shift", dx=5, matches=4)
    assert prev["status"] == "Possible strand buildup"
    prev = combine(prev, 9, 14, 7, state="shift", dx=6, matches=4)
    assert prev["status"] == "Possible displacement"
    prev = combine(prev, 23, 33, 10)
    assert prev["streak"] == 1 and prev["texture"]["growing"]
    assert combine(prev, 25, 36, 13)["streak"] == 2


@pytest.mark.parametrize(
    "features,shift,limited,score,answer,expected",
    [
        ({}, False, False, 0, "", "Insufficient"),
        (dict(growing=True), False, False, 0.8, "spaghetti", "tangled"),
        (dict(detectorCue=True), False, False, 0, "strands", "tangled"),
        (dict(dense=9), True, False, 0, "part slipped", "shifted"),
        ({}, False, True, 0, "bad lighting", "obscured"),
        (dict(liftReview=True), False, True, 0, "lift", "edge"),
        ({}, False, True, 0, "start now", "Inconclusive"),
    ],
)
def test_model_response_must_agree_with_evidence(
    monkeypatch, features, shift, limited, score, answer, expected
):
    monkeypatch.setattr(vis, "query83", lambda _: answer)
    assert expected in vis.reason83(features, shift, limited, score)


def test_advice_cache_and_failed_review(monkeypatch):
    class Inline:
        def __init__(self, target, daemon):
            self.start = target

    monkeypatch.setattr(vis, "threading", SimpleNamespace(Thread=Inline))
    monkeypatch.setattr(vis, "_cache83", {})
    monkeypatch.setattr(vis, "time", SimpleNamespace(time=lambda: NOW))
    monkeypatch.setattr(notify, "queue", Mock())
    monkeypatch.setattr(vis, "query83", Mock(side_effect=["filament", RuntimeError]))
    s = dict(
        kind="strand",
        streak=1,
        status="Checking",
        texture=dict(dense=9),
        graph={},
        adaptive=dict(reviewed=dict(good=1)),
    )
    vis.advise83(s, {}, JOB, NOW)
    assert "Reviewing" in s["advice"]
    vis.advise83(s, {}, JOB, NOW + 5)
    assert "tangled" in s["advice"] and s["graph"]["advisory"] == "Used graph context"
    vis.query83.assert_called_once()
    s.update(kind="lift", status="Possible lift pattern", limited=True)
    vis.advise83(s, dict(job=JOB, poorViews=4), JOB, NOW + 6)
    assert notify.queue.call_args.args[0].startswith("obscured:")
    vis.advise83(s, {}, JOB, NOW + 7)
    assert s["advice"].startswith("Model unavailable")


def test_query_uses_isolated_engine(monkeypatch):
    proc = Mock()
    proc.stdout.readline.return_value = b'"limited"\n'
    monkeypatch.setattr(vis, "_reviewer83", None)
    monkeypatch.setattr(vis, "Path", Mock())
    spawn = Mock(return_value=proc)
    monkeypatch.setattr(vis, "subprocess", SimpleNamespace(Popen=spawn, PIPE=-1, DEVNULL=-3))
    monkeypatch.setattr("select.select", lambda *_: ([proc.stdout], [], []))
    assert vis.query83("observations") == "limited"
    assert "--network=none" in spawn.call_args.args[0]
    assert json.loads(proc.stdin.write.call_args.args[0]) == "observations"


def test_history_votes_are_per_prior_run(scene):
    prev = {}
    for i in range(8):
        s = dict(job=JOB, at=NOW + i * 4, layer=2, score=0.10, streak=0)
        learn.remember(s, prev, NAME, b"sample")
        prev = s
    with learn.db() as c:
        assert c.execute("select count(*) from samples").fetchone()[0] == 1
        c.execute("update samples set label='strand'")
    assert not learn.profile(NAME, JOB, 2, 0.1, 0)["reviewed"]["strand"]
    current = learn.profile(NAME, "other", 2, 0.12, 0)
    assert current["threshold"] == 0.49 and current["reviewed"]["strand"] == 1
    assert learn.profile(NAME, "other", 2, 0.4, 0)["unusual"]
    assert learn.profile(NAME, "other", 8, 0.1, 0)["runs"] == 0
    assert learn.profile(NAME, None, 2, 0, 0) == {}


@pytest.fixture
def client(scene):
    site = Flask(__name__)
    vis.routes(site)
    return site.test_client()


def test_feedback_private_bounded_single_use(scene, client, monkeypatch):
    monkeypatch.setattr(vis.control69, "identity", lambda _: JOB)
    opt = dict(
        base_url=vis.config.ORIGIN, headers={"Origin": vis.config.ORIGIN, "X-Session": "test"}
    )
    path = "/api/detection-feedback"
    s = dict(job=JOB, layer=1, at=NOW, score=0.2, streak=0, status="Possible")
    feedback.record(s, NAME, b"frame")
    assert client.get(path).status_code == 403
    assert client.get(path + "?job=bad", **opt).status_code == 400
    assert client.get(path + "?job=" + "f" * 64, **opt).status_code == 409
    frame = client.get(path + "?job=" + JOB, **opt).json["frames"][0]
    assert frame["warning"] and "pic" not in frame
    key = frame["key"]
    photo = client.get(path + f"?job={JOB}&key={key}", **opt)
    assert base64.b64decode(photo.json["image"]) == b"frame"
    payload = dict(job=JOB, key=key, kind="false")
    assert client.post(path, json=payload, **opt).json["saved"]
    assert client.post(path, json=payload, **opt).status_code == 409
    assert client.post(path, json=dict(payload, kind="other"), **opt).status_code == 400
    rows = client.get("/api/learning").json
    assert rows["labels"] == 1 and rows["rows"][0]["label"] == "good"
    url = "/api/learning/" + str(rows["rows"][0]["id"])
    assert client.get(url + "/photo").data == b"frame"
    assert client.get("/api/learning/900/photo").status_code == 404
    assert client.post(url, json={"label": "strand"}).status_code == 403
    assert client.post(url, json={"label": "unknown"}, **opt).status_code == 400
    assert client.post(url, json={"label": "lift"}, **opt).json["saved"]
    assert learn.profile(NAME, "other", 1, 0.2, 0)["minimum"] == 3
    assert client.get("/api/vision").json["stale"]
    assert client.get("/api/incident").status_code == 404
    (vis.DIR / "incident.jpg").write_bytes(b"image")
    assert client.get("/api/incident").data == b"image"


def test_stale_frame_only_for_paused_job(scene):
    s = dict(job=JOB, layer=2, at=NOW - 700, score=0.1, streak=0, status="Monitoring")
    learn.remember(s, {}, NAME, b"frame")
    feedback.record(s, NAME, b"frame")
    assert feedback.candidates(JOB, False) == []
    item = feedback.candidates(JOB, True)[0]
    from werkzeug.exceptions import Conflict

    with pytest.raises(Conflict):
        feedback.save(item, "false")
    feedback.save(item, "lift")
    with pytest.raises(Conflict):
        feedback.save(item, "strand")
    assert feedback.candidates(JOB, True) == []


def test_graph_scope_and_consecutive_growth(scene, monkeypatch):
    key = hashlib.sha256(NAME.encode()).hexdigest()
    files = {
        key: dict(mesh="cup", material="pla", layer=0.16),
        "other": dict(mesh="case", material="pla"),
    }
    records = [
        dict(
            job=f"print{i}",
            id=i,
            label=label,
            phase="base",
            end=NOW - 5,
            layer=2,
            file="other" if i == 3 else key,
            alert=True,
            tiles=2,
            signature="01" * 160,
        )
        for i, label in enumerate(["strand", "good", "lift", "strand", "lift"])
    ]
    x = dict(schema=1, at=NOW, files=files, records=records)
    notify.write(graph.INDEX, x)
    with pytest.raises(ValueError, match="Stale"):
        graph.read86(NOW + 3601)
    labels = {i: r["label"] for i, r in enumerate(records[:-1])}
    prev = {}
    for t, area in [(NOW, 20), (NOW + 4, 26)]:
        s = dict(
            kind="strand",
            at=t,
            layer=2,
            streak=0,
            changes=3,
            texture=dict(area=area, dense=11, enhanced=0.5, strong=True, growing=True, box=BOX),
            job=JOB,
            frames=[t],
        )
        graph.evaluate86(s, prev, dict(signature="01" * 160), JOB, t, 2, NAME, labels, vis.overlap)
        h = s["graph"]
        assert h["runs"] == 4 and h["clear"] == h["strand"] == h["lift"] == h["similar"] == 1
        assert "Prioritize" in graph.context86(h)
        assert s["streak"] == (0 if not prev else 2)
        prev = s
    monkeypatch.setattr(tracking67, "info", lambda _: None)
    assert "Awaiting" in graph.match86(x, "unknown", JOB, 2, NOW, s, {}, labels)["state"]


def test_clear_view_rechecks_only_once():
    h = dict(state="Current", phase="base", head=True, clear=1, lift=0, strand=0, similar=0)
    prev = dict(job=JOB, layer=2, at=NOW, changes=4, graph=h.copy(), kind="lift", streak=1)
    s = dict(
        prev,
        streak=2,
        score=0.01,
        crop=dict(score=0.05),
        texture=dict(dense=1),
        track=dict(state="watching"),
    )
    graph.apply86(s, prev, {}, JOB, NOW + 4, 2, h, vis.overlap)
    assert s["streak"] == 1 and h["recheck"]
    prev["graph"] = h
    s["streak"] = 2
    graph.apply86(s, prev, {}, JOB, NOW + 8, 2, h.copy(), vis.overlap)
    assert s["streak"] == 2


def test_new_slice_identification(monkeypatch, tmp_path):
    graph.fresh86.cache_clear()
    monkeypatch.setattr(graph, "Path", lambda _: tmp_path)
    p = tmp_path / ("a" * 32)
    (p / "presets").mkdir(parents=True)
    notify.write(p / "report.json", dict(job=p.name, sha256=JOB, spool={}, input_sha256="mesh"))
    notify.write(p / "presets/process.json", dict(layer_height=0.2))
    assert graph.fresh86("invalid", JOB) is None
    assert graph.fresh86(p.name, "other") is None
    assert graph.fresh86(p.name, JOB)["layer"] == 0.2
    graph.fresh86.cache_clear()


def test_lift_alert_survives_optional_services_failing(scene, monkeypatch):
    smooth = base64.b64encode(bytes([170]) * 600).decode()
    shifted = base64.b64encode(
        bytes([85]) + bytes([170]) * 19 + bytes([85]) + bytes([170]) * 579
    ).decode()
    result = dict(box=[], score=0, surface=smooth)
    vis.worker.predict.return_value = result
    for _ in range(3):
        assert scene.scan()["streak"] == 0
    result["surface"] = shifted
    first = scene.scan()
    assert first["kind"] == "lift" and first["streak"] == 1
    vis.advise83.side_effect = RuntimeError
    monkeypatch.setattr(learn, "remember", Mock(side_effect=OSError))
    monkeypatch.setattr(feedback, "record", Mock(side_effect=OSError))
    second = scene.scan()
    assert second["incident"]["kind"] == "lift" and second["streak"] == 2
    assert second["adaptive"]["offline"]
    vis.pause.assert_called_once()


def test_stale_result_cannot_be_used_to_pause(scene):
    scene.scan()
    scene.clock.monotonic = Mock(side_effect=[100, 123])
    state = scene.scan()
    assert state["streak"] == 0 and state["misses"] == 1
    vis.pause.assert_not_called()


def test_run_archive_bound_and_latest_photo(tmp_path):
    import os
    from v61.archive91 import retain

    folder = tmp_path / "runs91"
    for i in range(61):
        key = f"{i:064x}"
        retain(tmp_path, dict(job=key, at=i), b"sample")
        os.utime(folder / (key + ".jsonl"), (i, i))
    assert len(list(folder.glob("*.jsonl"))) == len(list(folder.glob("*.jpg"))) == 60
    assert not list(folder.glob("0" * 64 + ".*"))
    log = folder / (key + ".jsonl")
    with log.open("ab") as f:
        f.truncate(8000000)
    retain(tmp_path, dict(job=key, at=200), b"latest")
    assert log.stat().st_size == 8000000
    assert log.with_suffix(".jpg").read_bytes() == b"latest"
