import io
import json
import math
import sys

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageStat

opt = ort.SessionOptions()
opt.intra_op_num_threads = 2
opt.inter_op_num_threads = 1
net = ort.InferenceSession("/failure.onnx", sess_options=opt, providers=["CPUExecutionProvider"])
spec = net.get_inputs()[0]
_, _, h, w = spec.shape
data = sys.stdin.buffer.read(4194305)
if not 1000 < len(data) <= 4194304:
    raise ValueError("Bad frame length")
im = Image.open(io.BytesIO(data), formats=["JPEG", "PNG"])
if im.width * im.height > 6000000:
    raise ValueError("Bad frame dimensions")
im = im.convert("RGB")
if ImageStat.Stat(im.convert("L")).stddev[0] < 14:
    raise ValueError("Insufficient contrast")
x = (
    np.asarray(im.resize((w, h), Image.Resampling.BILINEAR), dtype=np.float32).transpose(2, 0, 1)[
        None, ...
    ]
    / 255.0
)
boxes, conf = net.run(None, {spec.name: x})
assert conf.shape[2] == 1 and np.all(np.isfinite(conf))
i = int(np.argmax(conf[0, :, 0]))
score = float(conf[0, i, 0])
a, b, c, d = [float(k) for k in boxes[0, i, 0, :]]
assert 0 <= score <= 1 and all(math.isfinite(k) for k in (a, b, c, d))
print(json.dumps(dict(score=score, box=[max(0, min(1, k)) for k in (a, b, c, d)], size=im.size)))
