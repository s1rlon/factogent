#!/usr/bin/env bash
# Start local headless Factorio with RCON for factogent development.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=fresh-save-lib.sh
source "$SCRIPT_DIR/fresh-save-lib.sh"

ROOT="${FACTOGENT_ROOT:-$(cd "$SCRIPT_DIR/../.." && pwd)}"
CACHE="${FACTOGENT_CACHE:-$ROOT/.cache}"
FACTORIO="$CACHE/factorio"
SAVE="$CACHE/saves/agent.zip"
SETTINGS="$CACHE/server-settings.json"
MAP_GEN_SETTINGS="$ROOT/factorio-api/map-gen-settings.dev.json"
# Must match map-gen-settings.dev.json "seed" (CLI overrides JSON). Single QA
# baseline: all-1s default 1111111111; coordinate-stable QA/scripted runs may
# override via FACTOGENT_MAP_GEN_SEED.
MAP_GEN_SEED="${FACTOGENT_MAP_GEN_SEED:-1111111111}"
PASSWORD_FILE="$CACHE/rcon.password"
MOD_DIR="$ROOT/factorio-api/mod"
LOG="$CACHE/factorio-server.log"
RCON_HOST="${FACTOGENT_RCON_HOST:-127.0.0.1}"
RCON_PORT="${FACTOGENT_RCON_PORT:-27015}"
GAME_PORT="${FACTOGENT_GAME_PORT:-34197}"
# Game UDP bind only (default localhost). RCON always stays 127.0.0.1 — never public.
GAME_BIND="${FACTOGENT_GAME_BIND:-127.0.0.1}"

log() {
  printf 'start-server: %s\n' "$*" >&2
}

# Version-pinned Factorio Lua API docs cache (#745): runtime-api.json +
# prototype-api.json from lua-api.factorio.com at the exact server version,
# for the offline QA helper (factorio-api/api_docs.py). Best-effort: any
# failure logs and continues — never blocks server start. The helper errors
# with the setup command when the cache is missing; it never auto-fetches.
DOCS_DIR="$CACHE/factorio-docs"

resolve_factorio_version() {
  # "Version: 2.1.25 (build ...)" — first dotted version line only (the
  # binary also prints "Version: 64" / map versions, which must not match).
  "$FACTORIO/bin/x64/factorio" --version 2>/dev/null |
    sed -n 's/^Version: \([0-9][0-9.]*\.[0-9][0-9.]*\).*/\1/p' | head -n1
}

fetch_api_docs() {
  if ! command -v curl >/dev/null 2>&1; then
    log "curl not available; skipping docs cache fetch"
    return 0
  fi
  local ver
  ver="$(resolve_factorio_version || true)"
  if [[ -z "$ver" ]]; then
    log "cannot resolve Factorio version; skipping docs cache fetch"
    return 0
  fi
  if ! mkdir -p "$DOCS_DIR"; then
    log "cannot create $DOCS_DIR; skipping docs cache fetch"
    return 0
  fi
  local sidecar="$DOCS_DIR/VERSION"
  if [[ -f "$sidecar" && "$(cat "$sidecar")" == "$ver" ]] \
    && [[ -s "$DOCS_DIR/runtime-api.json" && -s "$DOCS_DIR/prototype-api.json" ]]; then
    log "docs cache up to date (Factorio $ver)"
    return 0
  fi
  local base="https://lua-api.factorio.com/$ver" f
  for f in runtime-api.json prototype-api.json; do
    if ! curl -fsSL --max-time 60 -o "$DOCS_DIR/$f.tmp" "$base/$f"; then
      log "docs fetch failed for $base/$f — continuing without cache refresh"
      rm -f "$DOCS_DIR/$f.tmp"
      return 0
    fi
    mv "$DOCS_DIR/$f.tmp" "$DOCS_DIR/$f"
  done
  printf '%s\n' "$ver" >"$sidecar"
  log "docs cache fetched for Factorio $ver"
}

