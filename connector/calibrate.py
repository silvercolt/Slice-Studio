"""Create private references from two operator-verified, empty-bed frames."""

import argparse
import hashlib
import os
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageFilter, ImageStat


def frame(path):
    raw = path.read_bytes()
    if not 1000 <= len(raw) <= 4194304:
        raise ValueError("Expected a full-resolution camera snapshot")
    with Image.open(BytesIO(raw), formats=["JPEG", "PNG"]) as im:
        if im.size != (640, 480):
            raise ValueError("Expected 640 x 480")
        rgb = im.convert("RGB")
        if ImageStat.Stat(rgb.convert("L")).stddev[0] < 22:
            raise ValueError("Insufficient contrast")
        return raw, rgb.filter(ImageFilter.GaussianBlur(1))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("empty", type=Path)
    parser.add_argument("alternate", type=Path)
    parser.add_argument("--verified-empty", required=True, action="store_true")
    a = parser.parse_args()
    os.umask(0o077)
    raw, _ = frame(a.empty)
    alt, im = frame(a.alternate)
    if alt == raw:
        parser.error("Supply a distinct frame with the alternate chain pose")
    chain = im.crop((360, 0, 576, 80)).tobytes()
    folder = Path("connector/calibration")
    folder.mkdir()
    (folder / "empty.jpg").write_bytes(raw)
    (folder / "chain.rgb").write_bytes(chain)
    (folder / "checksums.env").write_text(
        "V3C_SHA="
        + hashlib.sha256(raw).hexdigest()
        + "\nV64_SHA="
        + hashlib.sha256(chain).hexdigest()
        + "\n"
    )


if __name__ == "__main__":
    main()
