# Plan: MCP machine inventory insert / take / read

**GitHub issue:** [#135](https://github.com/s1rlon/factogent/issues/135)
**After merge:** [#160](https://github.com/s1rlon/factogent/pull/160) plan on `main` @ `dc59c79` (tree baseline still mod **0.3.6** / ten MCP tools from [#158](https://github.com/s1rlon/factogent/pull/158) @ `7e70546`). Prior character inventory: [#105](https://github.com/s1rlon/factogent/issues/105) `get_inventory`. **Enables** [#10](https://github.com/s1rlon/factogent/issues/10) (burner skills consume these primitives; do **not** implement #10 here).
**Amend:** Addresses auditor [#161](https://github.com/s1rlon/factogent/issues/161) / signoff [#162](https://github.com/s1rlon/factogent/issues/162) (`REQUEST CHANGES`) — module inventory **explicitly out of scope**; follow-up [#163](https://github.com/s1rlon/factogent/issues/163).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Add three Factorio MCP tools so the mod-managed agent character can **insert** items into a reachable machine inventory, **take** items out into character main, and **read** that machine’s inventories — enough for a no-raw-RCON path that fuels a **burner mining drill** and loads/unloads a **stone furnace** (ore + fuel in, plates out). Done means: `tools/list` exposes the three tools; live/offline tests prove fuel + furnace round-trip without `/c` inventory cheats in the player path; docs teach `get_inventory` (character) vs machine tools. **Agents do not merge.**

## Today on `main` (`dc59c79`; feature baseline `7e70546`)

| Piece | Behavior |
|---|---|
| Mod version ([`info.json`](../../factorio-api/mod/factogent-api/info.json)) | **0.3.6** |
| MCP tools ([`mcp_constants.py`](../../factorio-mcp/mcp_constants.py)) | ten, order `ping, get_state, get_inventory, observe_counts, observe, place, mine, craft, move, get_craft_queue`; `SERVER_INFO` **0.3.3** |
| Character inventory | [`inventory.lua`](../../factorio-api/mod/factogent-api/inventory.lua) / MCP `get_inventory` — full five character inventories; **no** entity/machine path |
| Place / mine | [`place.lua`](../../factorio-api/mod/factogent-api/place.lua) spends main inventory; [`mine.lua`](../../factorio-api/mod/factogent-api/mine.lua) finds nearest target in `util.MINE_RADIUS`, requires `character.can_reach_entity` else `out of range`; never hijacks observer |
| Freeplay starters ([#102](https://github.com/s1rlon/factogent/issues/102)) | burner drill + stone furnace + iron plate on create — place works; **cannot fuel/load** without this slice |
| Live join-and-watch | Furnace + burner drill already placed via MCP; blocked on machine insert |

## Contract (binding for implementor)

### Shared entity resolution (all three tools)

1. Resolve `surface` via `util.resolve_surface` (default nauvis).
2. Agent force is always `"player"` (`util.resolve_force("player")`).
3. **Writes (`insert` / `take`):** `agent.ensure_agent_character(surface, force)` (same as place/mine). **Read (`get_entity_inventory`):** `agent.find_agent_character` only — **never spawn** (same as `get_inventory`).
4. Find target entity nearest to `(x, y)` within **`util.MINE_RADIUS`** (same area style as `mine.find_mine_target`). Optional `name` string filters by prototype name. Skip invalid ents and `character`. Prefer entities that expose at least one of fuel / input / output inventories (below); if none in range → `no entity`.
5. **Ownership:** `entity.force == character.force` (player). Otherwise `wrong force` (do not touch observer-owned or enemy machines).
6. **Reach (insert / take / read):** `character.can_reach_entity(entity)` else `out of range`. Require reach on **all three** tools for consistency with hand interaction so the player must `move` first (compose `move` then read/insert/take; **no** nested `move` arg). Do not treat read as observe-like unlimited range.
7. No teleport; no free items; no observer hijack.

### Inventory keys (stable MCP names → Factorio 2.1)

| MCP `inventory` | Resolve |
|---|---|
| `fuel` | `entity.get_fuel_inventory()` |
| `input` | `entity.get_inventory(defines.inventory.crafter_input)` (stone-furnace ore; also assemblers later) |
| `output` | Prefer `entity.get_output_inventory()`; if nil, try `defines.inventory.crafter_output`, then `defines.inventory.chest` (burner drill buffer) |

Missing / nil Lua inventory for the requested key → `no inventory`. Unknown `inventory` string → `bad arguments`.

**Module inventory is explicitly out of scope for #135** (see Out of scope + Follow-ups [#163](https://github.com/s1rlon/factogent/issues/163)). Do **not** add MCP key `module`, call `get_module_inventory()`, or return a `module` entry from `get_entity_inventory` in this slice. Burner drill / stone furnace have no module slots; keep the PR on `fuel` / `input` / `output` only.

**Early-game mapping (must work):**

| Machine | fuel | input | output |
|---|---|---|---|
| `burner-mining-drill` | wood/coal/… | n/a (`no inventory` if requested) | mined ore buffer |
| `stone-furnace` | wood/coal/… | ore | plates |

Generalize to any entity where those Factorio APIs return a non-nil inventory (chests via `chest` only if exposed as `output` through `get_output_inventory` / `chest`). **Do not** invent a fourth MCP key (`module` or otherwise) in this slice — that is [#163](https://github.com/s1rlon/factogent/issues/163).

### `insert` (write)

**MCP / remote:** `factogent.insert` / tool `insert` (not readOnly).

| Arg | Semantics |
|---|---|
| `x`, `y` | required numbers |
| `item` | required prototype name |
| `inventory` | required: `fuel` \| `input` \| `output` |
| `count` | optional positive int, default **1**, hard max **1000** |
| `name` | optional entity name filter |
| `surface` | optional |

Flow: resolve entity → reach → remove `count` of `item` from **character main** (fail `missing items` if short; rollback if partial) → `inv.insert({name, count})` → if inserted `< count`, put remainder back into character and return `cannot insert` (full / filtered / wrong slot). Success JSON:

```json
{
  "ok": true,
  "name": "stone-furnace",
  "position": {"x": 1.5, "y": 2.5},
  "unit_number": 42,
  "inventory": "fuel",
  "item": "coal",
  "count": 5,
  "agent_inventory": { "...capped summary..." }
}
```

Echo capped `agent.inventory_summary(character)` as `agent_inventory` (same shape as place/mine results — keep the field name distinct from the machine `inventory` key string).

### `take` (write)

**MCP / remote:** `factogent.take` / tool `take`.

Args identical to `insert` (`item`, `inventory`, `count`, …). Flow: resolve → reach → require machine inv has ≥ `count` of `item` else `missing items` → `inv.remove` then character main `insert`; if character cannot accept full count, put items back into the machine and return `cannot insert`. Success mirrors `insert` (actual moved `count`, capped `agent_inventory`).

### `get_entity_inventory` (read)

**MCP / remote:** `factogent.get_entity_inventory` / tool `get_entity_inventory`, `readOnlyHint: true`.

| Arg | Semantics |
|---|---|
| `x`, `y` | required |
| `name` | optional entity filter |
| `surface` | optional |

No `inventory` arg — return **every** of `fuel` / `input` / `output` that resolves non-nil. **Never** include `module` / `get_module_inventory()` here (#163). Each present key uses the same completeness object as character `get_inventory`:

`{slots, free_slots, distinct, count, items:[{name, count, quality?}]}`  
(`quality` only when not `"normal"`; sorted by name then quality; empty `items` → Lua `{}` normalized to `[]` in MCP).

```json
{
  "ok": true,
  "name": "stone-furnace",
  "position": {"x": 1.5, "y": 2.5},
  "unit_number": 42,
  "tick": 12345,
  "inventories": {
    "fuel":   {"slots": 1, "free_slots": 0, "distinct": 1, "count": 5, "items": [{"name": "coal", "count": 5}]},
    "input":  {"slots": 1, "free_slots": 1, "distinct": 0, "count": 0, "items": []},
    "output": {"slots": 1, "free_slots": 1, "distinct": 0, "count": 0, "items": []}
  }
}
```

Omit keys whose Lua inventory is nil (burner drill has no `input`). MCP decoder: for each **present** key, enforce `len(items)==distinct` and `sum(counts)==count`; mismatch → `inventory incomplete`. Missing character → `no agent character` (find-only).

### Errors (fixed strings)

| Error | When |
|---|---|
| `bad arguments` | schema / types / unknown `inventory` key / non-positive `count` |
| `no agent character` | read path, character missing |
| `no entity` | nothing suitable at `(x,y)` |
| `wrong force` | entity force ≠ agent force |
| `out of range` | `can_reach_entity` false |
| `no inventory` | requested / all keys nil for that entity |
| `missing items` | character (insert) or machine (take) lacks count |
| `cannot insert` | target inventory rejects / character main full on take |
| `inventory incomplete` | MCP-only decode proof failure on read |
| `entity inventory error` | Lua `pcall` failure on these remotes |

## In scope

- **New mod module** `factorio-api/mod/factogent-api/entity_inventory.lua` (create in this feature PR; ~150–200 lines): shared resolve + `insert` / `take` / `get` runners; inventory key map above; reuse or lightly extract `full_contents` (prefer extract `util.inventory_contents(inv)` used by both `inventory.lua` and this module — tiny shared helper, no megafile).
- **`control.lua`:** register `insert`, `take`, `get_entity_inventory` with `pcall` → `entity inventory error` on panic.
- **Mod version:** `info.json` **0.3.6 → 0.3.7**.
- **`factorio-mcp/`:**
  - `mcp_constants.py`: three `TOOLS` entries (writes after `place` or beside other writes; read after `get_inventory`); add to `ACTION_TOOLS` for `insert`/`take`/`get_entity_inventory` **or** explicit branches like `get_inventory` if decode differs — prefer **`call_action_tool` for insert/take** (shared `_parse_ok_envelope`) and a **dedicated decode** for `get_entity_inventory` completeness (mirror `decode_inventory_result` but for dynamic fuel/input/output keys). Bump `SERVER_INFO` **0.3.3 → 0.3.4**. Update `SERVER_INSTRUCTIONS` (machine fuel/load/unload; prefer these over raw RCON).
  - `server.py`: routes + docstring tool list (thirteen tools).
  - Offline tests: tool list / schemas (`inventory` enum, `additionalProperties: false`); closed-port no password leak; decoder unit tests (`{}`→`[]`, completeness mismatch → `inventory incomplete`); Lua source guards (`can_reach_entity`, no teleport, `get_fuel_inventory` / `crafter_input`, find-only on read); version assert **0.3.7**.
  - Live tests (`FACTOGENT_LIVE=1`): place or use starters → `insert` coal into burner drill `fuel` + furnace `fuel`; `insert` iron-ore into furnace `input`; wait/smelt or fixture plates into `output` then `take` plates; `get_entity_inventory` shows stacks; far entity → `out of range`; wrong `inventory` on drill input → `no inventory`; missing character on read → `no agent character` / no spawn. Map-tolerant; no Cloud Factorio MCP / RCON leak.
- **Docs:** `docs/factorio-api.md` (all **v0.3.7** markers + three remotes); `factorio-mcp/README.md` (thirteen tools, errors, v0.3.7); `player/instructions.md` (fuel/load/unload via insert/take; read machine with `get_entity_inventory`; character still `get_inventory`); `docs/architecture.md` current-tools sentence only.
- **Why one reviewable PR:** one domain Lua module + three remotes + three MCP tools + tests + doc lines. Expected **≈ 400–550 lines net** (production ≪ 250). No skills, no observe changes, no logistics.

## Out of scope

- **Machine module inventory** — MCP key `module`, `entity.get_module_inventory()` / crafter module defines, and any insert/take/read of module slots. Tracked as follow-up [#163](https://github.com/s1rlon/factogent/issues/163) (auditor [#161](https://github.com/s1rlon/factogent/issues/161) / signoff [#162](https://github.com/s1rlon/factogent/issues/162); consultant: not on critical path for burner drill + stone furnace).
- **[#10](https://github.com/s1rlon/factogent/issues/10) burner-path skills / policy** — consumes these tools later; not this PR.
- Logistics / construction bots / requester chests as a network.
- Blueprint paste ([#96](https://github.com/s1rlon/factogent/issues/96)).
- Character `get_inventory` changes ([#105](https://github.com/s1rlon/factogent/issues/105) shipped).
- Craftable listing ([#134](https://github.com/s1rlon/factogent/issues/134)).
- Setting furnace/assembler **recipes**, circuits, wires, filters, trash slots as first-class tools (distinct from module *inventory* slots — those are [#163](https://github.com/s1rlon/factogent/issues/163)).
- Nested `move` on insert/take (compose standalone `move`).
- Quality-aware insert/take args (normal-quality early game; read may still echo non-normal `quality` if present).
- Vehicle / armor-grid / character inventories via these tools.
- Closing or re-planning [#100](https://github.com/s1rlon/factogent/issues/100) beyond clearing `active-plan` (feature already on `main`).
- Merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Extract or copy `full_contents` → implement `entity_inventory.lua` (resolve, key map, insert/take/get) per Contract.
3. Register remotes in `control.lua`; bump `info.json` **0.3.6 → 0.3.7**.
4. MCP: tool schemas + ACTION/read routing + `get_entity_inventory` decoder; `SERVER_INFO` **0.3.4**; instructions.
5. Offline tests (list, schemas, decode, Lua guards, version **0.3.7**).
6. Live tests: burner drill fuel + stone furnace fuel/input/output take; error cases.
7. Docs: factorio-api / MCP README / player instructions / architecture tool list → **v0.3.7** / thirteen tools.
8. Open small `feat:` PR referencing #135. Different-agent review; consultant merges. Do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] `tools/list` includes `insert`, `take`, `get_entity_inventory` (thirteen tools total); readOnly only on `get_entity_inventory`; schemas reject unknown keys / bad `inventory`.
- [ ] MCP-only path can fuel a burner drill and load a stone furnace (ore + fuel) then take plates (or fixture-equivalent output) without raw RCON in the player path.
- [ ] Reach / force / missing-items / no-inventory / cannot-insert errors match the table; read never spawns the character.
- [ ] `info.json` **0.3.7**; docs markers **v0.3.7**; `SERVER_INFO` **0.3.4**; offline version assert updated.
- [ ] Offline + live coverage above; no Cloud Factorio MCP / private RCON leak; feature PR stays reviewable (≪ 500–600 lines net preferred); conventional commits; agents do not merge.

## Follow-ups

- [#163](https://github.com/s1rlon/factogent/issues/163) — **module inventory** MCP `module` key (`get_module_inventory` / crafter modules) for insert/take/read on module-capable machines. **Required** deferred work from audit [#161](https://github.com/s1rlon/factogent/issues/161); not implemented in #135.
- [#10](https://github.com/s1rlon/factogent/issues/10) burner skills / player procedures calling `insert` / `take` / `get_entity_inventory` (+ existing place/mine/craft).
- Optional later: chests as explicit `chest` key; recipe set; quality args; assembling-machine full loop (beyond module slots).

## Risks / open questions

- **Drill output define:** prefer `get_output_inventory()` then `crafter_output` / `chest` — live test must prove burner drill buffer works; if engine returns unexpected nil, fix mapping in the same PR (still one inventory key: `output`).
- **Partial stack / filtered slots:** furnace fuel rejects ore — must surface `cannot insert`, not silent zero.
- **Count cap 1000:** keeps RCON args bounded; skills can loop if ever needed.
- **Modules:** closed for this plan — OOS + [#163](https://github.com/s1rlon/factogent/issues/163); implementors must not sneak in `module` / `get_module_inventory`.
- **Issue Status / labels:** `#135` remains `Todo` + sole `active-plan` (re-audit after this amend; no feature coding until `SIGNOFF`).

## Durable why (staged for PM backport)

**Target page:** `decisions/play-loop-machine-inventory-before-burner-skills.md` (also staged on [#135](https://github.com/s1rlon/factogent/issues/135#issuecomment-7566356586)).

**Decision:** Next sequenced play-loop slice after observe redesign is **machine inventory MCP primitives** (#135), not burner skills (#10).

**Why:** Placed burner machines are dead without insert/take/read; skills cannot complete the early economy on place/mine/craft alone. One reviewable primitive PR unblocks join-and-watch and #10.

**Consequences:** #10 stays open and waits; #135 holds `active-plan`; parallel infra does not steal that slot.
