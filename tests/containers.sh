#!/usr/bin/env bash
# Run from the repository root. Only builds need network access.
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
component=${1:?Choose dashboard, connector, vision or slicer}
image="slice-ci-$component:smoke"
run=(docker run --rm --network=none --read-only --cap-drop=ALL
     --security-opt=no-new-privileges --tmpfs /tmp:rw,nosuid,nodev,size=128m)

case "$component" in
  dashboard)
    bash studio config
    bash studio hub config
    docker compose -f compose.prebuilt.yaml config --quiet
    bash studio init
    # A public preview must work without a source checkout or host data.
    docker run --rm --network none --cap-drop ALL --security-opt=no-new-privileges \
      -i slice-studio-dashboard:local python - <<'PY'
from pathlib import Path
import os, sys
sys.path.insert(0, "dashboard")
import app
assert os.getuid() != 0
assert not any(Path("jobs").iterdir())
assert not Path("build").exists() and not Path("connector").exists()
assert Path("dashboard/static/twist.stl").stat().st_size > 84
assert len(list(Path("slots").glob("*.json"))) == 4
client = app.app.test_client()
assert client.get("/", base_url=app.ORIGIN).status_code == 200
assert client.get("/static/settings.js", base_url=app.ORIGIN).status_code == 200
headers = {"X-Session": app.KEY}
assert client.get("/api/preferences", base_url=app.ORIGIN, headers=headers).json["revision"] == 1
assert client.get("/api/health", base_url=app.ORIGIN, headers=headers).json == {"mode": "Demo"}
PY
    "${run[@]}" -v "$PWD/requirements.txt:/requirements.txt:ro" slice-studio-dashboard:local \
      python -m pip install --dry-run --no-index -r /requirements.txt
    "${run[@]}" --user "$(id -u):$(id -g)" -i -v "$PWD:/studio" -w /studio \
      slice-studio-dashboard:local python - <<'PY'
import sys
sys.path.insert(0, "dashboard")
import app
client = app.app.test_client()
assert client.get("/", base_url=app.ORIGIN).status_code == 200
assert client.get("/api/jobs", base_url=app.ORIGIN).status_code == 403
assert client.get("/api/jobs", base_url=app.ORIGIN, headers={"X-Session":app.KEY}).status_code == 200
print("Dashboard and session checks passed")
PY
    "${run[@]}" slice-studio-dashboard:local docker --version
    # Start the actual LAN app with a disposable password hash, no socket
    # or external network. Never change a local installation's credentials.
    openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj '/CN=localhost' \
      -addext 'subjectAltName=IP:127.0.0.1' -keyout "$tmp/key" -out "$tmp/cert" 2>/dev/null
    "${run[@]}" -i --user "$(id -u):$(id -g)" -v "$PWD:/source:ro" -v "$tmp:/tls:ro" slice-studio-dashboard:local sh -eu <<'SH'
