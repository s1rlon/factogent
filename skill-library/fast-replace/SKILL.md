---
name: fast-replace
description: DEFERRED — parameterized fast-replace how-skill (tip ids → one skill). Not playable until MCP place supports engine fast_replace; documents the gap honestly.
---

# Fast-replace (deferred)

**Status: deferred (#414).** Tip themes `fast-replace`, `fast-replace-direction`, `fast-replace-belt-splitter`, and `fast-replace-belt-underground` collapse into **one** parameterized skill (#182 / #299 / #375). This stub is **not** a playable how-procedure.

## Why deferred (MCP honesty)

Existing Factorio MCP **`place`** does **not** perform engine fast-replace:

- Mod `factorio-api` `place.lua` calls `surface.create_entity{…}` **without** `fast_replace = true` (Factorio defaults that flag to `false`).
- There is **no** MCP tool for `surface.can_fast_replace`.
- Engine `can_place_entity` with `build_check_type.manual` can still report placeable on a fast-replaceable footprint, while `create_entity` without `fast_replace` then fails → MCP `cannot place`. Do **not** treat `place_preview` green as “upgrade in place works.”

Until `place` (or a dedicated write) honestly simulates fast-replace and returns the replaced item to the agent inventory, **do not** teach agents to “fast-replace” via MCP.

## Do not fake it

| Anti-pattern | Why not |
|---|---|
| Label **`mine` then `place`** as fast-replace | Breaks connections, timing, and item return vs engine fast-replace; dishonest how |
| Invent `fast_replace` / rotate / pipette MCP verbs in this skill | Catalog forbids inventing tools in skill markdown |
| Ship per-tip or per-tier skill IDs | Violates #182 |

Empty-tile **`place`** of a new entity remains the normal path (see `belt-lanes-and-splitters`, `inserter-mechanics`, …). Upgrading or rotating an **occupied** tile in place stays blocked here.

## Intended skill (when unblocked)

When MCP `place` supports engine fast-replace (and ideally preview via `can_fast_replace` or an honest place-path note):

1. Parameterize by **replacement** item/entity `name` and live **`observe`** target position / facing — one skill for all compatible families, not four tip skills.
2. Cover shared mechanics only (surface-agnostic): replace-with-compatible-tier, same-entity direction change, belt↔splitter, belt↔underground where the engine allows.
3. How-only: procedure + MCP errors; no goals/strategy; paraphrase tips only (no control tokens / no locale dump).
4. Then add `player/opencode.jsonc` allowlist + a non-deferred README row.

## Memory

Do not store “fast-replace works via place” in player ai-memory. Re-check mod `place.lua` / MCP tool schema when unblocking. Never write into delivery `factogent`.
