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

# Version-pinned Factorio Lua API docs cache (#745): the two JSONs the offline
# QA helper (factorio-api/api_docs.py) reads. Best-effort — failure logs and
# continues. Deliberately placed BEFORE both early-exit paths below ("Factorio
# already present" and FACTORIO_SKIP_DOWNLOAD=1) so those paths still refresh
# the cache: the docs are pinned to $FACTORIO_VERSION and independent of the
# game archive SKIP_DOWNLOAD gates (Cloud QA parity — the cache must exist
# even when the tarball download is skipped or already installed).
DOCS_DIR="$CACHE/factorio-docs"

fetch_api_docs() {
  if ! mkdir -p "$DOCS_DIR"; then
    log "cannot create $DOCS_DIR; skipping docs cache fetch"
    return 0
  fi
  local sidecar="$DOCS_DIR/VERSION"
  if [[ -f "$sidecar" && "$(cat "$sidecar")" == "$FACTORIO_VERSION" ]] \
    && [[ -s "$DOCS_DIR/runtime-api.json" && -s "$DOCS_DIR/prototype-api.json" ]]; then
    log "docs cache up to date (Factorio $FACTORIO_VERSION)"
    return 0
  fi
  local base="https://lua-api.factorio.com/$FACTORIO_VERSION" f
  for f in runtime-api.json prototype-api.json; do
    if ! curl -fsSL --max-time 60 -o "$DOCS_DIR/$f.tmp" "$base/$f"; then
      log "docs fetch failed for $base/$f — continuing without cache refresh"
      rm -f "$DOCS_DIR/$f.tmp"
      return 0
    fi
    mv "$DOCS_DIR/$f.tmp" "$DOCS_DIR/$f"
  done
  printf '%s\n' "$FACTORIO_VERSION" >"$sidecar"
  log "docs cache fetched for Factorio $FACTORIO_VERSION"
}

fetch_api_docs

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
