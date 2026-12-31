#!/usr/bin/env bash
# The operator chooses a verified binding. Never accept names or paths from requests.
bind_studio() {
  local dir
  if [[ -z ${STUDIO_PRINTER_ID:-} && -z ${STUDIO_BINDING_REVISION:-} ]]; then
    export STUDIO_STAGING=/var/opt/qidi-mcp/staging
    return
  fi
  [[ ${STUDIO_PRINTER_ID:-} =~ ^[0-9a-f]{32}$ && ${STUDIO_BINDING_REVISION:-} =~ ^[1-9][0-9]{0,17}$ ]] || {
    echo "Invalid printer ID or binding revision." >&2
    return 1
  }
  : "${MOONRAKER_URL:?Missing printer origin}" "${CAMERA_BASE:?Missing camera origin}" "${STUDIO_HOST:?Missing dashboard address}"
  export COMPOSE_PROJECT_NAME="slice-studio-$STUDIO_PRINTER_ID"
  export STUDIO_EXECUTION="${STUDIO_EXECUTION:-/var/opt/slice-execution/$STUDIO_PRINTER_ID}"
  [[ $STUDIO_EXECUTION == /*/"$STUDIO_PRINTER_ID" && $STUDIO_EXECUTION != *:* && $(realpath -m "$STUDIO_EXECUTION") == "$STUDIO_EXECUTION" ]] || {
    echo "Expected a dedicated execution directory ending in the printer ID." >&2
    return 1
  }
  export STUDIO_WORK="$STUDIO_EXECUTION/work" STUDIO_STAGING="$STUDIO_EXECUTION/staging"
  for dir in "$STUDIO_WORK" "$STUDIO_STAGING" "$STUDIO_EXECUTION/calibration" "$STUDIO_EXECUTION/plate74"; do
    [[ ! -L "$dir" ]] || return 1
  done
}
