"""Job lineage and evidence integration tests on a temporary, printer-free library."""

import hashlib
import io
import json
import os
import runpy
import sys
import threading
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from flask import Flask, jsonify
from PIL import Image

import app
import jobs91
import learning70
import previews91
import qidi_preview
import tracking67
from v61 import vision
from v63 import rich
from v66 import review66 as review

JOB = "a" * 32
DIRECT = f"plus4-s1-v0-f7-c4-{JOB}.gcode"
UPLOAD = "mcp-" + "b" * 32 + "-" + DIRECT
MODEL = b"solid base\nvertex 0 0 0\nvertex 20 0 0\nvertex 20 20 1\nendsolid\n"
CODE = b"; HEADER_BLOCK_END\n; simulated motion data\n"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write(path, **data):
    path.write_text(json.dumps(data))


@pytest.fixture
def archive(tmp_path, monkeypatch):
    source = tmp_path / "jobs" / JOB
    source.mkdir(parents=True)
    (source / "input.stl").write_bytes(MODEL)
    (source / "output.gcode").write_bytes(CODE)
    write(
        source / "report.json",
        job=JOB,
        sha256=digest(CODE),
        input_sha256=digest(MODEL),
        bytes=len(CODE),
        spool=dict(slot=1),
    )
    write(
        source / "result.json",
        sliced_plates=[dict(total_predication=88, filaments=[dict(total_used_g=15)])],
    )
    stage = tmp_path / "staging"
    stage.mkdir()
    monkeypatch.setattr(tracking67, "INDEX", stage / "index.json")
    monkeypatch.setattr(review, "STAGE", stage)
    monkeypatch.setattr(review, "__file__", str(tmp_path / "dashboard/v66/review66.py"))
    now = int(time.time())
    attempt = dict(
        filename=".cache/" + UPLOAD,
        job_id="42",
        start_time=now - 100,
        end_time=now,
        print_duration=100,
        status="completed",
        metadata=dict(size=len(CODE), filament_type="PLA"),
    )
    records = [attempt]
    files = {UPLOAD: dict(path=UPLOAD, size=len(CODE))}
    monkeypatch.setattr(review, "history", lambda: (records, files))
    service = Flask(__name__)
    service.testing = True

    @service.get("/api/jobs")
    def history():
        return jsonify([app.summary(p.parent) for p in source.parent.glob("*/report.json")])

    @service.get("/api/past66")
    def past66():
        raise AssertionError("The integrated history must replace the original route")

    guard = threading.Lock()
    stage_command = Mock()
    jobs91.install(
        service, tmp_path, lambda key: source.parent / key, app.summary, guard, stage_command
    )
    client = service.test_client()

    def change(key=JOB, action="restage", **overrides):
        body = dict(confirmed=True, hash=digest(CODE))
        body.update(overrides)
        return client.post(f"/api/jobs91/{key}/{action}", json=body)

    return SimpleNamespace(
        root=tmp_path,
        source=source,
        stage=stage,
        attempt=attempt,
        records=records,
        token=jobs91.identity(attempt),
        client=client,
        change=change,
        guard=guard,
        command=stage_command,
    )


