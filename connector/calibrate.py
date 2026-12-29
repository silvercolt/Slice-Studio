"""Create private references from two operator-verified, empty-bed frames."""

import argparse
import hashlib
import os
import stat
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageFilter, ImageStat


def frame(path):
    if path.parent.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError("Use a regular calibration file")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError("Expected a regular image file")
        raw = source.read(4194305)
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
    parser.add_argument("--verified-empty", required=True, action="store_true")
    parser.parse_args()
    os.umask(0o077)
    raw, _ = frame(Path("frames/empty.jpg"))
    alt, im = frame(Path("frames/alternate.jpg"))
    if alt == raw:
        parser.error("Supply a distinct frame with the alternate chain pose")
    chain = im.crop((360, 0, 576, 80)).tobytes()
    folder = Path("connector/calibration")
    if folder.parent.is_symlink():
        parser.error("Use the local connector directory")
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
