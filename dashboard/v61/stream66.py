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
import hashlib
import signal


def surface(im):
    import base64

    # Fixed Plus4 view. Classify 8 px tiles on the visible lower plate.
    a = np.asarray(im, dtype=np.int16)[240:480, :640]
    if a.shape != (240, 640, 3):
        return ""
    y, x = np.indices((240, 640))
    inside = (
        (abs(x - 305) < (y + 12) * 1.55)
        & (x > 66 + 0.48 * np.maximum(y - 110, 0))
        & (x < 535 - 0.6 * np.maximum(y - 105, 0))
        & (y > 24)
    )
    light = a.mean(2)
    chroma = a.max(2) - a.min(2)
    color = (chroma > 42) & (chroma > light * 0.34) & (light > 44) & inside

    def blocks(b):
        return b.reshape(30, 8, 80, 8).mean((1, 3))

    neutral = (chroma < 34) & (light > 65) & (light < 205) & inside
    edges = (abs(np.diff(light, axis=1, prepend=light[:, :1])) > 25) | (
        abs(np.diff(light, axis=0, prepend=light[:1])) > 25
    )
    # 0 unknown or occluded, 1 smooth colored print, 2 exposed plate, 3 rough printed area
    c = blocks(color)
    z = np.zeros((30, 80), dtype=np.uint8)
    z[(c > 0.78) & (blocks(edges) < 0.05)] = 1
    z[(blocks(neutral) > 0.8) & (blocks(edges) < 0.05)] = 2
    z[(c > 0.34) & (blocks(edges) > 0.14)] = 3
    return base64.b64encode(np.packbits(np.stack((z & 1, z >> 1), axis=-1)).tobytes()).decode()


import time as clock71

from numpy.lib.stride_tricks import sliding_window_view


class Tracker:
    """Track stable corners on the visible print surface in camera pixels."""

    def __init__(self):
        self.prev = []
        self.key = None
        self.at = 0

    def check(self, im, key, digest):
        now = clock71.monotonic()
        if self.key != key or not key.strip() or now - self.at > 18:
            self.prev = []
        self.key = key
        self.at = now
        a = np.asarray(im, dtype=np.float32)
        gray = a.mean(axis=2)
        if any(digest == k for k, _ in self.prev):
            return {"state": "duplicate"}
        self.prev = (self.prev + [(digest, gray)])[-6:]
        if len(self.prev) < 5:
            return {"state": "acquiring"}
        ref = self.prev[-5][1]
        # Detect camera/gantry occlusion. Do not interpret a broad change as local slip.
        if np.mean(abs(gray[265:450, 125:450] - ref[265:450, 125:450]) > 32) > 0.26:
            return {"state": "obscured"}
        y, x = np.mgrid[252:453:10, 90:525:10]
        mask = (
            (x > 70 + 0.46 * np.maximum(0, y - 323))
            & (x < 525 - 0.61 * np.maximum(0, y - 301))
            & (abs(x - 300) < (y - 196) * 1.86)
        )
        y, x = y[mask], x[mask]

        def patches(z):
            return sliding_window_view(z, (17, 17))[y - 8, x - 8]

        base = patches(ref)

        def energy(a):
            return np.mean(abs(a), axis=(1, 2))

        strength = np.minimum(energy(np.diff(base, axis=1)), energy(np.diff(base, axis=2)))
        valid = (strength > 2.1) & (base.std((1, 2)) > 9)
        for _, prior in self.prev[-4:-2]:
            valid &= energy(patches(prior) - base) < 6
        delta = energy(patches(gray) - base)
        ids = np.flatnonzero(valid & (delta > 10))
        moves = []
        for k in ids[np.argsort(-delta[ids])[:42]]:
            u, v = int(x[k]), int(y[k])
            template = base[k] - base[k].mean()
            win = sliding_window_view(gray[v - 20 : v + 21, u - 20 : u + 21], (17, 17))
            norm = win - win.mean((2, 3), keepdims=True)
            corr = (norm * template).sum((2, 3)) / np.maximum(
                1, np.sqrt((template**2).sum() * (norm**2).sum((2, 3)))
            )
            j, i = np.unravel_index(corr.argmax(), corr.shape)
            dx, dy = int(i) - 12, int(j) - 12
            if dx * dx + dy * dy < 16 or corr[j, i] < 0.86 or corr[j, i] - corr[12, 12] < 0.18:
                continue
            # Reject ambiguous straight edges and repetitive infill.
            peak = corr[j, i]
            corr[max(j - 2, 0) : j + 3, max(i - 2, 0) : i + 3] = -1
            if peak - corr.max() < 0.045:
                continue
            moves.append((u, v, dx, dy))
        group = []
        for p in moves:
            near = [
                q
                for q in moves
                if abs(q[2] - p[2]) <= 2
                and abs(q[3] - p[3]) <= 2
                and max(abs(q[0] - p[0]), abs(q[1] - p[1])) <= 94
            ]
            if len(near) > len(group):
                group = near
        rec = dict(state="watching", stable=int(valid.sum()), matches=len(group))
        if len(group) >= 3:
            xs, ys, dxs, dys = zip(*group, strict=False)
            if max(max(xs) - min(xs), max(ys) - min(ys)) >= 20:
                rec.update(
                    state="shift",
                    dx=int(np.median(dxs)),
                    dy=int(np.median(dys)),
                    box=[
                        (min(xs) - 14) / 640,
                        (min(ys) - 14) / 480,
                        (max(xs) + 14) / 640,
                        (max(ys) + 14) / 480,
                    ],
                )
        return rec


