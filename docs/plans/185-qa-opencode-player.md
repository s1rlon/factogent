# Plan: QA agent (`player-qa`) — separate surface, dual harness

**GitHub issue:** [#185](https://github.com/s1rlon/factogent/issues/185)
**After merge:** [#188](https://github.com/s1rlon/factogent/pull/188) @ `d2b8c90` (player feedback via allowlisted `gh issue create`, [#184](https://github.com/s1rlon/factogent/issues/184)). Prerequisites on `main`: player scaffold [#11](https://github.com/s1rlon/factogent/issues/11); skills join + ai-memory pin [#172](https://github.com/s1rlon/factogent/issues/172) / [#174](https://github.com/s1rlon/factogent/issues/174); `file-player-feedback` (#184 / #188).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

Consultant binding (preferences + [#185](https://github.com/s1rlon/factogent/issues/185) + amends on [#189](https://github.com/s1rlon/factogent/pull/189)): delivery order **#184 → #185 → seed `player-qa` Issues**. **`player-qa` is a separate agent**, not a subset of the completion `player`. It needs a **broader** tool surface to **verify** bugs (Factorio **mod API** / deeper inspection / debug). Player play-skills are only a **small subset** of what QA does. Dual harness priority: **local Grok CLI is the primary target (~80% of QA sessions)**; **OpenCode is secondary**, used when testing whether **Qwen4** can handle QA tasks. **Not** an OpenCode subagent of `player`. **Not** Cloud Grok Build. Do **not** frame QA as “same as player with an adversarial prompt.” Do **not** seed the QA Issue backlog in this PR.

## Goal

Ship a **separate-agent** local QA harness **`player-qa`** whose job is to **verify** tools, skills, instructions, and lockdown — filing findings via `file-player-feedback` — with a **superset** allowlist (player skills + feedback + inspection/debug/mod-API surfaces), dual-harness launch (**Grok CLI primary**, OpenCode/Qwen4 secondary), and a documented whole-session workflow (start → pick work → probe/verify → file → stop → PM handoff).

Done means: client-neutral **`qa-instructions.md`** describing a **QA verifier** (not a completion-player clone); **local Grok CLI** documented as the **default (~80%)** launch path; sibling **`mode: "primary"`** OpenCode agent `player-qa` kept for **Qwen4 capability checks** (`default_agent` stays `player`); permissions are an explicit **superset** (not “eight skills only”); concrete **gaps vs today’s player lockdown / MCP** named with **follow-up Issues**; workflow + peaceful/local/non-Cloud rules; seed queue deferred.

## In scope

### Binding shape (decide here — implement exactly this)

| Piece | Choice |
|---|---|
| Product role | **Separate QA agent** — verifies / adversarially probes. **Not** “completion `player` + mean prompt.” Player skills are a **subset** of QA work, used when exercising play procedures under test |
| Layout | Config lives under **`player/`** workspace (shared cwd / MCP attach). **No** new top-level tool dir required for the harness; QA-only MCP tools may later land in `factorio-mcp/` / `factogent-api` via **follow-up Issues** |
| Agent relationship | Sibling OpenCode **`mode: "primary"`** agent **`player-qa`**. **Not** a subagent / child / tool of `player` |
| OpenCode default_agent | **`default_agent: "player"`** unchanged — when using OpenCode for QA, select **`player-qa`** explicitly |
| Launch cwd | **Always `cd player`** for **Grok CLI** and OpenCode |
| Instructions SoT | **`player/qa-instructions.md`** (QA verifier prompt — client-neutral). Keep `instructions.md` for completion only |
| Harnesses (priority) | **(1) Local Grok CLI — primary / ~80%** of `player-qa` sessions. **(2) OpenCode — secondary**, when testing whether **Qwen4** can handle QA tasks. **Not** Cloud Grok Build / Cursor Cloud / `@grok/agent-sdk` delivery play |
| Allowlist | **Superset** of completion `player` (see below) — **must not** be “same eight skills as player only” |
| Feedback | Mandatory **`file-player-feedback`** + QA board list/view for `player-qa` Issues |
| Auth | Local play-host **`gh`** only — never Cloud `GH_TOKEN` / App token |
| Biters | **Peaceful** until [#97](https://github.com/s1rlon/factogent/issues/97) |
| Host | **Local only** — Grok Build / Cloud delivery agents **do not play** |
| Powers still denied | No PR/merge/admin; no Issue close/edit/comment; no `shell *` / `edit` / `webfetch`; no raw RCON password in prompts/tools |

### QA allowlist = **superset** (not player-parity)

Completion **`player` today** (baseline to exceed):

| Class | Player surface |
|---|---|
| MCP | All current `factorio_*` tools (`ping`, `get_state`, `get_inventory`, `get_entity_inventory`, `observe` / `observe_counts`, `get_craft_queue`, `move` / `mine` / `craft` / `place` / `insert` / `take`) |
| Memory | `memory_*` (`player` / `session1`) |
| Skills | **Exactly eight** IDs: burner path (5) + `goal-stack` + `critic-check` + `file-player-feedback` |
| Shell | **Only** `gh issue create --repo s1rlon/factogent *` |

**`player-qa` must allow at least:**

| Layer | QA surface (superset) |
|---|---|
| A. Exercise under test | Same Factorio MCP server + **all** current `factorio_*` + the eight play skills (subset used when replaying play procedures) + `memory_*` |
| B. Feedback / board | Skill `file-player-feedback` + shell create **and** QA-only `gh issue list --repo s1rlon/factogent --label player-qa *` + `gh issue view … --repo s1rlon/factogent …` |
| C. Broader skills | OpenCode: allow **`skill` `*`** for `player-qa` **or** explicitly allow every skill ID under `skill-library/` **plus** future `qa-*` skills — **do not** freeze QA to the player’s eight IDs. Prefer `skill` `*` on QA only so new QA skills attach without another lockdown PR. Grok CLI path mirrors that intent |
| D. Inspection / debug / mod-API | Surfaces needed to **verify** bugs beyond play actions (see gaps). Wire permissions for tools as they exist; **file follow-ups** for missing ones — do not pretend player tools are enough |

**Still keep `player` lockdown unchanged** (narrow skill IDs, create-only shell). Widening is **QA-only**.

### Concrete gaps vs current player lockdown / MCP

What QA needs for verification that **today’s player surface does not provide** (or only partially provides):

| Gap | Why QA needs it | Status / follow-up |
|---|---|---|
| **Allowlisted Factorio mod-API / remote inspect** | Confirm mod `remote` results, entity fields, or debug views that play tools omit — without exposing RCON password or free `/c` | **Missing.** Open follow-up Issue after plan merge: e.g. `feat: QA allowlisted mod-API / inspect MCP` (structured `remote.call("factogent", …)` or dedicated inspect remotes — **not** raw password, **not** arbitrary Lua). Block full “mod-API verify” claims until it lands |
| **Deep machine / entity runtime inspect** | “Is this drill mining? furnace working? fuel/progress?” for bug confirmation | Partially helped by `observe` status filters + `get_entity_inventory`; dedicated inspect still [#136](https://github.com/s1rlon/factogent/issues/136). Keep #136 linked; do not re-scope it into #185’s feature PR |
| **Craftable / recipe introspection** | Verify craft refusals vs recipe truth | Missing play tool — [#134](https://github.com/s1rlon/factogent/issues/134) |
| **Module slot read/write** | Verify module-related bugs | Deferred play surface — [#163](https://github.com/s1rlon/factogent/issues/163) |
| **QA procedure skills (`qa-*`)** | Repeatable verification checklists (not burner playbooks) | **Missing.** Follow-up after harness: add `skill-library/qa-*` skills; QA’s broader skill allow picks them up |
| **Board read for probe queue** | Pick `player-qa` Issues | **In this #185 feature** (list/view shell on OpenCode; Grok CLI documents same `gh` argv) — player lacks this |
| **Raw `/silent-command` / password** | — | **Forbidden** for player **and** QA. Prefer structured mod remotes |

**This #185 feature PR** ships the **separate agent + dual harness (Grok primary) + workflow + superset permission skeleton**. It does **not** implement new Factorio MCP/mod remotes in the same PR. **Done-when for the plan** requires naming these gaps; **after plan merge / with feature PR**, PM+implementor ensure follow-ups exist (reuse #136/#134/#163; **open** the mod-API inspect Issue if still absent).

### Dual harness: shared vs dual-maintained

**Shared SoT in git:** `qa-instructions.md`, `skill-library/**`, `factorio-mcp` server, `player/.ai-memory.toml`, README/architecture/operations.

**Local Grok CLI (primary runtime):** README-documented invoke against the shared artifacts; local-only model routing (~80% of QA). Effective allow surface must match the **QA superset intent** (document parity gaps vs OpenCode-enforced allows — do not “fix” with `shell *`). Prefer not forking instruction/skill bodies.

**OpenCode (secondary runtime + allowlist SoT in git):** `opencode.jsonc` → `agents.player-qa` with **superset** permissions (sibling primary). Used when testing **Qwen4** on QA tasks; also the reviewable lockdown definition Grok CLI should not exceed.

### Local Grok CLI path (primary / ~80%)

Default way to run `player-qa`:

```bash
# Factorio up (peaceful); gh auth status OK
cd player
# Document exact local Grok CLI argv on the feature PR, e.g. conceptually:
#   grok … --cwd . --system-file ./qa-instructions.md \
#     --mcp factorio: python3 ../factorio-mcp/server.py \
#     --skills ../skill-library …
# Model/provider from local env/config — never from git / never Cloud Grok Build
```

Requirements:

- Same **cwd** `player/`
- Same **`qa-instructions.md`**
- Same Factorio MCP command
- Same skill-library (superset intent) including **`file-player-feedback`**
- Same feedback / list/view `gh` argv patterns
- Lockdown intent = QA OpenCode superset (document gaps)
- Explicit README: **Cloud Grok Build / delivery agents do not play**

### OpenCode path (secondary — Qwen4 checks)

Use when the consultant wants to see whether **Qwen4** (local OpenCode model path) can handle QA tasks — not the day-to-day default.

```bash
cd player
opencode   # explicitly select agent player-qa (default_agent remains player)
```

`agents.player-qa`:

- `mode: "primary"` — separate agent, **not** nested under `player`
- `system: "{file:./qa-instructions.md}"`
- deny-`*` then allow:
  - `factorio_*` / `memory_*`
  - **`skill` `*`** (or exhaustive skill-library + `qa-*` list — prefer `*`)
  - shell `gh issue create --repo s1rlon/factogent *`
  - shell `gh issue list --repo s1rlon/factogent --label player-qa *`
  - shell `gh issue view … --repo s1rlon/factogent …` (one verified argv; `--repo` mandatory)
- When follow-up MCP tools ship (`inspect`, mod-API, etc.), they appear under `factorio_*` and are usable by QA without widening `player`

Leave **`player`** block unchanged.

### Whole-agent working workflow (both harnesses)

```text
1. START → 2. PICK WORK → 3. PROBE / VERIFY → 4. FILE FEEDBACK → 5. STOP → 6. HANDOFF TO PM
```

#### 1. Start

1. Peaceful Factorio up (local/LAN).
2. `cd player`.
3. Harness:
   - **Default (~80%):** local **Grok CLI** (documented argv).
   - **Secondary:** OpenCode → select **`player-qa`** (Qwen4 capability check — not day-to-day default).
4. Smoke MCP + `gh auth status`.
5. Role check: **QA verifier** — not “complete Factorio,” not “play with a harsher tone.”

#### 2. Pick work

| Mode | When | How |
|---|---|---|
| **Issue-driven** | Open **`player-qa`**-labeled Issues | List → oldest open (or consultant #) → view → that scenario |
| **Freestyle** | No seeds yet / consultant open-ended | Verify tools/skills/instructions/lockdown; use inspection surfaces when present |
| **Override** | Consultant names focus | Wins |

Bootstrap label **`player-qa`** once. Seed queue = **follow-up after feature merge**.

#### 3. Probe / verify

QA work includes (not limited to play-skill replay):

- Reproduce suspected bugs with **play tools + inspection/debug/mod-API** (when available)
- Compare skill/instruction text vs live MCP
- Confirm deny-closed lockdown on completion `player` vs QA’s broader allows
- Red-science / burner edge cases when those skills are under test
- If a needed inspect/mod-API tool is **missing**, file `player-feedback` / `enhancement` (or point at existing #136/#134/…) — do not invent raw RCON

Peaceful until #97; no PR/merge/admin; no secrets/PII/RCON password in Issue bodies.

#### 4. File feedback

Mandatory **`file-player-feedback`** on clear findings (`player-feedback` + `bug`/`enhancement`). One Issue per distinct problem.

#### 5. Stop conditions (any)

Consultant stop; seed scenario verified + feedback filed (or blocked with filed Issue); time/finding budget; short pass with no new clear findings; hard MCP/auth block after filing attempt. Never “hold red science” as QA success.

#### 6. Handoff to PM

Findings on the board (`player-feedback`) are the handoff. PM triages; QA does not open/merge PRs or close seeds. After #185 **feature** merges: PM opens seed-queue follow-up; ensure mod-API / inspect follow-ups are on the board.

### Instructions checklist (`player/qa-instructions.md`)

Must state: **separate QA agent** (not player subset / not adversarial-player clone); **superset** tools intent; player skills = small subset; use inspection/mod-API when present; file when tools missing; dual-harness-neutral behavior with **Grok CLI as the usual runtime**; peaceful/local; mandatory feedback; pick/stop/PM handoff; Cloud/Grok Build non-play.

### Docs at implement time

- `player/README.md` — separate QA agent; **Grok CLI primary (~80%)** vs OpenCode/Qwen4 secondary; superset vs player table; workflow; gaps/follow-ups; Cloud non-play
- `docs/architecture.md` — `player-qa` separate product role; broader verify surface; dual harness with Grok-first priority
- `docs/operations.md` — Grok-first launch + OpenCode secondary; peaceful/LAN
- Staging Decision/Why: separate agent / superset / **Grok CLI primary**

### Why one reviewable feature PR (after signoff)

Harness docs + instructions + OpenCode QA agent block (allowlist SoT) + Grok CLI launch recipe. Target **≪ 400 lines net**. **No** new Factorio MCP/mod remotes in that PR. No seed backlog megapr. No Cloud play path.

## Out of scope

- Implementing new Factorio MCP/mod-API inspect tools **inside** the #185 feature PR (track as follow-ups: new mod-API Issue + existing [#136](https://github.com/s1rlon/factogent/issues/136) / [#134](https://github.com/s1rlon/factogent/issues/134) / [#163](https://github.com/s1rlon/factogent/issues/163)).
- Seeding the `player-qa` Issue queue (follow-up after feature merge).
- Wiring QA as OpenCode **subagent** of `player`.
- Framing or implementing QA as “same eight skills / same allows as `player` + adversarial prompt.”
- Making OpenCode the day-to-day default for `player-qa` (that is **secondary** / Qwen4 checks only).
- Widening **completion `player`** lockdown.
- Cloud Grok Build / Cursor Cloud play; committing model ids/keys.
- GitHub MCP; Issue comment/close/edit; PR/merge from QA; `shell *` / repo `edit` / `webfetch`.
- Replacing Offline CI smokes; combat (#97); blueprints (#96); completion model wiring (#50).

## Steps

1. Land **this plan** on [#189](https://github.com/s1rlon/factogent/pull/189); keep **`active-plan`** on [#185](https://github.com/s1rlon/factogent/issues/185); **re-request review**. Agents do not merge.
2. After plan merge: PM ensures follow-ups exist — **open** `feat: QA allowlisted mod-API / inspect MCP` if absent; keep #136/#134/#163 linked. Auditor signs the plan (`SIGNOFF`) before feature coding.
3. After **`SIGNOFF`**: add `qa-instructions.md` (separate QA agent; superset; Grok-primary workflow).
4. Document **Grok CLI primary** launch in `player/README.md` / operations; add OpenCode sibling primary `player-qa` with **superset** allows (`skill` `*` preferred; create + list/view) as secondary/Qwen4 path + allowlist SoT; leave `player` unchanged; `default_agent` stays `player`.
5. Docs: architecture + staging why — Grok-first dual harness, gap table. Bootstrap `player-qa` label.
6. Local verify: **Grok CLI primary** smoke (redacted); **OpenCode secondary** smoke for Qwen4 path. Confirm QA skills beyond player eight; `player` still narrow.
7. Small `feat:` PR for #185 harness only. Different-agent review; consultant merges.
8. After feature merge: seed-queue follow-up; prioritize mod-API/inspect MCP follow-up so QA can fully verify.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** before feature coding.
- [ ] Plan frames QA as **separate agent / superset**, **Grok CLI primary (~80%)**, OpenCode secondary for **Qwen4** checks — not “same as player + adversarial prompt,” not OpenCode-default QA.
- [ ] Follow-ups tracked: mod-API/inspect MCP (new if needed) + links to #136/#134/#163; seed queue still post-feature.
- [ ] Feature: `qa-instructions.md` + Grok CLI launch docs + sibling primary `player-qa` (superset allows) for Qwen4 path; `default_agent` = `player`; `player` unchanged.
- [ ] Docs: dual harness with Grok-first priority, workflow, separate-agent framing, Cloud/Grok Build non-play, peaceful until #97.
- [ ] Feature PR ≪ 500 lines (target ≪ 400); no new MCP remotes in that PR; conventional commits; agents do not merge.

## Board hygiene

- Keep **`active-plan`** on #185; Status **`Todo`** when Projects allows.
- Comment on #185: **Grok CLI primary** flip; re-review #189.
- Do not seed `player-qa` Issues until feature merges (or PM says otherwise).

## Durable why (staged for PM backport)

**Target page:** `decisions/player-qa-opencode-agent.md`

- **Decision:** `player-qa` is a **separate** local QA agent with a **superset** allowlist over completion `player`. **Primary runtime is local Grok CLI (~80%)**; **OpenCode is secondary** for testing whether **Qwen4** can handle QA. OpenCode still holds the reviewable allowlist SoT (`agents.player-qa`). Not a subagent; not “adversarial player clone.” Feedback via `file-player-feedback`; Cloud/Grok Build delivery does not play.
- **Why:** Day-to-day verification wants the stronger local Grok path; OpenCode/Qwen4 remains useful as a capability probe and as the enforceable permission config. Keeping player narrow preserves play lockdown; QA’s broader surface (and tracked tool gaps) makes findings trustworthy without Cloud RCON or merge powers.
- **Consequences:** Docs must not call OpenCode the QA default; implementors lead with Grok CLI recipes; auditors fail “OpenCode-default QA” or “same eight skills” framing; mod-API/inspect gaps stay on the board as follow-ups.

## Risks / open questions

- **Permission parity (Grok CLI primary vs OpenCode SoT)** — OpenCode can enforce `skill` `*` + deny-`*`; Grok CLI may not. Document effective surface; never exceed OpenCode QA allows via `shell *`.
- **Auth (`gh`)** — local Issues write required on both paths; no Cloud/App token fallback.
- **Model routing** — **Grok CLI = primary QA model path**; OpenCode/Qwen4 = secondary capability check. Do not confuse local Grok CLI with **Cloud Grok Build** (delivery agents still do not play).
- **Missing mod-API MCP** — until the follow-up ships, QA cannot fully verify some classes of bugs; file `enhancement` / point at #136 etc., not invent raw RCON.
- **`skill` `*` on QA (OpenCode)** — broader than player by design; still no edit/web/PR.
- **OpenCode two primaries** — only needed for Qwen4 checks; record select argv; never spawn QA from `player`.
- **Empty seed queue** — freestyle until seed follow-up; clear-finding-only filing.
- **Shared `player` / `session1` memory** — v0 OK; separate QA project optional later.
