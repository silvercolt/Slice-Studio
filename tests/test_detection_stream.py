"""Exercise the actual frame stream protocol and pixel calculations on synthetic images."""

import base64
from hashlib import sha256
import io
import json
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import onnxruntime
from PIL import Image
import pytest

from v61 import infer66

ROOT = Path(infer66.__file__).parent
ID = b"a" * 64


def encoded(im):
    f = io.BytesIO()
    im.save(f, format="PNG")
    return f.getvalue()


@pytest.fixture
def run_detector(monkeypatch, capsys):
    def classify(outputs, inputs):
        batch = inputs["frame"]
        assert batch.shape == (1, 3, 16, 32)
        assert batch.dtype == np.float32 and batch.min() >= 0 and batch.max() <= 1
        boxes = np.array([[[[0.3, 0.2, 0.7, 0.5]], [[-0.1, 0.3, 0.8, 1.2]]]])
        return boxes, np.array([[[0.2], [0.9]]])

    model = Mock()
    model.get_inputs.return_value = [SimpleNamespace(name="frame", shape=(1, 3, 16, 32))]
    model.run.side_effect = classify
    monkeypatch.setattr(onnxruntime, "InferenceSession", lambda *_args, **_kwargs: model)
    monkeypatch.setattr("signal.alarm", lambda _: None)

    def run(raw, stream=True):
        path = ROOT / ("stream66.py" if stream else "model/detect.py")
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(raw)))
        monkeypatch.syspath_prepend(str(ROOT / "model"))
        namespace = runpy.run_path(str(path), run_name="__main__")
        return namespace, [json.loads(s) for s in capsys.readouterr().out.splitlines()]

    return run


def packet(data):
    return len(data).to_bytes(4, "big") + ID + data


def test_stream_and_still_agree_on_clamped_box_and_peak_score(run_detector):
    im = Image.new("RGB", (640, 480), "black")
    im.paste("white", (0, 0, 160, 480))
    data = encoded(im)
    _, [single] = run_detector(data, False)
    assert single == dict(score=0.9, box=[0, 0.3, 0.8, 1], size=[640, 480])
    functions, [ready, first, second] = run_detector(packet(data) * 2)
    assert ready == {"ready": True}
    assert all(first[k] == v for k, v in single.items())
    assert first["digest"] == sha256(data).hexdigest()
    assert len(base64.b64decode(first["surface"])) == 600
    assert len(bytes.fromhex(first["signature"])) == 160
    assert first["track"]["state"] == "acquiring"
    assert second["track"]["state"] == "duplicate"
    assert first["texture"]["limited"] and first["texture"]["enhanced"] == 0.9
    assert first["crop"]["box"] == pytest.approx([40 / 640, 270 / 480, 360 / 640, 1])
    small = im.resize((10, 10))
    assert functions["surface"](small) == functions["signature86"](small) == ""


@pytest.mark.parametrize("stream", [False, True])
def test_detector_rejects_blank_and_truncated_frames(run_detector, stream):
    blank = encoded(Image.new("RGB", (640, 480), "gray"))
    with pytest.raises(ValueError, match="contrast"):
        run_detector(packet(blank) if stream else blank, stream)
    with pytest.raises(ValueError, match="length"):
        run_detector(b"\0\0\0\1", stream)
    if stream:
        with pytest.raises(ValueError, match="Short frame"):
            run_detector(packet(blank)[:-5])


@pytest.mark.parametrize(
    ("score", "coord"),
    [(float("nan"), 0.5), (1.1, 0.5), (0.4, float("inf"))],
)
def test_detector_rejects_invalid_scores_and_coordinates(score, coord):
    from v61.model.detect import peak

    net = Mock()
    net.get_inputs.return_value = [SimpleNamespace(name="frame", shape=(1, 3, 16, 32))]
    net.run.return_value = np.array([[[[0, coord, 1, 1]]]]), np.array([[[score]]])
    with pytest.raises(ValueError, match="Invalid detector"):
        peak(net, Image.new("RGB", (32, 16)))