def detail83(im):
    # Count crossing highlight ridges on a dark print, excluding the bright toolhead.
    a = np.asarray(im.convert("L"), dtype=np.float32)[192:432, 96:544]
    hi = a > 62
    ridges = []
    for axis in (0, 1):
        ridges.append((a - np.maximum(np.roll(a, 2, axis), np.roll(a, -2, axis))) > 9)

    def tiles(m):
        return m.reshape(30, 8, 56, 8).sum((1, 3))

    y, x = np.indices((30, 56))
    valid = (tiles(hi) < 8) & (tiles(a < 30) > 36) & (abs(x - 26) < 14 + y * 0.58) & (y > 4)
    marks = valid & (tiles(ridges[0]) >= 2) & (tiles(ridges[1]) >= 2)
    windows = np.lib.stride_tricks.sliding_window_view(marks, (8, 9)).sum((2, 3))
    j, i = map(int, np.unravel_index(windows.argmax(), windows.shape))
    zone = a[56:192, 104:304]
    glare = (zone > 165).mean()
    shadow = (zone < 28).mean()
    return dict(
        dense=int(windows.max()),
        area=int(marks.sum()),
        shadow=round(float(shadow), 3),
        limited=bool(glare > 0.13 or shadow > 0.38 or (shadow > 0.24 and glare > 0.06)),
        box=[(96 + i * 8) / 640, (192 + j * 8) / 480, (168 + i * 8) / 640, (256 + j * 8) / 480],
    )


def signature86(im):
    # Fixed-camera, quantized brightness grid for comparison only, not a JPEG.
    if im.size != (640, 480):
        return ""
    return bytes(
        x // 16
        for x in im.crop((96, 192, 544, 432))
        .convert("L")
        .resize((16, 10), Image.Resampling.BOX)
        .tobytes()
    ).hex()


tracker = Tracker()
gamma83 = [round(255 * (i / 255) ** 0.45) for i in range(256)] * 3


def detect71(im, rect):
    x0, y0, x1, y1 = rect
    view = im.crop(rect)
    x = (
        np.asarray(view.resize((w, h), Image.Resampling.BILINEAR), dtype=np.float32).transpose(
            2, 0, 1
        )[None, ...]
        / 255.0
    )
    boxes, conf = net.run(None, {spec.name: x})
    if conf.shape[2] != 1 or not np.all(np.isfinite(conf)):
        raise ValueError("Invalid crop scores")
    i = int(np.argmax(conf[0, :, 0]))
    score = float(conf[0, i, 0])
    a, b, c, d = [max(0, min(1, float(k))) for k in boxes[0, i, 0, :]]
    return dict(
        score=round(score, 5),
        box=[
            round((x0 + a * (x1 - x0)) / 640, 5),
            round((y0 + b * (y1 - y0)) / 480, 5),
            round((x0 + c * (x1 - x0)) / 640, 5),
            round((y0 + d * (y1 - y0)) / 480, 5),
        ],
    )


print(json.dumps({"ready": True}))
while True:
    signal.alarm(120)
    header = sys.stdin.buffer.read(4)
    if not header:
        break
    signal.alarm(12)
    n = int.from_bytes(header, "big")
    if not 1000 < n <= 4194304:
        raise ValueError("Bad length")
    key = sys.stdin.buffer.read(64)
    data = sys.stdin.buffer.read(n)
    if len(data) != n:
        raise ValueError("Short frame")
    if not 1000 < len(data) <= 4194304:
        raise ValueError("Bad frame length")
    im = Image.open(io.BytesIO(data), formats=["JPEG", "PNG"])
    if im.width * im.height > 6000000:
        raise ValueError("Bad frame dimensions")
    im = im.convert("RGB")
    if ImageStat.Stat(im.convert("L")).stddev[0] < 14:
        raise ValueError("Insufficient contrast")
    x = (
        np.asarray(im.resize((w, h), Image.Resampling.BILINEAR), dtype=np.float32).transpose(
            2, 0, 1
        )[None, ...]
        / 255.0
    )
    boxes, conf = net.run(None, {spec.name: x})
    assert conf.shape[2] == 1 and np.all(np.isfinite(conf))
    i = int(np.argmax(conf[0, :, 0]))
    score = float(conf[0, i, 0])
    a, b, c, d = [float(k) for k in boxes[0, i, 0, :]]
    assert 0 <= score <= 1 and all(math.isfinite(k) for k in (a, b, c, d))
    digest = hashlib.sha256(data).hexdigest()
    try:
        motion = tracker.check(im, key, digest)
        crop = max(
            (detect71(im, bounds) for bounds in [(40, 180, 440, 480), (200, 180, 600, 480)]),
            key=lambda z: z["score"],
        )
    except Exception:
        motion = {"state": "unavailable"}
        crop = dict(score=0, box=[])
    texture = {}
    try:
        texture = detail83(im)
        if texture["dense"] >= 7 or texture["shadow"] > 0.16:
            texture["enhanced"] = detect71(im.point(gamma83), (230, 265, 390, 385))["score"]
    except Exception:
        texture = {}
    print(
        json.dumps(
            dict(
                signature=signature86(im),
                texture=texture,
                track=motion,
                crop=crop,
                surface=surface(im),
                score=score,
                box=[max(0, min(1, k)) for k in (a, b, c, d)],
                size=im.size,
                digest=hashlib.sha256(data).hexdigest(),
            )
        )
    )
