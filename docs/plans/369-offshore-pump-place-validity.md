# Plan: Engine-backed place validity / `can_place` preview

**GitHub issue:** [#369](https://github.com/s1rlon/factogent/issues/369)  
**Unblocked / landed enablers:** [#376](https://github.com/s1rlon/factogent/pull/376) (`inspect_terrain` + orphan FoW, #366 / #358 @ `766af99`); [#377](https://github.com/s1rlon/factogent/pull/377) (observe ports + footprint, #363 / #354 @ `a4f49f6`); [#382](https://github.com/s1rlon/factogent/pull/382) (`find_nearest` charted-only, #367 @ `4972940`)  
**After merge tip at plan revise:** `4972940` on `main`  
**Audit revise:** clears [#385](https://github.com/s1rlon/factogent/issues/385) (charted-only on **single-point** too) after [#386](https://github.com/s1rlon/factogent/issues/386) `REQUEST CHANGES`

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan / stack recommendation

| Queue | Role |
|---|---|
| **#369 (this plan)** | **Play-blocking** sole **`active-plan`**. Opaque `cannot place` + blind pump probes. Hold until SIGNOFF → implement. Drop leftover `parallel` while sole active-plan. |
| [#367](https://github.com/s1rlon/factogent/issues/367) | **Shipped** via [#382](https://github.com/s1rlon/factogent/pull/382) — charted `find_nearest` on tip `main`. Do **not** fold into this PR. |
| [#375](https://github.com/s1rlon/factogent/issues/375) | Skills sibling (steam/fluids how-only; fix “pump on water”). **Out of this PR** — cross-link only. |
| [#358](https://github.com/s1rlon/factogent/issues/358) / [#363](https://github.com/s1rlon/factogent/issues/363) | **Shipped** via #376 / #377 — coast context + facing/ports available for compose; this slice does not re-implement them. |

## Goal

Ship a **read-only, engine-backed** MCP/mod **`can_place`** (place-preview) so agents can discover tiles + directions where an entity **would** place green — especially **`offshore-pump`** water-edge + facing — **before** burning inventory on blind `place` probes. Validity comes from `surface.can_place_entity` (same engine path as vanilla build checks), not hardcoded pump offsets. **Every** candidate (single-point and scan) is **charted-only** — no god-view placeability probe into fog. Optional small align of `place`’s check type with the preview. **Agents do not merge.**

## Today on `main` (`4972940`)

| Piece | Behavior |
|---|---|
| [`place.lua`](../../factorio-api/mod/factogent-api/place.lua) | Inventory + `build_distance` + `can_place_entity` → success or opaque `"cannot place"` / `"missing items"` / `"out of range"`. No preview; no failure taxonomy; no `build_check_type`. |
| MCP `place` | Same error strings. |
| [`inspect_terrain`](../../factorio-api/mod/factogent-api/inspect_terrain.lua) (#358) | Charted-only water/walkability summary — **find coast**, not place validity. |
| [`find_nearest`](../../factorio-api/mod/factogent-api/find_nearest.lua) (#367) | Charted-only nearest entity/resource — honesty precedent for this tool. |
| Observe ports / footprint (#363) | Direction + fluid faces **after** an entity exists; does not preview placement. |
| Skills | `lab-research-automation` still says pump “on water” — owned by [#375](https://github.com/s1rlon/factogent/issues/375), not this PR. |

## Contract (binding)

### Tool

- Name: **`can_place`** (fixed unless audit renames; aliases like `place_preview` rejected to keep one verb).
- `readOnlyHint: true` — **no** inventory mutation, **no** `create_entity`.
- Not in announce-tools list (read-only).
- Optional `surface` (default nauvis). Optional `force` for the **would-be entity owner** (same spirit as `place`; default `player`).
- **Chart predicate (binding, all modes):** always force **`player`** `is_chunk_charted` — same honesty as `inspect_terrain` / `find_nearest` / [#66](https://github.com/s1rlon/factogent/issues/66). Applies to **single-point and scan**.

### Args

| Arg | Required | Notes |
|---|---|---|
| `name` | **yes** | Entity prototype name (e.g. `offshore-pump`). Unknown → `unknown entity`. |
| `x`, `y` | **yes** | Single-tile check center, or scan origin. |
| `direction` | no | Factorio **2.1** string name via existing `util.resolve_direction` (omit → `north`). Reject numbers → `bad arguments`. |
| `directions` | no | Either omit, or the string **`cardinals`** (N/E/S/W only). Mutually exclusive with a single `direction` when scanning multiple facings — if both set → `bad arguments`. Prefer **`cardinals`** for `offshore-pump` coast search. |
| `radius` | no | Default **0** = **single-point** check only. When >0: bounded scan (default clamp max **16**, same order as `inspect_terrain`). Reject NaN / negative → `bad arguments`. |
| `surface` / `force` | no | As above. |

Semantics:

1. **Charted-only gate (before engine):** for **every** candidate tile — including single-point `(x,y)` — if the chunk is **not** `force.is_chunk_charted` (force `player`), do **not** call `can_place_entity` (engine must not be a fog oracle). Treat as not placeable for preview purposes: single-point → each check `placeable: false`; scan → omit from `valid`. Response stays `ok` (fog / unexplored is not an error).
2. **Engine check (charted tiles only):** `surface.can_place_entity{ name, position, direction, force, build_check_type = defines.build_check_type.manual }` — mirrors **player manual** build green boxes, not ghost-revive defaults. Do **not** invent water-edge math / hardcoded intake offsets.
3. **Single-point (`radius` 0):** after the chart gate, return whether that `(x,y)` + resolved direction(s) is placeable. Uncharted point → all `placeable: false` without engine call.
4. **Scan (`radius` > 0):** iterate integer tile centers in the box; **skip uncharted chunks** (same gate); for each charted tile × requested direction set, collect placeable hits. Cap returned hits (e.g. ≤ **20**, document). Prefer nearest-to-origin first when truncating.
5. **Reach / items:** preview does **not** require the place-result item and does **not** enforce `build_distance`. Docs must say: green here ≠ `place` will succeed — still need items + range + compose `move`. (Spend-item `place` may still attempt fog tiles if the character somehow reaches them — that is out of this slice; preview never peeks.)
6. **No fake reason taxonomy** on false: `can_place_entity` is boolean; uncharted is also just `placeable: false` / omitted (do not invent `uncharted` / `not_water_edge` / `wrong_facing` strings unless a later Issue). Agents use `inspect_terrain` + this tool’s true hits instead.

### Payload (compact — sketch; rename OK)

**Single-point:**

```text
{
  ok, name, position: {x,y}, radius: 0,
  charted: bool,   -- whether (x,y)'s chunk is charted for force player
  checks: [{ direction, placeable: bool }, ...]   -- one entry, or four when directions=cardinals
}
```

When `charted: false`, every `placeable` is `false` and no engine call was made.

**Scan:**

```text
{
  ok, name, center: {x,y}, radius,
  charted_tiles_checked: <int>,
  valid: [ { x, y, direction }, ... ],   -- capped; may be empty with ok=true
  truncated?: bool
}
```

Empty `valid` after a scan is **`ok`** (explored but no green / fully fogged) — same honesty as empty `inspect_terrain` / `find_nearest` miss.

### `place` alignment (small, same PR if cheap)

In [`place.lua`](../../factorio-api/mod/factogent-api/place.lua), pass the same `build_check_type = defines.build_check_type.manual` into `can_place_entity` so preview and spend-item place agree on collision rules. **Do not** expand `place` error strings in this slice. **Do not** add charted-only gating to spend-item `place` here (actor reach is the gate; FoW honesty for reads stays on preview / terrain / find_nearest).

## In scope

- New mod module (e.g. `can_place.lua`) + `remote` + MCP tool / `TOOLS` schema / docs (`factorio-mcp` README, `docs/factorio-api.md`, architecture tool list, short player/qa tip: prefer `can_place` before pump `place`).
- Optional `place.lua` `build_check_type` align above.
- Patch bumps: `factogent-api` + `factorio-mcp` `SERVER_INFO`.
- Offline tests: schema/`readOnlyHint`; unknown entity; bad direction; radius clamp; Lua contract guards (`is_chunk_charted` **before** `can_place_entity` for single-point **and** scan; `build_check_type.manual`; hit cap); not in announce tools; fixture/string guard that uncharted single-point never calls engine placeability.
- Live / `FACTOGENT_LIVE` (seed **`284042001`**): near charted water, `can_place` `offshore-pump` with `directions=cardinals` returns ≥1 coast hit whose `place` succeeds when items+range allow; inland / wrong-only facing yields empty or `placeable:false`; **fogged single-point** → `charted: false` / all `placeable: false` with `ok` (no engine peek); fogged scan → empty `valid` with `ok`.
- Staging Decision/Why/Consequences for PM backport (charted-only universal).
- One reviewable `feat:` PR ≪ 500 lines net (prefer ≪ 400). Rough file set: new Lua + `control.lua`, MCP constants/server/README/tests, docs, version bumps, staging already in plan PR.

## Out of scope

- Skills / `lab-research-automation` rewrite ([#375](https://github.com/s1rlon/factogent/issues/375)).
- Re-implementing `inspect_terrain`, observe ports, or `find_nearest` ([#358](https://github.com/s1rlon/factogent/issues/358) / [#363](https://github.com/s1rlon/factogent/issues/363) / [#367](https://github.com/s1rlon/factogent/issues/367) shipped).
- Structured `place` failure reasons beyond shared `build_check_type`.
- Charted-only gate on spend-item `place` itself.
- Auto-path to coast / auto-pick best pump tile / inventory cheats / free place.
- Blueprint stamp UX (#96); ghost build_check variants as the primary SoT.

## Steps

1. Branch from tip `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan (re-audit after #385 revise).
2. Add `can_place` Lua (single + scan, **universal** charted-only gate, cardinals mode, caps) + remote; optionally align `place` `build_check_type`; bump mod patch.
3. Wire MCP tool + schema + docs + architecture list; bump `SERVER_INFO`.
4. Offline CI green; live notes for seed `284042001` pump coast + single-point fog.
5. Open small `feat:` PR referencing #369; different-agent review; consultant merges.

## Done when

- [ ] MCP/mod `can_place` returns engine-backed placeability for a named entity at a point and (with `radius`) a capped list of valid `{x,y,direction}` hits.
- [ ] **Every** candidate (single-point and scan) respects charted-only; uncharted → no `can_place_entity` call; `placeable: false` / omit from `valid` with `ok`.
- [ ] `offshore-pump` + `directions=cardinals` can surface water-edge greens matching vanilla manual build checks (no hardcoded offsets).
- [ ] Empty `valid` / uncharted single-point is `ok`; no inventory spend.
- [ ] Docs: compose `inspect_terrain` (coast) → `can_place` (greens) → `move`/`place`; note reach/items still on `place`; pointer that skills correctness is #375.
- [ ] Offline CI green (incl. single-point fog guard); live seed note; PR reviewably small.
- [ ] Auditor **`SIGNOFF`** consumed before coding (clears #385 / flips #386).

## Risks / open questions

1. **`build_check_type`.** Docs default for `can_place_entity` is `ghost_revive`; UI greens track **manual**. Binding this plan to `manual` for both preview and `place`. If live shows drift vs consultant green boxes, auditor may require `manual_ghost` experiment — document outcome; do not hardcode pump rules.
2. **Scan cost.** Radius ≤16 × 4 cardinals is bounded; keep hit cap. Do not raise max without audit.
3. **Character collision.** Standing on the tile can make `can_place_entity` false (known assembler smoke). Document: step aside / expect false underfoot; do not special-case character ignore in v0 unless live proves pumps uniquely need it.
4. **Issue Project Status.** Cloud often cannot flip Projects → `Todo`; PM/consultant set Status when convenient. Sequencing SoT: `active-plan` + this plan.
5. **Optional `charted` field.** Single-point payload includes `charted: bool` so agents can tell fog vs inland collision without a reason taxonomy; auditor may accept omit if docs are clear — prefer keep.

## Related

- Issue: [#369](https://github.com/s1rlon/factogent/issues/369)
- Audit: [#385](https://github.com/s1rlon/factogent/issues/385) (finding), [#386](https://github.com/s1rlon/factogent/issues/386) (signoff thread)
- Terrain: [#358](https://github.com/s1rlon/factogent/issues/358) / [#376](https://github.com/s1rlon/factogent/pull/376); ports: [#363](https://github.com/s1rlon/factogent/issues/363) / [#377](https://github.com/s1rlon/factogent/pull/377); nearest: [#367](https://github.com/s1rlon/factogent/issues/367) / [#382](https://github.com/s1rlon/factogent/pull/382)
- Skills sibling: [#375](https://github.com/s1rlon/factogent/issues/375)
- Place direction: [#197](https://github.com/s1rlon/factogent/issues/197) (closed)
- Observe FoW: [#66](https://github.com/s1rlon/factogent/issues/66)

## Durable why (staged for PM backport)

See [`docs/staging-offshore-pump-place-validity.md`](../staging-offshore-pump-place-validity.md) (indexed from [`docs/memory.md`](../memory.md)).
