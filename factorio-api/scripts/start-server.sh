#!/usr/bin/env bash
# Start local headless Factorio with RCON for factogent development.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
CACHE="$ROOT/.cache"
FACTORIO="$CACHE/factorio"
SAVE="$CACHE/saves/agent.zip"
SETTINGS="$CACHE/server-settings.json"
MAP_GEN_SETTINGS="$ROOT/factorio-api/map-gen-settings.dev.json"
PASSWORD_FILE="$CACHE/rcon.password"
MOD_DIR="$ROOT/factorio-api/mod"
LOG="$CACHE/factorio-server.log"
RCON_PORT="${FACTOGENT_RCON_PORT:-27015}"
GAME_PORT="${FACTOGENT_GAME_PORT:-34197}"
# Game UDP bind only (default localhost). RCON always stays 127.0.0.1 — never public.
GAME_BIND="${FACTOGENT_GAME_BIND:-127.0.0.1}"

log() {
  printf 'start-server: %s\n' "$*" >&2
}

gen_password() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex 24
  else
    # Fallback when openssl is unavailable
    head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n'
  fi
}

mkdir -p "$CACHE/saves"

if [[ ! -x "$FACTORIO/bin/x64/factorio" ]]; then
  log "missing Factorio binary at $FACTORIO/bin/x64/factorio"
  exit 1
fi

if [[ ! -f "$PASSWORD_FILE" ]]; then
  log "generating new RCON password file (not printed)"
  gen_password >"$PASSWORD_FILE"
  chmod 600 "$PASSWORD_FILE"
else
  log "using existing RCON password file"
fi

if [[ ! -f "$SETTINGS" ]]; then
  log "writing $SETTINGS"
  cat >"$SETTINGS" <<'EOF'
{
  "name": "factogent-dev",
  "description": "Local agent development server (not public).",
  "tags": ["factogent", "dev"],
  "max_players": 4,
  "visibility": { "public": false, "lan": false },
  "username": "",
  "password": "",
  "token": "",
  "game_password": "",
  "require_user_verification": false,
  "max_upload_in_kilobytes_per_second": 0,
  "max_upload_slots": 5,
  "minimum_latency_in_ticks": 0,
  "max_heartbeats_per_second": 60,
  "ignore_player_limit_for_returning_players": false,
  "allow_commands": "admins-only",
  "autosave_interval": 10,
  "autosave_slots": 3,
  "afk_autokick_interval": 0,
  "auto_pause": false,
  "auto_pause_when_players_connect": false,
  "only_admins_can_pause_the_game": true,
  "autosave_only_on_server": true,
  "non_blocking_saving": false,
  "segment_sizes": [16, 8, 4],
  "maximum_segment_size": 100,
  "minimum_segment_size": 25
}
EOF
else
  log "using existing $SETTINGS (template changes do not overwrite; edit or delete to refresh)"
fi

if [[ ! -f "$SAVE" ]]; then
  if [[ ! -f "$MAP_GEN_SETTINGS" ]]; then
    log "missing map-gen settings at $MAP_GEN_SETTINGS"
    exit 1
  fi
  # Peaceful biters for all demos/tests until combat (#97). Applies only at --create.
  log "creating save $SAVE (peaceful_mode from map-gen-settings.dev.json)"
  "$FACTORIO/bin/x64/factorio" \
    --mod-directory "$MOD_DIR" \
    --map-gen-settings "$MAP_GEN_SETTINGS" \
    --create "$SAVE"
else
  log "using existing save $SAVE (map-gen changes need delete/recreate to apply)"
fi

log "starting Factorio game=${GAME_BIND}:${GAME_PORT} rcon=127.0.0.1:${RCON_PORT}"
log "console-log=$LOG (RCON password not logged; redirect this script's stdout if you want a process log)"
log "mod-directory=$MOD_DIR"
if [[ "$GAME_BIND" != "127.0.0.1" && "$GAME_BIND" != "localhost" ]]; then
  log "game bind is not localhost — keep visibility.public false; RCON remains 127.0.0.1 only"
fi

# Password is required on argv by Factorio; avoid echoing the expanded command.
exec "$FACTORIO/bin/x64/factorio" \
  --mod-directory "$MOD_DIR" \
  --start-server "$SAVE" \
  --server-settings "$SETTINGS" \
  --bind "$GAME_BIND" \
  --port "$GAME_PORT" \
  --rcon-bind "127.0.0.1:${RCON_PORT}" \
  --rcon-password "$(cat "$PASSWORD_FILE")" \
  --console-log "$LOG"
