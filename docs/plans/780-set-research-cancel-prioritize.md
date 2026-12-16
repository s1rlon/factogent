# Plan: Add `cancel`, `prioritize`, and `clear` actions to `set_research`

**GitHub issue:** [#780](https://github.com/s1rlon/factogent/issues/780)  
**After merge:** [#768](https://github.com/s1rlon/factogent/pull/768) @ `e97d895` on `main` (mod **0.3.76** / MCP **0.3.75**)

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

- Labeled **`P3, parallel`** — touches `research.set` in `research.lua` and `set_research` schema in `mcp_constants.py` (cleanly independent of `get_research` read enhancements `#779`/`#781`).

## Goal

Allow agents to pivot research priorities or undo mistaken queues cleanly via `set_research` by adding optional `action` (`"queue"` default | `"prioritize"` | `"cancel"` | `"clear"`) over vanilla Factorio 2.1 `LuaForce` queue APIs — 100% backwards-compatible with existing `set_research(name=...)` calls (input args unchanged; responses are an additive superset of today's keys) and zero `researched = true` cheats. **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`e97d895`)

| Surface | Today |
|---|---|
| [`research.lua`](../../factorio-api/mod/factogent-api/research.lua) | `research.set(args)` requires `name` and only calls `force.add_research(name)`. No way to cancel active research, remove a queued item, clear the queue, or move a tech to the front. |
| [`mcp_constants.py`](../../factorio-mcp/mcp_constants.py) | `set_research` `inputSchema` requires `["name"]` and has no `action` field. |

## Factorio 2.x Lua API verification

Verified against <https://lua-api.factorio.com/latest/classes/LuaForce.html> (Factorio 2.1.25/2.1.27):

- **`LuaForce::add_research(technology) → boolean`**: append to back of research queue.
- **`LuaForce::cancel_current_research()`**: stop the research currently in progress (advances queue if another tech is queued; Factorio 2.x preserves partial progress on the cancelled technology).
- **`LuaForce.research_queue :: RW array[TechnologyID]`**: read/write the full research queue (writing `{}` clears the queue; writing `{target, existing_1, ...}` reorders cleanly, with the engine validating prerequisites/researchability).

## Contract (binding)

### 1. Tool signature (`set_research`)

```json
{
  "action": "prioritize",
  "name": "military"
}
```

| Arg | Type | Rule |
|---|---|---|
| `action` | `string` (optional, default `"queue"`) | Enum: `"queue"` \| `"prioritize"` \| `"cancel"` \| `"clear"`. Unknown value → `bad arguments`. |
| `name` | `string` (optional depending on `action`) | **Required** for `"queue"` and `"prioritize"`; **optional** for `"cancel"` (omit → cancel `current_research`; provide → remove `name` from `research_queue`, or cancel current if at front); **rejected** on `"clear"` — a non-nil `name` with `action="clear"` is `bad arguments` (reject, not ignore: silent-ignore would mask caller bugs). |

### 2. Semantics per `action` (`research.lua`)

- **`"queue"` (default):** existing `force.add_research(name)` behavior (100% backwards-compatible).
- **`"prioritize"`:**
  - Validate `tech = force.technologies[name]` exists (`"unknown technology"`), is not already researched (`"already researched"`), is researchable / prereqs met (`"cannot queue"` if locked/disabled/trigger-only).
  - Build new queue `{ name, <remaining existing queue entries != name> }` and assign `force.research_queue = new_queue` inside `pcall` (if engine rejects because of prereq order on a trailing entry, fall back cleanly to `{ name }` and report `queue` accurately).
- **`"cancel"`:**
  - If `name == nil`: if `force.current_research == nil` → return ok with `{action="cancel", cancelled=nil, current_research=nil, queue=[]}` (idempotent, not an error); else record `cancelled = force.current_research.name`, call `force.cancel_current_research()`, and return updated `current_research` + `queue`.
  - If `name ~= nil`: validate `name` exists (`"unknown technology"`). If `current_research` matches `name`, call `force.cancel_current_research()`. Else remove `name` from `force.research_queue` (reassigning the filtered array; if `name` wasn't queued, return `"not queued"`).
- **`"clear"`:** set `force.research_queue = {}` (which also cancels current research cleanly in Factorio 2.1) and return `{action="clear", current_research=nil, queue=[]}`. A non-nil `name` is `bad arguments` (see §1).
- **Response (exact shape, all actions on success):** `{action, name?, cancelled?, queued?, current_research, research_progress, queue}` —
  - `action`: echo of the requested action; `name`: echo of the input name for `queue`/`prioritize` (and `cancel` when given); `cancelled`: `cancel` action only.
  - `current_research`: current tech name or `nil` — **same key as `get_research`/`get_state`** (no `current` rename).
  - `research_progress`: `force.research_progress` (number; `0.0` idle) — unchanged from today.
  - `queue`: remaining research queue as `string[]` (empty normalized to `[]` in `mcp_actions.py`).
  - `queued`: `true` for the `queue` action only (preserves today's key); omitted for other actions.
  - **Backwards compatibility:** default `set_research(name=...)` returns a **superset** of today's `{name, queued, current_research, research_progress}` — existing callers and keys are unaffected; `action`/`queue` are purely additive.

### 3. Version pins

Bump `factogent-api` patch and MCP `SERVER_INFO` patch sequentially from `main` at implement time.

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - `research.lua`: extend `research.set` with `action` (`"queue"` | `"prioritize"` | `"cancel"` | `"clear"`); bump `info.json`.
- **MCP (`factorio-mcp/`):**
  - `mcp_constants.py`: add optional `action` enum to `set_research`, make `name` optional in `inputSchema` (validated by mod per `action`), update description, bump `SERVER_INFO`.
  - `mcp_actions.py`: normalize empty Lua `{}` `queue` on `set_research` to `[]` if needed.
  - `README.md`: document `set_research` actions and the exact response shape (`{action, name?, cancelled?, queued?, current_research, research_progress, queue}` — superset of today's keys; `current_research` consistent with `get_research`/`get_state`).
- **Docs & skills:** `docs/factorio-api.md`, `docs/memory.md`, `docs/staging-set-research-actions.md`, and `skill-library/lab-research-automation/SKILL.md`.
- **Tests:** `factorio-mcp/test_offline.py` schema/Lua guards + `factorio-mcp/test_live.py` verifying `queue` → `prioritize` (switches `current` to front while keeping queue) → `cancel` (current & specific queued item) → `clear` (empties queue).

Expected size: ~260–420 lines net — small, clean, single reviewable PR (<1000 lines).

## Out of scope

- Any `researched = true` cheat or progress mutation.
- `get_research` read enhancements (`#779`, `#781`).

## Player skills

**Required** (adds cancel/prioritize/clear verbs to `set_research`). Ship in the **same** implement PR; how-only, surface-agnostic, no new skill IDs or allowlist churn:

| File | Update |
|---|---|
| `skill-library/lab-research-automation/SKILL.md` | Document `set_research` `action="prioritize"` (switch active tech to front), `action="cancel"` (cancel current or remove queued tech), and `action="clear"` (empty queue; `name` rejected). Note the response keeps today's `name`/`queued`/`current_research`/`research_progress` keys and adds `action`/`queue`. |

## Steps

1. **Mod (`research.lua`):** implement `action` dispatch (`queue` / `prioritize` / `cancel` / `clear`) using `LuaForce` queue APIs; bump `info.json`.
2. **MCP (`mcp_constants.py`, `mcp_actions.py`, `README.md`):** update `set_research` schema, normalize empty `queue`, bump `SERVER_INFO`.
3. **Docs & skills:** update `docs/factorio-api.md`, `docs/memory.md`, add `docs/staging-set-research-actions.md`, and update `skill-library/lab-research-automation/SKILL.md`.
4. **Tests:** add offline guards in `factorio-mcp/test_offline.py` and live queue-lifecycle test in `factorio-mcp/test_live.py`.

## Done when

- [ ] Offline CI green ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — `factorio-mcp`, `world-state`, `factorio-api`, lint, and PR-size gate (<1000 net lines).
- [ ] `set_research` remains 100% backwards-compatible for `set_research(name=...)` — response is a superset of today's `{name, queued, current_research, research_progress}` keys — and supports `prioritize`, `cancel`, and `clear` (`clear` + non-nil `name` → `bad arguments`).
- [ ] Live `FACTOGENT_LIVE=1` test verifies `queue`, `prioritize`, `cancel` (current and queued), and `clear`.
- [ ] Docs, staging doc (+ `docs/memory.md`), and `lab-research-automation/SKILL.md` updated.

## Risks / open questions

- **Prerequisite dependency inside existing queue on `prioritize`:** If queue is `[A, B]` where `B` depends on `A`, prioritizing `C` yields `[C, A, B]` (valid), whereas prioritizing `B` ahead of `A` is rejected by Factorio because `A` isn't researched yet. The `pcall` + fallback-or-reject behavior should return `"cannot queue"` cleanly when `name` itself lacks prerequisites, and preserve valid trailing entries when reordering.