def test_timeline_combines_reviews_camera_and_printer_without_cross_run_leaks(archive, monkeypatch):
    a = archive
    start = a.attempt["start_time"]
    camera = a.root / "dashboard/v61"
    retained = camera / "runs91"
    retained.mkdir(parents=True)
    monkeypatch.setattr(vision, "DIR", camera)
    monkeypatch.setattr(learning70, "DB", a.root / "sample.sqlite")
    learning70.init()
    with learning70.db() as db:
        db.executemany(
            "INSERT INTO samples(job,ts,layer,label,reason,pic) VALUES (?,?,?,?,?,?)",
            [
                (a.token, start + 15, 2, None, "notice", None),
                (a.token, start + 21, 3, "confirmed", "defect", b"review"),
                (a.token, start + 30, 4, None, "already monitored", None),
                ("other", start + 35, 4, "unrelated", "", b"unrelated"),
            ],
        )
    monkeypatch.setattr(rich, "EVENTS", a.root / "alerts")
    monkeypatch.setattr(rich, "D", a.root / "alerts")
    rich.EVENTS.mkdir()
    alert = "f" * 32
    write(
        rich.EVENTS / (alert + ".json"),
        jobId="42",
        ended=start + 100,
        at=start + 20,
        title="Pause",
        name=UPLOAD,
        image=True,
    )
    monkeypatch.setattr(
        jobs91.v6monitor,
        "snapshot",
        lambda: dict(
            events=[dict(at=start - 1, text="outside"), dict(at=start + 10, text="warming")]
        ),
    )
    (camera / "checks69.previous").write_text(
        "broken\n" + json.dumps(dict(job=a.token, at=start + 30, status="old")) + "\n"
    )
    (camera / "checks69.jsonl").write_text(
        "\n".join(
            json.dumps(x)
            for x in [
                dict(job=a.token, at=start + 30, status="Detection", kind="lift", score=0.812),
                dict(job="other", at=start + 33, status="foreign"),
                dict(job=a.token, at=start + 40, layer=7),
                dict(job=a.token),
            ]
        )
    )
    write(retained / (a.token + ".jsonl"), job=a.token, at=start + 50, status="Watching", streak=2)
    image = retained / (a.token + ".jpg")
    image.write_bytes(b"latest")
    os.utime(image, (start + 80, start + 80))
    path = "/api/jobs91/run/" + a.token
    timeline = a.client.get(path, base_url="https://localhost").json
    assert timeline["checks"] == 3
    assert [e["kind"] for e in timeline["events"]] == [
        "start",
        "printer",
        "sample",
        "alert",
        "review",
        "detection",
        "check",
        "detection",
        "end",
    ]
    assert [e["at"] for e in timeline["events"]] == sorted(e["at"] for e in timeline["events"])
    assert timeline["events"][5]["text"] == "Detection · lift · score 0.81"
    assert timeline["events"][-1]["text"] == "Completed"
    assert [url for _, url in timeline["photos"]] == [
        "/alerts/" + alert + "/photo.jpg",
        "/api/learning/2/photo",
        "/api/jobs91/frame/" + a.token,
    ]
    assert a.client.get(timeline["photos"][-1][1]).data == b"latest"
    assert len(a.client.get(path).json["photos"]) == 2
    assert a.change(a.token, "delete").json["deleted"]
    assert a.client.get(path).status_code == 404
    assert image.is_file()
    a.command.assert_not_called()


def test_job_and_run_lineage(archive):
    a = archive
    write(a.source / "receipt66.json", filename=UPLOAD, size_bytes=500)
    write(a.source / "lineage91.json", root="d" * 32, parent="d" * 32)
    row = a.client.get("/api/jobs").json[0]
    assert row["family"] == "d" * 32 and row["restaged"] and row["model"]
    assert row["upload"] == UPLOAD and not row["pending"]
    a.records.extend(
        [
            dict(a.attempt, job_id="43", metadata=dict(size=500)),
            dict(a.attempt, job_id="44", metadata=dict(size=999)),
            dict(a.attempt, job_id="45", filename=DIRECT),
            dict(a.attempt, job_id="46", filename="custom.gcode"),
        ]
    )
    rows = a.client.get("/api/past66").json
    assert [r["source"] for r in rows] == [JOB, JOB, None, JOB, None]
    assert rows[0]["raw"] == "r42" and rows[0]["meta"]["filament_type"] == "PLA"
    assert rows[1]["unavailable"] and rows[-1]["unavailable"]
    assert a.change(JOB, "delete").json["deleted"]
    assert a.client.get("/api/jobs").json == []
    assert [r["printed"] for r in a.client.get("/api/past66").json] == ["46"]
    assert a.change(rows[-1]["key91"], "delete").json["deleted"]
    assert not a.client.get("/api/past66").json
    assert (a.source / "input.stl").read_bytes() == MODEL
    a.command.assert_not_called()


