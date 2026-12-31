#!/usr/bin/env bash
# Run only from the trusted operator checkout. Keys stay outside the Compose mounts.
set -euo pipefail
umask 077
home=${STUDIO_MANAGER:-"$STUDIO_ROOT.manager"}
[[ "$home" == /* && "$home" != *:* && ! -L "$home" && $(realpath -m "$home") == "$home" ]]
[[ "$home/" != "$STUDIO_ROOT/"* ]] || exit 1
for dir in "$home" "$home"/{keys,trusted,ipc,work}; do
  [[ ! -L "$dir" ]] || exit 1
  mkdir -p "$dir"
  [[ -O "$dir" ]] || exit 1
  chmod 700 "$dir"
done
ids=()
for ref in "$@"; do
  if [[ "$ref" == disabled && ${#ids[@]} == 3 ]]; then ids+=(disabled); continue; fi
  if (( ${#ids[@]} ));then
    id=$(python3 "$(dirname "$0")/resolve_worker.py" "$ref")
  else
    id=$(docker image inspect --format '{{.Id}}' "$ref")
  fi
  [[ "$id" =~ ^sha256:[a-f0-9]{64}$ ]] || exit 1
  printf 'Approving %s %s\n' "$ref" "$id"
  ids+=("$id")
done
extra=()
if [[ ${APPROVE_ADVISOR:-0} == 1 ]]; then
  extra=(-e APPROVE_ADVISOR=1 -v /var/opt/slice-studio/engine:/var/opt/slice-studio/engine:ro)
fi
docker run --rm --pull=never --network=none --read-only --cap-drop=ALL \
  --security-opt=no-new-privileges --user "$(id -u):$(id -g)" \
  -v "$home/keys:/keys" -v "$home/trusted:/trusted" \
  -e STUDIO_PROOF -e STUDIO_OFFICIAL "${extra[@]}" "${ids[0]}" python component_catalog.py "${ids[@]}"
