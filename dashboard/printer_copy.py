"""Optional removal of one verified Studio upload from an idle printer."""

import hashlib
import json
import re
import secrets
from urllib.request import Request

from flask import abort, jsonify
import box42 as box
from route_guards import require_lan_session
import target_scope
import tracking67

CHANGED = "Printer file or state changed. Refresh Jobs and check printer files."
FILES = "/server/files/gcodes/"


def require(condition):
    if not condition:
        abort(409, CHANGED)


def idle():
    info = json.loads(box.get("/server/info"))["result"]
    require(info["klippy_connected"] and info["klippy_state"] == "ready")
    state = json.loads(box.get("/printer/objects/query?print_stats&idle_timeout"))["result"][
        "status"
    ]
    require(state["print_stats"]["state"] in {"standby", "complete", "cancelled"})
    require(state["idle_timeout"]["state"] in {"Ready", "Idle"})
    require(json.loads(box.get("/server/job_queue/status"))["result"]["queued_jobs"] == [])


def listed(name):
    rows = json.loads(box.get("/server/files/list?root=gcodes"))["result"]
    return [row for row in rows if row["path"] == name]


def upload(p, job):
    path = p / "receipt66.json"
    require(not path.is_symlink() and path.is_file())
    row = json.loads(path.read_bytes())
    name = row["filename"]
    require(tracking67.CLEAN.fullmatch(name) or tracking67.OLD.fullmatch(name))
    record = tracking67.details(name)
    require(record and record["job"] == p.name and row["verified"] is True)
    require(row.get("source_sha256", row["sha256"]) == job["hash"])
    require(record["sha256"] in (None, row["sha256"]))
    require(re.fullmatch("[a-f0-9]{64}", row["sha256"]))
    require(0 < row["size_bytes"] <= 128 * 1024**2)
    return name, row["sha256"], row["size_bytes"]


def fingerprint(name, size):
    digest = hashlib.sha256()
    count = 0
    with box.client.open(box.BASE + FILES + name, timeout=15) as stream:
        while chunk := stream.read(1024 * 128):
            count += len(chunk)
            require(count <= size)
            digest.update(chunk)
    require(count == size)
    return digest.hexdigest()


def inspect_copy(p, job):
    import target_guard

    require_lan_session()
    evidence = target_guard.context(p.parent.parent)
    name, digest, size = upload(p, job)
    idle()
    rows = listed(name)
    require(len(rows) == 1 and rows[0]["size"] == size)
    return name, evidence, (p.name, job["hash"], name, digest, size, rows[0]["modified"])


class Reviews:
    def __init__(self):
        from target_guard import Tickets

        self.tickets = Tickets()

    def preview(self, p, job):
        name, evidence, intent = inspect_copy(p, job)
        token = secrets.token_hex(24)
        self.tickets.issue(token, evidence, intent)
        return jsonify(filename=name, ticket=token)

    def remove(self, p, job, ticket):
        name, evidence, intent = inspect_copy(p, job)
        self.tickets.consume(ticket, evidence, intent)
        require(fingerprint(name, intent[4]) == intent[3])
        require(inspect_copy(p, job) == (name, evidence, intent))
        target_scope.require_enabled()
        request = Request(box.BASE + FILES + name, method="DELETE")
        try:
            with box.client.open(request, timeout=12) as response:
                require(response.status == 200)
            require(not listed(name))
        except OSError:
            abort(
                409,
                "Printer deletion unconfirmed. Local files retained. Check printer files before retrying.",
            )