def test_in_progress_and_pending_upload_protect_source(archive):
    a = archive
    a.attempt["status"] = "in_progress"
    for key, action in [
        (JOB, "delete"),
        (JOB, "restage"),
        (a.token, "delete"),
        (a.token, "restage"),
    ]:
        assert a.change(key, action).status_code == 409
    a.records.clear()
    write(a.source / "receipt66.json", pending=True)
    assert a.client.get("/api/jobs").json[0]["pending"]
    assert a.change().status_code == 409
    assert a.change(JOB, "delete").status_code == 409
    assert not jobs91.archived(a.root, JOB)
    assert not a.guard.locked()
    a.command.assert_not_called()


def test_restaging_rejections_and_rollback(archive, monkeypatch):
    a = archive
    assert a.change("bad").status_code == 404
    assert a.change(JOB, "start").status_code == 404
    assert a.change(confirmed=1).status_code == 400
    with a.guard:
        assert a.change().status_code == 409
    with monkeypatch.context() as m:
        m.setattr(jobs91.shutil, "disk_usage", lambda path: SimpleNamespace(free=1024))
        assert a.change().status_code == 409
    (a.source / "output.gcode").write_bytes(b"edited")
    assert a.change().status_code == 409
    (a.source / "output.gcode").write_bytes(CODE)
    path = a.source / "report.json"
    saved = jobs91.read(path)
    write(path, **dict(saved, spool=None))
    assert a.change().status_code == 409
    write(path, **saved)
    a.command.assert_not_called()
    a.command.side_effect = ValueError("Could not publish")
    assert a.change().status_code == 409
    a.command.assert_called_once()
    assert not a.guard.locked()
    assert list(a.source.parent.iterdir()) == [a.source]
    assert (a.source / "output.gcode").read_bytes() == CODE
    assert not jobs91.archived(a.root, JOB)


def test_multicolor_restaged_only_when_source_and_project_match(archive):
    a = archive
    report = jobs91.read(a.source / "report.json")
    report.update(multi=dict(project=digest(b"plate"), source=digest(b"source")))
    write(a.source / "report.json", **report)
    (a.source / "source.3mf").write_bytes(b"source")
    (a.source / "project.3mf").write_bytes(b"changed")
    assert a.change().status_code == 409
    assert list(a.source.parent.iterdir()) == [a.source]
    (a.source / "project.3mf").write_bytes(b"plate")
    jid = a.change().json["id"]
    renewed = a.source.parent / jid
    assert jobs91.read(renewed / "workspace-stage.json")["hash"] == digest(CODE)
    from dashboard import identity as devices

    assert devices.read(renewed / "printer.json") == devices.printer_id(renewed.parent.parent)
    assert jobs91.read(renewed / "report.json")["printer"] == devices.read(renewed / "printer.json")
    assert jobs91.read(renewed / "lineage91.json")["parent"] == JOB
    assert (renewed / "project.3mf").read_bytes() == b"plate"
    assert a.change(jid).status_code == 200
    assert all(jobs91.origin(folder) == JOB for folder in a.source.parent.iterdir())
    a.command.assert_not_called()


def test_local_and_staged_thumbnails(archive):
    a = archive
    path = "/api/jobs91/thumb/"
    preview = a.client.get(path + JOB)
    assert preview.mimetype == "image/png"
    with Image.open(io.BytesIO(preview.data)) as image:
        assert image.size == (272, 272)
        assert image.getchannel("A").getextrema() == (0, 255)
    export = a.stage / "twist.gcode"
    export.write_bytes(previews91.attach(a.source, CODE))
    key = review.tag(export)
    assert a.client.get(path + key).data == preview.data
    export.write_bytes(CODE)
    assert a.client.get(path + key).status_code == 404
    assert a.change("s" + "f" * 64, "delete").status_code == 404
    assert a.change(key, "delete").json["deleted"]
    assert export.is_file()
    assert review.stagefiles() == []


