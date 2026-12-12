#!/usr/bin/env bash
# Offline smoke for reset-qa-world / fresh-save-lib (#284). No Factorio required.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
RESET="$SCRIPT_DIR/reset-qa-world.sh"
# shellcheck source=fresh-save-lib.sh
source "$SCRIPT_DIR/fresh-save-lib.sh"

fail() {
  printf 'test_fresh_save_offline: FAIL: %s\n' "$*" >&2
  exit 1
}

pass() {
  printf 'test_fresh_save_offline: ok: %s\n' "$*" >&2
}

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

CACHE="$TMP/cache"
SAVES="$CACHE/saves"
mkdir -p "$SAVES"
printf 'dummy' >"$SAVES/agent.zip"
printf 'auto' >"$SAVES/_autosave1.zip"
printf 'keep' >"$SAVES/other.zip"
printf '12345\n' >"$CACHE/map-seed"   # ping seed sidecar (#703) — wipe must remove it

# Pick a free high port unlikely to have a listener.
TEST_PORT=37199
if factogent_rcon_appears_live 127.0.0.1 "$TEST_PORT"; then
  TEST_PORT=37201
fi
if factogent_rcon_appears_live 127.0.0.1 "$TEST_PORT"; then
  fail "could not find a free port for offline refuse test"
fi

FACTOGENT_CACHE="$CACHE" FACTOGENT_RCON_PORT="$TEST_PORT" "$RESET"
[[ ! -e "$SAVES/agent.zip" ]] || fail "agent.zip still present after wipe"
[[ ! -e "$SAVES/_autosave1.zip" ]] || fail "_autosave1.zip still present after wipe"
[[ -e "$SAVES/other.zip" ]] || fail "unrelated save was deleted"
[[ ! -e "$CACHE/map-seed" ]] || fail "map-seed sidecar still present after wipe (#703)"
pass "wipe deletes agent.zip + autosaves only (+ map-seed sidecar)"

# Live-refuse: keep a listener on TEST_PORT, assert reset exits non-zero and leaves files.
printf 'dummy' >"$SAVES/agent.zip"
printf 'auto' >"$SAVES/_autosave2.zip"
listener_pid=""
if command -v python3 >/dev/null 2>&1; then
  # Stay listening across probe connects (one-shot accept would free the port).
  python3 -c '
import socket, sys, time
port = int(sys.argv[1])
s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", port))
s.listen(5)
s.settimeout(0.2)
deadline = time.time() + 10
while time.time() < deadline:
    try:
        c, _ = s.accept()
        c.close()
    except socket.timeout:
        pass
s.close()
' "$TEST_PORT" >/dev/null 2>&1 &
  listener_pid=$!
else
  pass "skip live-refuse (no python3 listener)"
fi

if [[ -n "$listener_pid" ]]; then
  ready=0
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    if factogent_rcon_appears_live 127.0.0.1 "$TEST_PORT"; then
      ready=1
      break
    fi
    sleep 0.1
  done
  [[ "$ready" -eq 1 ]] || fail "listener never became reachable on ${TEST_PORT}"
  set +e
  FACTOGENT_CACHE="$CACHE" FACTOGENT_RCON_PORT="$TEST_PORT" "$RESET"
  rc=$?
  set -e
  kill "$listener_pid" >/dev/null 2>&1 || true
  wait "$listener_pid" 2>/dev/null || true
  [[ "$rc" -ne 0 ]] || fail "expected non-zero exit when RCON port answers"
  [[ -e "$SAVES/agent.zip" ]] || fail "agent.zip deleted despite live refuse"
  [[ -e "$SAVES/_autosave2.zip" ]] || fail "autosave deleted despite live refuse"
  pass "live RCON refuse leaves saves untouched (exit $rc)"
fi

pass "all checks passed"
