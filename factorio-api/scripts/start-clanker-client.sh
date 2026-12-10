#!/usr/bin/env bash
# OPTIONAL CURIOSITY ONLY (#341) — not required for play, QA, or MCP writes.
# Actor SoT is the mod-owned orphan character; tools ignore a connected "Clanker"
# LuaPlayer if one is present.
#
# Prepare an isolated Factorio *client* write-data dir for username Clanker,
# then print (or run) the --mp-connect launch command. Prefer non-Steam /
# standalone so service-username "Clanker" is not overridden by Steam.
#
# Placeholders only — no hostnames or PII in defaults.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="${FACTOGENT_ROOT:-$(cd "$SCRIPT_DIR/../.." && pwd)}"
CACHE="${FACTOGENT_CACHE:-$ROOT/.cache}"
CLANKER_DIR="${FACTOGENT_CLANKER_WRITE_DATA:-$CACHE/clanker-client}"
MOD_DIR="${FACTOGENT_CLANKER_MOD_DIR:-$ROOT/factorio-api/mod}"
CONFIG_INI="$CLANKER_DIR/config.ini"
PLAYER_DATA="$CLANKER_DIR/player-data.json"
SERVER_HOST="${FACTOGENT_MP_HOST:-<demo-host>}"
SERVER_PORT="${FACTOGENT_MP_PORT:-34197}"
GAME_PASSWORD="${FACTOGENT_GAME_PASSWORD:-}"
CLIENT_BIN="${FACTORIO_CLIENT_BIN:-}"
RUN=0

usage() {
  cat <<'EOF'
Usage: start-clanker-client.sh [--run] [--host HOST] [--port PORT]

OPTIONAL: prepares isolated write-data for username Clanker and prints the
Factorio client launch command. Not required for MCP/QA (#341). With --run
(and FACTORIO_CLIENT_BIN set), execs it.

Env:
  FACTORIO_CLIENT_BIN     Full Factorio client binary (required for --run)
  FACTOGENT_CLANKER_WRITE_DATA  Isolated write-data dir (default: .cache/clanker-client)
  FACTOGENT_CLANKER_MOD_DIR     Mod directory (default: factorio-api/mod)
  FACTOGENT_MP_HOST / FACTOGENT_MP_PORT   Server for --mp-connect
  FACTOGENT_GAME_PASSWORD       Optional server game_password
  FACTOGENT_ROOT / FACTOGENT_CACHE
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --run) RUN=1; shift ;;
    --host) SERVER_HOST="$2"; shift 2 ;;
    --port) SERVER_PORT="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *)
      echo "start-clanker-client: unknown arg: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

mkdir -p "$CLANKER_DIR"

if [[ ! -f "$CONFIG_INI" ]]; then
  cat >"$CONFIG_INI" <<EOF
[path]
read-data=__PATH__executable__/../../data
write-data=$CLANKER_DIR
EOF
fi

if [[ ! -f "$PLAYER_DATA" ]]; then
  # Standalone/non-Steam: service-username becomes the multiplayer player name.
  cat >"$PLAYER_DATA" <<'EOF'
{
  "service-username": "Clanker",
  "service-token": ""
}
EOF
fi

CONNECT="${SERVER_HOST}:${SERVER_PORT}"
MP_CONNECT="$CONNECT"
if [[ -n "$GAME_PASSWORD" ]]; then
  # Some Factorio builds accept host:port:password on --mp-connect.
  MP_CONNECT="${CONNECT}:${GAME_PASSWORD}"
fi

echo "start-clanker-client: write-data=$CLANKER_DIR" >&2
echo "start-clanker-client: player-data service-username=Clanker" >&2
echo "start-clanker-client: mods=$MOD_DIR (must match server factogent-api version)" >&2
echo "start-clanker-client: prefer standalone/non-Steam client so the name sticks" >&2

print_launch() {
  echo "  <factorio-client> --config $CONFIG_INI --mod-directory $MOD_DIR --mp-connect $MP_CONNECT"
}

if [[ "$RUN" -eq 1 ]]; then
  if [[ -z "$CLIENT_BIN" || ! -x "$CLIENT_BIN" ]]; then
    echo "start-clanker-client: set FACTORIO_CLIENT_BIN to an executable full client for --run" >&2
    echo "Printed command (run on a machine with the GUI client):" >&2
    print_launch
    exit 1
  fi
  exec "$CLIENT_BIN" --config "$CONFIG_INI" --mod-directory "$MOD_DIR" --mp-connect "$MP_CONNECT"
fi

echo "Launch (set FACTORIO_CLIENT_BIN and pass --run to exec):"
echo "  FACTORIO_CLIENT_BIN=/path/to/factorio \\"
echo "  $0 --run --host ${SERVER_HOST} --port ${SERVER_PORT}"
echo
echo "Or manually:"
print_launch
