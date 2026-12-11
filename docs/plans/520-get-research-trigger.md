# Plan: Expose `research_trigger` on MCP `get_research`

**GitHub issue:** [#520](https://github.com/s1rlon/factogent/issues/520)  
**After merge tip at plan author:** [#507](https://github.com/s1rlon/factogent/pull/507) @ `092f9c9` on `main`

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

| Queue | Role |
|---|---|
| **#520 (this plan)** | Small additive MCP/mod read. Label **`parallel`**. Do **not** steal `active-plan` if another slice holds it. |
| #235 | Already shipped — craft → production stats for `craft-item` unlocks. Unrelated to surfacing the trigger field. |

## Goal

Surface Factorio **2.1 / Space Age** `LuaTechnologyPrototype.research_trigger` on each MCP `get_research` tech row so agents can see trigger-based unlocks (type + item/entity/count as the engine exposes) without hardcoding vanilla tech trees. Done means: rows with a prototype trigger include optional `research_trigger`; pack-only techs omit it; mod **0.3.40** / MCP **0.3.36**; offline guard for a known trigger tech. **Agents do not merge.**

## Today on `main` (`092f9c9`)

| Piece | Behavior |
|---|---|
| Mod ([`info.json`](../../factorio-api/mod/factogent-api/info.json)) | **0.3.39** |
| MCP ([`mcp_constants.py`](../../factorio-mcp/mcp_constants.py)) | `SERVER_INFO` **0.3.35** |
| [`research.lua` `tech_row`](../../factorio-api/mod/factogent-api/research.lua) | Emits `name`, `prerequisites`, `science_cost`, status flags — **omits** `research_trigger` |
| Engine (2.1) | `tech.prototype.research_trigger` is a `ResearchTrigger?` (`craft-item`, `mine-entity`, `craft-fluid`, `send-item-to-orbit`, `capture-spawner`, `build-entity`, `create-space-platform`, `scripted`) |

## Contract (binding)

Additive only on matched tech rows:

1. Read `tech.prototype.research_trigger`. If nil / missing → **omit** the key (do not emit `null`).
2. Emit a JSON-safe object with at least `type` (string).
3. Copy engine fields when present and JSON-safe:
   - `craft-item` / `send-item-to-orbit`: `item` (string name from string or `ItemIDFilter.name`), optional `count` (number)
   - `mine-entity`: `entity` (string) and/or sorted `entities` (string array) as the runtime table exposes
   - `craft-fluid`: `fluid` (string), optional `amount` (number)
   - `capture-spawner` / `build-entity`: `entity` (string name from string or filter `.name`)
   - `create-space-platform` / `scripted`: `type` only (skip `LocalisedString` bodies)
4. Do **not** invent triggers, change filters, or cheat-set `researched`.
5. MCP empty-list normalization: if `research_trigger.entities` is Lua `{}`, normalize to `[]`.

### Versions

- Mod `info.json` **0.3.39 → 0.3.40**
- MCP `SERVER_INFO` **0.3.35 → 0.3.36** (offline pins via `version_pins()`)

## In scope

- Mod: serialize trigger in `tech_row`; bump **0.3.40**.
- MCP: tool description / `SERVER_INSTRUCTIONS` mention optional `research_trigger`; bump **0.3.36**; normalize `entities` if needed.
- Docs: [`docs/factorio-api.md`](../factorio-api.md) + [`factorio-mcp/README.md`](../../factorio-mcp/README.md) one clear mention.
- Tests:
  - **Offline:** Lua source guard (`prototype.research_trigger` / serialize path); extend `test_set_research_lua_contract` (or sibling); decode fixture with a trigger row (known tech shape: `automation-science-pack` → `craft-item` / `lab`).
  - **Live (`FACTOGENT_LIVE=1`, optional):** `get_research` `name=automation-science-pack` asserts `research_trigger.type == "craft-item"` and `item == "lab"`.
- Expected size: ≪ 200 lines net.

## Out of scope

- Changing `available`/`locked` semantics for trigger techs.
- Craft production-stat credit (shipped #235).
- New MCP tools; `set_research` behavior; skill rewrites (N/A below).

## Player skills

**N/A** — additive read field on an existing browse tool; how-skills already compose `get_research` for prereqs/science_cost. No new play mechanic or wrong how-instruction to fix. Follow-up only if QA finds skills that hardcode trigger chains instead of reading the field.

## Steps

1. Auditor **`Plan signoff: SIGNOFF`** on this plan (consultant asked for issue **and** fix in one pass — plan ships in the same implement PR; do not merge without signoff + different-agent review).
2. Implement `research_trigger` serialize in `tech_row`; bump mod/MCP; docs + offline (+ optional live) tests.
3. Open small `feat:` PR referencing #520. Different-agent review; consultant merges. Do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** before merge (note: concurrent plan+implement per consultant ask).
- [ ] Trigger techs expose optional `research_trigger` with `type` + item/entity/count as engine exposes; pack-only techs omit the key.
- [ ] Offline CI green; known trigger tech covered (`automation-science-pack` / craft-item `lab`).
- [ ] Mod **0.3.40** / MCP **0.3.36**; docs updated; ≪ 500 lines; agents do not merge.

## Risks / open questions

- Runtime `mine-entity` may expose `entities` (array) vs prototype-stage `entity` — serialize whatever the live table has; do not invent the other.
- `ItemIDFilter` / `EntityIDFilter` may be string or `{name,…}` — always emit a string `item`/`entity` name when resolvable.

## Durable why (staged for PM backport)

**Target page:** `decisions/get-research-trigger.md`

**Decision:** `get_research` tech rows include optional JSON-safe `research_trigger` from `LuaTechnologyPrototype.research_trigger`, omitted when absent.

**Why:** Space Age / 2.1 early unlocks are trigger-based; without the field agents must hardcode vanilla chains and miss planet-specific triggers.

**Consequences:** Implementors serialize type + item/entity/count; docs/skills keep composing `get_research`; no cheat unlocks.