gen_password() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex 24
  else
    # Fallback when openssl is unavailable
    head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n'
  fi
}

gen_random_seed() {
  # Random map seed in [2, 2^31-1] for play mode (#698). Not 0 — Factorio's
  # "random" sentinel in map-gen JSON; not 1 — see map-gen-settings.dev.json.
  # Modulo bias is negligible for a game seed (~2^-31 collision across creates).
  local hex
  if command -v openssl >/dev/null 2>&1; then
    hex="$(openssl rand -hex 4)"
  else
    hex="$(head -c 4 /dev/urandom | od -An -tx1 | tr -d ' \n')"
  fi
  echo $(( 16#$hex % 2147483646 + 2 ))
}

mkdir -p "$CACHE/saves"

if [[ ! -x "$FACTORIO/bin/x64/factorio" ]]; then
  log "missing Factorio binary at $FACTORIO/bin/x64/factorio"
  exit 1
fi

# QA / live e2e: force recreate of disposable agent.zip (+ autosaves). Default
# unset keeps resume behavior for completion player / join-and-watch demos (#284).
if [[ "${FACTOGENT_FRESH_SAVE:-}" == "1" ]]; then
  need_wipe=0
  if [[ -e "$SAVE" ]]; then
    need_wipe=1
  else
    shopt -s nullglob
    autosaves=("$CACHE/saves"/_autosave*.zip)
    shopt -u nullglob
    if ((${#autosaves[@]} > 0)); then
      need_wipe=1
    fi
  fi
  if ((need_wipe)); then
    if factogent_rcon_appears_live "$RCON_HOST" "$RCON_PORT"; then
      log "refuse FACTOGENT_FRESH_SAVE=1: RCON appears live at ${RCON_HOST}:${RCON_PORT}"
      log "stop Factorio first, or run factorio-api/scripts/reset-qa-world.sh after TERM"
      exit 1
    fi
    factogent_delete_disposable_saves "$CACHE/saves" "$SAVE"
    log "FACTOGENT_FRESH_SAVE=1: deleted disposable saves (will --create)"
  fi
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
  # Seed resolution at --create only (#698): explicit FACTOGENT_MAP_GEN_SEED wins;
  # play mode (FACTOGENT_PLAY=1 — consultant-joinable launches) generates a random
  # seed; QA/dev default stays fixed. Peaceful biters until combat (#97). Resume
  # never reaches here — Factorio bakes the seed into the map.
  if [[ -n "${FACTOGENT_MAP_GEN_SEED:-}" ]]; then
    log "creating save $SAVE (peaceful_mode + seed=${MAP_GEN_SEED} from FACTOGENT_MAP_GEN_SEED)"
  elif [[ "${FACTOGENT_PLAY:-}" == "1" ]]; then
    MAP_GEN_SEED="$(gen_random_seed)"
    log "creating save $SAVE (play mode: peaceful_mode + random seed=${MAP_GEN_SEED})"
  else
    log "creating save $SAVE (peaceful_mode + seed=${MAP_GEN_SEED} from map-gen-settings.dev.json)"
  fi
  "$FACTORIO/bin/x64/factorio" \
    --mod-directory "$MOD_DIR" \
    --map-gen-settings "$MAP_GEN_SETTINGS" \
    --map-gen-seed "$MAP_GEN_SEED" \
    --create "$SAVE"
  # Record the create's seed as the MCP ping sidecar (#703): the launcher is the
  # only honest seed oracle (no Lua path; console /seed disables achievements).
  # All three seed modes above flow through $MAP_GEN_SEED, so one write covers
  # them. set -e: a failed --create leaves no sidecar → honest null. Resume never
  # reaches here, so the sidecar always matches the save's baked-in seed.
  printf '%s\n' "$MAP_GEN_SEED" >"$CACHE/map-seed"
else
  log "using existing save $SAVE (map-gen changes need delete/recreate to apply; QA: reset-qa-world.sh or FACTOGENT_FRESH_SAVE=1)"
fi

fetch_api_docs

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
