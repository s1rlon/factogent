# Plan: Tree-safe mine default duration + clear name errors

**GitHub issue:** [#390](https://github.com/s1rlon/factogent/issues/390)  
**After merge tip at plan write:** `e84d778` on `main` (`docs(player): bottleneck→automate before hand grinding` [#391](https://github.com/s1rlon/factogent/pull/391)). Prior mine identity: [#319](https://github.com/s1rlon/factogent/issues/319) / [#334](https://github.com/s1rlon/factogent/pull/334) shipped (nil `unit_number` re-resolve) — **not** this bug.  
**QA reproduce:** Cloud in-VM Factorio 2.1.25, seed **284042001**, MCP **0.3.22** / mod **0.3.26** — short mine leaves `*-stump` corpse; remine original name → `no resource`; stump unminable; `name:"tree"` → `bad arguments`; `duration≥10` fells in one call.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan / stack recommendation

| Queue | Role |
|---|---|
| **#390 (this plan)** | **Play-blocking** sole **`active-plan`**. Short default `mine` mid-fells trees into unreachable stumps. Hold implement until SIGNOFF. |
| [#369](https://github.com/s1rlon/factogent/issues/369) | **Shipped** via [#388](https://github.com/s1rlon/factogent/pull/388) — clear leftover board/`active-plan` via PM hygiene; do **not** fold into this PR. |
| [#387](https://github.com/s1rlon/factogent/issues/387) / [#389](https://github.com/s1rlon/factogent/issues/389) | Move polish siblings (water / short goals). **Out of this PR** — cross-link only. |
| [#319](https://github.com/s1rlon/factogent/issues/319) / [#320](https://github.com/s1rlon/factogent/issues/320) | **Closed** nil-identity path — do **not** reopen; this slice is duration ergonomics + name validation. |

## Goal

Make hand-`mine` **safe by default for trees**: one gated call with the default duration fells a vanilla tree (wood lands; leftover stump corpse is expected and **not** a remine target). Unknown / type-as-name filters return a **clear short error** instead of pcall-mapped `bad arguments`. **Agents do not merge.**

## Today on `main` (`e84d778`)

| Piece | Behavior |
|---|---|
| [`util.MINE_DURATION_DEFAULT`](../../factorio-api/mod/factogent-api/util.lua) | **`1`** second (max 30) |
| MCP `mine` schema / docs | Documents default **1s** |
| Smokes / demos | Already use **10–12s** — agents that omit `duration` get the unsafe 1s default |
| [`mine.find_mine_target`](../../factorio-api/mod/factogent-api/mine.lua) | Exact optional `name` + `MINE_RADIUS`; minable \|\| `type==resource` |
| Factorio tree mid-fell (QA) | Short `duration` (e.g. 0.5s, or borderline 1s) can flip living `tree-NN` → **`tree-NN-stump` `type=corpse`**. Remine with original name → sync **`no resource`**. Aiming the stump (named or unnamed) → **`no resource`** (corpse not minable). Issue “health 1” wording is misleading — prefer **stump corpse**. |
| `name:"tree"` | `find_entities_filtered{name="tree"}` throws `Unknown entity name: tree`; remote `pcall` → terse **`bad arguments`** |
| Workaround (confirmed) | `duration≥10` completes felling in one gated call |

## Contract (binding)

### Primary — default duration

1. Raise **`MINE_DURATION_DEFAULT`** so common vanilla trees fell in **one** default gated call. **Binding default: `10` seconds** (matches join-and-watch demo + QA workaround; still ≤ `MINE_DURATION_MAX` 30).
2. Keep progressive `mining_state` + `get_state` poll — **no** one-shot `mine_entity` deplete-as-done; **no** `amount` loot knob ([#77](https://github.com/s1rlon/factogent/issues/77)).
3. Explicit short `duration` remains allowed (clamp unchanged). Callers who pass `<~tree-fell time` may still leave a stump — that is Factorio remnant behavior, not a new pickup path.
4. **Do not** make `*-stump` corpses minable. After a successful fell, stump + remine `no resource` is expected.
5. Docs / MCP tool description / player+qa one-liners: default is tree-safe; short duration can leave an unminable stump; remine the **living** tree (or a new tree), not the stump name.

### Secondary — name validation (same PR)

1. Before `find_entities_filtered` with a `name` filter, if `name` is non-empty and **`prototypes.entity[name]` is missing**, return a fixed short sync error — **not** pcall-`bad arguments`.
2. Preferred error text (keep ≤120 chars): something like `unknown entity (use prototype e.g. tree-07; see observe)` — auditor may tighten wording; must mention **prototype** vs type and point at observe / existing discovery tools.
3. Do **not** accept `type` as a substitute filter in this slice (no new `type=` mine arg).

### Non-goals for retarget

- Do **not** auto-retarget `tree-05` → `tree-05-stump` (stump unminable).
- Do **not** change #319 nil-`unit_number` re-resolve rules except as needed for the prototype-existence guard.

## In scope

1. **Mod:** bump `MINE_DURATION_DEFAULT` to **10**; pre-validate optional `name` against `prototypes.entity` in `mine.run` (and any shared path that would throw the same way); patch bump `factogent-api`.
2. **MCP:** schema/description default **10**; server/version pin as required by repo convention; offline tests for default string + unknown-name error.
3. **Docs:** `docs/factorio-api.md`, `factorio-mcp/README.md`, brief player/qa tip if they still say default 1s / omit tree-stump footgun.
4. **Tests:** Offline CI green. Live / `FACTOGENT_LIVE` (or smoke) on seed **284042001**: default-duration (omit `duration`) `mine` on a reachable tree → wood gain and living tree gone (stump OK); `name:"tree"` → new clear error (not `bad arguments`).
5. **Size:** one `fix:` PR ≪ 300 lines net after SIGNOFF. This plan PR is docs-only.

## Out of scope

- New chop / pickup MCP verbs.
- Mining or destroying stump corpses.
- Move water / short-goal polish (#387 / #389).
- Reopening #319/#320 identity design.
- Skills megadump / steam-island skills (#375).
- Changing `MINE_DURATION_MAX` or inventing per-prototype auto-duration tables (fixed default 10 is enough).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan.
2. Set `MINE_DURATION_DEFAULT = 10`; add prototype-name guard + clear error; bump mod patch.
3. Update MCP constants/docs/offline assertions; player/qa one-liners if needed.
4. Live/smoke tree default-duration gate on seed **284042001**.
5. Open small `fix:` PR referencing #390; different-agent review; consultant merges.

## Done when

- [ ] Omitting `duration` (default **10**) on a reachable vanilla tree: sync `ok`+`mining`, job runs, **character main gains wood**, living tree entity gone (stump corpse OK).
- [ ] Short explicit `duration` may still leave a stump; stump remine stays `no resource` (documented, not “fixed” into minable).
- [ ] `mine` with `name:"tree"` (or other unknown prototype) returns the **new clear error**, not `bad arguments`.
- [ ] #319 nil-`unit_number` path not regressed (resources/piles/trees still mine for the duration window).
- [ ] Offline CI green; live/smoke gate recorded; PR reviewably small; Issue **#390** sole **`active-plan`**.
- [ ] Auditor **`SIGNOFF`** consumed before coding.

## Risks / open questions

- **Borderline trees:** QA saw two×1s fell `tree-04` while 0.5s paths left stumps — default **10** is conservative; if live finds a slower tree, raise slightly (still ≤30) rather than add per-name tables in this slice.
- **Observe health_ratio:** often stays `1` until the stump flip — do not teach agents to poll HP; teach duration + re-observe entity `name`/`type`.
- **Board:** PM should close shipped #369 and keep #390 as sole `active-plan`.

## Durable why (staged for PM backport)

See [`docs/staging-tree-mine-duration.md`](../staging-tree-mine-duration.md).