mkdir /tmp/site
cd /tmp/site
cp -r /source/dashboard /source/*.py /source/VERSION .
export PYTHONPATH=/tmp/site STUDIO_HOST=127.0.0.1:8766
python -c 'import secrets,werkzeug.security as s;print(s.generate_password_hash(secrets.token_hex()))' > dashboard/lan/login.hash
gunicorn --chdir dashboard/lan --bind "$STUDIO_HOST" --workers 1 --threads 5 --certfile=/tls/cert --keyfile=/tls/key studio_lan:application &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
python - <<'PY'
import http.client, time, ssl
context = ssl.create_default_context(cafile="/tls/cert")
for attempt in range(30):
    try:
        c = http.client.HTTPSConnection("127.0.0.1",8766,timeout=5,context=context)
        c.request("GET","/")
        response = c.getresponse()
        assert response.status == 401, response.status
        print("Gunicorn rejected unauthenticated access")
        break
    except ConnectionRefusedError:
        time.sleep(.25)
else:
    raise SystemExit("Gunicorn did not start")
PY
SH
    ;;
  connector)
    docker build -f connector/Dockerfile -t "$image" .
    "${run[@]}" "$image" python -m pip check
    "${run[@]}" -i -e MOONRAKER_URL=http://127.0.0.1:7125 \
      -e CAMERA_BASE=http://127.0.0.1:10088 -e V3C_SHA=fixture -e V64_SHA=fixture \
      "$image" python - <<'PY'
import asyncio, io, os, server, bridge
from PIL import Image
assert os.getuid() != 0
assert bridge.m is server and callable(bridge.run)
tools = asyncio.run(server.mcp.list_tools())
assert {"get_server_info", "get_printer_info"} <= {t.name for t in tools}
data = io.BytesIO()
Image.linear_gradient("L").resize((640,480)).save(data, "JPEG")
assert server.v3c_decode(data.getvalue()).size == (640,480)
print("MCP tool registration and camera decoding passed")
PY
    ;;
  vision)
    docker build -t "$image" dashboard/v61/model
    "${run[@]}" --entrypoint python "$image" -m pip check
    "${run[@]}" -i --entrypoint python "$image" - > "$tmp/frame" <<'PY'
import os, sys
from PIL import Image
assert os.getuid() != 0
Image.linear_gradient("L").resize((640,480)).save(sys.stdout.buffer, "JPEG")
PY
    "${run[@]}" -i "$image" < "$tmp/frame" > "$tmp/single"
    python3 - "$tmp/frame" > "$tmp/input" <<'PY'
import pathlib, sys
data = pathlib.Path(sys.argv[1]).read_bytes()
sys.stdout.buffer.write(len(data).to_bytes(4, "big") + b"a"*64 + data)
PY
    "${run[@]}" -i --memory=1500m --cpus=2 --entrypoint python \
      -v "$PWD/dashboard/v61/model/detect.py:/detect.py:ro" \
      -v "$PWD/dashboard/v61/stream66.py:/stream66.py:ro" \
      "$image" -Bu /stream66.py < "$tmp/input" > "$tmp/stream"
    python3 - "$tmp" <<'PY'
import json, pathlib, sys, hashlib
p = pathlib.Path(sys.argv[1])
ready, frame = map(json.loads, (p/"stream").read_text().splitlines())
assert ready["ready"] is True
assert frame["digest"] == hashlib.sha256((p/"frame").read_bytes()).hexdigest()
for result in (json.loads((p/"single").read_text()), frame):
    assert result["size"] == [640,480] and 0 <= result["score"] <= 1
    assert len(result["box"]) == 4 and all(0 <= x <= 1 for x in result["box"])
print("Single-frame and streaming ONNX inference passed")
PY
    ;;
  slicer)
    # The vendor AppImage is private. Test the real package list, Xvfb and
    # entrypoint with an isolated fixture, never the operator's extracted files.
    cp build/Dockerfile build/.dockerignore "$tmp/"
    mkdir "$tmp/squashfs-root"
    cat > "$tmp/squashfs-root/AppRun" <<'SH'
#!/bin/sh
set -eu
test "$(id -u)" != 0
test -n "$DISPLAY"
test "$PWD" = /job
test "$1" = --fixture
test -S "/tmp/.X11-unix/X${DISPLAY#:}"
echo "Slicer runtime and virtual display passed"
SH
    chmod 0755 "$tmp/squashfs-root/AppRun"
    docker build -t "$image" "$tmp"
    # The placeholder cannot exercise QIDI's native dependencies itself.
    # Resolve symbols for the actual legacy ABIs, including transitive libraries.
    "${run[@]}" -i --entrypoint sh "$image" -eu <<'SH'
for soname in libwebkit2gtk-4.0.so.37 libjavascriptcoregtk-4.0.so.18 libtiff.so.5; do
    path="/opt/qidi-compat/$soname"
    test -f "$path"
    ldd -r "$path" > /tmp/links 2>&1 || { cat /tmp/links; exit 1; }
    if grep -E 'not found|undefined symbol' /tmp/links; then exit 1; fi
done
SH
    timeout 45 "${run[@]}" --init "$image" --fixture
    ;;
  *) echo "Choose dashboard, connector, vision or slicer" >&2; exit 2 ;;
esac
