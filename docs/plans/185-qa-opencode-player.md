# Plan: QA OpenCode player agent (`player-qa`)

**GitHub issue:** [#185](https://github.com/s1rlon/factogent/issues/185)
**After merge:** [#188](https://github.com/s1rlon/factogent/pull/188) @ `d2b8c90` (player feedback via allowlisted `gh issue create`, [#184](https://github.com/s1rlon/factogent/issues/184)). Prerequisites on `main`: player scaffold [#11](https://github.com/s1rlon/factogent/issues/11); skills join + ai-memory pin [#172](https://github.com/s1rlon/factogent/issues/172) / [#174](https://github.com/s1rlon/factogent/issues/174); `file-player-feedback` skill + narrow create shell (#184 / #188).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

Consultant binding (preferences + [#185](https://github.com/s1rlon/factogent/issues/185)): delivery order is **#184 → #185 → then seed a `player-qa` Issue queue**. This slice is the **second OpenCode agent profile** only — adversarial local play that **must** file through `file-player-feedback`. Do **not** invent a sibling top-level tool dir; do **not** seed the QA Issue backlog in this PR.

## Goal

Ship a locked-down local OpenCode agent **`player-qa`** beside the existing **`player`**, sharing the same Factorio MCP, skill-library discovery, `memory_*` pin, and `file-player-feedback` channel — but with **adversarial** instructions that probe edge cases (tool failures, ambiguous skill text, lockdown gaps, red-science path nits) and **mandatory** Issue filing when findings land.

Done means: `player/opencode.jsonc` defines both agents; `default_agent` stays `player`; QA has its own instructions file; permissions reuse the shipped allow surface (plus **narrow read-only `gh` list/view** on `player-qa` only so it can select work once a seed queue exists); docs say when to run QA vs main player, peaceful biters until [#97](https://github.com/s1rlon/factogent/issues/97), local-only / no Cloud play, no merge/admin; the **picking contract** for `player-qa`-labeled Issues is written; **seeding that queue is an explicit follow-up Issue** (not this PR).

## In scope

### Binding shape (decide here — implement exactly this)

| Piece | Choice |
|---|---|
| Layout | Stay in **`player/`** (second agent profile). **No** new top-level `player-qa/` tool dir |
| Agent ID | OpenCode agent key **`player-qa`** |
| Default | Keep `default_agent: "player"` — consultant must **explicitly** select `player-qa` |
| Instructions | New **`player/qa-instructions.md`** (adversarial). Leave `player/instructions.md` as the completion-path prompt (one-line cross-link OK in README only) |
| MCP / skills | **Same** `mcp.servers.factorio` + `skills: ["../skill-library"]` as `player` |
| Skill allowlist | **Same** eight skill IDs as `player` (burner path, goal-stack, critic-check, **`file-player-feedback`**) — not a thinner QA-only allowlist in v0 |
| Feedback | **Mandatory** use of skill **`file-player-feedback`** for bugs / suggestions / instruction nits (same create-only argv + labels as #184) |
| Auth | Local play-host `gh` only — never Cloud `GH_TOKEN`, never `donotmakemistake` App token |
| Biters | **Peaceful** worlds only until combat [#97](https://github.com/s1rlon/factogent/issues/97) — same rule as demos / live tests ([`docs/operations.md`](../operations.md)) |
| Host | **Local only** — Cloud delivery agents never play and never get Factorio MCP |
| Powers | Deny-`*` first; no edit/web; no `gh pr *`; no Issue close/edit/comment; no merge/admin |

### Permissions (`player/opencode.jsonc`)

- Keep the existing **`player`** block unchanged (including create-only shell).
- Add **`agents.player-qa`**:
  - `mode: "primary"` (or whatever the consultant’s OpenCode build requires for a selectable primary peer — match `player`; document if the build needs `mode: "all"` / subagent — config-only fix).
  - `system: "{file:./qa-instructions.md}"`
  - Same deny-`*` → `factorio_*` → `memory_*` → eight skill allows → shell `gh issue create --repo s1rlon/factogent *`
  - **Additionally** (QA only — so picking works once seeds exist):
    1. `{ "action": "shell", "resource": "gh issue list --repo s1rlon/factogent --label player-qa *", "effect": "allow" }`
    2. `{ "action": "shell", "resource": "gh issue view * --repo s1rlon/factogent *", "effect": "allow" }` **or** the argv order that the local OpenCode scanner accepts for `gh issue view <n> --repo s1rlon/factogent` (implementor verifies one working pattern; keep `--repo s1rlon/factogent` mandatory; do **not** allow `gh issue *` / `gh *`)

Do **not** give `player` the list/view allows in this slice (main player stays create-only). Do **not** allow Issue comment/close/edit/PR.

### Adversarial instructions (`player/qa-instructions.md`)

Client-neutral prompt, short. Must include:

1. **Role:** You are the **QA** Factorio OpenCode agent for factogent — not the completion player. Probe edges; do not “finish the game” as the primary goal.
2. **Same tools:** Act through Factorio MCP for game actions; load the same play skills when exercising them; trust live state over memory; no raw Lua / broad shell / edit / web.
3. **Adversarial focus (examples, not a megascript):**
   - Tool `ok=false` / wrong payload vs live `get_state` / inventory / observe
   - Ambiguous or contradictory skill text vs live MCP
   - Lockdown gaps (attempt denied actions should fail closed — note if they do not)
   - Red-science / burner-path edge cases (missing reach, empty inventories, craft-queue stalls, observe paging)
4. **Mandatory feedback:** On a clear finding, load **`file-player-feedback`** and file one Issue (`player-feedback` + `bug`/`enhancement`) per #184 rules — no secrets/PII/RCON/home paths/tokens. Resume probing after create.
5. **Peaceful biters** until #97 — do not require combat / non-peaceful saves.
6. **Local only** — never assume Cloud RCON or delivery tokens.
7. **Work selection** (see below).

### How `player-qa` picks work (contract now; seed queue later)

| When | Behavior |
|---|---|
| Open Issues labeled **`player-qa`** exist | List them with allowlisted `gh issue list --repo s1rlon/factogent --label player-qa …`; pick the **oldest open** unless the consultant names a number in the session prompt; `gh issue view` that Issue; probe that scenario; file feedback via `file-player-feedback` (do **not** close or edit the seed Issue from the agent) |
| No `player-qa`-labeled Issues yet | Freestyle adversarial probes against today’s MCP + skills + lockdown (red-science path edges). Still file via `file-player-feedback` |
| **Follow-up (out of this PR)** | PM/planner **seeds** a small backlog of Issues labeled `player-qa` (concrete edge cases). That seed queue is a **separate Issue/PR after #185 ships** — do not create the seed Issues in this feature PR |

Bootstrap repo label **`player-qa`** once if missing (`gh label create player-qa --description "Queued edge-case probes for the local player-qa OpenCode agent" --color "B60205"` or UI). Distinct from `player-feedback` (findings) vs `player-qa` (queued probes).

### Docs

- `player/README.md` — table row for `qa-instructions.md`; **when to run QA vs main player** (main = complete Factorio; QA = edge probes + mandatory Issues); how to select agent `player-qa` in the consultant’s OpenCode (CLI flag / UI — implementor records the working invoke); peaceful + local-only reminders; list/view allows are QA-only.
- `docs/architecture.md` — one sentence: second OpenCode agent `player-qa` (#185) shares Factorio MCP + skills + `file-player-feedback`; adversarial; local/peaceful; picks `player-qa`-labeled Issues when present.
- `docs/operations.md` — one bullet under OpenCode client: how to start QA vs player; still peaceful / LAN-only.
- Optional staging why: `docs/staging-player-qa-opencode-agent.md` → `decisions/player-qa-opencode-agent.md` for PM backport.

### Why one reviewable PR

Config + one instructions file + thin README/architecture/operations (+ optional staging). Target **≪ 250 lines net**. No Python packages, no mod bump, no new MCP tools, no seed Issue backlog, no GitHub MCP.

## Out of scope

- **Seeding** the `player-qa` labeled Issue queue / backlog content — **follow-up after this slice merges**.
- Changing the main `player` completion prompt beyond README cross-links; do not make `player` adversarial.
- GitHub MCP; `gh issue comment` / close / edit; PR create/review/merge from either agent.
- Broadening lockdown (`shell` `*`, `edit`, `webfetch`, `skill` `*`, `gh *`).
- Giving `player` list/view shell allows.
- Replacing CI `smoke_*.py` / Offline CI; Cloud play / Cloud Factorio MCP.
- Combat / non-peaceful worlds (#97); blueprints (#96); model wiring (#50); parameterized skill consolidation (#182); separate QA ai-memory project (keep `player` / `session1` pin for v0).
- New Factorio MCP tools solely for QA.

## Steps

1. Land **this plan file** (`docs:` PR). Label [#185](https://github.com/s1rlon/factogent/issues/185) **`active-plan`**; set Issue Status **`Todo`**; clear `active-plan` from [#184](https://github.com/s1rlon/factogent/issues/184) (feature shipped via #188). Hand to auditor. Do not implement in the planning session.
2. After **`Plan signoff: SIGNOFF`**: branch from `main`; add `player/qa-instructions.md` with adversarial role, peaceful/local rules, mandatory `file-player-feedback`, and the picking contract (oldest `player-qa` Issue / consultant override / freestyle if empty).
3. Update `player/opencode.jsonc`: add `agents.player-qa` with shared MCP/skills allows + create shell + QA-only list/view patterns; leave `default_agent` and `player` block intact.
4. Update `player/README.md`, `docs/architecture.md`, `docs/operations.md`; bootstrap `player-qa` label; optional staging Decision/Why.
5. Local verify (consultant / play host — Cloud cannot): peaceful save; `cd player && opencode` → select **`player-qa`** → `factorio_ping` / load a skill → confirm deny blocks `gh pr list` → confirm create still works via `file-player-feedback` → confirm `gh issue list --repo s1rlon/factogent --label player-qa` is allowed (empty list OK until seed follow-up). Paste **redacted** evidence on the feature PR.
6. Open small `feat:` PR referencing **#185** only. Different-agent review; consultant merges. Agents do not merge.
7. After merge: PM opens / nominates the **seed-queue follow-up** Issue (label recipes for concrete probes). Do not smuggle seeds into the feature PR.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before feature coding.
- [ ] `player/qa-instructions.md` exists with adversarial mandate, peaceful/local rules, mandatory `file-player-feedback`, and `player-qa` Issue picking contract (seed queue called out as follow-up).
- [ ] `player/opencode.jsonc` defines `player-qa` reusing Factorio MCP + eight skills + create shell; QA-only narrow list/view; `default_agent` remains `player`; `player` permissions unchanged.
- [ ] README + architecture (+ operations) document when to run QA vs player; local-only; peaceful until #97; no Cloud play.
- [ ] Repo has label `player-qa` (bootstrap once). No seed Issues created in the feature PR.
- [ ] Deny-`*` still blocks unrelated shell/edit/web/`gh pr` / merge; no GitHub MCP; no CI replacement claim.
- [ ] Feature PR ≪ 500 lines net (target ≪ 250); conventional commits; agents do not merge.

## Board hygiene (this plan PR / Issue comments)

- Put **`active-plan`** on [#185](https://github.com/s1rlon/factogent/issues/185); Status **`Todo`** (awaiting audit).
- Clear **`active-plan`** from [#184](https://github.com/s1rlon/factogent/issues/184) (shipped via #188); ask PM to close #184 if still open.
- Comment on #185: plan path + awaiting auditor; seed `player-qa` queue deferred to follow-up after feature merge.
- Do **not** file the seed-queue Issue until #185’s feature PR has merged (or PM explicitly sequences otherwise).

## Durable why (staged for PM backport)

**Target page:** `decisions/player-qa-opencode-agent.md`

- **Decision:** Factogent gets a second local OpenCode agent `player-qa` inside `player/` (not a sibling product dir) that shares Factorio MCP + skill-library + `file-player-feedback`, with adversarial instructions and QA-only narrow `gh issue list/view` for label `player-qa`, while `default_agent` stays `player`. Seed Issues for that label are a follow-up after the agent ships. Peaceful biters until #97; local-only; no merge/admin.
- **Why:** Consultant wants continuous edge-case pressure on tools/skills/instructions without turning the completion player into a critic, without Cloud RCON, and without replacing Offline CI smokes. Reusing #184’s create channel keeps lockdown small; separating the seed queue avoids a megapr of synthetic Issues.
- **Consequences:** Implementors add one instructions file + agent block + thin docs; auditors fail the PR if Cloud tokens are prescribed, if shell widens to `gh *`, if seed Issues are bulk-created here, or if `player` becomes adversarial by default.

## Risks / open questions

- **OpenCode multi-agent select** — exact CLI/UI to start `player-qa` varies by build; implementor records the working invoke on the feature PR (config-only if `mode` must differ).
- **`gh issue view` argv / scanner** — resource pattern must keep `--repo s1rlon/factogent`; if scanner is picky, prefer one documented argv order rather than widening allows.
- **Empty seed queue** — v0 freestyle probing may be noisy; mitigate with skill “file only on clear findings” (same as #184) until the follow-up seeds focused Issues.
- **Shared `player` / `session1` memory** — QA notes may mix with completion SI; acceptable for v0; separate QA project only if PM opens a follow-up.
- **Label missing** — bootstrap `player-qa` once; list filter fails closed if skipped.
- **Issue Status / `active-plan`** — if Projects write fails from this harness, PM sets #185 → `Todo` + label and clears #184.
- **Open `audit:` Issues** — treat as non-gates unless PM says otherwise (#187 was signoff for #184 plan — not a gate for this plan).
