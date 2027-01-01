"""Stable identity for one private printer root, independent of its display name."""

import json
import os
import re
import tempfile
import uuid
from pathlib import Path


def valid(value):
    return isinstance(value, str) and bool(re.fullmatch("[a-f0-9]{32}", value))


def location(root):
    path = Path(root) / "dashboard/monitor/printer.json"
    if path.parent.is_symlink() or path.is_symlink():
        raise ValueError("Linked identity")
    return path


def read(path):
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict) or data.get("schema") != 1 or not valid(data.get("id")):
        raise ValueError("Unknown printer identity")
    return data["id"]


def create(path, value):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w") as stream:
        json.dump(dict(schema=1, id=value), stream)
        stream.flush()
        os.fsync(stream.fileno())
        try:
            os.link(stream.name, path)
        except FileExistsError:
            return


def printer_id(root):
    expected = os.getenv("STUDIO_PRINTER_ID", "")
    path = location(root)
    if expected and not valid(expected):
        raise ValueError("Invalid configured printer identity")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        if expected and any((Path(root) / "jobs").glob("*/report.json")):
            raise ValueError("Verify ownership before attaching existing jobs")
        create(path, expected or uuid.uuid4().hex)
    current = read(path)
    if expected and expected != current:
        raise ValueError("Printer identity mismatch")
    return current


def owns(job, current):
    marker = job / "printer.json"
    if marker.is_symlink():
        return False
    if not marker.exists():
        return not os.getenv("STUDIO_PRINTER_ID")
    try:
        return read(marker) == current
    except (ValueError, OSError):
        return False


def install(app, root):
    @app.get("/api/identity")
    def identity():
        try:
            return {"id": printer_id(root), "schema": 1}
        except (ValueError, OSError):
            return {"error": "Check printer ownership and private storage."}, 503
