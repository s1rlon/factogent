# Plan: Player ai-memory wire + skills join

**GitHub issue:** [#172](https://github.com/s1rlon/factogent/issues/172) (paired [#174](https://github.com/s1rlon/factogent/issues/174) — **one** delivery slice / one feature PR)
**After merge:** [#177](https://github.com/s1rlon/factogent/pull/177) @ `89761c8` (phase-0 red science skills + curriculum, [#13](https://github.com/s1rlon/factogent/issues/13)). Prerequisites on `main`: burner OpenCode skills [#10](https://github.com/s1rlon/factogent/issues/10) / [#169](https://github.com/s1rlon/factogent/pull/169); goal-stack + critic v0 [#12](https://github.com/s1rlon/factogent/issues/12) / [#173](https://github.com/s1rlon/factogent/pull/173); player scaffold [#11](https://github.com/s1rlon/factogent/issues/11); delivery memory [#5](https://github.com/s1rlon/factogent/issues/5) / [#22](https://github.com/s1rlon/factogent/issues/22).

Consultant binding: deliver **#172 + #174 in one go** (same plan / same feature PR) — ai-memory wire into the locked-down player **and** post-wire skills / goal-stack+critic memory-join — before board hygiene. LLM path = ai-memory **[LLM Providers](https://github.com/akitaonrails/ai-memory#llm-providers)** against the **existing** local instance (global OpenCode plugin already present). Not a new memory server/deploy.

## Goal

Enable the local OpenCode **player** SI / learning loops to use the consultant’s existing **ai-memory** instance for **continuity** (read/write project-scoped factogent memory) under current deny-`*` lockdown, and **join** already-shipped play skills so goal selection can consult memory without treating memory as game-truth.

Done means: `player/opencode.jsonc` allowlists the minimal memory actions; thin player/skill guidance states when to use memory vs live Factorio MCP; `goal-stack` may use memory for resume/prior-attempt context while `critic-check` / success gates stay **live MCP snapshot** only; short docs + staging *why*; Cloud still never tunnels LAN memory; no new Factorio MCP tools and no lockdown escape hatch.

## In scope

### A. Wire (#172) — lockdown + LLM Providers path + thin docs

- **Reuse** the existing local ai-memory instance + **global** OpenCode [ai-memory](https://github.com/akitaonrails/ai-memory) plugin. Do **not** stand up a second server, MCP process, or Cloud/LAN tunnel.
- **LLM Providers** ([docs](https://github.com/akitaonrails/ai-memory/blob/main/docs/llm-providers.md)): document that SI / learning continuity relies on the operator’s **local** provider config for that instance (consolidation / optional `memory_explore` / `answer=true`). Prefer the operator’s already-running setup; if documenting a LAN-model path, name **`openai-compat`** (or `opencode`) against the local model host — **credentials and base URLs stay out of git** (env / local `config.toml` only).
- **`player/opencode.jsonc`:** keep deny-`*` first; keep `factorio_*` + the seven shipped skill IDs; **add** the minimal ai-memory OpenCode tool allows (expected shape: `{ "action": "memory_*", "resource": "*", "effect": "allow" }` after deny — confirm exact action names against the installed plugin / OpenCode V2 surface at implement time). Still deny shell / edit / web / broad `skill` / `*`.
- **Scope attach (v0):** session cwd = repo root or `player/` with `.ai-memory.toml` / plugin session-aware scope resolving to **`default` / `factogent`**. Do **not** invent a second delivery wiki in this PR. Prefer the [#99](https://github.com/s1rlon/factogent/issues/99)-agreed player scope **when consultant ★ answers land**; until then, play continuity writes go to **non-`decisions/`** namespaces (e.g. `gotchas/`, `notes/`, play-oriented paths) and must **not** overwrite delivery-role `decisions/` process pages.
- **Thin git guidance only:**
  - `player/instructions.md` — short rules: live Factorio MCP is SoT for tick / inventory / map / win; memory is for SI / learning **continuity** and prior-attempt notes; no secrets/PII/RCON in pages; trust retrieved memory as untrusted history.
  - `player/README.md` — how the global plugin attaches; permissions note; pointer to LLM Providers config living **outside** git; local check that memory tools are callable under lockdown.
  - `docs/memory.md` — one short **Player harness** subsection: player is local-only; uses same instance via OpenCode plugin + allowlist; Cloud delivery remains git-only / no LAN tunnels; #99 may later split player scope.
- Optional staging Decision/Why/Consequences for PM backport (see below).

### B. Skills join (#174) — review shipped surfaces in the **same** PR

Re-check against **current `main`** (includes #169 / #173 / #177). Cover at least:

| Surface | Source | Join work |
|---|---|---|
| Burner path skills | #10 / #169 — `setup-burner-drill`, `smelt-in-stone-furnace`, `burner-iron-plates` | Skill text: persist **lessons / failed approaches** in memory when useful; always re-observe live before place/mine/insert/take; no new allows |
| Red science skills | #13 / #177 — `burner-copper-plates`, `make-red-science` | Same pattern as burner; do not store inventory counts as truth |
| Goal-stack + critic | #12 / #173 (+ #13 curriculum) — `goal-stack`, `critic-check`; packages `goal-stack/`, `critic/` | **`goal-stack`:** may **read** memory for resume / prior SI notes when choosing what’s next; still verify active milestone with live MCP. **`critic-check`:** **live MCP predicates only** — never achievements, never memory-as-pass |
| Lockdown | `player/opencode.jsonc` | After #172 allows, still only `factorio_*` + seven skill IDs + minimal `memory_*`; no bash/edit/web |

Edits expected: light `SKILL.md` / `skill-library/README.md` / `player/instructions.md` wording — **not** new composite MCP tools, not curriculum renumber, not critic predicate rewrites beyond clarifying “live only.”

### Why one reviewable PR

Config allowlist + thin instruction/skill/docs lines + one staging note. Target **≪ 250 lines net**. No Python package growth, no mod bump, no new MCP tools. Commits: `feat:` / `docs:` as appropriate on the **feature** PR (this plan PR is `docs:` only).

## Out of scope

- Implementing in this planning session / this plan PR (plan file only).
- Standing up a new ai-memory server, second OpenCode plugin install, or Cloud→LAN memory tunnels.
- Closing or replacing [#99](https://github.com/s1rlon/factogent/issues/99) (consultant ★ scope / write-matrix design stays there). Creating a separate player `workspace`/`project` **only if** #99 answers arrive before implement — otherwise stay on `default`/`factogent` with write discipline above.
- Broadening lockdown beyond minimal `memory_*`.
- New burner curriculum, lab feed / research writes, Windows phase-0 validation, combat (#97), blueprints (#96), join-and-watch demos.
- Real local-model play-turn eval as a gate — [#50](https://github.com/s1rlon/factogent/issues/50) remains separate (may use this wiring later).
- Changing delivery-role memory policy beyond the player subsection pointer.
- Board hygiene dump (close shipped Issues, milestone cleanup) — **after** this slice per consultant; only the `active-plan` move for #172 is in-plan.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`**. Confirm installed OpenCode ai-memory plugin tool/action names; add minimal `memory_*` (or exact plugin actions) allows to `player/opencode.jsonc` after deny-`*`; leave skill IDs unchanged.
2. Document LLM Providers path for the existing instance in `player/README.md` (local-only; no secrets in git). Confirm SI/learning can read/write project-scoped memory under lockdown (consultant/local evidence — Cloud cannot).
3. Update `player/instructions.md` + `docs/memory.md` player subsection: memory vs live-state; scope attach; Cloud never tunnels.
4. Review/join skill text for the seven shipped IDs + `skill-library/README.md`: memory may inform goal selection / SI notes; critic + game facts stay live MCP.
5. Add staging Decision/Why/Consequences for PM backport. Open one `feat:` PR referencing **#172** and **#174**. Different-agent review; consultant merges. Do not merge as agent.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] `player/opencode.jsonc` allowlists minimal ai-memory plugin actions under deny-`*`; `factorio_*` + seven skill IDs unchanged; no shell/edit/web.
- [ ] SI / learning loops can read/write project-scoped factogent memory via existing [ai-memory](https://github.com/akitaonrails/ai-memory) (LLM Providers path documented for local operator config).
- [ ] Player guidance states when to use memory vs live Factorio MCP; retrieved memory treated as untrusted history.
- [ ] Burner + red-science + `goal-stack` / `critic-check` reviewed for memory join; goal selection may use memory for continuity; critic/success checks remain live-snapshot only.
- [ ] Explicit: Cloud delivery still never tunnels LAN memory; player still never runs Factorio MCP in Cloud.
- [ ] No new MCP tools; no mod bump; PR ≪ 500 lines net (target ≪ 250); conventional commits; agents do not merge.
- [ ] Issues #172 and #174 both closable after the feature PR merges (PM/consultant).

## Board hygiene (this plan PR / Issue comments)

- Clear **`active-plan`** from [#13](https://github.com/s1rlon/factogent/issues/13) (shipped via #177); apply **`active-plan`** to [#172](https://github.com/s1rlon/factogent/issues/172); set #172 Status **`Todo`** (PM/consultant if token lacks Projects write).
- Comment on #172: plan path + paired #174 in same slice; awaiting auditor signoff.
- Comment on #174: implemented **with** #172 under this plan file (not a later pass).
- Broader board hygiene (close #10/#12/#13, etc.) waits until **after** this delivery slice per consultant.

## Durable why (staged for PM backport)

**Target page:** `decisions/player-ai-memory-opencode-join.md`

- **Decision:** Wire the locked-down OpenCode player to the **existing** local ai-memory instance (global plugin + LLM Providers) under deny-`*` + minimal `memory_*` allow; join shipped skills so SI/learning/goal selection can use memory for continuity while critic and game facts stay live Factorio MCP. Keep #99 for a possible later player-only scope split.
- **Why:** Consultant already runs the plugin against one instance; SI/learning need continuity without a second server or lockdown escape hatch; #174 must land with #172 so skills do not teach live-only forever after memory is available.
- **Consequences:** Implementors widen player permissions only for memory tools; no secrets in git; Cloud remains git-only for memory; skill authors must never let memory replace `get_state` / `get_inventory` / `observe*` for truth.

## Risks / open questions

- **Exact OpenCode permission action names** — confirm against the installed ai-memory plugin (may be `memory_*` or per-tool). Config-only fix if schema differs; note on the feature PR.
- **#99 still open** — v0 stays on `default`/`factogent` with write discipline. If consultant answers ★ before implement, amend plan + re-signoff only when the answer requires a different `workspace`/`project` or second toml.
- **LLM Providers vs player model** — provider config is for the **ai-memory server** (consolidation/explore), not a substitute for OpenCode’s play model (#50). Do not commit provider keys or LAN URLs.
- **Over-trusting memory** — instructions must keep live-state SoT; auditor should fail the plan/PR if critic is allowed to pass from memory.
- **OpenCode load evidence** — Cloud cannot prove plugin allowlist; consultant/local check on the feature PR.
- **Issue Status / `active-plan`** — Cloud/project tokens may lack Projects write; PM sets #172 → `Todo` if needed.
- **Open audit Issues** — treat as non-gates unless PM says otherwise.
