#!/usr/bin/env bash
# Wipe disposable Factorio save(s) so the next start-server create path yields a
# fresh/known map for QA (#284). Does not start Factorio.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=fresh-save-lib.sh
source "$SCRIPT_DIR/fresh-save-lib.sh"

ROOT="${FACTOGENT_ROOT:-$(cd "$SCRIPT_DIR/../.." && pwd)}"
CACHE="${FACTOGENT_CACHE:-$ROOT/.cache}"
SAVES_DIR="$CACHE/saves"
SAVE="$SAVES_DIR/agent.zip"
RCON_HOST="${FACTOGENT_RCON_HOST:-127.0.0.1}"
RCON_PORT="${FACTOGENT_RCON_PORT:-27015}"

log() {
  printf 'reset-qa-world: %s\n' "$*" >&2
}

if factogent_rcon_appears_live "$RCON_HOST" "$RCON_PORT"; then
  log "refuse: RCON appears live at ${RCON_HOST}:${RCON_PORT}"
  log "stop Factorio first (kill -TERM on the Factorio PID), then re-run"
  exit 1
fi

factogent_delete_disposable_saves "$SAVES_DIR" "$SAVE"
# The ping seed sidecar (#703) goes with the world: ping returns to null until
# the next create records a fresh seed.
rm -f -- "$CACHE/map-seed"
log "deleted disposable saves under .cache/saves/ (agent.zip + _autosave*.zip) + map-seed sidecar"
log "next: run factorio-api/scripts/start-server.sh (create path)"
