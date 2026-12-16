# Plan: #873 Rate-only throughput & science milestones above hand-craft+1-factory with `peak_1m` latching

- **Issue:** #873
- **Base:** `main` (`d6e7872` — includes #875 `circuit-mall` + #884; `factogent-api` `0.3.86`, `factorio-mcp` `0.3.91`)
- **Revision:** 2026-12-16 — addresses auditor REQUEST CHANGES on PR #874: base refreshed to `d6e7872`; **Player skills** N/A section added; `circuit-mall` (#875) classified total-only; #885 (pre-existing red DAG-count test) acknowledged out-of-scope; #886 (docs 48→49 counts) folded into the docs touch; hand-craft semantics spot-check on the two "no hand-craft" rows.

## Problem

After Tier 0 (`smelt-iron` / `smelt-copper`), 21 throughput and scaled-science milestones currently accept `rate OR total` (or `total`-only for `steel-smelting`), and several rate thresholds sit at or below what hand-crafting + 1 factory can produce. Agents can pass automation milestones by hand-crafting or letting 2–4 starter machines trickle to the lifetime total instead of building real scaled production lines.

Simply removing `OR total` without latching would cause a second failure mode: `get_milestones` reads the live 1-minute rolling flow window (`defines.flow_precision_index.one_minute`), so whenever a belt backs up (e.g., research finishes between techs), the 1m rate drops to `0/s`, un-completing previously finished milestones and re-locking downstream quests.

## Goal

1. Switch all **21 throughput and scaled-science milestones** after Tier 0 to **rate-only** (no `OR total` fallback), with thresholds strictly above **hand-craft + 1 factory** (Factorio 2.1 crafting speeds).
2. Add **quest-agnostic `peak_1m` rate latching** in mod `storage` (`peak_produced_per_sec` / `peak_consumed_per_sec` per `(surface, item)` and summed `"all"`) so genuinely achieved 1-minute sustained throughput stays latched across belt back-ups, while hand-crafting or slow trickling can never reach the threshold.
3. Keep total-only checks only on genuine one-off bootstrap/unlock milestones (`spawn`, Tier 0 `mine-*` / `smelt-iron` / `smelt-copper`, `red-science-start` 10 prod+cons, `belt-mall` 50 belts + placed island, `circuit-mall` 50 electronic-circuits + placed island (#875 — see Design §2 classification), `robotics` 10 bots + roboport, `rocket-silo` 10 rocket parts + silo, and the 4 Space Age planet starter unlocks).

## Design

### 1. Mod: `peak_1m` rate latching (`milestone_snapshot.lua` + `tick.lua`)

- **Storage layout** (lazily initialized on demand so existing saves migrate with zero boilerplate):
  - `storage.milestone_peak_1m = { [surface_name] = { [item_name] = { produced_per_sec = <num>, consumed_per_sec = <num> } } }`
  - `storage.milestone_watch = { items = {...}, surfaces = {...} }` (updated whenever `milestone_snapshot.get(args)` is called — keeps Lua 100% quest-agnostic with zero hardcoded quest names).
- **Update helper `update_peaks(force, items, surfaces_arg)`** in `factorio-api/mod/factogent-api/milestone_snapshot.lua`:
  - Uses `defines.flow_precision_index.one_minute` and existing `aggregate_item(stats, item_name, precision_index)` (dot-calls only, `prototypes.item` guard, quality-aware).
  - For each existing `surface_name` in `surfaces_arg` and each `item_name` in `items`:
    - Compare live `row.produced_per_sec` and `row.consumed_per_sec` against `storage.milestone_peak_1m[surface_name][item_name]`; store the running maximum (`math.max`).
  - Also maintain `storage.milestone_peak_1m["all"][item_name]` as the running maximum of the live summed `"all"` 1m rates (so cross-surface science/plate peaks also latch cleanly).
- **Two sampling points:**
  1. Inside `milestone_snapshot.get(args)`: record `storage.milestone_watch = { items = items, surfaces = surfaces_arg }`, run `update_peaks(...)` immediately, and emit **`peak_produced_per_sec`** and **`peak_consumed_per_sec`** alongside the existing live `produced_per_sec`, `consumed_per_sec`, `produced_total`, `consumed_total` on every row in `production[surface][item]` and `production.all[item]`.
  2. Export `milestone_snapshot.sample_peaks()` and register `script.on_nth_tick(600, function() milestone_snapshot.sample_peaks() end)` inside `tick.register()` (`factorio-api/mod/factogent-api/tick.lua`): every 10 seconds, if `storage.milestone_watch` is populated, sample the watched `{items, surfaces}` into `storage.milestone_peak_1m` (no-op when `milestone_watch` is nil/empty; never spawns the agent character). This ensures a peak reached between `get_milestones` calls is captured even if the belt backs up before the next MCP call.
- **Note on `readOnlyHint`:** `milestone_snapshot` never spawns the character or alters world entities/inventories/research — updating a monotonic high-water-mark cache in mod `storage` has zero gameplay side effects.

### 2. MCP: Rate-only thresholds & peak-aware evaluator (`factorio-mcp/mcp_milestones.py`)

#### Evaluator change (`_flow_ratio` & `_flow_missing`)
- Read live `per = float(row.get(f"{direction}_per_sec", 0) or 0)` and latched `peak = float(row.get(f"peak_{direction}_per_sec", 0) or 0)`.
- Effective rate: `effective = max(per, peak)` (gracefully falls back to `per` when `peak_*` is absent in older fixtures).
- `rate_ok = req.min_per_sec > 0 and effective >= req.min_per_sec`.
- In `_flow_missing(...)`: when `peak > per`, format `{direction}:{req.item} {per:.2f}/s (peak {peak:.2f}/s) / {req.min_per_sec:g}/s` so the agent sees both live and latched peak rates; when `peak <= per`, keep the concise `{direction}:{req.item} {per:.2f}/{req.min_per_sec:g} per_sec`.

#### Updated milestone table (21 milestones switched to rate-only, `min_total=0`)

| Milestone | Old (`rate OR total`) | New (**rate-only**, `min_total=0`) | Rationale (vs hand-craft + 1 factory) |
|---|---|---|---|
| `iron-smelt-line` | `0.5/s` or `100` | **`1.0/s`** | 1 stone furnace = `0.3125/s` (no hand-craft); needs ≥4 active stone furnaces (`1.25/s`) |
| `copper-smelt-line` | `0.5/s` or `100` | **`1.0/s`** | Needs ≥4 active stone furnaces |
| `steel-smelting` | `total 20` | **`0.2/s`** | 1 stone furnace = `0.0625/s`; steel plate = `smelting` category → **not hand-craftable** (furnace-only); needs ≥4 stone or ≥2 steel furnaces |
| `green-circuits` | `0.5/s` or `150` | **`2.0/s`** | Hand from plates `0.8/s` + 1 AM1 `1.0/s` = `1.8/s`; needs ≥2 AM1s/AM2s + cable feeders |
| `red-science-scaled` | `0.25/s` or `100` | **`0.4/s`** *(prod+cons)* | Hand `0.18/s` + 1 AM2 `0.15/s` = `0.33/s`; needs ≥4 AM1s / ≥3 AM2s + labs |
| `green-science-scaled` | `0.25/s` or `120` | **`0.35/s`** *(prod+cons)* | Hand `0.105/s` + 1 AM2 `0.125/s` = `0.23/s`; needs ≥5 AM1s / ≥3 AM2s |
| `scale-iron` | `2.0/s` or `800` | **`2.5/s`** | ≥8 stone or ≥4 steel furnaces |
| `scale-copper` | `1.5/s` or `600` | **`2.0/s`** | ≥7 stone or ≥4 steel furnaces |
| `red-circuits` | `0.25/s` or `100` | **`0.35/s`** | Hand `0.17/s` + 1 AM2 `0.125/s` = `0.29/s`; needs ≥3 AM2s / ≥5 AM1s + plastic |
| `blue-science-scaled` | `0.2/s` or `120` | **`0.3/s`** *(prod+cons)* | Hand `0.083/s` + 1 AM2 `0.125/s` = `0.21/s`; needs ≥3 AM2s + engines/sulfur |
| `scale-iron-2` | `6.0/s` or `4000` | **`6.0/s`** | Drop `OR total` |
| `scale-copper-2` | `4.0/s` or `2500` | **`4.0/s`** | Drop `OR total` |
| `scale-steel` | `0.5/s` or `300` | **`0.5/s`** | Drop `OR total` |
| `blue-circuits` | `0.1/s` or `50` | **`0.15/s`** | 1 AM2 = `0.075/s`; processing unit = `crafting-with-fluid` (sulfuric acid) → **not hand-craftable**; needs ≥2 AM2s + sulfuric acid |
| `purple-science-scaled` | `0.2/s` or `120` | **`0.3/s`** *(prod+cons)* | 1 AM2 = `0.214/s`; needs ≥2 AM2s + rails/furnaces/modules |
| `yellow-science-scaled` | `0.2/s` or `120` | **`0.3/s`** *(prod+cons)* | 1 AM2 = `0.214/s`; needs ≥2 AM2s + processing units/LDS/frames |
| `space-science` | `0.1/s` or `100` | **`0.15/s`** *(prod+cons)* | Orbital crusher platform only; drop `OR total` |
| `metallurgic-science` | `0.1/s` or `100` | **`0.15/s`** *(prod+cons)* | Vulcanus foundry chain; drop `OR total` |
| `electromagnetic-science` | `0.1/s` or `100` | **`0.15/s`** *(prod+cons)* | Fulgora EM plant chain; drop `OR total` |
| `agricultural-science` | `0.1/s` or `100` | **`0.15/s`** *(prod+cons)* | Gleba biochamber chain; drop `OR total` |
| `cryogenic-science` | `0.1/s` or `100` | **`0.15/s`** *(prod+cons)* | Aquilo cryo plant chain; drop `OR total` |

- Update `summary` (and `hint` where rates are mentioned) on each of the 21 milestones so text matches the new rate-only thresholds.
- **Unchanged total-only milestones:** Tier 0 (`mine-*`, `smelt-iron` 50, `smelt-copper` 10), `red-science-start` (10 prod+cons), `belt-mall` (50 belts + placed island), `circuit-mall` (50 electronic-circuits + placed island), `robotics` (10 bots + roboport), `rocket-silo` (10 rocket parts + silo), and the 4 planet starter unlocks (`vulcanus-tungsten`, `fulgora-superconductor`, `gleba-carbon-fiber`, `aquilo-quantum` — 10 each).
- **`circuit-mall` (#875, lands after the plan's original base) is classified total-only — NOT switched:** it is a `belt-mall`-style bootstrap island (placed ≥4 assemblers + ≥4 chests + ≥6 inserters AND `electronic-circuit` **total** 50 — no rate leg; prereq `belt-mall`), so it joins Goal #3's keep list, not the 21-milestone switch table. Goal #1's "all throughput and scaled-science milestones after Tier 0" is unaffected: `circuit-mall` is a mall/one-off gate like `belt-mall` (which is also kept total-only), not a throughput or scaled-science gate. The DAG is **49** quests post-#875 (48 + `circuit-mall`); the docs that still hardcode 48 are fixed in §3 (#886). Offline test pinning: `circuit-mall` stays a total-only quest (its `docs/milestones.md` row is unchanged); no rate-only assertion may be written for it.
- **Hand-craft semantics spot-check (Factorio 2.1, auditor nit):** the character declares only the `crafting` + (vestigial, empty in base) `hand-crafting` categories, and fluid recipes are machine-only — so `steel-plate` (`smelting`, furnace-only) and `processing-unit` (`crafting-with-fluid`, sulfuric acid) are **not hand-craftable**; both "(no hand-craft)" rows above hold, and the auditor's "if processing units are hand-craftable" case cannot occur (hand-craft + 1 AM2 = `0.075/s` < `0.15/s`). #235 hand-craft credit rides the same force production stats, so **pin the property for every switched threshold: strictly above hand-craft + 1 factory** — hand-craftable items (e.g. `electronic-circuit`, `crafting` category) are bounded by ingredient supply + chain-craft time (≈`0.8/s` ceiling, already accounted in the `green-circuits` row).

### 3. Docs & memory staging

- `docs/milestones.md`: update the quest table thresholds (remove `or <total>` on all 21 milestones, update rate numbers, document `peak_1m` latching). Also **fold in #886**: the hardcoded "48 quests" (line 3) and "## The 48-quest DAG" heading (line 33) must not ship stale — drop the hardcoded counts in favor of pointing at `factorio-mcp/mcp_milestones.py` (#886's done-when option; counts drift — #885's lesson). The `circuit-mall` row already exists on main since #875 and stays total-only (unchanged).
- `docs/architecture.md`: **#886 folded into this plan (decision):** fix the "(48 quests `spawn`→`victory`)" line (~54) the same way — drop the count, point at `mcp_milestones.py`. Rationale: this slice rewrites `docs/milestones.md`'s quest table anyway, so shipping it (or the architecture line) with a stale 48 while the DAG is 49 would be self-contradictory docs; the fix is two lines and closes #886 with no separate PR.
- `docs/factorio-api.md`: document `peak_produced_per_sec` / `peak_consumed_per_sec` on `milestone_snapshot` and the 10-second `on_nth_tick(600)` peak sampler.
- `factorio-mcp/README.md`: update the `get_milestones` notes to reflect rate-only throughput/science gates + `peak_1m` latching, and drop the hardcoded "48 bite-sized" quest count (same drift class as #886 — this doc is already in the touch set).
- `docs/staging-873-rate-only-milestones.md` + link in `docs/memory.md`: record why `OR total` was removed in favor of rate-only above hand-craft+1-factory + `peak_1m` latching in mod `storage`.

### 4. Version bumps

- Bump `factorio-api/mod/factogent-api/info.json` and `factorio-mcp/mcp_constants.py` (`SERVER_INFO["version"]`) sequentially from `main` at implementation time (one patch bump each).

## Files to modify

- `factorio-api/mod/factogent-api/milestone_snapshot.lua`
- `factorio-api/mod/factogent-api/tick.lua`
- `factorio-api/mod/factogent-api/info.json`
- `factorio-mcp/mcp_milestones.py`
- `factorio-mcp/mcp_constants.py`
- `factorio-mcp/README.md`
- `factorio-mcp/test_offline.py`
- `factorio-mcp/live_tests/test_live_core.py`
- `docs/milestones.md`
- `docs/architecture.md`
- `docs/factorio-api.md`
- `docs/staging-873-rate-only-milestones.md` (new)
- `docs/memory.md`

## Verification plan

1. **Offline tests (`PYTHONPATH=factorio-mcp python3 -m unittest factorio-mcp/test_offline.py`):**
   - Update existing `#813` / `#818` rate-OR-total tests to match the new rate-only contract:
     - High lifetime `produced_total` (e.g., `5000` iron plates) with `produced_per_sec == 0` and `peak_produced_per_sec == 0` **fails** `iron-smelt-line`, `scale-iron`, `green-circuits`, and `*-science-scaled`.
     - `produced_per_sec == 0` with `peak_produced_per_sec >= threshold` **passes** (proves backed-up belts do not un-complete a latched milestone).
     - Science quests (`#818`) still require BOTH `produced` AND `consumed` rates (live or peak).
     - `red-science-start`, `belt-mall`, and Tier 0 total-only quests still pass on totals.
   - Static Lua checks: `milestone_peak_1m` and `sample_peaks` present in `milestone_snapshot.lua`, `on_nth_tick(600` registered in `tick.lua`, no hardcoded quest ids in Lua.
2. **Live Factorio 2.1 test (`factorio-mcp/live_tests/test_live_core.py`):**
   - Call `factogent.milestone_snapshot` for `iron-plate` on `nauvis`; assert `peak_produced_per_sec` and `peak_consumed_per_sec` numeric fields are present on both `production.nauvis["iron-plate"]` and `production.all["iron-plate"]`, and `peak_produced_per_sec >= produced_per_sec`.
   - Produce items (or credit flow) so `produced_per_sec > 0`, read snapshot to latch `peak_produced_per_sec > 0`, verify `peak_produced_per_sec` is monotonically non-decreasing on a subsequent snapshot call.
3. **No new hardcoded quest counts anywhere (#885 lesson):** tests derive expectations from `mcp_milestones` exports / live `get_milestones` responses, never literals. The pre-existing red `test_get_milestones_dag_readonly_and_818` (asserts **48**; main is **49** since #875) will keep the fresh-save live gate red on this branch until #885 lands — implementor reports it, does not absorb it (see Out of scope).

## Out of scope

- Changing `get_production_stats` (stays pure live window readout; `peak_*` is specific to `milestone_snapshot`).
- Retroactively resetting `storage.milestone_peak_1m` (monotonic per-save high-water mark; fresh worlds start at 0).
- Changing any prerequisite edges in the quest DAG.
- **Fixing #885** — `test_get_milestones_dag_readonly_and_818` in `factorio-mcp/live_tests/test_live_core.py` asserts **48** quests while main is **49** since #875: pre-existing red on main, independent of this slice, **deferred to #885** (whose fix shape derives the count from `mcp_milestones` exports). The implementor touches `test_live_core.py` only to add the `peak_1m` live assertions above — do not fix, rewrite, or "clean up" the count assertion, and do not add new hardcoded counts.

## Player skills

**N/A — no `skill-library/` updates** (the slice touches MCP/mod internals + quest-gate internals, not player-facing how-mechanics):

- `goal-stack` / `critic-check` (SI skills) consume live `get_milestones` only — `recommended`, row `status == "done"`, `progress` / `missing[]` — and hardcode **no rates, thresholds, or quest counts**; the rate-only switch and `peak_1m` latching are invisible to them (verified against `skill-library/goal-stack/SKILL.md` + `skill-library/critic-check/SKILL.md` on main). The #818 produced+consumed proof critic-check cites stays evaluated inside `get_milestones` (both legs kept by the per-direction `max(per, peak)` design).
- How-skills (`science-pack-crafting`, `smelting-and-furnaces`, `advanced-crafting-intermediates`, …) teach machine mechanics, not quest gates; none quotes a milestone threshold, so none needs a threshold update.
- No new MCP tool and no response-shape break: `peak_*` fields are additive on existing snapshot rows, and the `missing[]` line gains an optional `(peak …/s)` suffix only when the latch exceeds live — skills display rows verbatim. No `player/opencode.jsonc` allowlist or README change.
