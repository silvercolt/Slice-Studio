"""Build standard QIDI thumbnails from verified slice inputs, without changing motion."""

import base64
import hashlib
import json
import re
import struct
import tempfile
from pathlib import Path

import qidi_preview


def extract(raw):
    images = {}
    for m in re.finditer(
        rb"(?m)^; thumbnail begin (96|272)x\1 (\d+)\r?\n((?:; [A-Za-z0-9+/=]+\r?\n)+); thumbnail end",
        raw[: 512 * 1024],
    ):
        n = int(m[1])
        encoded = b"".join(line[2:] for line in m[3].splitlines())
        if len(encoded) != int(m[2]):
            continue
        png = base64.b64decode(encoded, validate=True)
        if png.startswith(b"\x89PNG\r\n\x1a\n") and png[16:24] == struct.pack(">II", n, n):
            images[n] = png
    return images


def pictures(p, raw):
    images = extract(raw)
    if len(images) == 2:
        return images
    report = json.loads((p / "report.json").read_text())
    sha = report["input_sha256"]
    if not re.fullmatch("[a-f0-9]{64}", sha):
        raise ValueError("Invalid model checksum.")
    folder = p.parent.parent / "previews91"
    folder.mkdir(mode=0o700, exist_ok=True)
    cache = {n: folder / (sha + "-" + str(n) + ".png") for n in (96, 272)}
    if not all(f.is_file() for f in cache.values()):
        f = p / "input.stl"
        if f.is_symlink() or f.stat().st_size > 128 * 1024**2:
            raise ValueError("Invalid model.")
        data = f.read_bytes()
        if hashlib.sha256(data).hexdigest() != sha:
            raise ValueError("Model changed. Slice again.")
        for n, img in qidi_preview.draw(data).items():
            with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
                tmp.write(img)
            Path(tmp.name).replace(cache[n])
    return {n: images.get(n) or f.read_bytes() for n, f in cache.items()}


def attach(p, raw):
    marker = b"; HEADER_BLOCK_END"
    images = extract(raw)
    if len(images) == 2:
        return raw
    if raw.count(marker) != 1:
        raise ValueError("Unknown slice header. Reslice the model.")
    lines = []
    for n, img in pictures(p, raw).items():
        if n in images:
            continue
        b = base64.b64encode(img)
        lines.extend([b"; THUMBNAIL_BLOCK_START", b"; thumbnail begin %dx%d %d" % (n, n, len(b))])
        lines.extend(b"; " + b[i : i + 76] for i in range(0, len(b), 76))
        lines.extend([b"; thumbnail end", b"; THUMBNAIL_BLOCK_END"])
    out = raw.replace(marker, marker + b"\n" + b"\n".join(lines), 1)
    if len(extract(out)) != 2 or len(out) > 128 * 1024**2:
        raise ValueError("Preview verification failed.")
    return out


if __name__ == "__main__":
    import sys

    for f in Path(sys.argv[1]).glob("*/report.json"):
        try:
            with (f.parent / "output.gcode").open("rb") as fp:
                pictures(f.parent, fp.read(524288))
            print(f.parent.name, "ready", flush=True)
        except Exception as e:
            print(f.parent.name, str(e), flush=True)
