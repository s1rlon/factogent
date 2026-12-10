# Plan: Player feedback via allowlisted `gh issue create` skill

**GitHub issue:** [#184](https://github.com/s1rlon/factogent/issues/184)
**After merge:** [#180](https://github.com/s1rlon/factogent/pull/180) @ `70dea1e` (player ai-memory wire + skills join, [#172](https://github.com/s1rlon/factogent/issues/172) / [#174](https://github.com/s1rlon/factogent/issues/174)). Prerequisites on `main`: player scaffold [#11](https://github.com/s1rlon/factogent/issues/11); burner / red-science / goal-stack skills [#10](https://github.com/s1rlon/factogent/issues/10) / [#12](https://github.com/s1rlon/factogent/issues/12) / [#13](https://github.com/s1rlon/factogent/issues/13); OpenCode deny-`*` lockdown with `factorio_*` + `memory_*` + seven skill IDs.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

Consultant binding: OpenCode has **no GitHub MCP / plugin**. Player feedback goes through a **thin allowlisted OpenCode client skill** that drives **`gh issue create`** under lockdown — not a second MCP server, not Cloud delivery tokens, not PR/merge powers. **[#185](https://github.com/s1rlon/factogent/issues/185)** (QA OpenCode player) is the **follow-up after this slice ships** — do **not** implement QA agent config in this plan or its feature PR.

## Goal

Give the locked-down local OpenCode **`player`** a safe, documented path to open **labeled Issues** on `s1rlon/factogent` when play instructions are clearly wrong, or tools are missing / broken / failing at the MCP/RCON boundary — without opening shell/edit/web or delivery-repo write beyond Issue create.

Done means: one new skill ID in `skill-library/`; `player/opencode.jsonc` allows that skill plus a **narrow** `shell` pattern for `gh issue create --repo s1rlon/factogent …` only; player instructions/README teach when and how; deny-`*` still blocks unrelated actions; local `gh` auth only; no PII/secrets/RCON in Issue bodies; Cloud never plays and never gets this path as a delivery-agent feature.

## In scope

### Binding shape (decide here — implement exactly this)

| Piece | Choice |
|---|---|
| Exposure | **OpenCode client skill** (same pattern as burner / goal-stack) — **not** a Factorio MCP tool, **not** GitHub MCP |
| Skill ID / dir | `file-player-feedback` under `skill-library/file-player-feedback/SKILL.md` |
| Create path | OpenCode **`shell`** running **`gh issue create --repo s1rlon/factogent …`** (exact flags constrained by skill text) |
| Comment on Issues | **Out of this slice** (v0 create-only — keeps the shell allow surface smaller) |
| Labels | Always **`player-feedback`** (create the label once if missing). Also attach **`bug`** for broken-tool / MCP-RCON failures; **`enhancement`** for wrong-instructions / missing-tool |
| Auth | **Local play-host `gh` auth only** (operator `gh auth login` / local credential). **Never** Cloud Agent `GH_TOKEN`, **never** `donotmakemistake` App token, **never** commit tokens |
| Lockdown | Keep deny-`*` first; keep `factorio_*` + `memory_*` + existing seven skill IDs; **add** skill allow for `file-player-feedback` + **one** narrow shell allow (below). Still deny edit / web / broad `skill` / broad `shell` / `gh pr *` / merge |

### Permissions (`player/opencode.jsonc`)

After the existing allows, add:

1. `{ "action": "skill", "resource": "file-player-feedback", "effect": "allow" }`
2. `{ "action": "shell", "resource": "gh issue create --repo s1rlon/factogent *", "effect": "allow" }`

Do **not** allow `shell` `*`, `gh *`, `gh issue *`, `gh pr *`, or bare `gh issue create *` without the `--repo s1rlon/factogent` prefix. Compound commands are scanned per OpenCode’s shell scanner — subcommands outside the allow remain denied by deny-`*`. Confirm V2 action name is **`shell`** (not V1 `bash`) against the consultant’s OpenCode build at implement time; config-only fix if the local build differs.

### Skill content (`SKILL.md`)

YAML frontmatter: `name: file-player-feedback` + discoverable `description`.

**When to file** (only these — not every hiccup):

| Category | Use when | Extra label |
|---|---|---|
| wrong instructions | Skill/player text clearly contradicts live MCP / game | `enhancement` |
| missing tool | Needed Factorio capability is absent from today’s MCP surface | `enhancement` |
| broken tool | Tool exists but returns wrong/`ok=false` / inconsistent with live state | `bug` |
| MCP/RCON failure | Transport / RCON / server attach failure blocking play | `bug` |

**Required `gh` shape** (skill must spell this argv; no pipes, no `&&`, no other binaries):

```bash
gh issue create --repo s1rlon/factogent \
  --label player-feedback \
  --label <bug|enhancement> \
  --title "[player] <category>: <short>" \
  --body "$(cat <<'EOF'
## Category
<wrong instructions | missing tool | broken tool | MCP/RCON failure>

## What I was doing
…

## What went wrong
…

## Evidence (redacted)
tool names, ok/error strings, skill IDs — no secrets, no PII, no RCON password, no home paths, no tokens
EOF
)"
```

If the local OpenCode shell scanner rejects heredoc / nested quotes, implementor may switch body to `--body-file` writing a **temp file under `/tmp`** with a fixed name pattern **or** pass `--body` as a single quoted string — still **only** via the allowed `gh issue create --repo s1rlon/factogent *` pattern; document the chosen argv on the feature PR. Do **not** widen shell to `cat`/`rm`/`bash` broadly unless the auditor demands a wrapper (see Risks).

**Hard skill rules:** one Issue per distinct problem; resume play after create; never `gh pr`, `issue close`, `issue edit`, `issue comment`, `api`, or `auth`; never paste RCON password, tokens, emails, or absolute home paths.

### Docs / instructions

- `player/instructions.md` — short exception: game actions stay `factorio_*`; the **only** allowed shell is via skill `file-player-feedback` → `gh issue create --repo s1rlon/factogent …` for the four categories; no other shell/edit/web.
- `player/README.md` — local auth prerequisite (`gh auth status` on the play host; Issues write on `s1rlon/factogent`); how to verify skill load + one dry create (consultant may use a throwaway Issue and close it); reminder Cloud delivery agents do not play.
- `skill-library/README.md` — add the eighth skill row; update the deny-`*` sentence (seven → eight skills + narrow `gh issue create` shell allow).
- `docs/architecture.md` — one sentence under player harness: feedback to GitHub Issues is an allowlisted OpenCode skill + `gh issue create` (no GitHub MCP) (#184).

### Label bootstrap

If `player-feedback` is missing on the repo, create it once (`gh label create player-feedback --description "Opened by the local Factorio player harness" --color "5319E7"` or GitHub UI). Prefer doing this in the feature PR’s operator notes / first local verify — not a separate delivery-tool change. Existing `bug` / `enhancement` labels stay as-is.

### Why one reviewable PR

One `SKILL.md` + permission lines + thin instruction/README/architecture/skill-library README edits + optional staging Decision/Why. Target **≪ 200 lines net**. No Python packages, no mod bump, no Factorio MCP tools, no QA agent (#185).

## Out of scope

- **[#185](https://github.com/s1rlon/factogent/issues/185)** QA OpenCode player / `player-qa` profile / adversarial edge-case agent — **follow-up only** after #184 lands; mention in Risks, do not implement here.
- GitHub MCP server or OpenCode GitHub plugin for the player.
- `gh issue comment` / close / edit / Project Status writes / PR create / review / merge from the player.
- Broadening lockdown (`shell` `*`, `edit`, `webfetch`, `skill` `*`).
- Changing `memory_*` / `player`/`session1` scope (#172) beyond leaving those allows intact.
- Cloud Factorio MCP / RCON; Cloud agent filing Issues *as the player* (delivery agents already have their own Issue path).
- Auto-closing Issues; PM/delivery workflow from the player.
- New Factorio tools for “file feedback”; CI that calls live `gh` (local consultant verify only).
- Parameterized skill consolidation (#182); combat (#97); blueprints (#96); model wiring (#50).

## Steps

1. Land **this plan file** (`docs:` PR). Label [#184](https://github.com/s1rlon/factogent/issues/184) **`active-plan`**; set Issue Status **`Todo`**. Hand to auditor. Do not implement in the planning session.
2. After **`Plan signoff: SIGNOFF`**: branch from `main`; add `skill-library/file-player-feedback/SKILL.md` with categories, argv template, PII/secret bans.
3. Update `player/opencode.jsonc`: allow skill `file-player-feedback` + shell `gh issue create --repo s1rlon/factogent *` after deny-`*`; leave `factorio_*` / `memory_*` / seven play skills unchanged.
4. Update `player/instructions.md`, `player/README.md`, `skill-library/README.md`, `docs/architecture.md` as above. Ensure `player-feedback` label exists.
5. Optional: staging Decision/Why/Consequences for PM backport (`docs/staging-player-feedback-gh-issue.md` → `decisions/player-feedback-gh-issue.md`).
6. Local verify (consultant / play host — Cloud cannot): `cd player && opencode` → load skill → `gh auth status` → one labeled Issue create → confirm deny still blocks e.g. `gh pr list` / `echo test`. Paste **redacted** evidence on the feature PR.
7. Open small `feat:` PR referencing **#184** only. Different-agent review; consultant merges. Agents do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before feature coding.
- [ ] `skill-library/file-player-feedback/SKILL.md` exists with four categories, fixed `gh issue create --repo s1rlon/factogent` shape, and no-PII/no-secret rules.
- [ ] `player/opencode.jsonc` allows that skill ID + the narrow shell pattern; deny-`*` still holds for unrelated shell/edit/web/`gh pr` / broad `gh`.
- [ ] Player can create an Issue labeled **`player-feedback`** (plus `bug` or `enhancement` as specified) from a local play session using local `gh` auth.
- [ ] `player/instructions.md` + `player/README.md` document when/how; architecture + skill-library README updated.
- [ ] No GitHub MCP; no QA agent (#185) files in the feature PR; no Cloud/App tokens documented as the player credential.
- [ ] Feature PR ≪ 500 lines net (target ≪ 200); conventional commits; agents do not merge.

## Board hygiene (this plan PR / Issue comments)

- Put **`active-plan`** on [#184](https://github.com/s1rlon/factogent/issues/184); Status **`Todo`** (awaiting audit). Clear `active-plan` from other Issues if any remain.
- Comment on #184: plan path + awaiting auditor; #185 deferred until after feature merge.
- Do **not** retarget the board to #185 until #184’s feature PR has merged (or PM explicitly sequences otherwise).

## Durable why (staged for PM backport)

**Target page:** `decisions/player-feedback-gh-issue.md`

- **Decision:** Player feedback/bugs go to GitHub Issues via an allowlisted OpenCode client skill (`file-player-feedback`) that runs only `gh issue create --repo s1rlon/factogent …` under deny-`*`, with label `player-feedback` (+ `bug`/`enhancement`), using local play-host `gh` auth — not GitHub MCP, not Cloud/App delivery tokens, not Issue comment/PR/merge from the player.
- **Why:** OpenCode has no GitHub MCP; the consultant needs the red-science player to leave durable board feedback when instructions/tools fail; a narrow shell allow is smaller than adding MCP surface or relaxing lockdown to general shell/web.
- **Consequences:** Implementors add one skill + two permission rules and thin docs; must not widen to `gh *` or QA agent in the same PR; #185 builds on this channel after it ships; auditors fail the PR if Cloud tokens are prescribed for the player or if shell allow is broader than the `--repo s1rlon/factogent` create prefix.

## Risks / open questions

- **Shell pattern vs argv creativity** — wildcard after the required prefix still permits extra `gh issue create` flags. Mitigate with skill “required shape” + reviewer checklist; if auditor **`REQUEST CHANGES`** for stronger enforcement, add a tiny wrapper script (prefer under `skill-library/file-player-feedback/`, not a new top-level tool) that hard-codes repo/labels and allow only that script path — still one PR amend, still no GitHub MCP.
- **Heredoc / quoting** — local OpenCode scanner may not like nested shells; implementor picks a working body-passing style and documents it; do not broaden allow to arbitrary `bash -c`.
- **Auth on play host** — without local `gh` login, create fails; README must say so. Do not fall back to Cloud secrets.
- **Label missing** — create `player-feedback` once; feature verify fails closed if label create was skipped.
- **Noise Issues** — skill says file only on clear wrong-instructions / missing / broken / MCP-RCON; not every `ok=false` retry.
- **OpenCode version** — confirm `shell` action + resource matching on the consultant’s build (same class of risk as #11/#10).
- **Follow-up [#185](https://github.com/s1rlon/factogent/issues/185)** — QA agent depends on this channel; plan it only after #184 feature merges; do not smuggle QA instructions into this slice.
- **Issue Status / `active-plan`** — if Projects write fails from this harness, PM sets #184 → `Todo` + label.
- **Open `audit:` Issues** — treat as non-gates unless PM says otherwise.
