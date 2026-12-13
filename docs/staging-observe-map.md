# Staging: Compact 2D ASCII tile map tool (`observe_map`) (#734)

**Target ai-memory page:** `decisions/observe-map-ascii-grid.md` (PM backport from cloud git).

## Decision

Add a read-only Lua-rendered 2D ASCII tile map tool **`observe_map`** (`factorio-api/mod/factogent-api/observe_map.lua`, registered on `factogent` remote interface and in `factorio-mcp` `ACTION_TOOLS` with `readOnlyHint: True`):

- **Encoding:** 2 chars/tile with 1 space between columns (3-char column stride) and aligned `x`/`y` rulers. Coordinates in `[-9, 99]` render a compact 1-row `x` header; coordinates with `x <= -10` or `x >= 100` render vertical-digit `x` header rows so column alignment never drifts.
- **Bounds & defaults:** optional `x`/`y` pair (omit both → Clanker's current tile via find-only `agent.find_agent_character`; error `"no character"` if absent), `radius` default `10` (21×21), min `1`, clamped max `16` (33×33), `surface` default `"nauvis"`.
- **3-tier FoW (`#66`):** reuses per-call memoized `agent.chunk_visibility`:
  - `uncharted` → `??` (never leaks tiles/resources/entities).
  - `charted` (mapped-fog) → static terrain/ore/obstacles/buildings/ghosts only; hides `**` ground piles, moving non-player units, live `status`/`drop_target`, and live-only `oo`; marks `visibility: "charted"` on legend rows.
  - `visible` → full live detail including `**`, uncovered `oo` drill drop markers (overwritten by Layer 7 covering buildings/belts/chests), live `status`, and sparse `drop_target` (`{unit_number, name}` or `"ground"`, never `null`).
- **Legend:** deterministic top-left-to-bottom-right 2-char IDs (`M1`.., `F1`.., `A1`.., `C1`.., `L1`.., `P1`.., `Bo`, `Se`, `Op`, `Tu`, `Gh`, `E1`..), capped at `LEGEND_CAP = 60` (`legend_truncated`). Self-describing logistics (`B`/`U`/`I`+`^>v<`, `Pi`/`Pg`/`Sp`/`Wa`) stay off the legend to keep payloads small (~450–1100 tokens).

## Why

Flat JSON entity/tile lists from `observe` / `inspect_terrain` force LLMs to mentally rasterize footprints, adjacency, and uncovered drill drop tiles. Rendering the 2D grid directly in Lua keeps RCON to a single ~2–5 KB payload and gives text-only and multimodal agents immediate spatial gestalt within ~500–1000 tokens.

## Consequences

- Agents should prefer `observe_map` for 2D local layout, adjacency, water/cliff edges, and verifying drill drop coverage (`oo` vs `F1`/`C1`/`B>`), composing with `observe` for full entity/port fields and `place_preview` for engine placement checks.
- `world-state` remains typed over `observe` / `observe_counts` and does not parse ASCII grids.
