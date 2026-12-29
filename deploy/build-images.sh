#!/usr/bin/env bash
# Build from tracked files, never the host's working data or extracted slicer.
set -euo pipefail
cd "$(dirname "$0")/.."
ref=${1:-HEAD}
revision=$(git rev-parse --verify "$ref")
version=$(git show "$revision:VERSION")
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || exit 2
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
git archive "$revision" | tar -xf - -C "$tmp"
cd "$tmp"
python3 deploy/release.py
build=(docker buildx build --load --platform linux/amd64
  --label org.opencontainers.image.source=https://github.com/silvercolt/Slice-Studio
  --label "org.opencontainers.image.revision=$revision"
  --label "org.opencontainers.image.version=$version")
"${build[@]}" -t "silvercolt/slice-studio:$version" -f deploy/Dockerfile .
"${build[@]}" -t "silvercolt/slice-studio-connector:$version" -f connector/Dockerfile .
"${build[@]}" -t "silvercolt/slice-studio-vision:$version" --target runtime dashboard/v61/model
