# Plan: QA player agent (`player-qa`) — dual harness workflow

**GitHub issue:** [#185](https://github.com/s1rlon/factogent/issues/185)
**After merge:** [#188](https://github.com/s1rlon/factogent/pull/188) @ `d2b8c90` (player feedback via allowlisted `gh issue create`, [#184](https://github.com/s1rlon/factogent/issues/184)). Prerequisites on `main`: player scaffold [#11](https://github.com/s1rlon/factogent/issues/11); skills join + ai-memory pin [#172](https://github.com/s1rlon/factogent/issues/172) / [#174](https://github.com/s1rlon/factogent/issues/174); `file-player-feedback` skill + narrow create shell (#184 / #188).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

Consultant binding (preferences + [#185](https://github.com/s1rlon/factogent/issues/185) + plan amend/replan on [#189](https://github.com/s1rlon/factogent/pull/189)): delivery order is **#184 → #185 → then seed a `player-qa` Issue queue**. This slice ships a **separate primary** local QA agent (`player-qa`) whose **whole working workflow** runs on a **dual harness**: **OpenCode (default)** and **local Grok CLI (smarter model when needed)**. Same cwd, Factorio MCP, skills, `file-player-feedback`, and lockdown **intent**. **Not** an OpenCode subagent of `player`. **Not** Cloud Grok Build / Cursor Cloud delivery play. Do **not** invent a sibling top-level tool dir; do **not** seed the QA Issue backlog in this PR.

## Goal

Give factogent a locked-down **`player-qa`** agent that adversarially probes Factorio tools / skills / instructions and **must** file findings through `file-player-feedback`, with the **entire session loop** (start → pick work → probe → file → stop → PM handoff) documented and workable on **both**:

1. **OpenCode** (default): `cd player && opencode`, explicitly select **`player-qa`**
2. **Local Grok CLI** (when a smarter model is needed): same cwd **`player/`**, same Factorio MCP + skill-library + `file-player-feedback` + lockdown intent — **not** Cloud Grok Build

Done means: sibling **`mode: "primary"`** OpenCode agent `player-qa` (`default_agent` stays `player`); client-neutral `qa-instructions.md`; OpenCode permissions reuse shipped allows + QA-only narrow `gh` list/view; docs spell out **shared vs dual-maintained** config across harnesses; full workflow + stop conditions + PM handoff; peaceful biters until [#97](https://github.com/s1rlon/factogent/issues/97); local-only; **Grok Build delivery agents still do not play**; seed `player-qa` Issue queue deferred to a follow-up.

## In scope

### Binding shape (decide here — implement exactly this)

| Piece | Choice |
|---|---|
| Layout | Stay in **`player/`**. **No** new top-level `player-qa/` tool dir |
| Agent relationship | **Separate primary** — **not** a subagent / child / tool of `player`. Never nested under or spawned by the completion agent |
| OpenCode agent ID | **`player-qa`** with **`mode: "primary"`** |
| Default | Keep **`default_agent: "player"`** — bare `opencode` still starts completion; QA requires explicit select |
| Launch cwd | **Always `cd player`** (nearest `.ai-memory.toml` → `player` / `session1`) for **both** harnesses |
| Instructions SoT | Single client-neutral **`player/qa-instructions.md`** (shared by OpenCode + Grok CLI). Leave `player/instructions.md` for completion `player` |
| Harnesses | **(1) OpenCode** default **(2) local Grok CLI** for smarter-model QA. **Not** Cloud Grok Build, **not** Cursor Cloud catalog play, **not** `@grok/agent-sdk` hosted delivery |
| MCP / skills / feedback | **Same** Factorio MCP server command, **same** eight skill IDs (incl. **`file-player-feedback`**), **same** create-only `gh` feedback channel as #184 |
| Auth | Local play-host **`gh`** only — never Cloud `GH_TOKEN`, never `donotmakemistake` App token |
| Biters | **Peaceful** until combat [#97](https://github.com/s1rlon/factogent/issues/97) |
| Host | **Local only** — Cloud / Grok Build **delivery** agents never play / never get Factorio MCP |
| Powers | Deny-first lockdown **intent** on both harnesses: no edit/web; no `gh pr *`; no Issue close/edit/comment; no merge/admin |

### Dual harness: what is shared vs dual-maintained

**Shared in git (single SoT — edit once):**

| Artifact | Role |
|---|---|
| `player/qa-instructions.md` | Adversarial system prompt + workflow/stops (client-neutral) |
| `skill-library/**` incl. `file-player-feedback` | Procedures both harnesses load |
| `factorio-mcp/server.py` | Game interface both harnesses start (`python3 ../factorio-mcp/server.py` from `player/`) |
| `player/.ai-memory.toml` | Scope pin `player` / `session1` when cwd is `player/` |
| `player/README.md` + architecture/operations | Launch recipes, workflow, non-play rules for Cloud/Grok Build |

**OpenCode-owned in git:**

| Artifact | Role |
|---|---|
| `player/opencode.jsonc` → `agents.player-qa` | Sibling primary agent, `{file:./qa-instructions.md}`, deny-`*` permissions, MCP + skills discovery |

**Grok CLI — dual-maintained carefully:**

| Layer | Policy |
|---|---|
| In-repo | Prefer **README-documented invoke** that points at the **same** shared artifacts (instructions path, MCP command, skill-library root). Add at most a **thin** committed stub (e.g. example flags / MCP attach notes under `player/`) if the local Grok CLI cannot discover OpenCode config — **no** second copy of `qa-instructions.md`, **no** forked skill text |
| Local-only (never commit) | Model id, provider, endpoint, API keys, any Grok CLI user/global config that selects a smarter model |
| Lockdown | Grok CLI may lack OpenCode’s permission scanner. Implementor must document the **effective** allow surface and keep it **no wider** than OpenCode’s (`factorio_*`, `memory_*`, eight skills, create + QA list/view `gh` patterns). If parity is imperfect, call out the gap on the feature PR and in Risks — do **not** “fix” by allowing `shell *` |
| Skills | Prefer loading OpenCode-format skills from `../skill-library` when the local Grok CLI can; if not, require the agent to follow `file-player-feedback` **argv** from that skill’s text (still via allowlisted `gh issue create`) and treat other skills as procedure docs |

Do **not** dual-maintain two instruction bodies. Do **not** commit Cloud Grok Build / Cursor delivery model routing.

### OpenCode path (default)

```bash
# 0. Headless Factorio up (peaceful save); local gh auth for Issues write
cd player
opencode   # or the documented flag/UI to select agent player-qa
# Explicitly select agent: player-qa  (default_agent is still player)
```

- MCP: `opencode.jsonc` starts `factorio-mcp` over stdio (existing block — shared with `player`).
- Skills: `skills: ["../skill-library"]`; allow eight skill IDs on `player-qa`.
- Permissions on **`agents.player-qa`** (sibling primary):
  - `mode: "primary"` — **required**; not subagent / nested under `player`
  - `system: "{file:./qa-instructions.md}"`
  - deny-`*` → `factorio_*` → `memory_*` → eight skill allows → shell `gh issue create --repo s1rlon/factogent *`
  - **QA-only** also allow:
    1. `gh issue list --repo s1rlon/factogent --label player-qa *`
    2. `gh issue view … --repo s1rlon/factogent …` (one verified argv order; `--repo` mandatory; no `gh issue *` / `gh *`)
- Leave the existing **`player`** block unchanged (create-only shell; no list/view).

### Local Grok CLI path (smarter model)

Use when the consultant wants a **stronger** model for the same QA job (harder edge probes, ambiguous skill adjudication). Still **local LAN play host** only.

```bash
# Same prerequisites: Factorio up (peaceful); gh auth status OK
cd player
# Document exact local Grok CLI argv on the feature PR, e.g. conceptually:
#   grok … --cwd . --system-file ./qa-instructions.md \
#     --mcp factorio: python3 ../factorio-mcp/server.py \
#     --skills ../skill-library …
# Model/provider from local env/config — never from git / never Cloud Grok Build
```

Requirements for “done” on this path (docs + verify):

- Same **cwd** `player/`
- Same **instructions** file
- Same **Factorio MCP** process/command
- Same **skills** surface (or skill text as procedures) including **`file-player-feedback`**
- Same **feedback** channel (`gh issue create --repo s1rlon/factogent …` + labels)
- Same **lockdown intent** (document parity / gaps)
- Explicit README line: **Cloud Grok Build / delivery agents do not play** and do not get this MCP

### Whole-agent working workflow (both harnesses)

Ordered loop the implementor must encode in `qa-instructions.md` + README:

```text
1. START
2. PICK WORK
3. PROBE
4. FILE FEEDBACK (mandatory on clear findings)
5. STOP (conditions)
6. HANDOFF TO PM
```

#### 1. Start

1. Confirm peaceful Factorio server reachable (local/LAN RCON — never Cloud).
2. `cd player` (mandatory).
3. Choose harness:
   - **Default:** OpenCode → select **`player-qa`** (not bare default `player`; not “ask player to spawn QA”).
   - **Smarter model:** local Grok CLI with the documented invoke.
4. Smoke: `factorio_ping` / `factorio_get_state`; `gh auth status` if feedback may be needed.
5. Confirm role: QA / adversarial — **not** “complete Factorio”.

#### 2. Pick work

| Mode | When | How |
|---|---|---|
| **Issue-driven** | Open Issues labeled **`player-qa`** exist (after seed follow-up) | `gh issue list --repo s1rlon/factogent --label player-qa …`; pick **oldest open** unless consultant names a number; `gh issue view` that Issue; treat body as the probe scenario |
| **Freestyle** | No `player-qa` Issues yet, or consultant asks open-ended | Probe today’s MCP + skills + lockdown (red-science / burner edges, ambiguous skill text, tool `ok=false`, deny gaps) |
| **Consultant override** | Session prompt names an Issue # or focus | That wins over oldest-open |

Do **not** close, edit, or comment on seed Issues from the agent. Bootstrap label **`player-qa`** once if missing (distinct from findings label **`player-feedback`**).

**Seed queue** of concrete `player-qa` Issues = **follow-up after #185 feature ships** — not this PR.

#### 3. Probe

Adversarial focus (examples, not a megascript):

- Tool `ok=false` / wrong payload vs live `get_state` / inventory / observe / craft-queue
- Ambiguous or contradictory skill text vs live MCP
- Lockdown gaps (denied actions should fail closed — file if they do not)
- Red-science / burner-path edges (reach, empty inventories, craft stalls, observe paging)

Rules: game actions only via Factorio MCP; trust live state over memory; peaceful biters until #97; no raw Lua / broad shell / edit / web; no PR/merge/admin.

#### 4. File feedback

On each **clear** finding: load **`file-player-feedback`** and create one Issue (`player-feedback` + `bug`/`enhancement`) per #184 argv/template. No secrets, PII, RCON password, home paths, or tokens. One Issue per distinct problem. Resume probing until a stop condition.

Do **not** file on every retryable hiccup.

#### 5. Stop conditions (any)

| Stop | Applies |
|---|---|
| Consultant ends the session / says stop | Both modes |
| Named or oldest **seed** scenario probed and feedback filed (or blocked with a filed Issue) | Issue-driven |
| Consultant-stated time or finding budget exhausted | Freestyle |
| Short probe pass over focus areas with **no new clear findings** | Freestyle |
| Auth/MCP hard-blocked after filing (or attempting) an MCP-RCON / auth feedback Issue | Both |

Never treat “complete Factorio / hold red science” as a QA stop condition. Never close seed Issues from the agent.

#### 6. Handoff to PM

When stopping, the QA session (or consultant pasting from it) leaves the board in a PM-ready state:

1. **Findings** already on GitHub as `player-feedback` (+ `bug`/`enhancement`) Issues — that **is** the handoff artifact (no parallel wiki).
2. Optional short session summary for the consultant (counts filed, seed Issue # probed, blockers) — not committed; consultant may paste into an Issue comment.
3. **PM** triages `player-feedback` Issues onto the delivery board; schedules fixes; does **not** expect the QA agent to open PRs, review, merge, or close seeds.
4. After the **feature** for #185 merges, **PM/planner** opens the **seed-queue follow-up** (concrete `player-qa`-labeled probes). Until then, freestyle is expected.

### Adversarial instructions checklist (`player/qa-instructions.md`)

Must include: separate-primary role (not subagent of `player`); same tools; adversarial focus; mandatory `file-player-feedback`; peaceful/local; both-harness awareness (behavior identical; client differs); pick-work table; stop conditions; PM handoff via filed Issues; no Cloud/Grok Build play assumptions.

### Docs to update at implement time

- `player/README.md` — `qa-instructions.md` row; dual launch (OpenCode default + local Grok CLI); shared vs dual-maintained table; full workflow; cwd rule; Cloud/Grok Build non-play; QA-only list/view on OpenCode.
- `docs/architecture.md` — separate primary `player-qa`; dual harness; shared instructions/MCP/skills; not subagent; delivery non-play.
- `docs/operations.md` — start recipes; workflow sketch; peaceful / LAN-only.
- Optional staging: `docs/staging-player-qa-opencode-agent.md` → `decisions/player-qa-opencode-agent.md`.

### Why one reviewable feature PR (after signoff)

Sibling OpenCode agent block + one instructions file + README/architecture/operations (+ optional thin Grok CLI stub / staging). Target **≪ 350 lines net**. No Python packages, no mod bump, no new MCP tools, no seed backlog, no GitHub MCP, no Cloud play path.

## Out of scope

- **Seeding** the `player-qa` Issue queue — **follow-up after feature merge**.
- Wiring `player-qa` as an OpenCode **subagent** of `player`.
- Making completion `player` adversarial; changing `instructions.md` beyond README cross-links.
- Cloud Grok Build / Cursor Cloud / `@grok/agent-sdk` hosted play; committing model ids, endpoints, or keys.
- GitHub MCP; `gh issue comment` / close / edit; PR create/review/merge from QA.
- Broadening lockdown (`shell` `*`, `edit`, `webfetch`, `skill` `*`, `gh *`); giving `player` list/view.
- Replacing CI `smoke_*.py` / Offline CI.
- Combat (#97); blueprints (#96); completion-player model wiring (#50); skill parameterization (#182); separate QA ai-memory project (keep `player` / `session1` for v0).
- New Factorio MCP tools solely for QA.

## Steps

1. Land **this plan file** on plan PR [#189](https://github.com/s1rlon/factogent/pull/189) (amend/replan). Keep **`active-plan`** on [#185](https://github.com/s1rlon/factogent/issues/185); Status **`Todo`**. Request **re-review** after push. Do not implement in the planning session. Agents do not merge.
2. After consultant merge of the plan PR + auditor **`Plan signoff: SIGNOFF`**: branch from `main`; add `player/qa-instructions.md` with the full workflow (start → pick → probe → file → stop → PM handoff).
3. Update `player/opencode.jsonc`: sibling **`agents.player-qa`** `mode: "primary"`; shared MCP/skills; create shell + QA list/view; leave `default_agent` + `player` intact.
4. Document dual harness in `player/README.md`, `docs/architecture.md`, `docs/operations.md` (shared SoT vs dual-maintained; OpenCode + local Grok CLI recipes; Cloud/Grok Build non-play). Bootstrap `player-qa` label. Optional staging Decision/Why. Thin Grok CLI stub only if required — no secret commits.
5. Local verify (play host only):
   - **OpenCode:** `cd player` → select `player-qa` (not spawned from `player`) → ping/skill → deny `gh pr list` → `file-player-feedback` create → `gh issue list --label player-qa` (empty OK).
   - **Local Grok CLI:** same cwd/instructions/MCP/feedback; redacted evidence of smarter-model path; note permission parity.
6. Open small `feat:` PR for #185 only. Different-agent review; consultant merges.
7. After feature merge: PM nominates **seed-queue follow-up**; PM triages any `player-feedback` from QA sessions.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before feature coding.
- [ ] `player/qa-instructions.md` encodes separate-primary role, dual-harness-neutral behavior, full workflow (start → pick → probe → file → stop → PM handoff), peaceful/local rules, mandatory `file-player-feedback`, seed queue as follow-up.
- [ ] `player/opencode.jsonc` has sibling primary `player-qa`; `default_agent` is `player`; `player` permissions unchanged; QA not nested under `player`.
- [ ] Docs cover OpenCode default launch, local Grok CLI alternate, **shared vs dual-maintained** config, workflow + stops + PM handoff, peaceful until #97, **Grok Build delivery agents do not play**.
- [ ] Label `player-qa` exists; no seed Issues in the feature PR.
- [ ] Deny-first lockdown intent holds on OpenCode; Grok CLI parity documented (gaps explicit); no GitHub MCP; no Cloud play path.
- [ ] Feature PR ≪ 500 lines net (target ≪ 350); conventional commits; agents do not merge.

## Board hygiene (this plan PR / Issue comments)

- Keep **`active-plan`** on [#185](https://github.com/s1rlon/factogent/issues/185); aim Status **`Todo`** (PM if Projects write fails).
- Comment on #185: dual-harness **replan** on #189; request re-review; seed queue still deferred.
- Do **not** file the seed-queue Issue until the #185 **feature** PR merges (or PM sequences otherwise).

## Durable why (staged for PM backport)

**Target page:** `decisions/player-qa-opencode-agent.md`

- **Decision:** `player-qa` is a **separate primary** local QA agent in `player/` (not a subagent of `player`) whose working workflow is dual-harness: **OpenCode default** + **local Grok CLI** for smarter models, sharing one `qa-instructions.md`, Factorio MCP, skill-library, and `file-player-feedback`, with deny-first lockdown intent. Seed `player-qa` Issues are a follow-up. Peaceful until #97; Cloud/Grok Build delivery does not play.
- **Why:** Edge-case pressure must not hijack the completion agent or Cloud RCON. One instruction SoT avoids drift; OpenCode owns enforceable permissions; local Grok CLI covers harder probes without opening Cloud play. Filing via #184 is the PM handoff.
- **Consequences:** Implementors ship sibling primary config + workflow docs for both launches; auditors fail subagent wiring, Cloud play prescriptions, `gh *` widening, instruction forks, or seed megaprs in the feature PR.

## Risks / open questions

- **Permission parity (OpenCode vs Grok CLI)** — OpenCode deny-`*` is enforceable in-config; Grok CLI may not mirror scanners. Mitigate: document effective allows; never widen past OpenCode; feature PR must state parity or explicit gaps. Auditor **`REQUEST CHANGES`** if Grok path documents `shell *` / edit / web as OK.
- **Auth (`gh`)** — both harnesses need local play-host `gh` with Issues write on `s1rlon/factogent`. Missing auth → feedback path fails; README must require `gh auth status` at start. Never fall back to Cloud `GH_TOKEN` or App tokens for the QA agent.
- **Model routing** — OpenCode uses the consultant’s local OpenCode model config (often Qwen on LAN). Grok CLI uses a **separate** local smarter-model route. Both stay out of git. Risk: operators confuse **local Grok CLI** with **Cloud Grok Build** — docs must repeat the non-play rule for delivery/Cloud. Do not wire Cursor Cloud catalog models into `player-qa`.
- **OpenCode two primaries** — record working select argv; smallest config that keeps QA separately selectable; never “ask player to spawn QA”.
- **`gh issue view` argv / scanner** — keep `--repo s1rlon/factogent`; one documented order.
- **Empty seed queue** — freestyle noise; mitigate with clear-finding-only filing + stop conditions until seed follow-up.
- **Shared `player` / `session1` memory** — QA may mix with completion SI; v0 OK.
- **Skills on Grok CLI** — if OpenCode skill loader unavailable, follow skill markdown as procedures; do not fork skill bodies into `player/`.
- **Open `audit:` Issues** — non-gates unless PM says otherwise.
