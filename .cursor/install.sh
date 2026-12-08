#!/usr/bin/env bash
# Idempotent Cloud Build prep: host tools + optional Factorio headless under .cache/.
# Runs from the repo root after Cursor clones the tree. Does not start the game server.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CACHE="$ROOT/.cache"
FACTORIO_BIN="$CACHE/factorio/bin/x64/factorio"
# Keep in sync with docs/operations.md (verified build).
FACTORIO_VERSION="${FACTORIO_VERSION:-2.1.25}"
DOWNLOAD_URL="https://factorio.com/get-download/${FACTORIO_VERSION}/headless/linux64"

log() {
  printf 'cursor-install: %s\n' "$*" >&2
}

need_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    log "missing required command: $1"
    exit 1
  fi
}

need_cmd python3
need_cmd openssl
need_cmd curl
need_cmd tar
need_cmd xz

mkdir -p "$CACHE"

if [[ -x "$FACTORIO_BIN" ]]; then
  log "Factorio already present at $FACTORIO_BIN"
  exit 0
fi

if [[ "${FACTORIO_SKIP_DOWNLOAD:-}" == "1" ]]; then
  log "FACTORIO_SKIP_DOWNLOAD=1; leaving .cache/factorio unset"
  exit 0
fi

TMP="$(mktemp -d)"
cleanup() { rm -rf "$TMP"; }
trap cleanup EXIT

ARCHIVE="$TMP/factorio-headless.tar.xz"
log "downloading Factorio headless ${FACTORIO_VERSION}"

# Public headless build needs no account. Optional username/token if the
# operator prefers the authenticated get-download path (dashboard secrets).
if [[ -n "${FACTORIO_USERNAME:-}" && -n "${FACTORIO_TOKEN:-}" ]]; then
  curl -fsSL \
    --get "$DOWNLOAD_URL" \
    --data-urlencode "username=${FACTORIO_USERNAME}" \
    --data-urlencode "token=${FACTORIO_TOKEN}" \
    -o "$ARCHIVE"
else
  curl -fsSL "$DOWNLOAD_URL" -o "$ARCHIVE"
fi

tar -xJf "$ARCHIVE" -C "$CACHE"
if [[ ! -x "$FACTORIO_BIN" ]]; then
  log "extract succeeded but binary missing at $FACTORIO_BIN"
  exit 1
fi

log "Factorio ready at $FACTORIO_BIN"
