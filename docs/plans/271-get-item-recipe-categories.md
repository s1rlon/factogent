# Plan: Fix `get_item` Factorio 2.1 recipe `categories`

**GitHub issue:** [#271](https://github.com/s1rlon/factogent/issues/271)
**After merge:** [#265](https://github.com/s1rlon/factogent/pull/265) @ `0874575` (`get_item` / #258). SIGNOFF [#264](https://github.com/s1rlon/factogent/issues/264) consumed. Related deferred: [#253](https://github.com/s1rlon/factogent/issues/253) `set_recipe`, [#254](https://github.com/s1rlon/factogent/issues/254) rotate/pickup.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#271](https://github.com/s1rlon/factogent/issues/271) the sole `active-plan`.** Clear `active-plan` from every other Issue (including closed [#258](https://github.com/s1rlon/factogent/issues/258)). Do **not** fold [#253](https://github.com/s1rlon/factogent/issues/253) / [#254](https://github.com/s1rlon/factogent/issues/254) into this hotfix PR.

| Queue | Why separate |
|---|---|
| **#271 (this plan)** | Critical path: live `get_item` is totally broken on Factorio 2.1 — every call → opaque `bad arguments` |
| #253 | `set_recipe` — next feature after catalog works |
| #254 | Rotate / ground pickup — parallel-friendly after #253 |

## Goal

Restore the shipped read-only **`get_item`** catalog on Factorio **2.1** so MCP/`factogent.get_item` returns real rows again (filters, `unlock_path`, ingredients, `place_cost` / `hand_craftable`, `placeable` via `place_result.name`). Done means: stop reading removed `LuaRecipePrototype.category`; keep a stable recipe payload field; offline + **live** gates catch this class of 2.1 API drift; docs one-liner if the field shape changes. **Agents do not merge.**

## Today on `main` (`0874575`)

| Piece | Behavior |
|---|---|
| Mod ([`info.json`](../../factorio-api/mod/factogent-api/info.json)) | **0.3.17** — `item.lua` + `factogent.get_item` present |
| MCP ([`mcp_constants.py`](../../factorio-mcp/mcp_constants.py)) | **0.3.14** — `get_item` in `TOOLS` / `ACTION_TOOLS` |
| Live (2.1.25) | **Every** `get_item` call fails with `bad arguments` (RCON remote and MCP) |
| Root cause | [`item.lua`](../../factorio-api/mod/factogent-api/item.lua) recipe payload sets `category = proto.category`. Factorio **2.1** removed `LuaRecipePrototype.category` in favor of **`categories`** (e.g. `iron-gear-wheel` → `["crafting"]`). `control.lua` `pcall` maps the throw to opaque `bad arguments` |
| Still OK | `craft.lua` uses `proto.has_category` (safe). Standalone `item.place_result.name` userdata read works when probed outside `get_item` |
| Offline | Schema / fixture / static Lua guards pass — they never execute recipe prototypes inside Factorio, so this 2.1 key removal was invisible |

### Root cause (binding)

Payload field access uses a **1.1-era single `category` key** that no longer exists on 2.1 recipe prototypes. Not an MCP arg bug; not filter logic; the whole tool aborts before returning rows.

## Contract (binding for implementor)

### 1. Recipe category field on each `recipes[]` row

| Field | Rule |
|---|---|
| Keep key name | **`category`** (string) — matches [#258](https://github.com/s1rlon/factogent/issues/258) / plan example and existing offline fixtures |
| Source | Read **`proto.categories`** (2.1). Never read `proto.category` |
| Value | Deterministic primary: prefer `"crafting"` if present in `categories`; else the lexicographically first category string; else `null` / omit if the table is empty |
| Optional extra | Do **not** add a `categories[]` array in this hotfix unless offline fixtures already require it — keep the PR tiny |

`hand-craftable` continues to use `proto.has_category` + default `character` crafting categories (unchanged; already 2.1-safe).

### 2. Errors

Do **not** broaden the `pcall` → `bad arguments` mapping as the fix. Fix the prototype access so `item.get` returns success rows. Stable error strings stay `bad arguments` / `unknown item` for real arg/unknown cases only.

### 3. Versions / docs

- Mod `info.json`: **0.3.17 → 0.3.18**
- MCP `SERVER_INFO`: **0.3.14 → 0.3.15** (even if Python-only test/doc touch — keep pins in lockstep when the live catalog contract is repaired)
- Docs: one line in [`docs/factorio-api.md`](../factorio-api.md) / MCP README if needed noting 2.1 `categories` → payload `category` string. No new staging page required unless the implementor changes the public field name (this plan does **not**).

## In scope

- Fix [`item.lua`](../../factorio-api/mod/factogent-api/item.lua) recipe payload category read.
- Offline: static guard that `item.lua` must **not** contain `proto.category` (or equivalent recipe `.category` access); fixtures keep string `category`.
- Live (`FACTOGENT_LIVE=1`): `test_get_item_catalog` green — gear ingredients, furnace `place_result`/`place_cost`, unknown item, empty args → `bad arguments`. Add a cheap assert that a returned recipe row’s `category` is a non-empty string when recipes exist.
- Adversarial spot-checks in the same live test or a tiny sibling: `filter=placeable` returns rows with non-null `place_result`; `filter=hand-craftable` includes `iron-gear-wheel`; locked assembler shows `unlock_path` when still locked — map-tolerant.
- Version bumps + minimal docs.
- One reviewable hotfix PR (≪ 200 lines expected).

## Out of scope

- Redesigning filters, paging, unlock_path, or place_cost.
- Changing `craft` / `place` / `get_research`.
- [#253](https://github.com/s1rlon/factogent/issues/253) `set_recipe`, [#254](https://github.com/s1rlon/factogent/issues/254) rotate/pickup, [#134](https://github.com/s1rlon/factogent/issues/134) list_craftable.
- Replacing `pcall` error mapping globally (optional nit only if free; not required for SIGNOFF).
- Expanding recipe payload with full `categories[]` (defer unless auditor requires).

## Steps

1. Replace `proto.category` with deterministic primary from `proto.categories` in `recipe_payload_rows`.
2. Offline static guard + keep fixtures; bump mod/MCP versions.
3. Confirm `FACTOGENT_LIVE=1` `test_get_item_catalog` (+ small filter spot-checks) on Factorio 2.1 headless.
4. Docs one-liner if helpful; open hotfix PR referencing #271; different-agent review; **consultant merges**.

## Done when

- [ ] Auditor `Plan signoff: SIGNOFF` on this plan (implementor waits).
- [ ] Live `get_item` `name=iron-gear-wheel` returns `ok` with plate ingredients and string `category` (typically `"crafting"`).
- [ ] `placeable` / `hand-craftable` filters return matching rows; `place_result`/`place_cost` work for `stone-furnace`.
- [ ] Offline CI green; no `proto.category` left in `item.lua`.
- [ ] Mod **0.3.18** / MCP **0.3.15** on main after consultant merge.
- [ ] Different-agent PR Verdict; agents did not merge.

## Risks / open questions

- **Multi-category recipes:** primary-string rule (`crafting` preferred, else lex-first) may hide secondary categories — acceptable for catalog UI; full array is a follow-up if players need it.
- **Opaque `bad arguments` from pcall:** still masks future prototype key errors; consider a distinct `mod error` string later — out of scope unless free.
- **Issue Status `Todo`:** `#271` labeled **`active-plan`** in this planning session. Cloud often lacks Status write — **PM/consultant** set Project Status to `Todo` if UI still shows Backlog.
