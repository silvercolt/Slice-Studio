#!/usr/bin/env bash
# Pillow's patched source archive is pinned by commit and SHA-256 in the connector.
set -euo pipefail
dir=$(mktemp -d)
trap 'rm -rf -- "$dir"' EXIT
pin=$(grep '^Pillow @ ' connector/requirements.txt)
[[ "$pin" =~ ^Pillow\ @\ https://codeload\.github\.com/python-pillow/Pillow/tar.gz/[a-f0-9]{40}#sha256=[a-f0-9]{64}$ ]]
python -m pip wheel --no-deps --wheel-dir "$dir" "$pin"
python -m pip install --no-index --no-deps --only-binary :all: "$dir"/*.whl
