#!/usr/bin/env bash
# Idempotent Compose entrypoint: mirror factorio-api/scripts/start-server.sh for the
# LAN demo host. Container-internal binds are fixed (0.0.0.0); host publish is in
# docker-compose.yml via GAME_BIND / required RCON_BIND.
set -euo pipefail

FACTORIO_BIN="${FACTORIO_BIN:-/opt/factorio/bin/x64/factorio}"
DATA_DIR="${DATA_DIR:-/factorio/data}"
# Run-data dir for the ping seed sidecar (#703). One name, two sides of the same
# bind mount: docker-compose.yml interpolates ${RUN_DATA_DIR:-./run-data} on the
# HOST (mount source, .env knob) while this default is the CONTAINER-side mount
# target. Compose does not pass RUN_DATA_DIR into the container env, so the two
# uses never collide; the host-readable mount is the docker-host-MCP route.
RUN_DATA_DIR="${RUN_DATA_DIR:-/factorio/run-data}"
MOD_DIR="${MOD_DIR:-/factorio/mods}"
MAP_GEN_SETTINGS="${MAP_GEN_SETTINGS:-/factorio/map-gen-settings.dev.json}"
# Must match map-gen-settings.dev.json "seed" (CLI overrides JSON). Single QA
# baseline: all-1s default 1111111111; coordinate-stable QA/scripted runs may
# override via FACTOGENT_MAP_GEN_SEED.
MAP_GEN_SEED="${FACTOGENT_MAP_GEN_SEED:-1111111111}"
SETTINGS_TEMPLATE="${SETTINGS_TEMPLATE:-/opt/factorio/server-settings.template.json}"
SAVE="${DATA_DIR}/saves/agent.zip"
SETTINGS="${DATA_DIR}/server-settings.json"
PASSWORD_FILE="${DATA_DIR}/rcon.password"
LOG="${DATA_DIR}/factorio-server.log"
# Fixed inside the bridge container — never the host LAN IP.
GAME_BIND_INTERNAL="0.0.0.0"
GAME_PORT_INTERNAL="34197"
RCON_BIND_INTERNAL="0.0.0.0:27015"

log() {
  printf 'compose-entrypoint: %s\n' "$*" >&2
}

gen_password() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex 24
  else
    head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n'
  fi
}

if [[ ! -x "$FACTORIO_BIN" ]]; then
  log "missing Factorio binary at $FACTORIO_BIN"
  exit 1
fi

mkdir -p "${DATA_DIR}/saves"

if [[ ! -f "$PASSWORD_FILE" ]]; then
  log "generating new RCON password file (not printed)"
  gen_password >"$PASSWORD_FILE"
  chmod 600 "$PASSWORD_FILE"
else
  log "using existing RCON password file"
fi

if [[ ! -f "$SETTINGS" ]]; then
  if [[ ! -f "$SETTINGS_TEMPLATE" ]]; then
    log "missing server-settings template at $SETTINGS_TEMPLATE"
    exit 1
  fi
  log "writing $SETTINGS from template"
  cp "$SETTINGS_TEMPLATE" "$SETTINGS"
else
  log "using existing $SETTINGS (template changes do not overwrite; edit or delete to refresh)"
fi

if [[ ! -f "$SAVE" ]]; then
  if [[ ! -f "$MAP_GEN_SETTINGS" ]]; then
    log "missing map-gen settings at $MAP_GEN_SETTINGS"
    exit 1
  fi
  if [[ ! -d "$MOD_DIR" ]]; then
    log "missing mod directory at $MOD_DIR"
    exit 1
  fi
  # Peaceful biters + fixed seed until combat (#97). Applies only at --create.
  # Read-only mod mount may log a non-fatal writeModlist Permission denied — expected.
  log "creating save $SAVE (peaceful_mode + seed=${MAP_GEN_SEED} from map-gen-settings.dev.json)"
  "$FACTORIO_BIN" \
    --mod-directory "$MOD_DIR" \
    --map-gen-settings "$MAP_GEN_SETTINGS" \
    --map-gen-seed "$MAP_GEN_SEED" \
    --create "$SAVE"
  # Compose parity with start-server.sh (#703): record the create's seed in the
  # bind-mounted run-data dir so an MCP on the docker host can report it via
  # FACTOGENT_SEED_FILE. Fixed seed only — compose has no play mode (separate
  # follow-up); FACTOGENT_PLAY is deliberately ignored. Resume untouched.
  mkdir -p "$RUN_DATA_DIR"
  printf '%s\n' "$MAP_GEN_SEED" >"$RUN_DATA_DIR/map-seed"
else
  log "using existing save $SAVE (map-gen changes need wipe of the data volume to apply)"
fi

log "starting Factorio game=${GAME_BIND_INTERNAL}:${GAME_PORT_INTERNAL} rcon=${RCON_BIND_INTERNAL}"
log "console-log=$LOG (RCON password not logged)"
log "mod-directory=$MOD_DIR"

# Factorio must be PID 1 so docker compose down SIGTERM triggers save-on-shutdown.
# Password is required on argv by Factorio; avoid echoing the expanded command.
exec "$FACTORIO_BIN" \
  --mod-directory "$MOD_DIR" \
  --start-server "$SAVE" \
  --server-settings "$SETTINGS" \
  --bind "$GAME_BIND_INTERNAL" \
  --port "$GAME_PORT_INTERNAL" \
  --rcon-bind "$RCON_BIND_INTERNAL" \
  --rcon-password "$(cat "$PASSWORD_FILE")" \
  --console-log "$LOG"
