#!/usr/bin/env bash
set -euo pipefail
[[ "$SOURCE_BRANCH" == main && "$REVISION" == "$GITHUB_SHA" && "$GITHUB_REF" == refs/heads/main ]]
tag="v$(<VERSION)"
[[ -s release.sigstore.json ]]
{
  echo "Validated commit $GITHUB_SHA"
  echo
  echo '### Docker Hub images'
  echo '~~~'
  cat image-digests.txt
  echo '~~~'
  echo '### Passing checks'
  cat checks.md
} > release-notes.md
gh release create "$tag" --target "$GITHUB_SHA" --title "Slice Studio $tag" \
  --notes-file release-notes.md compose.prebuilt.yaml image-digests.txt checks.md release.json release.sigstore.json
