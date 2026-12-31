"""One-use confirmation receipts for a single printer's LAN dashboard worker."""

import hashlib
import os
import secrets
import subprocess
import threading
import time
from collections import OrderedDict

from flask import abort, g, jsonify, request, session

import broker_client
import chat_access
from werkzeug.exceptions import HTTPException
import hardware
import identity
import target_scope
import tracking67

REVIEW = "Printer, session or job changed. Reopen the review."


def calibration():
    result = subprocess.run(
        broker_client.command("calibration", []),
        capture_output=True,
        timeout=12,
        check=True,
    )
    return result.stdout


def context(root):
    # Re-read operator decisions at both ends of the review window.
    settings = hardware.current(root)
    digest = hashlib.sha256(calibration())
    for slot in range(1, 5):
        path = root / "slots" / f"{slot}.json"
        if path.is_symlink() or path.stat().st_size > 65536:
            abort(409, REVIEW)
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return (
        session.setdefault("operator", secrets.token_hex(16)),
        os.getenv("STUDIO_USER", "operator"),
        target_scope.binding(),
        target_scope.require_enabled(),
        settings["revision"],
        settings["digest"],
        digest.digest(),
    )


class Tickets:
    """Bounded and ephemeral. A restart invalidates every pending review."""

    def __init__(self):
        self.entries = OrderedDict()

    def issue(self, token, evidence, intent):
        self.entries[token] = (time.monotonic() + 300, evidence, intent)
        if len(self.entries) > 1024:
            self.entries.popitem(last=False)

    def consume(self, token, evidence, intent):
        item = self.entries.pop(token, None) if isinstance(token, str) else None
        if not item or time.monotonic() >= item[0] or item[1:] != (evidence, intent):
            abort(409, REVIEW)


def transfer_ready(root, row):
    if not row.get("hash") or (row.get("blocked") and not row.get("canMap")):
        return False
    try:
        client = chat_access.delegated(root, row["id"], row["hash"])
    except (HTTPException, ValueError, OSError):
        row.update(blocked=chat_access.STALE, canMap=False)
        return False
    if client:
        row["preparedBy"] = client
    return True


def transfer_rows(view, tickets, root):
    rows = view().get_json()["rows"]
    if rows:
        evidence = context(root)
        for row in rows:
            if not transfer_ready(root, row):
                continue
            action = "map89" if row.get("canMap") else "send66"
            token = secrets.token_hex(24)
            tickets.issue(token, evidence, (action, row["id"], row["hash"]))
            row["reviewScope"] = token
    return jsonify(rows=rows)


def reviewed_job(root):
    data = request.get_json()
    if not isinstance(data, dict) or not isinstance(data.get("filename"), str):
        abort(400)
    record = tracking67.details(data["filename"])
    if not record or not record["sha256"]:
        abort(409, "Restage this job on the selected printer.")
    job = root / "jobs" / record["job"]
    if job.is_symlink() or not identity.owns(job, target_scope.printer()):
        abort(409, REVIEW)
    try:
        hardware.require_match(root, job)
    except (OSError, ValueError):
        abort(409, REVIEW)
    client = chat_access.delegated(root, job.name, record["sha256"])
    return data, record, client


def approve(view, op, tickets, root):
    if op not in {"review", "approve", "approve-start"}:
        return view(op)
    data, record, client = reviewed_job(root)
    evidence = context(root)
    intent = (data.get("action"), data["filename"], record["job"], record["sha256"])
    if op != "review":
        if (op == "approve-start") != (data.get("action") == "start"):
            abort(409, REVIEW)
        tickets.consume(data.get("token"), evidence, intent)
    response, status = view(op)
    if op == "review" and status == 200:
        result = response.get_json()
        if result["fingerprint"]["sha256"] != record["sha256"]:
            abort(409, REVIEW)
        if client:
            result["preparedBy"] = client
            response = jsonify(result)
        tickets.issue(result["token"], evidence, intent)
    return response, status


def install(app, root):
    machine = target_scope.printer()
    if not machine:
        return
    if not broker_client.managed() or identity.printer_id(root) != machine:
        raise ValueError("Printer identity mismatch")
    app.config["SESSION_COOKIE_NAME"] = f"slice_session_{machine}"
    generation = secrets.token_hex(24)
    gate = threading.Lock()
    tickets = Tickets()

    def home():
        page = (root / "dashboard/static/index.html").read_text(encoding="utf8")
        return page.replace(
            "<head>", f'<head><meta name="studio-target" content="{generation}">', 1
        )

    app.view_functions["home"] = home

    @app.before_request
    def require_target():
        if request.method == "POST" and request.headers.get("X-Studio-Target") != generation:
            abort(409, REVIEW)
        if request.method == "POST" or request.endpoint == "staged84":
            if not gate.acquire(False):
                abort(409, "A printer operation is in progress. Refresh before retrying.")
            g.printer_lock = True

    @app.teardown_request
    def release_target(_error):
        if g.pop("printer_lock", False):
            gate.release()

    views = app.view_functions
    staged = views["staged84"]
    approval = views["approval"]
    views["staged84"] = lambda: transfer_rows(staged, tickets, root)

    def guarded_approval(op):
        with hardware.lock(root):
            return approve(approval, op, tickets, root)

    views["approval"] = guarded_approval

    @app.before_request
    def confirm_transfer():
        if request.endpoint in {"send66", "map89"}:
            data = request.get_json()
            if not isinstance(data, dict):
                abort(400)
            intent = (request.endpoint, request.view_args["jid"], data.get("hash"))
            tickets.consume(request.headers.get("X-Review"), context(root), intent)
            chat_access.delegated(root, request.view_args["jid"], data.get("hash"))
