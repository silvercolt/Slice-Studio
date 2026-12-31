"""Create private references from two operator-verified, empty-bed frames."""

import argparse
import base64
import json
import tempfile
import hashlib
import os
import stat
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageStat


def regular(path, limit):
    if path.parent.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError("Use a regular calibration file")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError("Expected a regular image file")
        raw = source.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Calibration file too large")
    return raw


def frame(path):
    return decode(regular(path, 4194304))


def decode(raw):
    if not 1000 <= len(raw) <= 4194304:
        raise ValueError("Expected a full-resolution camera snapshot")
    with Image.open(BytesIO(raw), formats=["JPEG", "PNG"]) as im:
        if im.size != (640, 480):
            raise ValueError("Expected 640 x 480")
        rgb = im.convert("RGB")
        if ImageStat.Stat(rgb.convert("L")).stddev[0] < 22:
            raise ValueError("Insufficient contrast")
        return raw, rgb.filter(ImageFilter.GaussianBlur(1))


def verified_pair():
    return decode_pair(json.loads(regular(Path("frames/pair.json"), 12000000)))


def decode_pair(data):
    if (
        not isinstance(data, dict)
        or set(data) != {"empty", "alternate", "confirmed"}
        or data["confirmed"] is not True
    ):
        raise ValueError("Expected a verified pair")
    first, a = decode(base64.b64decode(data["empty"], validate=True))
    second, b = decode(base64.b64decode(data["alternate"], validate=True))
    area = (360, 0, 576, 80)
    delta = ImageChops.difference(a.crop(area), b.crop(area)).convert("L")
    if ImageStat.Stat(delta).mean[0] < 3:
        raise ValueError("Check the alternate cable-chain position")
    return first, second, b


def publish(raw, chain, *, folder=Path("connector/calibration"), binding=None):
    if folder.parent.is_symlink():
        raise ValueError("Use the local connector directory")
    if folder.exists() or folder.is_symlink():
        raise FileExistsError("Existing calibration preserved")
    with tempfile.TemporaryDirectory(dir=folder.parent) as work:
        staged = Path(work) / "references"
        staged.mkdir()
        (staged / "empty.jpg").write_bytes(raw)
        (staged / "chain.rgb").write_bytes(chain)
        (staged / "checksums.env").write_text(
            "V3C_SHA="
            + hashlib.sha256(raw).hexdigest()
            + "\nV64_SHA="
            + hashlib.sha256(chain).hexdigest()
            + "\n"
        )
        if binding is not None:
            (staged / "binding").write_text(binding)
        staged.rename(folder)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verified-empty", required=True, action="store_true")
    parser.add_argument("--pair", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    if args.pair:
        raw, alt, im = verified_pair()
    else:
        raw, _ = frame(Path("frames/empty.jpg"))
        alt, im = frame(Path("frames/alternate.jpg"))
    if alt == raw:
        parser.error("Supply a distinct frame with the alternate chain pose")
    publish(raw, im.crop((360, 0, 576, 80)).tobytes())


if __name__ == "__main__":
    main()
