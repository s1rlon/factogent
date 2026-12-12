#!/usr/bin/env bash
# Offline test for compose/entrypoint.sh seed sidecar (#703). No Factorio and no
# docker required: a stub binary records argv, and every entrypoint path is
# env-overridable (FACTORIO_BIN / DATA_DIR / RUN_DATA_DIR / MAP_GEN_SETTINGS /
# SETTINGS_TEMPLATE / MOD_DIR), so the test stays in tmp dirs — the demo host and
# real volumes are never touched. Cases: A default create → sidecar 1111111111 /
# B explicit FACTOGENT_MAP_GEN_SEED=777 → sidecar 777 / C resume → sidecar
# unchanged / D play ignored: FACTOGENT_PLAY=1 still 1111111111 (compose is
# fixed-seed only — guards the no-play-mode boundary against future drift).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ENTRYPOINT="$SCRIPT_DIR/entrypoint.sh"

fail() {
  printf 'test_entrypoint_offline: FAIL: %s\n' "$*" >&2
  exit 1
}

pass() {
  printf 'test_entrypoint_offline: ok: %s\n' "$*" >&2
}

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# Shared fixtures: map-gen settings copy + minimal server-settings template.
MAPGEN="$TMP/map-gen-settings.dev.json"
cp "$SCRIPT_DIR/../map-gen-settings.dev.json" "$MAPGEN"
TEMPLATE="$TMP/server-settings.template.json"
printf '{"name":"factogent-compose-offline-test"}\n' >"$TEMPLATE"

CASE_NAME=""
# Fresh per-case dirs + a stub at $TMP/factorio-<case> that appends its argv
# (one line per invocation) to $TEST_RECORD and exits 0. The stub also serves
# the final --start-server exec, so entrypoint.sh completes. It does not
# materialize agent.zip — case C pre-places one instead.
setup_case() {
  CASE_NAME="$1"
  DATA_DIR_CASE="$TMP/data-$CASE_NAME"
  RUN_DIR_CASE="$TMP/run-data-$CASE_NAME"
  RECORD="$TMP/record-$CASE_NAME"
  : >"$RECORD"
  mkdir -p "$DATA_DIR_CASE/saves" "$RUN_DIR_CASE" "$TMP/mod-$CASE_NAME"
  cat >"$TMP/factorio-$CASE_NAME" <<'STUB'
#!/usr/bin/env bash
printf '%s\n' "$*" >>"${TEST_RECORD:?stub record file}"
exit 0
STUB
  chmod +x "$TMP/factorio-$CASE_NAME"
}

# Usage: run_entrypoint [ENV=VAL ...] — extra env for the case, then the script.
run_entrypoint() {
  TEST_RECORD="$RECORD" \
  FACTORIO_BIN="$TMP/factorio-$CASE_NAME" \
  DATA_DIR="$DATA_DIR_CASE" \
  MOD_DIR="$TMP/mod-$CASE_NAME" \
  MAP_GEN_SETTINGS="$MAPGEN" \
  SETTINGS_TEMPLATE="$TEMPLATE" \
  RUN_DATA_DIR="$RUN_DIR_CASE" \
    env "$@" "$ENTRYPOINT" 2>&1
}

sidecar() {
  cat "$RUN_DIR_CASE/map-seed" 2>/dev/null || true
}

# Case A: default create — fixed seed 1111111111 recorded in argv + sidecar.
setup_case default
out="$(run_entrypoint "$ENTRYPOINT")" || fail "case A: entrypoint.sh exited non-zero"
grep -q -- "--create" "$RECORD" || fail "case A: expected a --create invocation"
grep -q -- "--map-gen-seed 1111111111" "$RECORD" || fail "case A: recorded argv lacks --map-gen-seed 1111111111: $(cat "$RECORD")"
[[ "$(sidecar)" == "1111111111" ]] || fail "case A: sidecar map-seed != 1111111111: '$(sidecar)'"
pass "case A: default create records seed 1111111111 (+ sidecar)"

# Case B: explicit FACTOGENT_MAP_GEN_SEED wins and lands in the sidecar.
setup_case override
out="$(run_entrypoint FACTOGENT_MAP_GEN_SEED=777 "$ENTRYPOINT")" || fail "case B: exited non-zero"
grep -q -- "--map-gen-seed 777" "$RECORD" || fail "case B: recorded argv lacks --map-gen-seed 777: $(cat "$RECORD")"
[[ "$(sidecar)" == "777" ]] || fail "case B: sidecar map-seed != 777: '$(sidecar)'"
pass "case B: FACTOGENT_MAP_GEN_SEED=777 recorded (+ sidecar)"

# Case C: resume — pre-placed save means no --create; pre-existing sidecar is
# byte-identical afterwards (seed is baked into the map; create-only write).
setup_case resume
printf 'stub' >"$DATA_DIR_CASE/saves/agent.zip"
printf '987654321\n' >"$RUN_DIR_CASE/map-seed"
out="$(run_entrypoint "$ENTRYPOINT")" || fail "case C: exited non-zero"
if grep -q -- "--create" "$RECORD"; then
  fail "case C: --create ran despite existing save: $(cat "$RECORD")"
fi
grep -q -- "--start-server" "$RECORD" || fail "case C: expected --start-server exec: $(cat "$RECORD")"
[[ "$(sidecar)" == "987654321" ]] || fail "case C: resume rewrote sidecar map-seed: '$(sidecar)'"
pass "case C: resume untouched (sidecar unchanged)"

# Case D: play ignored — compose has NO play mode (#703 boundary guard): even
# with FACTOGENT_PLAY=1 the seed stays the fixed default.
setup_case play
out="$(run_entrypoint FACTOGENT_PLAY=1 "$ENTRYPOINT")" || fail "case D: exited non-zero"
grep -q -- "--map-gen-seed 1111111111" "$RECORD" || fail "case D: play mode changed the seed: $(cat "$RECORD")"
[[ "$(sidecar)" == "1111111111" ]] || fail "case D: sidecar map-seed != 1111111111 under FACTOGENT_PLAY=1: '$(sidecar)'"
pass "case D: FACTOGENT_PLAY=1 ignored — default seed 1111111111 (+ sidecar)"

pass "all checks passed"