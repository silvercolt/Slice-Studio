import json
import subprocess
import sys
from pathlib import Path

import studio_config as config


def call(data):
    src = Path(__file__).with_name("bridge.py").read_text()
    result = subprocess.run(
        ["docker", "exec", "-i", "qidi-mcp", "python", "-c", src],
        input=json.dumps(data),
        capture_output=True,
        text=True,
        timeout=310 if data.get("op") in ("send66", "approve-start") else 100,
    )
    if result.returncode:
        raise ValueError("QIDI MCP unavailable")
    return json.loads(result.stdout)


def install(app):
    from flask import abort, jsonify, request

    @app.post("/api/approval/<op>")
    def approval(op):
        if (
            request.host != config.HOST
            or not request.is_secure
            or request.headers.get("Origin") != config.ORIGIN
            or request.headers.get("X-Session") is None
        ):
            abort(403)
        if (
            op not in ["review", "approve", "approve-start", "list", "paused", "plate"]
            or not request.content_length
            or request.content_length > 2048
        ):
            abort(400)
        data = request.get_json()
        if not isinstance(data, dict):
            abort(400)
        if "op" in data or "source" in data:
            abort(400)
        if op in ("review", "approve", "approve-start") and data.get("action") == "start":
            import jobs91

            jobs91.require_new(data.get("filename"))
        r = call(dict(data, op=op, source="dashboard"))
        return jsonify(r), 400 if "error" in r else 200


if __name__ == "__main__":
    a = json.load(sys.stdin)
    print(json.dumps(call(dict(a, source="codex"))))
