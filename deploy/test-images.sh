#!/usr/bin/env bash
# Test the exact tagged images that would be published. Never call a printer.
set -euo pipefail
cd "$(dirname "$0")/.."
version=${IMAGE_TAG:-$(<VERSION)}
revision=${1:?Supply the tested revision}
base=silvercolt/slice-studio
run=(docker run --rm --network none --cap-drop ALL --security-opt=no-new-privileges)
for name in "$base" "$base-connector" "$base-vision"; do
  image="$name:$version"
  [[ "$(docker image inspect "$image" --format '{{index .Config.Labels "org.opencontainers.image.revision"}}')" == "$revision" ]]
  [[ "$(docker image inspect "$image" --format '{{index .Config.Labels "org.opencontainers.image.version"}}')" == "$version" ]]
  "${run[@]}" --entrypoint python "$image" -m pip check
done
"${run[@]}" -i "$base:$version" python - <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, "dashboard")
import app
assert app.app.test_client().get("/",base_url=app.ORIGIN).status_code == 200
assert Path("dashboard/static/twist.stl").is_file() and not any(Path("jobs").iterdir())
assert not Path("build").exists() and not Path("connector").exists()
for path in Path(".").rglob("*"):
    assert path.suffix not in {".key",".pem",".hash",".gguf",".gcode",".onnx",".AppImage",".jpg",".3mf"}
    assert not path.name.startswith(".env")
PY
"${run[@]}" -e MOONRAKER_URL=http://127.0.0.1:7125 -e CAMERA_BASE=http://127.0.0.1:10088 \
  -e V3C_SHA=fixture -e V64_SHA=fixture "$base-connector:$version" python -c \
  'import asyncio, server; assert "get_printer_info" in {t.name for t in asyncio.run(server.mcp.list_tools())}'
"${run[@]}" --entrypoint python "$base-vision:$version" -c \
  'import onnxruntime, numpy, PIL, pathlib; assert not pathlib.Path("/failure.onnx").exists()'
echo "Verified all three images for $version at $revision"
