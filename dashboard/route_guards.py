"""Shared guards for dashboard mutations. Route-specific policy stays in each handler."""

from contextlib import contextmanager

from flask import abort, request

import studio_config as config


def require_lan_session():
    if (
        not request.is_secure
        or request.host != config.HOST
        or request.headers.get("Origin") != config.ORIGIN
        or request.headers.get("X-Session") is None
    ):
        abort(403)


@contextmanager
def exclusive(guard, message):
    if not guard.acquire(False):
        abort(409, message)
    try:
        yield
    finally:
        guard.release()
