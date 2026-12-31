"""Ephemeral per-destination grants. Only the authenticated dashboard creates challenges."""

import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from dataclasses import dataclass, field

from flask import abort, current_app, request

import fleet
import identity
import target_scope
from route_guards import require_lan_session

DENIED = "Chat access unavailable. Check pairing and the selected printer."
STALE = "Chat access changed. Prepare a new slice and review again."


def digest(value):
    if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{64}", value):
        abort(403, DENIED)
    return hashlib.sha256(value.encode("ascii")).hexdigest()


def binding(root):
    printer = fleet.local(fleet.registry(root))
    if not printer["enabled"] or printer["id"] != target_scope.printer():
        abort(403, DENIED)
    return (
        printer["id"],
        target_scope.binding(),
        target_scope.require_enabled(),
        os.environ.get("STUDIO_USER", "operator"),
    )


@dataclass
class Grant:
    client: str
    scope: str
    target: tuple
    grant: str = field(default_factory=lambda: secrets.token_hex(16))
    until: float = field(default_factory=lambda: time.monotonic() + 300)
    credential: str = ""
    requests: dict = field(default_factory=dict)

    def public(self):
        return dict(
            client=self.client,
            scope=self.scope,
            grant=self.grant,
            printer=self.target[0],
            paired=bool(self.credential),
            expires=int(time.time() + self.until - time.monotonic()),
        )


class Grants:
    def __init__(self, root):
        self.root = root
        self.lock = threading.Lock()
        self.entries = {}
        self.used = set()

    def active(self):
        target = binding(self.root)
        now = time.monotonic()
        self.entries = {
            k: g for k, g in self.entries.items() if g.target == target and g.until > now
        }
        return target

    def add(self, data, target):
        if set(data) != {"printer", "code", "client", "scope"} or data["printer"] != target[0]:
            abort(400)
        code, label = data["code"], data["client"]
        if not isinstance(code, str) or not re.fullmatch("[a-f0-9]{64}", code):
            abort(400, "Enter the pairing code from your local chat adapter.")
        if not isinstance(label, str) or not re.fullmatch(
            r"[a-zA-Z0-9][a-zA-Z0-9 ._-]{0,31}", label
        ):
            abort(
                400,
                "Enter a short client name using letters, numbers, spaces, dots, dashes or underscores.",
            )
        if data["scope"] not in ("read", "prepare") or code in self.used:
            abort(409, "Request a new pairing code.")
        if len(self.entries) >= 32 or len(self.used) >= 4096:
            abort(409, "Pairing capacity reached.")
        self.used.add(code)
        self.entries[code] = Grant(label, data["scope"], target)

    def manage(self):
        require_lan_session()
        data = request.get_json()
        if not isinstance(data, dict):
            abort(400)
        with self.lock:
            target = self.active()
            if set(data) == {"revoke"} and identity.valid(data["revoke"]):
                self.entries = {k: g for k, g in self.entries.items() if g.grant != data["revoke"]}
            elif data:
                self.add(data, target)
            return dict(clients=[g.public() for g in self.entries.values()])

    def pair(self, verifier):
        with self.lock:
            code = digest(verifier)
            entry = self.entries.get(code)
            if not entry or entry.credential:
                abort(403, DENIED)
            self.active()
            if code not in self.entries:
                abort(403, DENIED)
            token = secrets.token_hex(32)
            entry.credential = digest(token)
            entry.until = time.monotonic() + 8 * 3600
            return dict(entry.public(), token=token)

    def find(self, grant):
        return next((g for g in self.entries.values() if g.grant == grant and g.credential), None)

    def authorize(self, data, token, prepare=False):
        with self.lock:
            entry = self.find(data.get("grant"))
            if (
                not entry
                or data.get("printer") != entry.target[0]
                or not hmac.compare_digest(entry.credential, digest(token))
            ):
                abort(403, DENIED)
            if prepare and entry.scope != "prepare":
                abort(403, DENIED)
            self.ensure_active(entry)
            return entry

    def ensure_active(self, entry):
        self.active()
        if self.find(entry.grant) is not entry:
            abort(403, DENIED)

    def reserve(self, grant, identifier):
        with self.lock:
            self.ensure_active(grant)
            if (
                not identity.valid(identifier)
                or identifier in grant.requests
                or len(grant.requests) >= 128
            ):
                abort(409, "Check saved jobs before requesting another preparation.")
            grant.requests[identifier] = None

    def complete(self, grant, record):
        with self.lock:
            self.ensure_active(grant)
            grant.requests[record["request"]] = record

    def review(self, record):
        with self.lock:
            entry = self.find(record.get("grant"))
            if (
                not entry
                or entry.scope != "prepare"
                or entry.requests.get(record.get("request")) != record
            ):
                abort(409, STALE)
            self.ensure_active(entry)
            return entry.client


def delegated(root, job, checksum):
    """Preserve provenance on restored jobs even when the adapter is disabled."""
    if not identity.valid(job):
        abort(409, STALE)
    path = root / "jobs" / job / "report.json"
    if path.parent.is_symlink() or path.is_symlink():
        abort(409, STALE)
    report = json.loads(path.read_bytes())
    if "delegation" not in report:
        return None
    record = report["delegation"]
    grants = current_app.extensions.get("chat_access")
    if (
        not grants
        or not isinstance(record, dict)
        or record.get("job") != job
        or record.get("hash") != checksum
    ):
        abort(409, STALE)
    return grants.review(record)
