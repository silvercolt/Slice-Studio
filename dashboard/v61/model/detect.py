import io
import json
import math
import sys

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageStat


def create_session():
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 2
    opt.inter_op_num_threads = 1
    net = ort.InferenceSession(
        "/failure.onnx", sess_options=opt, providers=["CPUExecutionProvider"]
    )
    return net


def peak(net, im):
    spec = net.get_inputs()[0]
    _, _, h, w = spec.shape
    x = (
        np.asarray(im.resize((w, h), Image.Resampling.BILINEAR), dtype=np.float32).transpose(
            2, 0, 1
        )[None, ...]
        / 255.0
    )
    boxes, conf = net.run(None, {spec.name: x})
    if conf.shape[2] != 1 or not np.all(np.isfinite(conf)):
        raise ValueError("Invalid detector scores")
    i = int(np.argmax(conf[0, :, 0]))
    score = float(conf[0, i, 0])
    coords = [float(k) for k in boxes[0, i, 0, :]]
    if not 0 <= score <= 1 or len(coords) != 4 or not all(map(math.isfinite, coords)):
        raise ValueError("Invalid detector result")
    return score, [max(0, min(1, k)) for k in coords]


def detect_frame(net, data):
    if not 1000 < len(data) <= 4194304:
        raise ValueError("Bad frame length")
    im = Image.open(io.BytesIO(data), formats=["JPEG", "PNG"])
    if im.width * im.height > 6000000:
        raise ValueError("Bad frame dimensions")
    im = im.convert("RGB")
    if ImageStat.Stat(im.convert("L")).stddev[0] < 14:
        raise ValueError("Insufficient contrast")
    score, box = peak(net, im)
    return im, dict(score=score, box=box, size=im.size)


if __name__ == "__main__":
    _, result = detect_frame(create_session(), sys.stdin.buffer.read(4194305))
    print(json.dumps(result))
