"""Read the same operator-managed printer inventory in Core preflight and the dashboard."""

import json
import re
from urllib.parse import urlsplit
from dashboard import identity


def origin(value):
    if not isinstance(value, str) or not re.fullmatch(r"https://[a-zA-Z0-9.-]+:[0-9]{1,5}", value):
        raise ValueError("Invalid dashboard origin")
    parsed = urlsplit(value)
    if not parsed.port or not parsed.hostname or ".." in parsed.hostname:
        raise ValueError("Invalid dashboard address")
    return f"https://{parsed.hostname}:{parsed.port}"


def label(value):
    if not isinstance(value, str) or not value.isprintable() or not 1 <= len(value.strip()) <= 32:
        raise ValueError("Invalid display name")
    return value.strip()


def member(data):
    device = data["id"]
    revision = data["revision"]
    hostname = data["hostname"]
    if not identity.valid(device) or type(revision) is not int or revision < 1:
        raise ValueError("Invalid binding")
    if not isinstance(hostname, str) or not re.fullmatch("[a-zA-Z0-9_.-]{1,128}", hostname):
        raise ValueError("Invalid hostname")
    return dict(
        id=device,
        revision=revision,
        label=label(data["label"]),
        origin=origin(data["origin"]),
        hostname=hostname.lower(),
    )


def load(path):
    if path.is_symlink() or path.stat().st_size > 65536:
        raise ValueError("Invalid inventory")
    data = json.loads(path.read_bytes())
    if data["schema"] != 1 or not isinstance(data["printers"], list):
        raise ValueError("Unknown inventory")
    items = [member(row) for row in data["printers"]]
    for key in ("id", "origin", "hostname"):
        if len({item[key] for item in items}) != len(items):
            raise ValueError("Duplicate printer binding")
    return items
