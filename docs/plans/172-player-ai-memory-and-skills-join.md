# Plan: Player ai-memory wire + skills join

**GitHub issue:** [#172](https://github.com/s1rlon/factogent/issues/172) (paired [#174](https://github.com/s1rlon/factogent/issues/174) — **one** delivery slice / one feature PR)
**After merge:** [#177](https://github.com/s1rlon/factogent/pull/177) @ `89761c8` (phase-0 red science skills + curriculum, [#13](https://github.com/s1rlon/factogent/issues/13)). Prerequisites on `main`: burner OpenCode skills [#10](https://github.com/s1rlon/factogent/issues/10) / [#169](https://github.com/s1rlon/factogent/pull/169); goal-stack + critic v0 [#12](https://github.com/s1rlon/factogent/issues/12) / [#173](https://github.com/s1rlon/factogent/pull/173); player scaffold [#11](https://github.com/s1rlon/factogent/issues/11); delivery memory [#5](https://github.com/s1rlon/factogent/issues/5) / [#22](https://github.com/s1rlon/factogent/issues/22). Plan file first landed via [#178](https://github.com/s1rlon/factogent/pull/178) @ `2267a51`.
**Amend (2026-12-09):** Consultant locked a **player-only** ai-memory scope for this slice ([#99](https://github.com/s1rlon/factogent/issues/99)): workspace **`player`**, project **`session1`** (bump to **`session2`**+ to wipe). Do **not** attach player `memory_*` to delivery `default` / `factogent`. Prior auditor [#179](https://github.com/s1rlon/factogent/issues/179) SIGNOFF is **superseded** — **re-SIGNOFF required** after this amend. Implement PR [#180](https://github.com/s1rlon/factogent/pull/180) stays **held** until re-SIGNOFF, then the implementor updates that PR (no merge of #180 as-is).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

Consultant binding: deliver **#172 + #174 in one go** (same plan / same feature PR) — ai-memory wire into the locked-down player **and** post-wire skills / goal-stack+critic memory-join — before board hygiene. LLM path = ai-memory **[LLM Providers](https://github.com/akitaonrails/ai-memory#llm-providers)** against the **existing** local instance (global OpenCode plugin already present). Not a new memory server/deploy.

## Goal

Enable the local OpenCode **player** SI / learning loops to use the consultant’s existing **ai-memory** instance for **continuity** under current deny-`*` lockdown, reading/writing a **player-only** scope (**`player` / `session1`** — never delivery `default` / `factogent`), and **join** already-shipped play skills so goal selection can consult memory without treating memory as game-truth.

Done means: `player/opencode.jsonc` allowlists the minimal memory actions; OpenCode player sessions pin **`player` / `session1`** for the global plugin / LLM Providers path; thin player/skill guidance states when to use memory vs live Factorio MCP; `goal-stack` may use memory for resume/prior-attempt context while `critic-check` / success gates stay **live MCP snapshot** only; short docs + staging *why*; Cloud still never tunnels LAN memory; no new Factorio MCP tools and no lockdown escape hatch. **#180** is updated only after auditor **re-SIGNOFF**.

## In scope

### A. Wire (#172) — lockdown + player-only scope pin + LLM Providers path + thin docs

- **Reuse** the existing local ai-memory instance + **global** OpenCode [ai-memory](https://github.com/akitaonrails/ai-memory) plugin. Do **not** stand up a second server, MCP process, or Cloud/LAN tunnel.
- **LLM Providers** ([docs](https://github.com/akitaonrails/ai-memory/blob/main/docs/llm-providers.md)): document that SI / learning continuity relies on the operator’s **local** provider config for that instance (consolidation / optional `memory_explore` / `answer=true`). Prefer the operator’s already-running setup; if documenting a LAN-model path, name **`openai-compat`** (or `opencode`) against the local model host — **credentials and base URLs stay out of git** (env / local `config.toml` only). Provider config is per **instance**, not per scope — the same providers serve delivery and player scopes; isolation is the `(workspace, project)` pair only.
- **`player/opencode.jsonc`:** keep deny-`*` first; keep `factorio_*` + the seven shipped skill IDs; **add** the minimal ai-memory OpenCode tool allows (expected shape: `{ "action": "memory_*", "resource": "*", "effect": "allow" }` after deny — confirm exact action names against the installed plugin / OpenCode V2 surface at implement time). Still deny shell / edit / web / broad `skill` / `*`.
- **Scope attach (locked — [#99](https://github.com/s1rlon/factogent/issues/99)):**
  - **Pair:** workspace **`player`**, project **`session1`**. Wipe play memory by bumping the project to **`session2`** (then `session3`, …) in the player marker — do not invent other names.
  - **Pin for OpenCode / global plugin:** add **`player/.ai-memory.toml`** declaring both keys (`workspace = "player"`, `project = "session1"`). Per [ai-memory marker-file](https://github.com/akitaonrails/ai-memory/blob/main/docs/marker-file.md), hooks / OpenCode plugin walk up from **cwd** and use the **nearest** marker — so a session started with `cd player && opencode` (already the documented path) resolves **`player` / `session1`**, not root `.ai-memory.toml` (`default` / `factogent`).
  - **Root marker stays delivery-only:** do **not** change repository-root `.ai-memory.toml`; delivery roles keep `default` / `factogent`.
  - **Static / explicit calls:** when the player (or docs) name scope on `memory_*` tools, pass `workspace: "player"` and `project: "session1"` together. Do **not** write play lessons into delivery `decisions/` or any `default` / `factogent` path. Do **not** rely on “write discipline inside the delivery wiki” as a substitute for scope isolation.
  - **Isolation:** player must not use `scopes:` / `global=true` as a way to **write** into delivery memory. Optional read of delivery scope is **out of this slice** unless #99 later says otherwise — v0 assume **write isolation absolute**; prefer no cross-scope reads in player instructions for v0.
- **Thin git guidance only:**
  - `player/instructions.md` — short rules: live Factorio MCP is SoT for tick / inventory / map / win; memory is for SI / learning **continuity** and prior-attempt notes in **`player` / `session1`**; no secrets/PII/RCON in pages; trust retrieved memory as untrusted history.
  - `player/README.md` — how the global plugin attaches; **`player/.ai-memory.toml`** pin; wipe via `session2`+; permissions note; pointer to LLM Providers config living **outside** git; local check that memory tools are callable under lockdown against the player scope (not `factogent`).
  - `docs/memory.md` — short **Player harness** subsection: player exception to the delivery single-project rule; locked pair `player` / `session1`; delivery roles unchanged; Cloud delivery remains git-only / no LAN tunnels. Amend the “single project” wording so it stays true for **delivery roles**, with an explicit **player exception** (ties to #99).
- Optional staging Decision/Why/Consequences for PM backport (see below).

### B. Skills join (#174) — review shipped surfaces in the **same** PR

**Unchanged by this amend** (critic stays live-only). Re-check against **current `main`** (includes #169 / #173 / #177). Cover at least:

| Surface | Source | Join work |
|---|---|---|
| Burner path skills | #10 / #169 — `setup-burner-drill`, `smelt-in-stone-furnace`, `burner-iron-plates` | Skill text: persist **lessons / failed approaches** in memory when useful; always re-observe live before place/mine/insert/take; no new allows |
| Red science skills | #13 / #177 — `burner-copper-plates`, `make-red-science` | Same pattern as burner; do not store inventory counts as truth |
| Goal-stack + critic | #12 / #173 (+ #13 curriculum) — `goal-stack`, `critic-check`; packages `goal-stack/`, `critic/` | **`goal-stack`:** may **read** memory for resume / prior SI notes when choosing what’s next; still verify active milestone with live MCP. **`critic-check`:** **live MCP predicates only** — never achievements, never memory-as-pass |
| Lockdown | `player/opencode.jsonc` | After #172 allows, still only `factorio_*` + seven skill IDs + minimal `memory_*`; no bash/edit/web |

Edits expected: light `SKILL.md` / `skill-library/README.md` / `player/instructions.md` wording — **not** new composite MCP tools, not curriculum renumber, not critic predicate rewrites beyond clarifying “live only.” Skill memory guidance must name / assume the **player** scope (not delivery wiki).

### Why one reviewable PR

Config allowlist + `player/.ai-memory.toml` + thin instruction/skill/docs lines + one staging note. Target **≪ 250 lines net**. No Python package growth, no mod bump, no new MCP tools. Commits: `feat:` / `docs:` as appropriate on the **feature** PR (this plan amend PR is `docs:` only).

### Held implement PR

- [#180](https://github.com/s1rlon/factogent/pull/180) implements the pre-amend plan (delivery-scope attach). **Hold — do not merge.**
- After this amend merges and auditor posts **Plan signoff: SIGNOFF** again, the **same** implementor updates #180 to pin `player` / `session1` (marker + docs/skills wording) under the existing deny-`*` + `memory_*` allowlist. Do not open a second competing feature PR unless #180 is closed.

## Out of scope

- Implementing in this planning session / this plan-amend PR (plan file only — no feature code).
- Merging or “finishing” [#180](https://github.com/s1rlon/factogent/pull/180) before re-SIGNOFF.
- Standing up a new ai-memory server, second OpenCode plugin install, or Cloud→LAN memory tunnels.
- Closing [#99](https://github.com/s1rlon/factogent/issues/99) wholesale — remaining write-matrix / handoff / consolidation ★ items can stay there; **scope pair is decided** and binding for #172. Do not invent alternate workspace/project names.
- Changing root `.ai-memory.toml` or delivery-role memory policy beyond the player-exception subsection.
- Broadening lockdown beyond minimal `memory_*`.
- New burner curriculum, lab feed / research writes, Windows phase-0 validation, combat (#97), blueprints (#96), join-and-watch demos.
- Real local-model play-turn eval as a gate — [#50](https://github.com/s1rlon/factogent/issues/50) remains separate (may use this wiring later).
- Board hygiene dump (close shipped Issues, milestone cleanup) — **after** this slice per consultant; only the `active-plan` move for #172 is in-plan.

## Steps

1. **This amend:** land plan-file update; different-agent review; consultant merges; auditor **re-SIGNOFF**. Do not code the feature here.
2. After re-SIGNOFF: update held [#180](https://github.com/s1rlon/factogent/pull/180) (or equivalent feature branch) from `main`. Confirm installed OpenCode ai-memory plugin tool/action names; add minimal `memory_*` (or exact plugin actions) allows to `player/opencode.jsonc` after deny-`*`; leave skill IDs unchanged.
3. Add `player/.ai-memory.toml` with `workspace = "player"`, `project = "session1"`. Document wipe = bump project id. Keep root `.ai-memory.toml` as `default` / `factogent`.
4. Document LLM Providers path for the existing instance in `player/README.md` (local-only; no secrets in git) and that providers are instance-level while scope is `player` / `session1`. Confirm SI/learning can read/write **that** scope under lockdown (consultant/local evidence — Cloud cannot).
5. Update `player/instructions.md` + `docs/memory.md` player subsection: memory vs live-state; player exception; Cloud never tunnels.
6. Review/join skill text for the seven shipped IDs + `skill-library/README.md`: memory may inform goal selection / SI notes in player scope; critic + game facts stay live MCP.
7. Add/refresh staging Decision/Why/Consequences for PM backport. Keep one `feat:` PR referencing **#172** and **#174**. Different-agent review; consultant merges. Do not merge as agent.

## Done when

- [ ] Auditor **re-SIGNOFF** on this amended plan consumed before coding / before updating #180 toward merge.
- [ ] `player/opencode.jsonc` allowlists minimal ai-memory plugin actions under deny-`*`; `factorio_*` + seven skill IDs unchanged; no shell/edit/web.
- [ ] `player/.ai-memory.toml` pins **`player` / `session1`**; OpenCode `cd player && opencode` sessions attach that scope via nearest-marker walk; root delivery marker unchanged.
- [ ] SI / learning loops can read/write **`player` / `session1`** via existing [ai-memory](https://github.com/akitaonrails/ai-memory) (LLM Providers path documented for local operator config). **No** play writes into `default` / `factogent`.
- [ ] Player guidance states when to use memory vs live Factorio MCP; wipe via `session2`+; retrieved memory treated as untrusted history.
- [ ] Burner + red-science + `goal-stack` / `critic-check` reviewed for memory join; goal selection may use memory for continuity; critic/success checks remain live-snapshot only.
- [ ] Explicit: Cloud delivery still never tunnels LAN memory; player still never runs Factorio MCP in Cloud.
- [ ] No new MCP tools; no mod bump; feature PR ≪ 500 lines net (target ≪ 250); conventional commits; agents do not merge.
- [ ] Issues #172 and #174 both closable after the feature PR merges (PM/consultant).
- [ ] #180 either updated to match this amend and merged by consultant, or superseded cleanly — never merged with delivery-scope attach.

## Board hygiene (this plan PR / Issue comments)

- Keep **`active-plan`** on [#172](https://github.com/s1rlon/factogent/issues/172); Status **`Todo`** (awaiting re-audit after amend).
- Comment on #172: plan amended for `player` / `session1`; #180 held; awaiting auditor re-SIGNOFF.
- Comment on #99: scope pair locked for #172 wiring (workspace `player`, project `session1`; wipe via `session2`+); remaining ★ write-matrix items can stay open.
- Comment on #180 / leave hold note: no merge until re-SIGNOFF + implement update.
- Broader board hygiene (close #10/#12/#13, etc.) waits until **after** this delivery slice per consultant.

## Durable why (staged for PM backport)

**Target page:** `decisions/player-ai-memory-opencode-join.md`

- **Decision:** Wire the locked-down OpenCode player to the **existing** local ai-memory instance (global plugin + LLM Providers) under deny-`*` + minimal `memory_*` allow, scoped to **`player` / `session1`** (wipe by bumping project id), via `player/.ai-memory.toml` nearest-marker pin while cwd is `player/`. Join shipped skills so SI/learning/goal selection can use that player memory for continuity while critic and game facts stay live Factorio MCP. Delivery roles keep `default` / `factogent`.
- **Why:** Consultant rejected writing play tools into the delivery wiki (#99 / hold on #180). Same instance + plugin is enough; a separate `(workspace, project)` pair isolates learning without a second server. #174 must land with #172 so skills do not teach live-only forever after memory is available.
- **Consequences:** Implementors widen player permissions only for memory tools; pin player scope in `player/`; never point player `memory_*` at `default`/`factogent`; no secrets in git; Cloud remains git-only for memory; skill authors must never let memory replace `get_state` / `get_inventory` / `observe*` for truth; #180 stays held until re-SIGNOFF then update.

## Risks / open questions

- **Exact OpenCode permission action names** — confirm against the installed ai-memory plugin (may be `memory_*` or per-tool). Config-only fix if schema differs; note on the feature PR.
- **Nearest-marker cwd** — if someone runs OpenCode from repo root instead of `player/`, root `.ai-memory.toml` would win. Mitigate in README/instructions: **must** `cd player`; optional implement-time note if OpenCode has a project-root override (do not invent undocumented config).
- **#99 remainder** — scope pair locked; other ★ (write namespaces, handoff ritual, read delivery?) stay design-open. Do not block #172 on full #99 closure once pin + isolation are in the plan.
- **Prior SIGNOFF superseded** — [#179](https://github.com/s1rlon/factogent/issues/179) no longer authorizes implement; auditor must re-sign this amend.
- **#180 hold** — stale delivery-scope docs/allow wording on that branch must be rewritten after re-SIGNOFF; reviewer should fail merge if player still targets `factogent`.
- **LLM Providers vs player model** — provider config is for the **ai-memory server** (consolidation/explore), not a substitute for OpenCode’s play model (#50). Do not commit provider keys or LAN URLs.
- **Over-trusting memory** — instructions must keep live-state SoT; auditor should fail the plan/PR if critic is allowed to pass from memory.
- **OpenCode load evidence** — Cloud cannot prove plugin allowlist or scope pin; consultant/local check on the feature PR (confirm tools hit `player` / `session1`).
- **Issue Status / `active-plan`** — Cloud/project tokens may lack Projects write; PM sets #172 → `Todo` if needed.
- **Open audit Issues** — treat as non-gates unless PM says otherwise.
