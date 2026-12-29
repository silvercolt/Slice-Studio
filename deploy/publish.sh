#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
version=$(python3 deploy/release.py tag "$REQUESTED_VERSION" "$SOURCE_BRANCH" "$REVISION" "$GITHUB_SHA")
tag="v$version"
images=(silvercolt/slice-studio silvercolt/slice-studio-connector silvercolt/slice-studio-vision)
[[ "$GITHUB_REF" == refs/heads/main ]]
[[ "$GITHUB_REPOSITORY" == silvercolt/Slice-Studio ]]
[[ "$(git rev-parse HEAD)" == "$GITHUB_SHA" ]]
# Fail closed on existing tags, access errors and registry outages.
if [[ "$SOURCE_BRANCH" == main ]]; then
status=$(curl --proto '=https' --silent --show-error -o /dev/null -w '%{http_code}' \
  "https://api.github.com/repos/$GITHUB_REPOSITORY/git/ref/tags/$tag")
[[ "$status" == 404 ]] || { echo "Git tag check returned $status for $tag"; exit 1; }
else
  [[ "$version" == dev-* ]]
fi
for image in "${images[@]}"; do
  status=$(curl --proto '=https' --silent --show-error -o /dev/null -w '%{http_code}' \
    "https://hub.docker.com/v2/repositories/$image/tags/$version")
  [[ "$status" == 404 ]] || { echo "Tag check returned $status for $image:$version"; exit 1; }
done
if [[ "$1" == preflight ]]; then exit 0; fi
[[ "$1" == publish ]]
[[ -s checks.md ]]
printf 'Slice Studio %s\nCommit %s\n' "$version" "$REVISION" > image-digests.txt
for image in "${images[@]}"; do
  ref="$image:$version"
  [[ "$SOURCE_BRANCH" == main || "$ref" == "$image:dev-"* ]]
  docker push "$ref" | tee push.log
  digest=$(sed -nE 's/.*digest: (sha256:[0-9a-f]{64}) .*/\1/p' push.log)
  [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]]
  remote=$(docker buildx imagetools inspect "$ref" | awk '$1=="Digest:"{print $2}')
  [[ "$digest" == "$remote" ]]
  printf '%s %s@%s\n' "$ref" "$image" "$digest" >> image-digests.txt
done
cat image-digests.txt >> "$GITHUB_STEP_SUMMARY"
if [[ "$SOURCE_BRANCH" != main ]]; then exit 0; fi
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
  --notes-file release-notes.md compose.prebuilt.yaml image-digests.txt checks.md
