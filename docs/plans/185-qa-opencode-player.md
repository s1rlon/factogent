# Plan: QA agent (`player-qa`) — separate surface, dual harness

**GitHub issue:** [#185](https://github.com/s1rlon/factogent/issues/185)
**After merge:** [#188](https://github.com/s1rlon/factogent/pull/188) @ `d2b8c90` (player feedback via allowlisted `gh issue create`, [#184](https://github.com/s1rlon/factogent/issues/184)). Prerequisites on `main`: player scaffold [#11](https://github.com/s1rlon/factogent/issues/11); skills join + ai-memory pin [#172](https://github.com/s1rlon/factogent/issues/172) / [#174](https://github.com/s1rlon/factogent/issues/174); `file-player-feedback` (#184 / #188).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

Consultant binding (preferences + [#185](https://github.com/s1rlon/factogent/issues/185) + amends on [#189](https://github.com/s1rlon/factogent/pull/189)): delivery order **#184 → #185 → seed `player-qa` Issues**. **`player-qa` is a separate agent**, not a subset of the completion `player`. It needs a **broader** tool surface to **verify** bugs (Factorio **mod API** / deeper inspection / debug). Player play-skills are only a **small subset** of what QA does. Dual harness: **OpenCode (default)** + **local Grok CLI** (smarter model). **Not** an OpenCode subagent of `player`. **Not** Cloud Grok Build. Do **not** frame QA as “same as player with an adversarial prompt.” Do **not** seed the QA Issue backlog in this PR.

## Goal

Ship a **separate-agent** local QA harness **`player-qa`** whose job is to **verify** tools, skills, instructions, and lockdown — filing findings via `file-player-feedback` — with a **superset** allowlist (player skills + feedback + inspection/debug/mod-API surfaces), dual-harness launch, and a documented whole-session workflow (start → pick work → probe/verify → file → stop → PM handoff).

Done means: sibling **`mode: "primary"`** OpenCode agent (`default_agent` stays `player`); client-neutral **`qa-instructions.md`** that describes a **QA verifier**, not a completion-player clone; permissions are an explicit **superset** (not “eight skills only”); concrete **gaps vs today’s player lockdown / MCP** are named with **follow-up Issues** where tools are missing; dual harness + workflow + peaceful/local/non-Cloud rules; seed queue deferred.

## In scope

### Binding shape (decide here — implement exactly this)

| Piece | Choice |
|---|---|
| Product role | **Separate QA agent** — verifies / adversarially probes. **Not** “completion `player` + mean prompt.” Player skills are a **subset** of QA work, used when exercising play procedures under test |
| Layout | Config lives under **`player/`** workspace (shared cwd / MCP attach). **No** new top-level tool dir required for the harness; QA-only MCP tools may later land in `factorio-mcp/` / `factogent-api` via **follow-up Issues** |
| Agent relationship | Sibling OpenCode **`mode: "primary"`** agent **`player-qa`**. **Not** a subagent / child / tool of `player` |
| Default | **`default_agent: "player"`** unchanged — QA always selected explicitly |
| Launch cwd | **Always `cd player`** for OpenCode **and** local Grok CLI |
| Instructions SoT | **`player/qa-instructions.md`** (QA verifier prompt — client-neutral). Keep `instructions.md` for completion only |
| Harnesses | **(1) OpenCode** default **(2) local Grok CLI** for smarter-model verification. **Not** Cloud Grok Build / Cursor Cloud / `@grok/agent-sdk` delivery play |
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
| C. Broader skills | OpenCode: allow **`skill` `*`** for `player-qa` **or** explicitly allow every skill ID under `skill-library/` **plus** future `qa-*` skills — **do not** freeze QA to the player’s eight IDs. Prefer `skill` `*` on QA only so new QA skills attach without another lockdown PR |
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
| **QA procedure skills (`qa-*`)** | Repeatable verification checklists (not burner playbooks) | **Missing.** Follow-up after harness: add `skill-library/qa-*` skills; QA’s `skill` `*` picks them up |
| **Board read for probe queue** | Pick `player-qa` Issues | **In this #185 feature** (list/view shell) — player lacks this |
| **Raw `/silent-command` / password** | — | **Forbidden** for player **and** QA. Prefer structured mod remotes |

**This #185 feature PR** ships the **separate agent + dual harness + workflow + superset permission skeleton** (including broader skills + board list/view). It does **not** implement new Factorio MCP/mod remotes in the same PR (keeps size reviewable). **Done-when for the plan** requires naming these gaps; **after plan merge / with feature PR**, PM+implementor ensure follow-ups exist (reuse #136/#134/#163; **open** the mod-API inspect Issue if still absent).

### Dual harness: shared vs dual-maintained

**Shared SoT in git:** `qa-instructions.md`, `skill-library/**`, `factorio-mcp` server, `player/.ai-memory.toml`, README/architecture/operations.

**OpenCode-owned:** `opencode.jsonc` → `agents.player-qa` with **superset** permissions (sibling primary).

**Grok CLI:** README-documented invoke against the **same** instructions/MCP/skills; local-only model routing; effective allow surface **≤ OpenCode QA superset** (document parity gaps — do not “fix” with `shell *`). Prefer not forking instruction/skill bodies.

### OpenCode path (default)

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

### Local Grok CLI path (smarter model)

Same cwd `player/`; same `qa-instructions.md`; same Factorio MCP command; same skill-library (superset intent); same feedback `gh` channel; lockdown intent matching QA OpenCode allows. Model/provider **local-only**, never committed. **Not** Cloud Grok Build. Delivery agents still do not play.

### Whole-agent working workflow (both harnesses)

```text
1. START → 2. PICK WORK → 3. PROBE / VERIFY → 4. FILE FEEDBACK → 5. STOP → 6. HANDOFF TO PM
```

#### 1. Start

1. Peaceful Factorio up (local/LAN).
2. `cd player`.
3. Harness: OpenCode → select **`player-qa`**, or local Grok CLI (documented argv).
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

Must state: **separate QA agent** (not player subset / not adversarial-player clone); **superset** tools intent; player skills = small subset; use inspection/mod-API when present; file when tools missing; dual-harness-neutral workflow; peaceful/local; mandatory feedback; pick/stop/PM handoff; Cloud/Grok Build non-play.

### Docs at implement time

- `player/README.md` — separate QA agent; superset vs player table; dual launch; workflow; gaps/follow-ups pointers; Cloud non-play
- `docs/architecture.md` — `player-qa` separate product role; broader verify surface; dual harness
- `docs/operations.md` — launch + peaceful/LAN
- Staging Decision/Why updated for “separate agent / superset,” not “player clone”

### Why one reviewable feature PR (after signoff)

Harness + instructions + docs + QA permission superset skeleton. Target **≪ 400 lines net**. **No** new Factorio MCP/mod remotes in that PR (those are linked follow-ups). No seed backlog megapr. No Cloud play path.

## Out of scope

- Implementing new Factorio MCP/mod-API inspect tools **inside** the #185 feature PR (track as follow-ups: new mod-API Issue + existing [#136](https://github.com/s1rlon/factogent/issues/136) / [#134](https://github.com/s1rlon/factogent/issues/134) / [#163](https://github.com/s1rlon/factogent/issues/163)).
- Seeding the `player-qa` Issue queue (follow-up after feature merge).
- Wiring QA as OpenCode **subagent** of `player`.
- Framing or implementing QA as “same eight skills / same allows as `player` + adversarial prompt.”
- Widening **completion `player`** lockdown.
- Cloud Grok Build / Cursor Cloud play; committing model ids/keys.
- GitHub MCP; Issue comment/close/edit; PR/merge from QA; `shell *` / repo `edit` / `webfetch`.
- Replacing Offline CI smokes; combat (#97); blueprints (#96); completion model wiring (#50).

## Steps

1. Land **this plan** on [#189](https://github.com/s1rlon/factogent/pull/189); keep **`active-plan`** on [#185](https://github.com/s1rlon/factogent/issues/185); **re-request review**. Agents do not merge.
2. After plan merge: PM ensures follow-ups exist — **open** `feat: QA allowlisted mod-API / inspect MCP` if absent; keep #136/#134/#163 linked. Auditor signs the plan (`SIGNOFF`) before feature coding.
3. After **`SIGNOFF`**: add `qa-instructions.md` (separate QA agent; superset; workflow).
4. `opencode.jsonc`: sibling primary `player-qa` with **superset** allows (`skill` `*` preferred; create + list/view); leave `player` unchanged; `default_agent` stays `player`.
5. Docs: README/architecture/operations — separate agent, dual harness, shared vs dual-maintained, gap table pointers. Bootstrap `player-qa` label. Optional staging why.
6. Local verify OpenCode + optional Grok CLI (redacted). Confirm QA can load skills beyond the player eight (e.g. any library skill) and that `player` still cannot.
7. Small `feat:` PR for #185 harness only. Different-agent review; consultant merges.
8. After feature merge: seed-queue follow-up; prioritize mod-API/inspect MCP follow-up so QA can fully verify.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** before feature coding.
- [ ] Plan (this file) frames QA as **separate agent / superset**, names gaps, and does **not** say “same as player + adversarial prompt.”
- [ ] Follow-ups tracked: mod-API/inspect MCP (new if needed) + links to #136/#134/#163; seed queue still post-feature.
- [ ] Feature: `qa-instructions.md` + sibling primary `player-qa` with **broader** skill allow than player’s eight + feedback list/view; `default_agent` = `player`; `player` unchanged.
- [ ] Docs: dual harness, workflow, separate-agent framing, Cloud/Grok Build non-play, peaceful until #97.
- [ ] Feature PR ≪ 500 lines (target ≪ 400); no new MCP remotes in that PR; conventional commits; agents do not merge.

## Board hygiene

- Keep **`active-plan`** on #185; Status **`Todo`** when Projects allows.
- Comment on #185: separate-agent / **superset** correction; re-review #189; follow-ups for mod-API inspect.
- Do not seed `player-qa` Issues until feature merges (or PM says otherwise).

## Durable why (staged for PM backport)

**Target page:** `decisions/player-qa-opencode-agent.md`

- **Decision:** `player-qa` is a **separate** local QA agent (sibling OpenCode primary + optional local Grok CLI) with a **superset** allowlist over completion `player` — play skills are only a subset; verification needs inspection/debug/mod-API surfaces (follow-up MCP when missing). Not a subagent; not “adversarial player clone.” Feedback via `file-player-feedback`; Cloud/Grok Build delivery does not play.
- **Why:** Bug verification needs deeper game/mod visibility than the locked-down completion agent should have. Keeping player narrow preserves the play lockdown; giving QA a broader surface (and tracked tool gaps) makes findings trustworthy without Cloud RCON or merge powers.
- **Consequences:** Implementors must not ship QA with player-identical skill allows; auditors fail “same eight skills” framing; mod-API/inspect gaps stay on the board as follow-ups rather than silent holes.

## Risks / open questions

- **Permission parity (OpenCode vs Grok CLI)** — QA OpenCode can enforce `skill` `*` + deny-`*`; Grok CLI may not. Document effective surface; never exceed OpenCode QA allows via `shell *`.
- **Auth (`gh`)** — local Issues write required; no Cloud/App token fallback.
- **Model routing** — OpenCode vs local Grok CLI are distinct local routes; do not confuse with Cloud Grok Build.
- **Missing mod-API MCP** — until the follow-up ships, QA cannot fully verify some classes of bugs; instructions must say file `enhancement` / point at #136 etc., not invent raw RCON.
- **`skill` `*` on QA** — broader than player by design; still no edit/web/PR. If consultant prefers explicit IDs instead of `*`, list all current skills + reserved `qa-*` prefix in config.
- **OpenCode two primaries** — record select argv; never spawn QA from `player`.
- **Empty seed queue** — freestyle until seed follow-up; clear-finding-only filing.
- **Shared `player` / `session1` memory** — v0 OK; separate QA project optional later.
