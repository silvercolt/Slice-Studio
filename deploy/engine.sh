#!/usr/bin/env bash
# Sourced only by the trusted operator wrapper.
engine() {
  docker --host "unix://$STUDIO_ENGINE_SOCKET" "$@"
}

require_engine() {
  : "${STUDIO_ENGINE_SOCKET:?Set the dedicated runtime socket}"
  : "${STUDIO_ENGINE_ID:?Pin the rootless Docker engine ID}"
  : "${STUDIO_ENGINE_GID:?Set the dedicated account group}"
  [[ "$STUDIO_ENGINE_SOCKET" =~ ^/run/user/([1-9][0-9]+)/docker\.sock$ ]] || return 1
  local uid=${BASH_REMATCH[1]}
  [[ $uid != "$STUDIO_UID" && -S $STUDIO_ENGINE_SOCKET && $(stat -c %u "$STUDIO_ENGINE_SOCKET") == "$uid" ]] || return 1
  STUDIO_SOCKET_GID=$(stat -c %g "$STUDIO_ENGINE_SOCKET")
  [[ $STUDIO_SOCKET_GID != 0 ]] || return 1
  export STUDIO_SOCKET_GID
  engine info --format '{{json .}}' | python3 -c 'import execution,json,os,sys; execution.validate(json.load(sys.stdin),os.environ["STUDIO_ENGINE_ID"])'
}

import_workers() {
  require_engine
  local ids=() ref id tag
  for ref in "$@";do
    if [[ $ref != disabled ]];then
      id=$(docker image inspect --format '{{.Id}}' "$ref")
      [[ "$id" =~ ^sha256:[a-f0-9]{64}$ ]] || return 1
      tag="slice-studio-transfer:${id#sha256:}"
      docker image tag "$id" "$tag"
      ids+=("$tag")
    fi
  done
  docker image save "${ids[@]}" | engine image load
  for ref in "${ids[@]}";do
    python3 deploy/resolve_worker.py "$ref"
  done
}

connector_stack() {
  require_engine
  export STUDIO_EXECUTION_IMAGE
  STUDIO_EXECUTION_IMAGE=$(python3 deploy/resolve_worker.py "$STUDIO_CONNECTOR_IMAGE")
  local files=(-f compose.execution.yaml)
  if [[ ${STUDIO_MANAGED_CALIBRATION:-0} == 1 ]]; then
    files+=(-f compose.calibration.yaml)
  fi
  engine compose -p "slice-workers${STUDIO_PRINTER_ID:+-$STUDIO_PRINTER_ID}" "${files[@]}" "$@"
}
