# Plan: MCP rotate + flip (fluid port facing)

**GitHub issue:** [#501](https://github.com/s1rlon/factogent/issues/501)  
**Folds / closes:** [#254](https://github.com/s1rlon/factogent/issues/254) (rotate-only remainder — pickup half already superseded by #319/#334; #501 is the wider write path including flip/mirroring)  
**After merge tip at plan author:** `e5e5e44` on `main` (skills: coordinates-and-terrain / hand-craft)  
**Related observe (read path, do not re-implement):** [#363](https://github.com/s1rlon/factogent/issues/363) direction+mirroring on observe; [#491](https://github.com/s1rlon/factogent/issues/491) / [#500](https://github.com/s1rlon/factogent/issues/500) fluidbox ports

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#501](https://github.com/s1rlon/factogent/issues/501) the sole `active-plan`.** Clear `active-plan` from every other Issue if any remain. **Prefer #501 over #254** — do **not** plan or implement a separate #254 feature PR.

| Queue | Why |
|---|---|
| **#501 (this plan)** | Player/QA missing-tool: post-place **rotate** + **flip** so fluid port facing (boilers, chem plants, fluid assemblers, pipe-to-ground, …) can be corrected without mine+replace |
| [#254](https://github.com/s1rlon/factogent/issues/254) | Older rotate-only board item. **Fold into #501**; PM **closes #254** as duplicate/superseded when this plan PR merges (or when the feature PR ships — prefer close-on-plan-merge with a comment pointing at #501) |
| [#491](https://github.com/s1rlon/factogent/issues/491) / [#500](https://github.com/s1rlon/factogent/issues/500) | Observe fluidbox abut / filter / `flow_direction` — **read** path; compose after rotate/flip, do not ship here |
| [#492](https://github.com/s1rlon/factogent/issues/492) | Live fluidbox neighbours — out of this PR |

## Goal

Add MCP/mod write primitives to **rotate** and **flip** already-placed player-force entities so agents can set **fluid port facing** (and other direction-/mirror-sensitive layout) without mining and re-placing. Done means: thin domain Lua + remotes + two MCP write tools; stable errors when the engine rejects the change; success echoes live `direction` + `mirroring` (same string/bool contract as `observe` / `place`); offline CI + live gate; skills stop saying “no rotate write yet — #254”. **Agents do not merge.**

## Today on `main` (`e5e5e44`)

| Piece | Behavior |
|---|---|
| Mod ([`info.json`](../../factorio-api/mod/factogent-api/info.json)) | **0.3.42** — place/insert/take/set_recipe/…; **no** rotate/flip remotes |
| MCP ([`mcp_constants.py`](../../factorio-mcp/mcp_constants.py)) | `SERVER_INFO` **0.3.38**; `ACTION_TOOLS` omit rotate/flip |
| `place` | Accepts Factorio **2.1 string** `direction` at create time only |
| `observe` (#363+) | Detail rows already expose `direction` + `mirroring` (+ fluidboxes) — agents can **see** wrong facing but cannot **fix** it |
| Skills | Multiple how-skills instruct re-place / cite [#254](https://github.com/s1rlon/factogent/issues/254) for missing rotate (`inserter-mechanics`, `fluid-pipe-networks`, `power-poles-and-steam`, `machine-to-machine-feed`, `turrets-and-walls`, …) |
| Factorio 2.1 API | `LuaEntity.rotate{reverse?=}`, `LuaEntity.flip{horizontal=}`, RW `direction` / `mirroring`, R `supports_direction`; some prototypes silently ignore direction/mirroring writes (esp. square assemblers without active fluid/asymmetry — engine optimization) |

### Root cause (binding)

`place.direction` orients at stamp time. Mid-build fluid/steam QA needs to reorient ports after the entity is down. There is no MCP/mod write for post-place rotate or mirroring, so agents mine+replace (breaks abutments once #491/#500 observe fields are used). #254 tracked rotate-only; #501 is the delivery Issue that also requires **flip**.

## Contract (binding for implementor)

### 1. Entity targeting (reach spirit — **not** inventory finder)

Reuse the same **reach / force / character** spirit as [`entity_inventory.lua`](../../factorio-api/mod/factogent-api/entity_inventory.lua) / `set_recipe` (`x`/`y` required; optional `name` filter; optional `surface`; `agent.ensure_agent_character`; `can_reach_entity`; force **`player`** only):

| Failure | Stable string |
|---|---|
| Missing/non-number coords, bad types, invalid enums | `bad arguments` |
| No entity near aim (after optional name filter) | `no entity` |
| Other force | `wrong force` |
| Out of reach | `out of range` |
| Character missing when ensure fails | `no agent character` |

**Target set:** any reachable **player-force** entity the engine can rotate/flip (not limited to assembling-machines). Prefer nearest matching entity at/near `(x,y)` within the usual aim radius (`util.MINE_RADIUS` or shared constant).

**Do not call `entity_inventory.find_entity_target` as-is** — that helper is **machine-inventory-gated** and skips belts / pipe-to-ground / many orientable entities. Add a small nearest-entity helper in the new domain module (or a shared util) that:

1. `find_entities_filtered` in the aim area (+ optional `name` filter).
2. Skips `character` and ground collectibles (item-on-ground / resources / trees) the same way insert avoids snapping to piles.
3. Picks nearest **valid** entity (no `has_any_machine_inventory` gate).

**Ghosts:** if the engine allows rotate/flip on the ghost entity, support them; otherwise stable `cannot rotate` / `cannot flip` — do not invent ghost-only hacks.

### 2. MCP + mod `rotate`

Add write tool **`rotate`** (remote `factogent.rotate`):

| Field | Rule |
|---|---|
| Args `x`, `y` | Required numbers — aim point |
| Arg `direction` | **Optional** Factorio 2.1 **string name** (same enum / resolve helper as `place` — `util.resolve_direction`). When present → **absolute** set `entity.direction` to that value |
| Arg `reverse` | **Optional** boolean. When `direction` is **omitted** → call `entity.rotate{ reverse = reverse or false }` once (player-R semantics). When `direction` is present → **ignore** `reverse` (or reject both together as `bad arguments` — pick one consistently; prefer **reject both** for clarity) |
| Arg `name` | Optional entity prototype name filter |
| Arg `surface` | Optional; default nauvis resolution via existing util |
| Force | Always **`player`** (no force arg) |

**Mutual exclusion:** exactly one mode — absolute `direction` **or** relative `rotate()` step (`direction` omitted). Empty/unknown direction strings → `bad arguments` (same as place).

**Success path:**

1. Resolve reachable player-force entity.
2. Absolute mode: resolve direction name → assign `entity.direction`; then **read back** live direction. If unchanged from pre-assign when a change was requested → **`cannot rotate`** (covers silent engine no-ops).
3. Relative mode: capture previous direction (+ mirroring if needed); `entity.rotate{ reverse = … }`; if method returns `false` **or** live direction unchanged when a change was expected → **`cannot rotate`**.
4. Success payload (compact): `{ name, position: {x,y}, unit_number?, direction, mirroring }` — `direction` as canonical **string name**; `mirroring` as live boolean (always echo both so agents compose with observe).

**Side effects forbidden:** no teleport, no free place/mine, no recipe/module edits, no force cheat.

### 3. MCP + mod `flip`

Add write tool **`flip`** (remote `factogent.flip`):

| Field | Rule |
|---|---|
| Args `x`, `y` | Required numbers |
| Arg `mirroring` | **Optional** boolean — **absolute** set `entity.mirroring = mirroring` |
| Arg `horizontal` | **Optional** boolean — when `mirroring` is **omitted**, call `entity.flip{ horizontal = horizontal }` (**`horizontal` required** in this mode; missing → `bad arguments`) |
| Arg `name` / `surface` | Same as rotate |
| Force | Always **`player`** |

**Mutual exclusion:** absolute `mirroring` **xor** relative `flip()` (`horizontal`). Prefer **reject both** as `bad arguments`.

**Success path:** assign or `flip()`; **read back** live `mirroring` (and `direction` — flips can change facing). If relative `flip()` returns `false` or absolute assign leaves `mirroring` unchanged when a change was requested → **`cannot flip`**.

**Success payload:** same shape as rotate — `{ name, position, unit_number?, direction, mirroring }`.

### 4. Wire-up / versions / announce

- New domain module preferred: `rotate_flip.lua` (or `orient.lua`) required from `control.lua`; remotes `factogent.rotate` + `factogent.flip`.
- MCP schemas in `mcp_constants.py`; add both to `ACTION_TOOLS` + `ANNOUNCE_TOOLS` (`mcp_announce.py`); server instructions one sentence: wrong facing → `rotate` / `flip`, then re-`observe` ports — do not mine+replace by default.
- Mod `info.json`: **0.3.42 → 0.3.43**
- MCP `SERVER_INFO`: **0.3.38 → 0.3.39**
- Docs: [`docs/factorio-api.md`](../factorio-api.md), [`factorio-mcp/README.md`](../../factorio-mcp/README.md); architecture tool-list bullet if it enumerates writes.
- Staging Decision/Why/Consequences (below) + `docs/memory.md` index row.

### 5. Tests

**Offline CI** (prefer green [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) over hand re-discover):

- Tools listed in schemas / `ACTION_TOOLS` / announce allowlist.
- Lua calls `entity.rotate` / `entity.flip` and/or assigns `.direction` / `.mirroring`; uses shared direction resolve; read-back failure → `cannot rotate` / `cannot flip`.
- Mutual exclusion / bad-args guards; version pins **0.3.43** / **0.3.39**.

**Live (`FACTOGENT_LIVE=1`, seed prefer `284042001`):**

- Place a **direction-sensitive** entity (prefer `boiler`, `pipe-to-ground`, or `burner-mining-drill` / `transport-belt` when inventory allows).
- Absolute `rotate` through cardinals; assert success `direction` + in-world / re-`observe` match.
- Relative `rotate` one step; assert direction advanced (or stable `cannot rotate` only when engine truly refuses).
- `flip` absolute and/or `horizontal`; assert `mirroring` (+ observe ports move for boiler/chem when fixture allows).
- Non-rotatable / silent no-op aim → `cannot rotate` or `cannot flip` (not a false `ok`).
- Map-tolerant skip only when placement/`missing items` blocks — **not** when orientation is wrong.

## In scope

- Mod remotes + MCP `rotate` / `flip` + schemas/dispatch/announce + version bumps.
- Offline + live tests as above.
- Docs + staging *why* + memory index row.
- **Player skills** updates in the **same** feature PR (see below).
- Board hygiene note: close #254 as folded into #501 (PM/implementor comment on close).
- **Why one PR:** two related write tools + tests/docs/skills. Expected **≈ 200–450 lines net**, ≪ 500.

## Out of scope

- Separate #254-only rotate PR (folded here).
- Ground item pickup / new collect verb (already `mine` — #319/#334).
- Observe fluidbox field work (#491/#500/#492/#499/#381) — read path only.
- Blueprint stamp / multi-entity rotate UX (#96).
- Quality / force args; teleport; free rebuild.
- Teaching strategy/goals in skills (how-only).
- Closing umbrella history beyond #254 fold; merging (agents do not merge).

## Player skills

Play-touching MCP write — **required** updates in the **same** implement PR (how-only; surface-agnostic):

| Skill / surface | Change |
|---|---|
| [`inserter-mechanics`](../../skill-library/inserter-mechanics/SKILL.md) | Wrong facing → `rotate` / `flip` then re-`observe` pickup/drop; remove “no rotate write yet — #254” |
| [`fluid-pipe-networks`](../../skill-library/fluid-pipe-networks/SKILL.md) | Pipe-to-ground / wrong mouth → rotate/flip + re-observe; cite #501 tools not re-place-only |
| [`power-poles-and-steam`](../../skill-library/power-poles-and-steam/SKILL.md) | Boiler / pump wrong port facing → rotate/flip; re-read nested `fluidboxes[]` |
| [`machine-to-machine-feed`](../../skill-library/machine-to-machine-feed/SKILL.md) | Inserter facing recovery via rotate/flip |
| [`turrets-and-walls`](../../skill-library/turrets-and-walls/SKILL.md) | Gate facing → rotate (when engine allows) |
| [`craft-place-crafting-machine`](../../skill-library/craft-place-crafting-machine/SKILL.md) | OOS / follow-up pointer: rotate/flip via MCP (replace #254 cite with shipped tools) |
| Allowlist / README | Add tools to any skill allowlist tables that enumerate writes; [`skill-library/README.md`](../../skill-library/README.md) only if it lists MCP verbs |
| `player/opencode.jsonc` / `qa/opencode.jsonc` | Only if they deny-by-default tool lists need the new names (Factorio MCP usually exposes all tools — touch only if an allowlist exists) |

Optional thin skill **only if** needed: do **not** invent a new skill ID unless existing skills cannot carry a short how-paragraph. Prefer editing the rows above.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Add domain Lua + `control.lua` remotes for `rotate` and `flip` (absolute + relative modes; read-back errors).
3. MCP schemas + `ACTION_TOOLS` + announce + server instructions; bump mod **0.3.43** / MCP **0.3.39**.
4. Offline guards + live tests; Offline CI green.
5. Docs + staging + memory index; update Player skills listed above.
6. Open small `feat:` PR referencing **#501** (body notes folds #254). Different-agent review; consultant merges. Do not merge.
7. **Board:** close #254 as duplicate/superseded by #501 (comment links plan + feature PR). Prefer close when feature ships if PM wants evidence first; plan-merge close is OK with clear pointer.
8. **After merge:** coordinator-dispatched **`qa`** `per-feature` on rotate/flip (boiler / pipe-to-ground / inserter; adversarial cannot-rotate cases).

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] MCP/`factogent.rotate` and `factogent.flip` reorient reachable player-force entities; success echoes live `direction` + `mirroring`.
- [ ] Absolute and relative modes work per contract; mutual exclusion + stable `bad arguments` / `cannot rotate` / `cannot flip`.
- [ ] Silent engine no-ops do **not** return false `ok`.
- [ ] Offline CI green; live gate documented (seed `284042001` preferred).
- [ ] Mod **0.3.43** / MCP **0.3.39**; docs list both tools; Player skills updated; PR ≪ 500 lines net; agents do not merge.
- [ ] #254 closed as folded into #501 (or explicitly scheduled close-on-feature-merge in the feature PR body).
- [ ] Post-merge coordinator-dispatched **`qa`** exercises #501 (pass or filed findings).

## Follow-ups (queue, not this PR)

1. [#500](https://github.com/s1rlon/factogent/issues/500) / [#491](https://github.com/s1rlon/factogent/issues/491) observe fluidbox richness — compose with rotate/flip for steam QA.
2. [#492](https://github.com/s1rlon/factogent/issues/492) neighbours / topology.
3. Blueprint multi-rotate (#96) if still needed after single-entity writes.

## Risks / open questions

- **Silent no-ops:** square assemblers without fluid/asymmetry may ignore `.direction` / `.mirroring` writes — read-back → `cannot rotate` / `cannot flip` is binding; do not claim success.
- **Flip vs mirroring vocabulary:** observe already uses `mirroring`; keep that name on success payloads; tool id stays `flip` (matches Factorio `entity.flip`).
- **Connected pipes / fluids:** rotate may leave dangling abutments — agent responsibility to re-pipe; tools must not auto-rebuild networks.
- **Issue Project Status `Todo`:** Cloud often cannot write Projects — PM/consultant flip when convenient; `active-plan` on #501 is the sequencing SoT.

## Durable why (stage for PM backport)

**Target page:** `decisions/mcp-rotate-flip-orientation.md`  
**Staging file (implement PR or this plan follow-up docs touch):** `docs/staging-mcp-rotate-flip-orientation.md` + `docs/memory.md` index row.

**Decision:** Ship MCP/mod **`rotate`** and **`flip`** for reachable player-force entities (absolute direction/mirroring **or** relative engine rotate/flip). Deliver under **#501**; **fold/close #254** (rotate-only leftover) rather than a second plan.

**Why:** `place.direction` is create-time only; steam/fluid QA and mid-build recovery need post-place orientation without mine+replace. Observe already exposes `direction`/`mirroring` (#363) and is growing fluidbox detail (#491/#500) — write path must catch up. #501 is the player-feedback Issue that explicitly requires flip; #254’s rotate remainder is a subset.

**Consequences:** Two write tools + version bump; skills teach rotate/flip then re-observe; #254 leaves the board; fluid observe Issues stay separate read work.
