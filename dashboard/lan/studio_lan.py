import ipaddress
import os
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from collections import deque

import app as studio
import target_guard
import chat_routes
from flask import Response, abort, request
from werkzeug.security import check_password_hash
from werkzeug.wrappers import Request

import studio_config as config

HOST = config.HOST
studio.ORIGIN = "https://" + HOST
studio.app.config["SESSION_COOKIE_SECURE"] = True
network = ipaddress.ip_network(os.environ.get("STUDIO_NETWORK", "127.0.0.0/8"))


# Keep the original on-demand launcher code intact. Adapt its API guard only
# in the dedicated LAN process, after authenticating all routes.
def verify_origin():
    if request.method not in ("GET", "HEAD") and request.headers.get("Origin") != studio.ORIGIN:
        abort(403)
    if request.path.startswith("/api/") and request.headers.get("X-Session") is None:
        abort(403)


before = studio.app.before_request_funcs[None]
before[before.index(studio.auth)] = verify_origin
secret = (HERE / "login.hash").read_text().strip()
attempts = {}
lock = threading.Lock()


def authenticate(addr, auth):
    if (
        not auth
        or auth.type.lower() != "basic"
        or auth.username != os.environ.get("STUDIO_USER", "operator")
        or not auth.password
        or len(auth.password) > 200
    ):
        return False
    with lock:
        now = time.monotonic()
        q = attempts.setdefault(addr, deque())
        while q and q[0] < now - 60:
            q.popleft()
        if len(q) >= 8:
            return False
        if check_password_hash(secret, auth.password):
            q.clear()
            return True
        q.append(now)
        return False


def application(environ, start_response):
    req = Request(environ)
    addr = ipaddress.ip_address(environ["REMOTE_ADDR"])
    if not (addr in network or addr.is_loopback) or req.host != HOST or not req.is_secure:
        return Response("Forbidden", 403)(environ, start_response)
    # Chrome's background fetch must never depend on a cached HTTP login.
    # Only this fixed, non-personal script is public on the restricted LAN.
    if req.path == "/push-worker.js" and req.method in ("GET", "HEAD"):
        script = (HERE.parent / "v61" / "sw.js").read_bytes()
        return Response(
            script,
            content_type="application/javascript; charset=utf-8",
            headers={
                "Service-Worker-Allowed": "/",
                "Cache-Control": "no-store, max-age=0",
                "X-Content-Type-Options": "nosniff",
                "Cross-Origin-Resource-Policy": "same-origin",
                "Content-Security-Policy": "default-src 'none'; connect-src 'self'; img-src 'self' data:",
            },
        )(environ, start_response)
    if req.path in {"/chat/pair", "/chat/status", "/chat/prepare"}:
        return chat_routes.respond(studio, req)(environ, start_response)
    if not authenticate(str(addr), req.authorization):
        return Response(
            "Slice Studio login required",
            401,
            headers={
                "WWW-Authenticate": 'Basic realm="Slice Studio", charset="UTF-8"',
                "Cache-Control": "no-store",
            },
        )(environ, start_response)
    environ.pop("HTTP_AUTHORIZATION", None)
    return studio.app(environ, start_response)


# A single worker polls even when no browser is connected.
target_guard.install(studio.app, studio.ROOT)
chat_routes.install(studio)
studio.v6monitor.start()
if os.environ.get("STUDIO_VISION") == "1":
    studio.vision.start()
elif os.environ.get("STUDIO_BROKER") == "1":
    studio.components.watch(studio.vision.start)

if os.getenv("STUDIO_PACKAGED") == "1":
    studio.health.start(studio.ROOT, studio.v6monitor.snapshot)
