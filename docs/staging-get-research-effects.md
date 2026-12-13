# Staging: get_research effects/unlocks, successors, and level/max_level — #779 decisions

**Intended ai-memory path:** `decisions/get-research-effects-and-progress.md` (new page;
complements `decisions/lab-feed-set-research.md`).
**Origin:** plan [#779](https://github.com/s1rlon/factogent/issues/779) — plan PR
[#782](https://github.com/s1rlon/factogent/pull/782) (signoff: Tree PASS / SIGNOFF on
re-audit `e096539`). Staged by the implementor session (git-only) for PM backport.

## Decision

`get_research` gains **additive-only** sparse per-tech fields (omitted when
empty / single-level — existing consumers unaffected):

- `unlocks_recipes` — sorted `string[]` of `effect.recipe` where
  `effect.type == "unlock-recipe"` (`LuaTechnologyPrototype.effects`).
- `other_effects` — compact array of non-recipe modifiers
  `{type, modifier?, space_location?, quality?, ammo_category?, turret_id?}`.
  **Deliberate omission:** `give-item` (`item`/`count`) and
  `change-recipe-productivity` (`change`) payloads are not carried;
  `LocalisedString` / `effect_description` / `icons` blobs are skipped.
- `successors` — sorted `string[]` of `LuaTechnology.successors` keys
  (forward tech-graph edges: techs listing this tech as a prerequisite).
- `level` / `max_level` / `infinite` — emit `level` only when
  `max_level > 1`; emit `infinite: true` when `max_level >= 4294967295`
  (the `0xffffffff` sentinel, **live-confirmed** on real infinite techs such
  as `health` / `asteroid-productivity` in the QA world), else emit
  `max_level`. All three omitted on standard single-level techs.

Extraction lives in `research.extract_effects(tech)` (module-level, returns
`(unlocks_recipes|nil, other_effects|nil)`) so **#781** (`search` / `unlocks` /
`available_packs` filters) reuses it directly instead of re-walking effects.

**Top-level `research_progress` is unchanged** — it already existed on `main`
(`force.research_progress`, always emitted, `0.0` when idle). The
omit-when-nil alternative was considered and **rejected**: a response-semantics
break for zero benefit. The live test is a regression guard on the existing
field, not a new field.

## Why

- Agents need tech **unlocks/effects**, **forward edges**, and
  multi-level/infinite progress metadata to pick and monitor technologies
  without RCON probes or guessing from memory. `get_research` is the tech
  browser; the fields keep that boundary (read-only, force-global — research
  state is not FoW-gated).
- Sparse/compact shape keeps `filter=locked` dumps cheap (~30–60 bytes/row);
  #781 adds `search`/`unlocks`/`available_packs`/`limit` to avoid dumping all
  ~180 locked Space Age techs.
- `extract_effects` as a shared module function honors the module-shape rule
  (one extractor, reused — not a copy in the #781 filter path).

## Consequences

- Any agent reading `get_research` rows may rely on the sparse fields being
  **absent** (not `null`/empty) when a tech has no such effects / is
  single-level.
- `other_effects` is intentionally lossy for `give-item` /
  `change-recipe-productivity` payloads; if a live need appears, extend in a
  follow-up (do not assume those payloads are present).
- `infinite: true` depends on the `max_level == 4294967295` sentinel; the live
  suite confirms it on a real infinite tech before the flag ships.
- #781 must call `research.extract_effects` rather than re-implement effect
  extraction.