def test_tracker_distinguishes_part_motion_from_occlusion_and_new_job(run_detector):
    functions, _ = run_detector(b"")
    tracker = functions["Tracker"]()
    a = np.full((480, 640, 3), 120, dtype=np.uint8)
    patch = np.random.default_rng(4).integers(0, 255, (76, 78, 3), dtype=np.uint8)
    a[300:376, 260:338] = patch
    for i in range(4):
        assert tracker.check(a, ID, i)["state"] == "acquiring"
    assert tracker.check(a, ID, 4)["state"] == "watching"
    result = tracker.check(np.roll(a, 6, axis=1), ID, 5)
    assert result["state"] == "shift" and result["dx"] == 6 and result["matches"] >= 3
    assert tracker.check(np.zeros_like(a), ID, 6)["state"] == "obscured"
    assert tracker.check(a, b"other", 7)["state"] == "acquiring"


@pytest.fixture
def pipes(monkeypatch):
    proc = Mock()
    proc.poll.return_value = None
    proc.stdin.fileno.return_value = 10
    proc.stdout.fileno.return_value = 11
    buf = bytearray()
    io_mock = Mock()
    io_mock.write.side_effect = lambda fd, payload: buf.extend(payload) or len(payload)
    spawn = Mock(return_value=proc)
    monkeypatch.setattr(infer66, "os", io_mock)
    monkeypatch.setattr(infer66, "subprocess", SimpleNamespace(Popen=spawn, PIPE=-1))
    selector = Mock(side_effect=lambda a, b, *args: (a, b, []))
    monkeypatch.setattr(infer66, "select", SimpleNamespace(select=selector))
    return SimpleNamespace(
        worker=infer66.Detector(), proc=proc, io=io_mock, buf=buf, spawn=spawn, select=selector
    )


def test_detector_negotiates_worker_and_sends_correct_packet(pipes):
    w = pipes.worker
    frame = bytes(70000)
    response = dict(score=0.8, size=[640, 480], digest=sha256(frame).hexdigest())
    pipes.io.read.side_effect = [b'{"ready":', b"true}\n", json.dumps(response).encode() + b"\n"]
    assert w.warm() and w.warm()
    args = pipes.spawn.call_args.args[0]
    assert {"--network=none", "--read-only", "--pull=never"}.issubset(args)
    w.track_id = ID.decode()
    assert w.predict(frame) == dict(score=0.8, size=[640, 480])
    assert pipes.buf == packet(frame)
    pipes.proc.poll.return_value = 1
    assert not w.warm() and not w.warm()
    pipes.spawn.assert_called_once()


@pytest.mark.parametrize("bad", [b"", b"x" * 4096, b'{"ready":false}\n'])
def test_negotiation_failure_closes_worker(pipes, bad):
    pipes.io.read.return_value = bad
    with pytest.raises(ValueError):
        pipes.worker.warm()
    assert pipes.worker.process is None
    pipes.proc.stdin.close.assert_called_once()


@pytest.mark.parametrize("failure", ["read", "write", "closed", "digest", "size", "score"])
def test_invalid_result_is_never_reused(pipes, failure):
    w = pipes.worker
    frame = bytes(1024)
    with pytest.raises(ValueError, match="unavailable"):
        w.predict(frame)
    pipes.io.read.return_value = b'{"ready":true}\n'
    assert w.warm()
    response = dict(score=0.8, size=[640, 480], digest=sha256(frame).hexdigest())
    if failure in ("read", "write"):
        pipes.select.side_effect = lambda a, b, *args: ([], b if failure == "read" else [], [])
    elif failure == "closed":
        pipes.io.write.side_effect = lambda *_: 0
    else:
        response[failure] = 2
    pipes.io.read.return_value = json.dumps(response).encode() + b"\n"
    with pytest.raises((TimeoutError, ValueError)):
        w.predict(frame)
    assert w.process is None and not w.ready and not w.warm()
