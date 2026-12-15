# Staging: red-science smoke fuel self-heal (#837)

**Source:** Issue [#837](https://github.com/s1rlon/factogent/issues/837) — found
during #831, implementor-verified pre-existing on `origin/main`. PM triage
2026-12-15: **small direct fix, no plan gate**; consultant-approved menu
prefers smoke self-heal over a starter grant. Related: #792 (baseline
self-heal family), #338 (baseline starters are a project-baseline decision),
#767 (QA baseline seed 1111111111), chop-tree skill / #390 / #474 (tree-safe
mine mechanics).

**Target ai-memory page (when local/PM can reach memory):**
`decisions/smoke-fuel-self-heal.md` (create).

When a local/PM session can reach ai-memory MCP, create that page with the
body below (H1 title included). This file may then be marked ingested or
removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Smokes self-heal solid fuel from the world; the QA baseline stays honest

**Decision:** `smoke_red_science` sources its own solid fuel instead of
relying on baseline grants. `smoke_burner_plates.ensure_fuel` tops solid
fuel up to `FUEL_TARGET=2` (mirrors #792's `wood_target=2` — the smoke picks
fuel twice from main: drill + furnace) by chopping trees at **every** fuel
pick point: the burner smoke's two iron-phase checks and the red-science
copper loop's furnace pick (`smelt_copper`). Mechanics follow the chop-tree
skill and the #792 self-heal family: `type=tree` observe over the spawn grid
(there is no entity named `tree`; `*-stump` corpses and already-tried trees
are skipped), stand off the trunk (`TREE_STAND_CLEAR=1.5` — outside trunk
collision, inside the ~2.7 resource reach), `mine` the live prototype name
with **no explicit duration** (the 10s default is the tree-safe one-call
gate), poll the **wood delta** as the success SoT (a depleted tree clears
quietly, #474). `CHOP_MAX_TREES=4` bounds one heal.

**Why:** on a fresh seed-1111111111 QA world the burner smoke exits `7`
("missing items") at the iron-phase fuel step — `drill_fuel:0`, main
`wood:1/coal:0` — so the canonical red-science acceptance path cannot
complete without solid fuel. A starter/baseline fuel grant would change what
"fresh world" means for every QA/player run (#338 keeps the baseline
decision separate); self-heal keeps the QA baseline honest and exercises real
mechanics. The copper loop burns one fuel per batch, so healing only the
observed iron-phase block would just move the wall — all three pick points
heal.

**Consequences:** step semantics and exit codes are unchanged — when the
world gives no solid fuel the steps still return exit `7` "missing items".
The fuel-sufficient path costs **zero** extra MCP calls (callers pass their
already-read inventory; `get_state` origin is read lazily only when a chop
is needed). `mine` on a tree uses the move shim to the stand-off point
(ensure_ore pattern). Offline coverage: `TestFuelSelfHealOffline` (sufficient
path, chop-one-tree heal, no-tree keeps missing fuel, full-vertical heal
integration); the live gate is a full `smoke_red_science` run on a fresh
local world (exit 0, all steps green). No mod/MCP pin impact — smoke scripts
are verification tooling.