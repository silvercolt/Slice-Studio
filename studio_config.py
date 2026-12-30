"""Site-specific values are read at startup. Defaults stay on loopback."""

from pathlib import Path
import os
import re
from urllib.parse import urlsplit

HOST = os.getenv("STUDIO_HOST", "127.0.0.1:8766")
if not re.fullmatch(r"[a-zA-Z0-9.-]+:\d{1,5}", HOST):
    raise ValueError("STUDIO_HOST must be a host and port")
ORIGIN = "https://" + HOST
EMAIL = os.getenv("STUDIO_EMAIL", "")
DETECTOR = os.getenv("STUDIO_DETECTOR", "slice-studio-vision:local")


def endpoint(key, port):
    url = os.getenv(key, f"http://127.0.0.1:{port}").rstrip("/")
    parsed = urlsplit(url)
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.username is not None
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(f"Invalid endpoint in {key}")
    return url


PRINTER = endpoint("MOONRAKER_URL", 7125)
CAMERA = endpoint("CAMERA_BASE", 10088)


def vision_state(legacy):
    return Path("/state/vision") if os.getenv("STUDIO_PACKAGED") == "1" else legacy
