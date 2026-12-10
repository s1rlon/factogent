# Plan: QA OpenCode player agent (`player-qa`)

**GitHub issue:** [#185](https://github.com/s1rlon/factogent/issues/185)
**After merge:** [#188](https://github.com/s1rlon/factogent/pull/188) @ `d2b8c90` (player feedback via allowlisted `gh issue create`, [#184](https://github.com/s1rlon/factogent/issues/184)). Prerequisites on `main`: player scaffold [#11](https://github.com/s1rlon/factogent/issues/11); skills join + ai-memory pin [#172](https://github.com/s1rlon/factogent/issues/172) / [#174](https://github.com/s1rlon/factogent/issues/174); `file-player-feedback` skill + narrow create shell (#184 / #188).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

Consultant binding (preferences + [#185](https://github.com/s1rlon/factogent/issues/185) + amend before merge of plan PR): delivery order is **#184 → #185 → then seed a `player-qa` Issue queue**. This slice adds a **separate primary** local QA harness (`player-qa`) — **not** an OpenCode subagent of `player` — with adversarial play that **must** file through `file-player-feedback`. Primary client is **OpenCode**; **local Grok CLI** is also allowed when a smarter model is needed. **Not** Cloud Grok Build / Cursor Cloud delivery play. Do **not** invent a sibling top-level tool dir; do **not** seed the QA Issue backlog in this PR.

## Goal

Ship a locked-down **separate primary** agent **`player-qa`** beside the existing **`player`**, sharing the same Factorio MCP, skill-library surface, `memory_*` pin, and `file-player-feedback` channel — but with **adversarial** instructions that probe edge cases (tool failures, ambiguous skill text, lockdown gaps, red-science path nits) and **mandatory** Issue filing when findings land.

Done means: `player/opencode.jsonc` defines **`player-qa` as its own `mode: "primary"` peer** (never nested under / spawned by `player`); `default_agent` stays `player`; QA has its own instructions file; permissions reuse the shipped allow surface (plus **narrow read-only `gh` list/view** on `player-qa` only so it can select work once a seed queue exists); docs cover **cwd always `player/`**, OpenCode select, **workflow** (freestyle vs `player-qa` Issues + **stop conditions**), **both launch paths** (OpenCode + local Grok CLI), peaceful biters until [#97](https://github.com/s1rlon/factogent/issues/97), local-only / **Grok Build delivery agents still do not play**, no merge/admin; the **picking contract** for `player-qa`-labeled Issues is written; **seeding that queue is an explicit follow-up Issue** (not this PR).

## In scope

### Binding shape (decide here — implement exactly this)

| Piece | Choice |
|---|---|
| Layout | Stay in **`player/`**. **No** new top-level `player-qa/` tool dir |
| Agent relationship | **Separate primary** OpenCode agent — **not** a subagent / child / tool of `player`. No `@player` nesting, no `mode` that makes QA only invocable from the completion agent |
| Agent ID | OpenCode agent key **`player-qa`** |
| Default | Keep `default_agent: "player"` — consultant must **explicitly** select `player-qa` |
| Launch cwd | **Always `cd player`** (nearest `.ai-memory.toml` → `player` / `session1`) for OpenCode **and** local Grok CLI |
| Instructions | New **`player/qa-instructions.md`** (adversarial, **client-neutral**). Leave `player/instructions.md` as the completion-path prompt (README cross-link OK) |
| Clients | **(1) OpenCode** (primary harness) **(2) local Grok CLI** when a smarter model is needed — same Factorio MCP + skills + `file-player-feedback`. **Not** Cloud Grok Build, **not** Cursor Cloud catalog play, **not** `@grok/agent-sdk` hosted delivery |
| MCP / skills | **Same** Factorio MCP + skill-library discovery as `player` (OpenCode: existing `mcp.servers.factorio` + `skills: ["../skill-library"]`; Grok CLI: wire the **same** server command + skill/instructions surface — implementor documents the working local invoke; thin local-only config OK if required, **no** Cloud model ids/keys in git) |
| Skill allowlist | **Same** eight skill IDs as `player` (burner path, goal-stack, critic-check, **`file-player-feedback`**) — not a thinner QA-only allowlist in v0 |
| Feedback | **Mandatory** use of skill **`file-player-feedback`** for bugs / suggestions / instruction nits (same create-only argv + labels as #184) |
| Auth | Local play-host `gh` only — never Cloud `GH_TOKEN`, never `donotmakemistake` App token |
| Biters | **Peaceful** worlds only until combat [#97](https://github.com/s1rlon/factogent/issues/97) — same rule as demos / live tests ([`docs/operations.md`](../operations.md)) |
| Host | **Local only** — Cloud / Grok Build **delivery** agents never play and never get Factorio MCP |
| Powers | Deny-`*` first (OpenCode); no edit/web; no `gh pr *`; no Issue close/edit/comment; no merge/admin. Grok CLI path must not widen beyond the same effective allow surface |

### Permissions (`player/opencode.jsonc`)

- Keep the existing **`player`** block unchanged (including create-only shell).
- Add **`agents.player-qa`** as a **sibling primary**:
  - **`mode: "primary"`** — required. Do **not** use subagent / nested / `mode` that only runs under `player`. If the local OpenCode build rejects two primaries, fix with the smallest config that still yields a **separately selectable** peer agent (document on the feature PR) — still **not** “spawned by player”.
  - `system: "{file:./qa-instructions.md}"`
  - Same deny-`*` → `factorio_*` → `memory_*` → eight skill allows → shell `gh issue create --repo s1rlon/factogent *`
  - **Additionally** (QA only — so picking works once seeds exist):
    1. `{ "action": "shell", "resource": "gh issue list --repo s1rlon/factogent --label player-qa *", "effect": "allow" }`
    2. `{ "action": "shell", "resource": "gh issue view * --repo s1rlon/factogent *", "effect": "allow" }` **or** the argv order that the local OpenCode scanner accepts for `gh issue view <n> --repo s1rlon/factogent` (implementor verifies one working pattern; keep `--repo s1rlon/factogent` mandatory; do **not** allow `gh issue *` / `gh *`)

Do **not** give `player` the list/view allows in this slice (main player stays create-only). Do **not** allow Issue comment/close/edit/PR.

### Adversarial instructions (`player/qa-instructions.md`)

Client-neutral prompt (OpenCode **or** local Grok CLI), short. Must include:

1. **Role:** You are the **QA** Factorio agent for factogent — a **separate** harness from the completion `player`, not its subagent. Probe edges; do not “finish the game” as the primary goal.
2. **Same tools:** Act through Factorio MCP for game actions; load the same play skills when exercising them; trust live state over memory; no raw Lua / broad shell / edit / web.
3. **Adversarial focus (examples, not a megascript):**
   - Tool `ok=false` / wrong payload vs live `get_state` / inventory / observe
   - Ambiguous or contradictory skill text vs live MCP
   - Lockdown gaps (attempt denied actions should fail closed — note if they do not)
   - Red-science / burner-path edge cases (missing reach, empty inventories, craft-queue stalls, observe paging)
4. **Mandatory feedback:** On a clear finding, load **`file-player-feedback`** and file one Issue (`player-feedback` + `bug`/`enhancement`) per #184 rules — no secrets/PII/RCON/home paths/tokens. Resume probing after create (until a stop condition).
5. **Peaceful biters** until #97 — do not require combat / non-peaceful saves.
6. **Local only** — never assume Cloud RCON, Cloud Grok Build, or delivery tokens.
7. **Work selection + stop conditions** (see workflow below).

### Launch paths (document both)

Always start from **`player/`**:

```bash
cd player
```

| Path | When | How (implementor records exact working argv on the feature PR) |
|---|---|---|
| **OpenCode** (primary) | Default QA harness | Select agent **`player-qa`** explicitly (CLI flag and/or UI — **not** by asking `player` to spawn a subagent). `default_agent` remains `player`, so a bare `opencode` still starts the completion agent |
| **Local Grok CLI** | When the consultant wants a **smarter** model for the same QA job | Local Grok CLI session against the **same** `qa-instructions.md` + Factorio MCP (`python3 ../factorio-mcp/server.py`) + skill-library / `file-player-feedback` + local `gh` auth. Provider/model/endpoint stay in **local** config/env — **never** committed. **Not** Cloud Grok Build; **not** Cursor Cloud delivery agents playing Factorio |

Docs must state explicitly: **Grok Build / Cloud delivery agents still do not play** and still do not get Factorio MCP / RCON.

### Workflow: freestyle vs `player-qa` Issues + stop conditions

| Mode | When | Behavior | Stop when (any) |
|---|---|---|---|
| **Issue-driven** | Open Issues labeled **`player-qa`** exist (after seed follow-up) | `gh issue list --repo s1rlon/factogent --label player-qa …`; pick **oldest open** unless the consultant names a number; `gh issue view` that Issue; probe that scenario; file findings via `file-player-feedback` (do **not** close/edit the seed Issue) | Consultant ends the session; the named/oldest seed scenario is probed and feedback filed (or blocked with a filed Issue); consultant says stop |
| **Freestyle** | No `player-qa`-labeled Issues yet, or consultant asks for open-ended probes | Adversarial probes against today’s MCP + skills + lockdown (red-science path edges). Still file via `file-player-feedback` | Consultant ends the session; consultant-stated time/finding budget; or a short probe pass over the focus areas above with no new clear findings |
| **Follow-up (out of this PR)** | After #185 feature ships | PM/planner **seeds** a small backlog of Issues labeled `player-qa` | — |

Never treat “complete Factorio / hold red science” as the QA stop condition. Never close seed Issues from the agent.

Bootstrap repo label **`player-qa`** once if missing (`gh label create player-qa --description "Queued edge-case probes for the local player-qa agent" --color "B60205"` or UI). Distinct from `player-feedback` (findings) vs `player-qa` (queued probes).

### Docs

- `player/README.md` — table row for `qa-instructions.md`; **cwd always `player/`**; **when to run QA vs main player**; OpenCode select for separate primary `player-qa`; **local Grok CLI** alternate path (smarter model; same MCP/skills/feedback; not Cloud); workflow freestyle vs Issue-driven + stop conditions; peaceful + local-only; **Grok Build delivery agents do not play**; list/view allows are QA-only (OpenCode).
- `docs/architecture.md` — separate primary `player-qa` (#185) shares Factorio MCP + skills + `file-player-feedback`; OpenCode primary + optional local Grok CLI; adversarial; local/peaceful; not a subagent of `player`; Cloud/Grok Build delivery still does not play.
- `docs/operations.md` — bullets: start cwd `player/`; OpenCode vs local Grok CLI launch; workflow modes; still peaceful / LAN-only.
- Optional staging why: `docs/staging-player-qa-opencode-agent.md` → `decisions/player-qa-opencode-agent.md` for PM backport.

### Why one reviewable PR

OpenCode agent block + one client-neutral instructions file + thin README/architecture/operations (+ optional staging / thin local Grok CLI wiring notes). Target **≪ 300 lines net**. No Python packages, no mod bump, no new MCP tools, no seed Issue backlog, no GitHub MCP, no Cloud play path.

## Out of scope

- **Seeding** the `player-qa` labeled Issue queue / backlog content — **follow-up after this slice merges**.
- Making `player-qa` an OpenCode **subagent** of `player`, or any design where QA only runs nested under the completion agent.
- Changing the main `player` completion prompt beyond README cross-links; do not make `player` adversarial.
- Cloud Grok Build / Cursor Cloud / `@grok/agent-sdk` hosted play; committing Grok/OpenCode model ids, endpoints, or keys.
- GitHub MCP; `gh issue comment` / close / edit; PR create/review/merge from either agent.
- Broadening lockdown (`shell` `*`, `edit`, `webfetch`, `skill` `*`, `gh *`).
- Giving `player` list/view shell allows.
- Replacing CI `smoke_*.py` / Offline CI.
- Combat / non-peaceful worlds (#97); blueprints (#96); model wiring for completion player (#50); parameterized skill consolidation (#182); separate QA ai-memory project (keep `player` / `session1` pin for v0).
- New Factorio MCP tools solely for QA.

## Steps

1. Land **this plan file** (`docs:` PR, including consultant amend). Label [#185](https://github.com/s1rlon/factogent/issues/185) **`active-plan`**; Status **`Todo`**; clear `active-plan` from [#184](https://github.com/s1rlon/factogent/issues/184). Hand to auditor after consultant merge of the plan PR. Do not implement in the planning session.
2. After **`Plan signoff: SIGNOFF`**: branch from `main`; add `player/qa-instructions.md` with separate-primary role, peaceful/local rules, mandatory `file-player-feedback`, freestyle vs Issue-driven workflow, and stop conditions.
3. Update `player/opencode.jsonc`: add **sibling** `agents.player-qa` with `mode: "primary"`, shared MCP/skills allows + create shell + QA-only list/view; leave `default_agent` and `player` block intact. Do not nest under `player`.
4. Update `player/README.md`, `docs/architecture.md`, `docs/operations.md` for cwd, OpenCode select, local Grok CLI path, workflow/stops, Cloud/Grok Build non-play; bootstrap `player-qa` label; optional staging Decision/Why. If local Grok CLI needs a thin in-repo pointer (e.g. README-only command + env names), keep secrets out of git.
5. Local verify (consultant / play host — Cloud/Grok Build cannot): peaceful save; **`cd player`** → OpenCode select **`player-qa`** (confirm it is **not** spawned from `player`) → `factorio_ping` / load a skill → deny blocks `gh pr list` → `file-player-feedback` create works → `gh issue list --label player-qa` allowed (empty OK). Optionally smoke the **local Grok CLI** path with the same instructions/MCP (redacted evidence). Paste evidence on the feature PR.
6. Open small `feat:` PR referencing **#185** only. Different-agent review; consultant merges. Agents do not merge.
7. After merge: PM opens / nominates the **seed-queue follow-up** Issue. Do not smuggle seeds into the feature PR.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before feature coding.
- [ ] `player/qa-instructions.md` exists with adversarial mandate, separate-primary (not subagent) wording, peaceful/local rules, mandatory `file-player-feedback`, freestyle vs Issue-driven workflow, and stop conditions (seed queue called out as follow-up).
- [ ] `player/opencode.jsonc` defines **sibling primary** `player-qa` reusing Factorio MCP + eight skills + create shell; QA-only narrow list/view; `default_agent` remains `player`; `player` permissions unchanged; QA is not nested under `player`.
- [ ] README + architecture (+ operations) document: cwd `player/`; OpenCode select; **local Grok CLI** alternate; workflow + stops; local-only; peaceful until #97; **Grok Build delivery agents do not play**.
- [ ] Repo has label `player-qa` (bootstrap once). No seed Issues created in the feature PR.
- [ ] Deny-`*` still blocks unrelated shell/edit/web/`gh pr` / merge; no GitHub MCP; no CI replacement claim; no Cloud play path.
- [ ] Feature PR ≪ 500 lines net (target ≪ 300); conventional commits; agents do not merge.

## Board hygiene (this plan PR / Issue comments)

- Keep **`active-plan`** on [#185](https://github.com/s1rlon/factogent/issues/185); Status **`Todo`** (awaiting audit after plan merge).
- `active-plan` already cleared from [#184](https://github.com/s1rlon/factogent/issues/184); PM may close #184 if acceptance is complete.
- Comment on #185 when this amend lands: separate primary + local Grok CLI + workflow/stops; seed queue still deferred.
- Do **not** file the seed-queue Issue until #185’s feature PR has merged (or PM explicitly sequences otherwise).

## Durable why (staged for PM backport)

**Target page:** `decisions/player-qa-opencode-agent.md`

- **Decision:** Factogent gets a **separate primary** local agent `player-qa` inside `player/` (not a sibling product dir, **not** an OpenCode subagent of `player`) that shares Factorio MCP + skill-library + `file-player-feedback`. Primary client is OpenCode; **local Grok CLI** is allowed for a smarter model on the same surface. Seed Issues for label `player-qa` are a follow-up after the agent ships. Peaceful biters until #97; local-only; Cloud/Grok Build delivery agents do not play; no merge/admin.
- **Why:** Consultant wants continuous edge-case pressure without turning the completion player into a critic, without nesting QA under that agent, without Cloud RCON, and without replacing offline CI. A second primary keeps selection explicit (`cd player` + choose QA). Local Grok CLI covers harder probes when the default local model is not enough, without opening Cloud play. Reusing #184’s create channel keeps lockdown small; separating the seed queue avoids a megapr of synthetic Issues.
- **Consequences:** Implementors add one client-neutral instructions file + sibling primary agent block + docs for both launch paths and stop conditions; auditors fail the PR if QA is wired as a subagent of `player`, if Cloud/Grok Build play is prescribed, if shell widens to `gh *`, if seed Issues are bulk-created here, or if `player` becomes adversarial by default.

## Risks / open questions

- **OpenCode two primaries** — some builds may be picky; implementor records the working select invoke and the smallest config that keeps QA a **separately selectable primary** (never “ask player to spawn QA”).
- **Local Grok CLI surface** — MCP/skills wiring differs from OpenCode; implementor documents one working local recipe; do not invent a second product tree or commit secrets. If lockdown cannot be mirrored 1:1, document the gap and keep the effective allow surface no wider than OpenCode’s.
- **`gh issue view` argv / scanner** — keep `--repo s1rlon/factogent`; prefer one documented argv order over widening allows.
- **Empty seed queue** — freestyle may be noisy; mitigate with “file only on clear findings” + stop conditions until the follow-up seeds focused Issues.
- **Shared `player` / `session1` memory** — QA notes may mix with completion SI; acceptable for v0.
- **Label missing** — bootstrap `player-qa` once; list filter fails closed if skipped.
- **Open `audit:` Issues** — treat as non-gates unless PM says otherwise.
