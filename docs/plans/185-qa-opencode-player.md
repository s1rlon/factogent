# Plan: QA agent (`player-qa`) — separate surface, triple harness

**GitHub issue:** [#185](https://github.com/s1rlon/factogent/issues/185)
**After merge:** [#188](https://github.com/s1rlon/factogent/pull/188) @ `d2b8c90` (player feedback via allowlisted `gh issue create`, [#184](https://github.com/s1rlon/factogent/issues/184)). Prerequisites on `main`: player scaffold [#11](https://github.com/s1rlon/factogent/issues/11); skills join + ai-memory pin [#172](https://github.com/s1rlon/factogent/issues/172) / [#174](https://github.com/s1rlon/factogent/issues/174); `file-player-feedback` (#184 / #188).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

Consultant binding (preferences + [#185](https://github.com/s1rlon/factogent/issues/185) + amends on [#189](https://github.com/s1rlon/factogent/pull/189)): delivery order **#184 → #185 → seed `player-qa` Issues**. **`player-qa` is a separate agent**, not a subset of the completion `player`. It needs a **broader** tool surface to **verify** bugs (Factorio **mod API** / deeper inspection / debug). Player play-skills are only a **small subset** of what QA does.

**Harness priority:**

1. **Local Grok CLI — primary (~80%)** of `player-qa` sessions
2. **OpenCode — secondary**, when testing whether **Qwen4** can handle QA tasks
3. **Cloud Grok — ready third path** — unlike completion `player` (local-only / no Cloud Factorio play), `player-qa` **can** run in Cloud on the **already-shipped** env defined by [`.cursor/environment.json`](../../.cursor/environment.json) (Dockerfile + [`.cursor/install.sh`](../../.cursor/install.sh) already carry Factorio/QA deps). Treat that file as the **ready** Cloud launch path — **not** a future build-out. `.grok/` may hold Grok workflows; Cloud env SoT for deps is **`.cursor/environment.json`**

**Not** an OpenCode subagent of `player`. Do **not** frame QA as “same as player with an adversarial prompt.” Do **not** seed the QA Issue backlog in this PR. Completion **`player`** stays local-only against private LAN RCON.

## Goal

Ship a **separate-agent** QA harness **`player-qa`** that **verifies** tools, skills, instructions, and lockdown — filing findings via `file-player-feedback` — with a **superset** allowlist, **three** launch paths (local Grok CLI primary, OpenCode/Qwen4 secondary, Cloud Grok on the [`.cursor/environment.json`](../../.cursor/environment.json) env), and a documented whole-session workflow (start → pick work → probe/verify → file → stop → PM handoff).

Done means: client-neutral **`qa-instructions.md`**; **local Grok CLI** documented as **~80% default**; OpenCode sibling primary for **Qwen4** checks; **Cloud Grok** documented as a **ready** launch path on **[`.cursor/environment.json`](../../.cursor/environment.json)** (Dockerfile/`install.sh` already provide Factorio/QA deps — not a future env), with explicit **RCON/MCP constraints** (in-VM Factorio/localhost RCON only — never private LAN RCON from Cloud); permissions are an explicit **superset**; concrete MCP gaps + follow-ups named; seed queue deferred.

## In scope

### Binding shape (decide here — implement exactly this)

| Piece | Choice |
|---|---|
| Product role | **Separate QA agent** — verifies / adversarially probes. **Not** “completion `player` + mean prompt.” Player skills are a **subset** of QA work |
| Layout | Config under **`player/`** (shared cwd / instructions / MCP attach points). QA-only MCP tools later via follow-ups in `factorio-mcp/` / `factogent-api` |
| Agent relationship | Sibling OpenCode **`mode: "primary"`** agent **`player-qa`**. **Not** a subagent of `player` |
| OpenCode `default_agent` | Stays **`player`** — select **`player-qa`** explicitly for Qwen4 QA checks |
| Launch cwd | Prefer **`cd player`** on all paths that share `qa-instructions.md` / nearest `.ai-memory.toml` |
| Instructions SoT | **`player/qa-instructions.md`** (client-neutral). Keep `instructions.md` for completion only |
| Harnesses | **(1) Local Grok CLI ~80% primary** **(2) OpenCode / Qwen4 secondary** **(3) Cloud Grok** on [`.cursor/environment.json`](../../.cursor/environment.json) (allowed for QA only) |
| Cloud env SoT (ready now) | **[`.cursor/environment.json`](https://github.com/s1rlon/factogent/blob/main/.cursor/environment.json)** (+ [`.cursor/Dockerfile`](../../.cursor/Dockerfile), [`.cursor/install.sh`](../../.cursor/install.sh) — Factorio headless under `.cache/`). **Already carries current QA/player deps for Cloud** — implementors document the launch recipe; do **not** plan a separate env build-out. `.grok/` workflows are separate; missing `.grok` env JSON ≠ “no Cloud QA.” |
| Completion player contrast | **`player` remains local-only** for completion play — no Cloud Factorio MCP as the completion harness / no private LAN RCON from Cloud ([`docs/architecture.md`](../architecture.md), [`docs/cursor-cloud.md`](../cursor-cloud.md)). **`player-qa` is the exception**: Cloud launch via `.cursor/environment.json` is **in scope and ready** |
| Allowlist | **Superset** of completion `player` — **must not** be “same eight skills only” |
| Feedback | Mandatory **`file-player-feedback`** (+ QA board list/view). Local paths: play-host `gh`. Cloud QA path: Cloud-injected Issues credential OK for create/list/view on `s1rlon/factogent` (still no PR/merge; never App merge powers) |
| Biters | **Peaceful** until [#97](https://github.com/s1rlon/factogent/issues/97) |
| Powers still denied | No PR/merge/admin; no Issue close/edit/comment; no `shell *` / broad `edit` / `webfetch`; no raw RCON password in prompts/tool args |

### QA allowlist = **superset** (not player-parity)

Completion **`player` today** (baseline to exceed):

| Class | Player surface |
|---|---|
| MCP | All current `factorio_*` tools |
| Memory | `memory_*` (`player` / `session1`) |
| Skills | **Exactly eight** IDs |
| Shell | **Only** `gh issue create --repo s1rlon/factogent *` |

**`player-qa` must allow at least:**

| Layer | QA surface (superset) |
|---|---|
| A. Exercise under test | Same Factorio MCP + all current `factorio_*` + eight play skills (subset) + `memory_*` |
| B. Feedback / board | `file-player-feedback` + create **and** `gh issue list --repo s1rlon/factogent --label player-qa *` + `gh issue view … --repo s1rlon/factogent …` |
| C. Broader skills | Prefer OpenCode **`skill` `*`** on `player-qa` (Grok paths mirror intent) — not frozen to eight IDs |
| D. Inspection / debug / mod-API | Verify surfaces beyond play actions; follow-ups when missing |

Keep **`player`** lockdown unchanged.

### Concrete gaps vs current player lockdown / MCP

| Gap | Why QA needs it | Status / follow-up |
|---|---|---|
| **Allowlisted Factorio mod-API / remote inspect** | Confirm mod remotes / fields play tools omit | **Missing** — open follow-up `feat: QA allowlisted mod-API / inspect MCP` (structured remotes; **not** raw `/c` / password) |
| **Deep machine / entity runtime inspect** | Working/mining/fuel confirmation | [#136](https://github.com/s1rlon/factogent/issues/136) |
| **Craftable / recipe introspection** | Craft refuse vs recipe truth | [#134](https://github.com/s1rlon/factogent/issues/134) |
| **Module slot read/write** | Module bugs | [#163](https://github.com/s1rlon/factogent/issues/163) |
| **QA procedure skills (`qa-*`)** | Verification checklists | Follow-up after harness |
| **Board read for probe queue** | Pick `player-qa` Issues | **In #185 feature** |
| **Raw `/silent-command` / password** | — | **Forbidden** on all paths |

**#185 feature PR** = harness + docs + OpenCode QA allowlist skeleton + Grok launch recipes (local + Cloud via `.cursor/environment.json`). **No** new Factorio MCP remotes in that PR.

### Triple harness: shared vs dual-maintained

**Shared SoT in git:** `qa-instructions.md`, `skill-library/**`, `factorio-mcp`, `player/.ai-memory.toml`, README/architecture/operations; OpenCode `agents.player-qa` as **reviewable allowlist SoT**.

| Path | Role | Config |
|---|---|---|
| **Local Grok CLI** | **Primary ~80%** | README-documented local invoke; local model routing; allow surface ≤ OpenCode QA SoT |
| **OpenCode** | **Secondary — Qwen4 checks** | `opencode.jsonc` sibling primary `player-qa`; enforceable deny-`*` |
| **Cloud Grok** | **Ready third path** | Run on the **existing** Cloud Agent env defined by **[`.cursor/environment.json`](../../.cursor/environment.json)** (Dockerfile + `install.sh` already install Factorio/QA deps — see [`docs/cursor-cloud.md`](../cursor-cloud.md)). Same instructions/MCP/skills/feedback intent. **Not** a substitute for completion `player` Cloud play (still forbidden) |

### RCON / MCP constraints (critical)

| Path | Factorio / RCON | Notes |
|---|---|---|
| Local Grok CLI / OpenCode | Private LAN or localhost Factorio on the play host | Full live QA against the consultant’s game stack |
| **Cloud Grok (`.cursor/environment.json`)** | **In-VM Factorio + localhost RCON** via [`.cursor/install.sh`](../../.cursor/install.sh) (headless under `.cache/factorio`; same class as Cloud `FACTOGENT_LIVE` smoke — **deps already in this env**) | **Never** tunnel to **private LAN RCON** from Cloud; **never** publish LAN RCON to Cloud/public. Cloud QA attaches Factorio MCP **as the QA agent’s tools** against that in-VM RCON. Do not treat Cloud QA as blocked pending a new env — the ready path is `.cursor/environment.json` today |
| Completion **`player`** | Local/LAN only | **Still forbidden** to run as Cloud play / attach Factorio MCP to generic delivery Cloud agents |

Password stays out of prompts, Issues, and PR text on every path.

### Local Grok CLI path (primary / ~80%)

```bash
cd player
# Document exact local Grok CLI argv on the feature PR (MCP + qa-instructions + skills)
```

### OpenCode path (secondary — Qwen4)

```bash
cd player
opencode   # select agent player-qa
```

`agents.player-qa`: `mode: "primary"`; `system: "{file:./qa-instructions.md}"`; deny-`*` → `factorio_*` / `memory_*` / `skill` `*` / create + list/view shell. Leave **`player`** unchanged.

### Cloud Grok path ([`.cursor/environment.json`](../../.cursor/environment.json))

1. Boot a Cloud / Grok Build session on the **existing** env from **[`.cursor/environment.json`](https://github.com/s1rlon/factogent/blob/main/.cursor/environment.json)** (Dockerfile + `install.sh` already provide Factorio/QA deps — ready path, not a future project). Cite that path in README; `.grok/workflows/` may assist orchestration but is **not** the env SoT.
2. From repo: `cd player`; load `qa-instructions.md`; start in-VM Factorio per [`docs/cursor-cloud.md`](../cursor-cloud.md) live-e2e pattern; attach Factorio MCP to **localhost RCON only**.
3. Same workflow / feedback / superset intent as local paths.
4. Docs must contrast: **QA Cloud ready** (this env) vs **completion player Cloud forbidden**.

Implementor documents the working Cloud invoke on the feature PR (redacted). No separate Cloud-env Issue is required for baseline deps.

### Whole-agent working workflow (all harnesses)

```text
1. START → 2. PICK WORK → 3. PROBE / VERIFY → 4. FILE FEEDBACK → 5. STOP → 6. HANDOFF TO PM
```

#### 1. Start

1. Factorio reachable for the chosen path (local/LAN **or** in-env Cloud per constraints above).
2. `cd player` when applicable.
3. Harness: **default** local Grok CLI; **or** OpenCode/`player-qa` (Qwen4); **or** Cloud Grok on the `.cursor/environment.json` env.
4. Smoke MCP (if live) + `gh auth status` / Cloud Issues auth.
5. Role: **QA verifier** — not complete Factorio; not adversarial-player clone.

#### 2–6. Pick / probe / file / stop / PM handoff

Unchanged in substance from prior amend: Issue-driven vs freestyle; probe with play + inspect/mod-API; mandatory `file-player-feedback`; stop conditions; PM triages `player-feedback`; seed queue follow-up after feature merge.

### Instructions checklist (`player/qa-instructions.md`)

Separate QA agent; **superset**; player skills = subset; Grok CLI usual local runtime; OpenCode = Qwen4 checks; **Cloud Grok on [`.cursor/environment.json`](../../.cursor/environment.json) allowed** with in-VM RCON only / no LAN tunnel; completion player stays local-only; mandatory feedback; pick/stop/PM handoff.

### Docs at implement time

- `player/README.md` — three paths (Grok CLI primary, OpenCode/Qwen4, Cloud via [`.cursor/environment.json`](../../.cursor/environment.json)); RCON/MCP table; vs completion player
- `docs/architecture.md` — QA Cloud exception citing `.cursor/environment.json`; player still local-only
- `docs/operations.md` / `docs/cursor-cloud.md` — cross-links; never LAN RCON to Cloud
- Staging Decision/Why: separate agent / superset / Grok-CLI-primary / Cloud-QA-via-`.cursor/environment.json`

### Why one reviewable feature PR (after signoff)

Instructions + OpenCode QA block + launch docs for three paths. Target **≪ 450 lines net**. No new MCP remotes; no seed megapr.

## Out of scope

- New Factorio MCP/mod-API tools inside the #185 feature PR (follow-ups + #136/#134/#163).
- Seeding `player-qa` Issues (post-feature follow-up).
- QA as OpenCode subagent of `player`; “same eight skills + mean prompt.”
- Making OpenCode or Cloud the day-to-day **default** (local Grok CLI stays ~80%).
- Enabling completion **`player`** Cloud play / LAN RCON from Cloud (QA Cloud on `.cursor/environment.json` is already in scope — do not invent a second Cloud env project).
- Widening completion `player` lockdown; GitHub MCP; PR/merge from QA; `shell *`.
- Replacing Offline CI; combat (#97); blueprints (#96); #50.

## Steps

1. Land **this plan** on [#189](https://github.com/s1rlon/factogent/pull/189); **re-request review**. Agents do not merge.
2. After plan merge: ensure mod-API/inspect follow-ups; auditor **`SIGNOFF`**.
3. After **`SIGNOFF`**: `qa-instructions.md` (separate agent; triple harness; RCON constraints).
4. OpenCode `player-qa` superset allows; README/ops/architecture for **Grok CLI primary**, OpenCode/Qwen4, **Cloud via `.cursor/environment.json`**; bootstrap `player-qa` label.
5. Verify locally (Grok CLI + optional OpenCode); document Cloud recipe on the **ready** `.cursor/environment.json` path (redacted). Confirm `player` still Cloud-forbidden for completion play.
6. Small `feat:` PR #185 only; different-agent review; consultant merges.
7. After feature: seed-queue follow-up; prioritize mod-API/inspect MCP.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** before feature coding.
- [ ] Plan states **Grok CLI primary (~80%)**, OpenCode secondary (Qwen4), **Cloud Grok on [`.cursor/environment.json`](../../.cursor/environment.json) as a ready path** (not future build-out), with RCON/MCP constraints; separate agent / **superset**; not “player + adversarial prompt.”
- [ ] Follow-ups tracked (mod-API + #136/#134/#163); seed queue post-feature.
- [ ] Feature docs + OpenCode QA agent + launch recipes for all three paths; `player` unchanged / still local-only for completion play.
- [ ] Feature PR ≪ 500 lines (target ≪ 450); conventional commits; agents do not merge.

## Board hygiene

- Keep **`active-plan`** on #185.
- Comment: Cloud Grok third path cites `.cursor/environment.json`; re-review #189.
- Do not seed `player-qa` Issues until feature merges.

## Durable why (staged for PM backport)

**Target page:** `decisions/player-qa-opencode-agent.md`

- **Decision:** `player-qa` is a **separate** QA agent with a **superset** allowlist. **Primary:** local Grok CLI (~80%). **Secondary:** OpenCode/Qwen4. **Third:** Cloud Grok on the **ready** env **[`.cursor/environment.json`](https://github.com/s1rlon/factogent/blob/main/.cursor/environment.json)** (Dockerfile/`install.sh` already carry Factorio/QA deps) — **unlike** completion `player`, which stays local-only for play. Cloud QA uses **in-VM Factorio/RCON only** (no private LAN RCON tunnel). OpenCode holds reviewable allowlist SoT. Feedback via `file-player-feedback`.
- **Why:** Stronger local Grok for day-to-day verify; Qwen4 probe via OpenCode; Cloud QA can use the **existing** committed Cloud env without a new env project and without opening completion-player Cloud play or LAN RCON exposure.
- **Consequences:** Docs must cite `.cursor/environment.json` as the ready Cloud QA path (not “build later”); auditors fail “QA = local-only like player,” “OpenCode-default QA,” “same eight skills,” or treating Cloud QA as blocked pending a new env; LAN RCON-from-Cloud remains a hard fail.

## Risks / open questions

- **Cloud path readiness** — `.cursor/environment.json` + Dockerfile/`install.sh` are the ready SoT; do not open a “build Cloud QA env” follow-up for baseline deps. Only file follow-ups for true missing QA MCP surfaces (mod-API/inspect), not for the env itself.
- **Permission parity** across Grok CLI / Cloud Grok / OpenCode SoT — never exceed OpenCode QA allows via `shell *`.
- **Auth** — local `gh` vs Cloud Issues credential; still no merge/admin; never paste tokens into Issues.
- **Model routing** — local Grok CLI ≠ Cloud Grok ≠ OpenCode/Qwen4; label paths clearly in README.
- **Missing mod-API MCP** — file enhancements; no raw RCON.
- **Empty seed queue** — freestyle until seed follow-up.
- **Shared `player` / `session1` memory** — v0 OK.
