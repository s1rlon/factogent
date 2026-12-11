# Staging: cliff visibility via MCP

**Issue:** [#630](https://github.com/s1rlon/factogent/issues/630)  
**Plan:** [`plans/630-cliff-visibility.md`](plans/630-cliff-visibility.md)  
**Cloud → PM backport target:** `decisions/cliff-visibility.md` (or similar) when local memory is reachable.

## Decision

Factorio cliffs are **entities** (`type=cliff`), not tiles named `"cliff"`. MCP **`inspect_terrain.flags.cliff`** (and a capped **`cliffs`** sample) must reflect **charted cliff entities** under the same FoW gate as tiles. Agents find cliffs with **`observe` / `find_nearest` `type=cliff`** (not `name=cliff`, not `force=player`). Prefer this API/MCP truth over skill-only name heuristics.

## Why

Tile-only inspect reported walkable grass with `flags.cliff=false` while RCON showed cliffs in r12 (1000-tile QA / #630). Skills taught `flags.cliff` as a first-class oracle; the flag was a tile-name substring that almost never matches real cliffs. Agents walked into cliff pockets blind.

## Consequences

- Implement PR updates mod `inspect_terrain` + docs/skills; soft-brick / pathfinder escape stays a follow-on.
- [#535](https://github.com/s1rlon/factogent/issues/535) skill-heuristic wording is superseded in spirit by entity SoT — PM triage/close after ship.
- Do not fold general entity collision (rocks #603) into `walkable`/`blocked` in the same slice.
