"""Resumable, installation-wide setup. No credentials or physical approvals."""

import sqlite3

from flask import abort, jsonify, request

import preferences

STEPS = {"demo": 3, "lan": 6, "vision": 7}


def validate(data):
    if not isinstance(data, dict) or set(data) != {"revision", "target", "images", "step", "state"}:
        abort(400, "Unexpected setup fields.")
    target, images, state = data["target"], data["images"], data["state"]
    step, revision = data["step"], data["revision"]
    if not isinstance(target, str) or target not in STEPS or images not in ("source", "hub"):
        abort(400, "Choose a setup path and image source.")
    if type(step) is not int or not 0 <= step < STEPS[target]:
        abort(400, "Invalid setup step.")
    if type(revision) is not int or not 0 < revision < 2**63:
        abort(400, "Invalid setup revision.")
    if state not in ("active", "skipped", "finished"):
        abort(400, "Unknown setup state.")
    if state == "finished" and step != STEPS[target] - 1:
        abort(400, "Review the last step first.")
    return target, images, step, state, revision


def progress(root, update):
    with preferences.transaction(root) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS setup (
            id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL,
            target TEXT NOT NULL, images TEXT NOT NULL, step INTEGER NOT NULL, state TEXT NOT NULL)""")
        db.execute("INSERT OR IGNORE INTO setup VALUES (1,1,'demo','hub',0,'new')")
        if update:
            changed = db.execute(
                "UPDATE setup SET target=?, images=?, step=?, state=?, revision=revision+1 WHERE revision=?",
                update,
            )
            if changed.rowcount != 1:
                abort(409, "Another session changed setup. Reload the page to resume.")
        return dict(db.execute("SELECT revision,target,images,step,state FROM setup").fetchone())


def install(app, root):
    @app.route("/api/setup", methods=["GET", "POST"])
    def setup():
        update = validate(request.get_json()) if request.method == "POST" else None
        try:
            return jsonify(progress(root(), update))
        except (sqlite3.Error, OSError):
            return abort(503, preferences.UNAVAILABLE)