def test_remote_history_thumbnails(archive, monkeypatch):
    a = archive
    thumbs = [
        "../outside.png",
        ".thumbs/a.png",
        ".thumbs/b.png",
        ".thumbs/c.png",
        "/gcodes/.cache/.thumbs/cup image.png",
    ]
    a.attempt["metadata"]["thumbnails"] = [
        dict(width=272 + i, relative_path=t) for i, t in enumerate(thumbs)
    ]
    a.attempt["metadata"]["thumbnails"].insert(0, dict(width=32, relative_path=".thumbs/last.png"))
    expected = qidi_preview.draw(MODEL)[272]
    fetch = Mock(
        side_effect=[
            OSError("lost"),
            io.BytesIO(b"bad"),
            io.BytesIO(b"\x89PNG" + bytes(1048576)),
            io.BytesIO(expected),
        ]
    )
    monkeypatch.setattr(review.box.client, "open", fetch)
    response = a.client.get("/api/jobs91/thumb/" + a.token)
    assert response.data == expected and response.mimetype == "image/png"
    urls = [c.args[0].split("/gcodes/")[1] for c in fetch.call_args_list]
    assert urls == [
        ".thumbs/a.png",
        ".thumbs/b.png",
        ".thumbs/c.png",
        ".cache/.thumbs/cup%20image.png",
    ]


def test_thumbnail_comment_integrity(archive):
    model = MODEL + b"vertex 0 0 0\nvertex 1 0 0\nvertex 2 0 0\n"
    out = qidi_preview.attach(CODE, model, "Łódź Café;\n?.STL")
    assert b"; Model label: odz-Cafe\n" in out
    assert len(previews91.extract(out)) == 2
    assert qidi_preview.label("✓.STL") == "Print"
    partial = out[: out.rindex(b"; THUMBNAIL_BLOCK_START")]
    assert set(previews91.extract(partial)) == {96}
    assert len(previews91.pictures(archive.source, out)) == 2
    restored = previews91.attach(archive.source, partial)
    assert len(previews91.extract(restored)) == 2
    assert restored.count(b"thumbnail begin 96x96") == 1
    assert qidi_preview.attach(out, MODEL, "cup").count(b"thumbnail begin") == 2
    assert not previews91.extract(b"; thumbnail begin 96x96 5\n; AAAA\n; thumbnail end")
    assert not previews91.extract(b"; thumbnail begin 96x96 4\n; AAAA\n; thumbnail end")
    for bad in [b"", CODE * 2]:
        with pytest.raises(ValueError, match="header"):
            qidi_preview.attach(bad, MODEL, "cup")
        with pytest.raises(ValueError, match="header"):
            previews91.attach(archive.source, bad)


def test_invalid_cache_and_link(archive, monkeypatch):
    p = archive.source
    write(p / "report.json", input_sha256="invalid")
    with pytest.raises(ValueError, match="checksum"):
        previews91.pictures(p, CODE)
    write(p / "report.json", input_sha256=digest(MODEL))
    (p / "input.stl").rename(p / "other")
    (p / "input.stl").symlink_to(p / "other")
    with pytest.raises(ValueError, match="Invalid model"):
        previews91.pictures(p, CODE)
    monkeypatch.setattr(previews91, "pictures", lambda *args: {96: b"not an image"})
    with pytest.raises(ValueError, match="verification failed"):
        previews91.attach(p, CODE)


def test_batch_preview_reports_per_job_failures(archive, monkeypatch, capsys):
    p = archive.source
    invalid = p.parent / "invalid"
    invalid.mkdir()
    write(invalid / "report.json", input_sha256=digest(MODEL))
    monkeypatch.setattr(sys, "argv", ["previews91.py", str(p.parent)])
    runpy.run_path(previews91.__file__, run_name="__main__")
    output = capsys.readouterr().out
    assert JOB + " ready" in output
    assert "invalid " in output and "invalid ready" not in output


def test_route_cache_and_job_guard_are_scoped_to_each_dashboard(archive, monkeypatch):
    first = archive.client
    assert first.get("/api/past66").json
    monkeypatch.setattr(review, "history", lambda: ([], {}))
    other = Flask("separate")
    other.view_functions["history"] = lambda: jsonify([])
    jobs91.install(
        other, archive.root, lambda _: archive.source, app.summary, threading.Lock(), Mock()
    )
    with archive.guard:
        assert archive.change().status_code == 409
        response = other.test_client().get("/api/jobs91/run/" + archive.token)
        assert response.status_code == 404
    assert first.get("/api/jobs91/run/" + archive.token).status_code == 200
    archive.command.assert_not_called()
