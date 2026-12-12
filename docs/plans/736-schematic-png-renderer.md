# Plan: Optional top-down schematic PNG renderer (`observe_schematic`) for multimodal models (reusable in `run-monitor/`)

**GitHub issue:** [#736](https://github.com/s1rlon/factogent/issues/736) (`enhancement, future`)  
**After merge:** [#742](https://github.com/s1rlon/factogent/pull/742) @ `0e5e712` on `main` (mod **0.3.71** / MCP **0.3.69**)

(No `**Status:**` line — lifecycle is Issue Status + `future` + auditor signoff.)

## Queue / dependency note

| Queue | Role |
|---|---|
| [#66](https://github.com/s1rlon/factogent/issues/66) | Current sole **`active-plan`** foundation (3-tier `agent.chunk_visibility`: `uncharted` / `charted` / `visible`; plan PR [#741](https://github.com/s1rlon/factogent/pull/741)). |
| [#734](https://github.com/s1rlon/factogent/issues/734) | **`parallel`** (`observe_map` Lua 2D tile/entity grid; plan PR [#740](https://github.com/s1rlon/factogent/pull/740)). **`#736` builds on `#734`** (reusing `observe_map`'s FoW-gated tile/entity data so `#736` requires no duplicate Lua terrain scanner and automatically inherits `#66`'s 3-tier visibility). |
| [#732](https://github.com/s1rlon/factogent/issues/732) | **`parallel`** (live `drop_target`/`pickup_target`; plan PR [#738](https://github.com/s1rlon/factogent/pull/738)). When present, port dots render green (connected) vs red (unconnected/ground spill). |
| **#736 (this plan)** | **`future`** — pure-Python stdlib PNG rasterizer in `factorio-mcp/mcp_schematic.py` + opt-in MCP tool `observe_schematic` returning an MCP `image/png` content block + compact text legend. |

## Goal

Provide an opt-in, headless-safe **top-down schematic PNG** MCP tool (`observe_schematic`) for vision-capable models (e.g. Grok, Qwen-VL) — implemented in **100% Python stdlib** (`zlib` + `struct` + `base64`, zero Pillow/external dependencies) so it works everywhere `factorio-mcp/` runs and can be reused directly by `run-monitor/` as a live map image without needing a Factorio GUI client. Text-only models continue using `observe_map` (#734) with zero image-token overhead. **No implement until auditor `Plan signoff: SIGNOFF` and dependencies (`#66`, `#734`) have landed. Agents do not merge.**

## Today on `main` (`0e5e712`)

| Surface | Today |
|---|---|
| [`factorio-mcp/server.py`](../../factorio-mcp/server.py) & [`mcp_actions.py`](../../factorio-mcp/mcp_actions.py) | `tool_result(text)` emits text-only content blocks (`{"content": [{"type": "text", "text": text}]}`); no `image` content block helper yet. |
| [`factorio-mcp/`](../../factorio-mcp/) | Strict **Python stdlib only** (`docs/architecture.md`). |
| [`run-monitor/`](../../run-monitor/) | Read-only stdlib Python + vanilla HTML/CSS/JS local dashboard (`serve.py`, `index.html`); no top-down map preview yet. |

## MCP protocol & Factorio API verification

- **MCP `tools/call` image content block** (MCP spec `2024-11-05` / `2025-03-26`, matching `SUPPORTED_PROTOCOL_VERSIONS` in `mcp_constants.py`):
  ```json
  {
    "content": [
      {"type": "image", "data": "<base64-png>", "mimeType": "image/png"},
      {"type": "text", "text": "<compact JSON bounds + legend>"}
    ],
    "isError": false
  }
  ```
- **No new Factorio Lua API calls required** beyond `#66` + `#734`: `observe_schematic` calls `remote.call("factogent", "observe_map", ...)` (reusing `#734`'s FoW-gated grid + legend) and rasterizes it in Python.

## Contract (binding)

### 1. Pure-Python stdlib PNG encoder & schematic rasterizer (`factorio-mcp/mcp_schematic.py`)

- **Zero third-party packages:** encode 24-bit RGB PNG via stdlib `struct` + `zlib` (`IHDR`, `IDAT`, `IEND` chunks with CRC32) and base64 via stdlib `base64`.
- **Canvas layout:**
  - `TILE_PX = 16` pixels per tile (configurable internally; e.g. `radius=10` → 21×21 tiles = `336×336` + 24px coordinate margins = `360×360` px, ~4–8 KB compressed PNG; `radius=16` → `552×552` px, ~10–15 KB).
  - Subtle 1px tile gridlines + crisp coordinate labels along top (`x`) and left (`y`) margins using a minimal built-in 3×5 pixel bitmap font (digits `0-9` and `-`).
- **Color & symbol layers (matching `#66` 3-tier visibility + `#734` grid):**
  - `"uncharted"` (`??`): solid near-black `#141418`.
  - `"charted"` (mapped-fog): rendered with darkened/desaturated palette (visually distinct from bright live-visible tiles, matching Factorio's map fog).
  - Terrain: walkable land `#2d3328`, water `#1f4e79`, cliff `#5c4632`, tree `#2e6b34`, rock `#6e6a63`.
  - Resources: distinct high-contrast tint per ore (`iron-ore` steel blue, `copper-ore` orange-copper, `coal` dark charcoal, `stone` tan, `uranium-ore` lime green, `crude-oil` magenta).
  - Entities: colored rectangles spanning exact tile footprints with 1px dark border + bold white directional triangle/arrow for belts (`B>`), inserters (`I>`), undergrounds (`U>`), and miners (`M1`).
  - **Port connection dots:** bright green dot on connected `drop_target` / `pickup_target` ports; bright red dot on uncovered ground-spill drill drop tiles (`oo` / `drop_target == null`).
  - **Ground piles (`**`):** yellow diamond/dot (only on `"visible"` tiles).
  - **Agent (`@@`):** bright cyan circle/crosshair for Clanker.
- **Public reusable helper:** `render_schematic_png(map_payload: dict) -> bytes` so `run-monitor/` (or offline tests) can import and render PNGs directly from fixture or live `observe_map` payloads.

### 2. MCP tool (`observe_schematic`)

Read-only (`annotations: {"readOnlyHint": True}`), dispatched in `server.py` / `mcp_actions.py` (`call_schematic_tool`):

```json
{
  "x": 10,
  "y": -4,
  "radius": 10,
  "surface": "nauvis"
}
```

- Same argument validation & defaults as `observe_map` (`x`/`y` optional pair defaulting to Clanker's tile; `radius` default `10`, clamped max `16`; `surface` default `"nauvis"`).
- Returns MCP `content` with:
  1. `{"type": "image", "data": "<base64>", "mimeType": "image/png"}`
  2. `{"type": "text", "text": "<compact JSON: center, radius, bounds, agent_tile, legend>"}` (so the VLM has exact coordinates & `unit_number`s alongside the image).
- On RCON / mod error: returns standard `tool_result(err, is_error=True)` (no broken image block).

### 3. Version pins

Bump MCP `SERVER_INFO` patch sequentially at implement time (no mod `info.json` bump needed if `#734`'s `observe_map` payload is already sufficient).

## In scope

- **MCP (`factorio-mcp/`):**
  - New `mcp_schematic.py`: stdlib PNG encoder (`_encode_png_rgb`), 3×5 bitmap font, top-down schematic rasterizer (`render_schematic_png(map_payload) -> bytes`), base64 helper.
  - `mcp_actions.py`: add `image_tool_result(...)` and `call_schematic_tool(arguments)` calling `observe_map` over RCON and rendering PNG.
  - `mcp_constants.py`: add `observe_schematic` schema to `TOOLS` (`readOnlyHint: True`), update `SERVER_INSTRUCTIONS` (note opt-in for vision-capable models; prefer `observe_map` for text-only models), bump `SERVER_INFO`.
  - `server.py`: dispatch `"observe_schematic"` → `call_schematic_tool`; update module docstring.
  - `README.md`: document `observe_schematic` and color legend.
- **Docs & staging:**
  - `docs/architecture.md` (note optional `observe_schematic` PNG tool for VLMs).
  - `docs/staging-observe-schematic.md` (cloud-staged Decision/Why/Consequences for PM backport).
- **Tests:**
  - New `factorio-mcp/test_schematic.py` (auto-discovered by Offline CI): verify valid PNG signature (`\x89PNG\r\n\x1a\n`), IHDR dimensions, CRC/zlib decompression round-trip, deterministic bytes on fixture `observe_map` payload, distinct pixel colors for fog/water/ore/entity/agent/red-port/green-port, and `server.py` `tools/call` returning valid `image` + `text` content blocks.
  - `factorio-mcp/test_offline.py`: schema/readOnlyHint guards.
  - `factorio-mcp/test_live.py`: live smoke (`FACTOGENT_LIVE=1`) verifying `observe_schematic` returns a valid base64 PNG from a live server.

Expected size: ~450–700 lines net — self-contained, zero external deps, fits in **one** reviewable PR (<1000 lines).

## Out of scope

- Wiring a live map tab into `run-monitor/serve.py` + `index.html` (keep `run-monitor/` UI integration as a small separate follow-up PR that imports `render_schematic_png` so this PR stays focused and under 1000 lines).
- Adding Pillow / Cairo / matplotlib / any third-party Python dependency.
- Capturing Factorio GUI screenshots (`game.take_screenshot` does not work headless).

## Player skills

**N/A —** `observe_schematic` is an opt-in multimodal representation of the same charted `observe_map` data (`#734`), intended for vision-capable models (e.g. Grok / Qwen-VL); `player/`'s default local model (Qwen4-35B-A3B) is text-first and uses `observe_map` (`skill-library/` stays model-agnostic and how-only without assuming image input). Brief mention in `mcp_constants.py` / `factorio-mcp/README.md` is sufficient.

## Steps

1. **Pure-Python rasterizer (`factorio-mcp/mcp_schematic.py`):** implement stdlib PNG encoder, 3×5 digit font, tile/entity/arrow/port-dot/fog renderer (`render_schematic_png`).
2. **MCP wiring (`mcp_actions.py`, `mcp_constants.py`, `server.py`):** add `image_tool_result`, `call_schematic_tool`, `observe_schematic` tool schema, dispatch, and `SERVER_INFO` bump.
3. **Docs:** update `factorio-mcp/README.md`, `docs/architecture.md`, and add `docs/staging-observe-schematic.md`.
4. **Tests:** add `factorio-mcp/test_schematic.py` (offline PNG/pixel/protocol tests), `test_offline.py` guards, and a `test_live.py` smoke test.

## Done when

- [ ] Offline CI green ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — `factorio-mcp` offline tests (including `test_schematic.py`), `world-state` tests, lint, and PR-size gate (<1000 net lines).
- [ ] `render_schematic_png` uses Python stdlib only (`zlib`/`struct`/`base64`), produces valid deterministic PNGs with coordinate rulers, terrain/ore/entity footprints, arrows, fog masking, and red/green port dots.
- [ ] `observe_schematic` returns a valid MCP `image/png` + compact `text` legend content array and fails closed on RCON/mod errors.
- [ ] Live `FACTOGENT_LIVE=1` smoke test decodes a valid PNG from a running headless Factorio server.
- [ ] `docs/staging-observe-schematic.md` staged.

## Risks / open questions

- **Dependency on `#734` (`observe_map`):** Wait until `#66` and `#734` merge before implementing `#736` so `mcp_schematic.py` consumes `#734`'s exact final `observe_map` JSON schema without churn.
- **Image token cost on VLMs:** Keep default `radius=10` (`360×360` px) so VLM vision encoders tile it into a single low-cost image tile (~250–400 tokens) rather than high-res multi-tile crops.
- **Client MCP image-block support:** Verify the target VLM harness (Grok CLI / OpenCode multimodal) forwards MCP `type: "image"` tool results to the model; the companion `text` block ensures graceful degradation if a client drops image blocks.
