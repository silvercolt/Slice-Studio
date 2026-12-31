"""The first references belong to a single operator-configured printer and camera."""

import hashlib
import json
import os
import re
from urllib.parse import urlsplit


def origin(key, source=None):
    raw = (os.environ if source is None else source)[key].rstrip("/")
    value = urlsplit(raw)
    if (
        value.scheme not in ("http", "https")
        or not value.hostname
        or value.username is not None
        or value.port == 0
        or value.path
        or value.query
        or value.fragment
        or "\\" in raw
        or any(c.isspace() for c in raw)
    ):
        raise ValueError("Invalid service origin")
    return value


def binding(hostname):
    key = os.environ["STUDIO_PRINTER_ID"]
    revision = os.environ["STUDIO_BINDING_REVISION"]
    expected = os.environ["STUDIO_PRINTER_HOSTNAME"].casefold()
    printer = origin("MOONRAKER_URL")
    camera = origin("CAMERA_BASE")
    if (
        os.getenv("STUDIO_MANAGED_CALIBRATION") != "1"
        or not re.fullmatch("[a-f0-9]{32}", key)
        or not re.fullmatch("[1-9][0-9]{0,17}", revision)
        or not re.fullmatch("[a-z0-9_.-]{1,128}", expected)
        or not isinstance(hostname, str)
        or hostname.casefold() != expected
        or printer.hostname != camera.hostname
    ):
        raise ValueError("Unverified printer or camera")
    return hashlib.sha256(
        json.dumps([key, revision, expected, printer.geturl(), camera.geturl()]).encode()
    ).hexdigest()
