"""Installation preferences. Physical policy and secrets remain host-owned."""

import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
import studio_config as config

from flask import abort, jsonify, request

SCHEMA = 1
UNAVAILABLE = "Preferences unavailable. Check storage permissions and database version."


def validate(data):
    if not isinstance(data, dict) or data.keys() != {"revision", "label", "refresh"}:
        abort(400, "Supply only revision, label and refresh.")
    label = data["label"]
    if not isinstance(label, str) or not label.isprintable() or not 1 <= len(label.strip()) <= 32:
        abort(400, "Enter a printable name of 1 to 32 characters.")
    revision, refresh = data["revision"], data["refresh"]
    if type(revision) is not int or not 0 < revision < 2**63:
        abort(400, "Invalid revision.")
    if type(refresh) is not int or refresh not in (0, 15, 30, 60):
        abort(400, "Choose a supported refresh interval.")
    return label.strip(), refresh, revision


def legacy_label(root):
    profile = root / "profiles" / "machine.json"
    try:
        if profile.is_file() and not profile.is_symlink() and profile.stat().st_size < 1024 * 1024:
            data = json.loads(profile.read_text(encoding="utf8"))
            label = data.get("printer_settings_id") if isinstance(data, dict) else None
            if isinstance(label, str) and label.isprintable() and label.strip():
                return label.strip()[:32]
    except (ValueError, OSError):
        return "Plus4"
    return "Plus4"


def initialize(db, root):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version == SCHEMA:
        return
    if version:
        raise sqlite3.DatabaseError(UNAVAILABLE)
    db.execute(
        """CREATE TABLE preferences (
        id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL,
        label TEXT NOT NULL, refresh INTEGER NOT NULL, baseline TEXT NOT NULL)"""
    )
    legacy = config.vision_state(root / "dashboard" / "v61")
    baseline = "No prior policy detected"
    if (legacy / "manual-only").is_file():
        baseline = "Alerts only"
    elif (legacy / ".initialized").is_file():
        baseline = "Manual-only marker absent"
    db.execute("INSERT INTO preferences VALUES (1, 1, ?, 0, ?)", (legacy_label(root), baseline))
    db.execute("PRAGMA user_version = 1")


@contextmanager
def transaction(root: Path):
    path = root / "dashboard" / "monitor" / "preferences.sqlite3"
    if path.is_symlink() or path.parent.is_symlink():
        raise sqlite3.DatabaseError(UNAVAILABLE)
    with closing(sqlite3.connect(path, timeout=1)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN IMMEDIATE")
        initialize(db, root)
        yield db


def store(root: Path, update=None):
    with transaction(root) as db:
        if update is not None:
            changed = db.execute(
                "UPDATE preferences SET label=?, refresh=?, revision=revision+1 WHERE revision=?",
                update,
            )
            if changed.rowcount != 1:
                abort(409, "Preferences changed elsewhere. Reload settings before saving.")
        row = db.execute("SELECT revision, label, refresh, baseline FROM preferences").fetchone()
        if row is None:
            raise sqlite3.DatabaseError(UNAVAILABLE)
        return dict(row)


def install(app, root):
    @app.route("/api/preferences", methods=["GET", "POST"])
    def preferences():
        update = validate(request.get_json()) if request.method == "POST" else None
        try:
            return jsonify(store(root(), update))
        except (sqlite3.Error, OSError):
            return abort(503, UNAVAILABLE)
