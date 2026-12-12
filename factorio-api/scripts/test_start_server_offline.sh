#!/usr/bin/env bash
# Offline test for start-server.sh map-seed modes (#698) + ping seed sidecar (#703).
# No Factorio required: a stub binary records argv, and FACTOGENT_ROOT /
# FACTOGENT_CACHE keep the test off the real .cache/ save and map-gen settings.
# Cases: A QA regression (fixed 284042001) / B play-mode randomness / C env
# precedence / D resume untouched — A/B/C also assert $CACHE/map-seed equals the
# resolved seed; D asserts a pre-existing sidecar is byte-identical after resume.
# FACTOGENT_FRESH_SAVE stays unset so the RCON-refuse path is not exercised.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
START_SERVER="$SCRIPT_DIR/start-server.sh"

fail() {
  printf 'test_start_server_offline: FAIL: %s\n' "$*" >&2
  exit 1
}

pass() {
  printf 'test_start_server_offline: ok: %s\n' "$*" >&2
}

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

ROOT="$TMP/root"
mkdir -p "$ROOT/factorio-api"
cp "$SCRIPT_DIR/../map-gen-settings.dev.json" "$ROOT/factorio-api/map-gen-settings.dev.json"

# Fresh per-case cache with a stub at $CACHE/factorio/bin/x64/factorio that
# appends its argv (one line per invocation) to $TEST_RECORD and exits 0. The
# stub also serves the final --start-server exec, so start-server.sh completes.
# It does not materialize agent.zip — case D pre-places one instead.
setup_case() {
  local name="$1"
  CACHE_DIR="$TMP/cache-$name"
  RECORD="$TMP/record-$name"
  : >"$RECORD"
  mkdir -p "$CACHE_DIR/factorio/bin/x64"
  cat >"$CACHE_DIR/factorio/bin/x64/factorio" <<'STUB'
#!/usr/bin/env bash
printf '%s\n' "$*" >>"${TEST_RECORD:?stub record file}"
exit 0
STUB
  chmod +x "$CACHE_DIR/factorio/bin/x64/factorio"
}

# Usage: run_start [ENV=VAL ...] — extra env for the case, then the script.
run_start() {
  TEST_RECORD="$RECORD" FACTOGENT_ROOT="$ROOT" FACTOGENT_CACHE="$CACHE_DIR" \
    env "$@" 2>&1
}

# Case A: QA regression — default run still creates with fixed seed 284042001.
setup_case qa
out="$(run_start "$START_SERVER")" || fail "case A: start-server.sh exited non-zero"
grep -q -- "--create" "$RECORD" || fail "case A: expected a --create invocation"
grep -q -- "--map-gen-seed 284042001" "$RECORD" || fail "case A: recorded argv lacks --map-gen-seed 284042001: $(cat "$RECORD")"
grep -q "284042001" <<<"$out" || fail "case A: stderr lacks 284042001"
[[ "$(cat "$CACHE_DIR/map-seed")" == "284042001" ]] || fail "case A: sidecar map-seed != 284042001: $(cat "$CACHE_DIR/map-seed" 2>/dev/null)"
pass "case A: default create keeps seed 284042001 (+ sidecar)"

# Case B: play mode — FACTOGENT_PLAY=1 creates with a random seed in
# [2, 2^31-1], logged to stderr; two creates differ (stub leaves no agent.zip,
# so the second run also takes the create branch).
setup_case play
out="$(run_start FACTOGENT_PLAY=1 "$START_SERVER")" || fail "case B: first run exited non-zero"
seed1="$(sed -n 's/.*--map-gen-seed \([0-9]\+\).*/\1/p' "$RECORD" | head -n1)"
[[ "$seed1" =~ ^[0-9]+$ ]] || fail "case B: seed is not an integer: '$seed1' (record: $(cat "$RECORD"))"
(( seed1 >= 2 && seed1 <= 2147483647 )) || fail "case B: seed $seed1 outside [2, 2^31-1]"
(( seed1 != 284042001 )) || fail "case B: seed equals QA default 284042001"
grep -q "random seed=$seed1" <<<"$out" || fail "case B: seed $seed1 not logged to stderr"
grep -q -- "--create" "$RECORD" || fail "case B: expected a --create invocation"
[[ "$(cat "$CACHE_DIR/map-seed")" == "$seed1" ]] || fail "case B: sidecar map-seed != $seed1: $(cat "$CACHE_DIR/map-seed" 2>/dev/null)"
out="$(run_start FACTOGENT_PLAY=1 "$START_SERVER")" || fail "case B: second run exited non-zero"
seed2="$(sed -n 's/.*--map-gen-seed \([0-9]\+\).*/\1/p' "$RECORD" | tail -n1)"
[[ "$seed2" =~ ^[0-9]+$ ]] || fail "case B: second seed is not an integer: '$seed2'"
(( seed2 != seed1 )) || fail "case B: two creates reused seed $seed1"
[[ "$(cat "$CACHE_DIR/map-seed")" == "$seed2" ]] || fail "case B: sidecar map-seed != $seed2 after second create: $(cat "$CACHE_DIR/map-seed" 2>/dev/null)"
pass "case B: play mode creates with fresh random seeds ($seed1, $seed2) (+ sidecar tracks)"

# Case C: precedence — explicit FACTOGENT_MAP_GEN_SEED wins over play mode.
setup_case precedence
out="$(run_start FACTOGENT_PLAY=1 FACTOGENT_MAP_GEN_SEED=777 "$START_SERVER")" || fail "case C: exited non-zero"
grep -q -- "--map-gen-seed 777" "$RECORD" || fail "case C: recorded argv lacks --map-gen-seed 777: $(cat "$RECORD")"
grep -q "seed=777" <<<"$out" || fail "case C: seed 777 not logged"
[[ "$(cat "$CACHE_DIR/map-seed")" == "777" ]] || fail "case C: sidecar map-seed != 777: $(cat "$CACHE_DIR/map-seed" 2>/dev/null)"
pass "case C: explicit FACTOGENT_MAP_GEN_SEED=777 wins over play mode (+ sidecar)"

# Case D: resume — existing save means no --create, even in play mode, and a
# pre-existing sidecar stays byte-identical (#703: resume never rewrites).
setup_case resume
mkdir -p "$CACHE_DIR/saves"
printf 'stub' >"$CACHE_DIR/saves/agent.zip"
printf '987654321\n' >"$CACHE_DIR/map-seed"
out="$(run_start FACTOGENT_PLAY=1 "$START_SERVER")" || fail "case D: exited non-zero"
if grep -q -- "--create" "$RECORD"; then
  fail "case D: --create ran despite existing save: $(cat "$RECORD")"
fi
grep -q -- "--start-server" "$RECORD" || fail "case D: expected --start-server exec: $(cat "$RECORD")"
grep -q "using existing save" <<<"$out" || fail "case D: resume log line missing"
[[ "$(cat "$CACHE_DIR/map-seed")" == "987654321" ]] || fail "case D: resume rewrote sidecar map-seed: $(cat "$CACHE_DIR/map-seed")"
pass "case D: resume untouched in play mode (sidecar unchanged)"

pass "all checks passed"