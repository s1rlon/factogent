#!/usr/bin/env bash
# Shared helpers for disposable QA/dev save wipe (#284).
# Sourced by reset-qa-world.sh and start-server.sh — not meant to be executed alone.
# shellcheck shell=bash

# Return 0 if something accepts TCP on host:port (treat as live RCON / Factorio).
# Conservative: any listener on the configured RCON port blocks wipe/FRESH_SAVE.
factogent_rcon_appears_live() {
  local host="${1:-127.0.0.1}"
  local port="${2:-27015}"
  # Bash /dev/tcp; timeout keeps a hung connect from stalling operators.
  if command -v timeout >/dev/null 2>&1; then
    timeout 1 bash -c "echo >/dev/tcp/${host}/${port}" >/dev/null 2>&1
  else
    bash -c "echo >/dev/tcp/${host}/${port}" >/dev/null 2>&1
  fi
}

# Delete agent.zip and _autosave*.zip under saves_dir. Paths must be under a
# repo-relative .cache (or FACTOGENT_CACHE) — never print secrets.
factogent_delete_disposable_saves() {
  local saves_dir="$1"
  local save_zip="$2"
  local f
  mkdir -p "$saves_dir"
  if [[ -e "$save_zip" ]]; then
    rm -f -- "$save_zip"
  fi
  shopt -s nullglob
  for f in "$saves_dir"/_autosave*.zip; do
    rm -f -- "$f"
  done
  shopt -u nullglob
}
