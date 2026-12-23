# Staging: Optional top-down schematic PNG renderer (`observe_schematic`) (#736)

**Target ai-memory page:** `decisions/observe-schematic-png.md` (PM backport; staging detected by path pattern per the PM checklist).

## Decision

Add an opt-in, read-only MCP tool **`observe_schematic`** that returns a top-down **schematic PNG** of the charted `observe_map` window for vision-capable models (e.g. Grok / Qwen-VL), rendered by a **100% Python stdlib** rasterizer (`factorio-mcp/mcp_schematic.py`: `zlib` + `struct` + `base64` — zero Pillow/external deps):

- **Data source:** `remote.call("factogent", "observe_map", ...)` — reuses the #734 FoW-gated grid + legend, so `#736` adds **no duplicate Lua terrain scanner** and automatically inherits #66's 3-tier visibility (charted-only; uncharted `??` renders near-black `#141418`; no god-view).
- **Protocol:** MCP `content` = `{"type":"image","data":"<base64 PNG>","mimeType":"image/png"}` (spec `2024-11-05` / `2025-03-26`, matching `SUPPORTED_PROTOCOL_VERSIONS`) + a compact text legend (`center`/`radius`/`bounds`/`agent_tile`/`legend` rows with `unit_number`s) so the VLM has exact coordinates alongside the image and clients that drop image blocks degrade gracefully. New `image_tool_result(...)` helper in `mcp_actions.py`; dispatched by name in `server.py` (not an `ACTION_TOOL`); silent (read tool — not in `ANNOUNCE_TOOLS`).
- **Canvas:** `TILE_PX=16` + 24 px coordinate margin (radius 10 → 360×360; radius 16 → 552×552), subtle 1px tile gridlines, 3×5 bitmap-font x/y rulers (digits + `-`), same args/defaults/validation as `observe_map` (Lua-side).
- **Layers:** terrain walkable/water/cliff/tree/rock + per-ore tints (Fe/Cu/Co/St/Ur/Oi/Or); entity footprints with 1px dark border + white direction arrows (B/U/I from grid codes; miners from legend `direction`, one arrow per drill top-left cell); green port dots on connected `drop_target`, red on uncovered ground spill (`oo` / `drop_target == "ground"`, #732); yellow pile diamonds (`**`); cyan agent circle+crosshair (`@@`).
- **Reusable helper:** `render_schematic_png(map_payload) -> bytes` (deterministic; fixed zlib level) so `run-monitor/` or offline tests can rasterize fixture/live payloads directly. The run-monitor UI hookup stays a **separate follow-up PR** (plan out-of-scope).
- **Fail closed:** RCON / mod / render errors → standard text `tool_result(err, is_error=True)` — never a broken image block (`ERR_SCHEMATIC`).
- **Tier mapping (payload limit, flagged in PR #736):** the `observe_map` grid collapses charted+visible terrain into one code set, so the renderer dims **charted legend entities** (legend `visibility: "charted"` — the only per-element tier evidence) and keeps terrain bright; port dots reflect `drop_target` only (the legend carries no `pickup_target`).

## Why

Text-only models rasterize footprints/adjacency mentally; VLMs get spatial gestalt from an image at ~250–400 vision tokens for the default 360×360 window. Stdlib-only keeps the `factorio-mcp/` zero-dependency rule and works everywhere the server runs (LAN, CI, headless); `run-monitor/` reuse needs no Factorio GUI (`game.take_screenshot` does not work headless). Text-only models keep `observe_map` with zero image-token overhead.

## Consequences

- Agents should call `observe_schematic` only when the harness is vision-capable; otherwise `observe_map` (cheaper, exact). The companion text block makes coordinate/unit_number lookup possible even when image blocks are dropped.
- `render_schematic_png` is a public stdlib-only seam: run-monitor's live map tab (follow-up PR) imports it; changes to the `observe_map` payload schema must keep the renderer's fail-closed contract.
- Pins: MCP `SERVER_INFO` 0.3.112 → **0.3.113** (new tool); mod unchanged (no Lua change); `LIVE_TEST_COUNT` 79 → **80** (one live smoke, `live_tests/test_live_vision.py::test_observe_schematic_live`); README "Thirty-eight" → **"Thirty-nine"** tools.
- Player skills: **N/A** (plan #736) — `observe_schematic` is an opt-in multimodal representation of the same charted data; `player/`'s default local model is text-first and skills stay model-agnostic/how-only.