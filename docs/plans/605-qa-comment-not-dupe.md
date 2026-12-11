# Plan: QA comment on existing player-feedback Issues (no duplicates)

**GitHub issue:** [#605](https://github.com/s1rlon/factogent/issues/605)
**After merge:** [#600](https://github.com/s1rlon/factogent/pull/600) @ `2c4438e` (skills FoW explore how). Slice nominated **ASAP** by consultant/PM after create-only duplicates [#599](https://github.com/s1rlon/factogent/issues/599) / [#602](https://github.com/s1rlon/factogent/issues/602) / [#604](https://github.com/s1rlon/factogent/issues/604). Builds on create-only skill [#184](https://github.com/s1rlon/factogent/issues/184) / QA harness [#185](https://github.com/s1rlon/factogent/issues/185).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Under OpenCode QA deny-`*`, when the same distinct `player-feedback` problem still reproduces, QA **comments** redacted evidence on the **existing open Issue** instead of opening another. Novel problems still **create** exactly as today. Done means: skill + wrapper + `qa/opencode.jsonc` + `qa/instructions.md` teach and allow search → match → comment; create only when no match; allowlist stays narrow (no close/edit/PR); completion `player/` stays create-only.

## In scope

### Binding shape (decide here — implement exactly this)

| Piece | Choice |
|---|---|
| Primary path | Extend `skill-library/file-player-feedback/create_issue.py` with a **`comment` mode** (subcommand or `--comment --issue <N>`). Hard-code `--repo s1rlon/factogent`. Prefer this over raw `gh issue comment` so heredoc/`$(cat)` stay unnecessary and the existing `python3 …/create_issue.py *` allow covers comment without a new binary. |
| Dedupe list | Narrow `gh issue list` allows for **`--label player-feedback`** (mirror today’s `--label qa` flag-order variants: `--repo` / `-R` / flag reorder). State filter: open only (`--state open` in skill-required argv). |
| Raw comment shell | Optional backup: narrow `gh issue comment <N> --repo s1rlon/factogent *` (+ `-R` / flag-order variants matching create). Prefer wrapper; keep raw only if auditor wants parity with create’s dual path. |
| Match rule | Agent judgment via skill text — **not** a fuzzy library. Order: (1) known Issue # from `friction/` / prior run table → comment that open Issue; (2) else `gh issue list --label player-feedback --state open` + `gh issue view` → same category + overlapping tool/symptom/title → comment; (3) else create. |
| Comment body | Redacted still-repro evidence only (same bans as create: no PII/secrets/RCON/home/tokens). Skill spells a short template (still-repro stamp, what was tried, new coords/errors). |
| Harness | **`qa/` only** for comment + player-feedback list. Completion **`player/opencode.jsonc`** unchanged (create-only). |
| Lockdown | Still deny close / edit / relabel / Project Status / `gh pr` / `gh api` / broad `gh issue *` / `shell *`. |

### Allowlist (`qa/opencode.jsonc`)

Add (flag-order variants parallel to existing create/list patterns):

1. `gh issue list --repo s1rlon/factogent --label player-feedback *` (+ `--label` / `-R` / mid-flag reorder siblings already used for `qa`).
2. If raw comment is included: `gh issue comment * --repo s1rlon/factogent *` and the usual `--repo` / `-R` / reorder siblings — **number + repo pinned**; never bare `gh issue comment *` without repo.
3. Do **not** add `gh search issues` in v0 unless list+view proves insufficient under deny-`*` (search wildcards are broader; prefer list first).

Existing `create_issue.py *`, create, `qa`-label list, and view allows stay.

### Wrapper (`create_issue.py`)

- Keep create argv/behavior identical for the default path.
- Add comment mode, e.g. `comment --issue <N> --body …` (or mutually exclusive `--comment --issue <N>`), running `gh issue comment <N> --repo s1rlon/factogent --body …`.
- Reject missing/invalid issue number; exit non-zero on `gh` failure; print the comment URL / issue URL on success when `gh` does.
- No edit/close/label helpers in this file.

### Skill + QA contract

- `skill-library/file-player-feedback/SKILL.md`: lift the blanket “Never `issue comment`” ban for the **allowlisted** wrapper/raw shapes only; document search → match → comment-or-create; keep never close/edit/pr/api.
- `qa/instructions.md`: **Friction Issues** + **Prior friction re-check** — still-repro on a known open `player-feedback` Issue → **comment**, do not create; novel → create; link comment/Issue on `friction/` + `milestone-runs/` when memory is available.
- Short `qa/README.md` touch: feedback path is dedupe-aware (comment or create).
- Optional one-liner in `docs/architecture.md` / `skill-library/README.md` if those still say create-only for QA.

### Why one reviewable PR

Wrapper mode + skill + QA allowlist/instructions (+ thin README/architecture). Target **≪ 250 lines net**. No Factorio MCP/mod changes, no CI live-`gh`, no `player/` allow widen.

## Out of scope

- Completion **`player/`** comment allow or player instructions teaching comment (default leave create-only; QA is the duplicate source).
- Issue edit / close / relabel / Project Status / PR create-review-merge.
- Auto-closing or bot-triaging the #599/#602/#604 cluster (human/PM after this ships).
- Broad `gh issue *`, `gh search` (unless list fails audit), `shell *`, GitHub MCP.
- Changing auth matrix (Cloud ambient create vs play-host `gh`) beyond “comment uses the same credential as create.”
- New top-level tool directory; fuzzy auto-dedupe library; closing Issues from still-repro.

## Player skills

- **Update** `skill-library/file-player-feedback/` (`SKILL.md` + `create_issue.py` comment mode) in the **same** implement PR.
- How-only: when/how to dedupe and comment vs create; no play strategy.
- Allowlist: `qa/opencode.jsonc` only for comment + `player-feedback` list (skill README row if it still says create-only).
- **N/A** for other `skill-library/` mechanics and for completion `player/opencode.jsonc` skill allow (already has create path; do not add comment there).

## Steps

1. Land **this plan file** (`docs:` PR). Label [#605](https://github.com/s1rlon/factogent/issues/605) **`active-plan`**; set Issue Status **`Todo`**. Ask PM to clear `active-plan` from any other Issue (today: [#575](https://github.com/s1rlon/factogent/issues/575) also carries it). Hand to auditor. Do not implement in the planning session.
2. After **`Plan signoff: SIGNOFF`**: branch from `main`; extend `create_issue.py` with comment mode (repo hard-coded; create path unchanged).
3. Update `SKILL.md`: search/list → match → comment-or-create; document wrapper comment argv + optional raw `gh`; lift blanket comment ban for those shapes only; keep redaction + never close/edit/pr/api.
4. Update `qa/opencode.jsonc`: add narrow `player-feedback` list allows; add raw comment allows only if keeping dual path; leave deny-`*` and all other allows intact.
5. Update `qa/instructions.md` (Friction + Prior friction re-check) and thin `qa/README.md` (+ optional architecture / skill-library README create-only wording).
6. Optional: staging Decision/Why/Consequences for PM backport (`docs/staging-qa-comment-not-dupe.md` → `decisions/…`) — QA may comment on open `player-feedback` after dedupe; player stays create-only.
7. Verify under OpenCode QA deny-`*` (Cloud or local): (a) list open `player-feedback`; (b) comment via wrapper on a throwaway/consultant-approved Issue; (c) novel create still works; (d) `gh issue close` / `gh pr list` / bare `gh issue comment` without repo still denied. Paste **redacted** evidence on the feature PR.
8. Open small `feat:` PR referencing **#605** only. Different-agent review; consultant merges. Agents do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before feature coding.
- [ ] Under QA deny-`*`, still-repro of an open `player-feedback` bug produces a **comment**, not a second Issue.
- [ ] Novel problems still **create** with the same labels/title shape as today (`player-feedback` + `bug`/`enhancement`).
- [ ] `SKILL.md` + `qa/instructions.md` teach search → match → comment; create only when no match; Prior friction **still-repro** routes to comment when Issue # is known/open.
- [ ] Allowlist stays narrow: repo-pinned comment (wrapper and/or raw) + `player-feedback` list; no close/edit/PR; `player/` unchanged.
- [ ] No PII/secrets/RCON in comment bodies (same redaction rules as create).
- [ ] Feature PR ≪ 500 lines net (target ≪ 250); conventional commits; agents do not merge.

## Board hygiene (this plan PR / Issue comments)

- Put **`active-plan`** on [#605](https://github.com/s1rlon/factogent/issues/605); Status **`Todo`** (awaiting audit).
- PM clears `active-plan` from [#575](https://github.com/s1rlon/factogent/issues/575) (player-feedback bug, not this delivery slice) and any other stray holders.
- Comment on #605: plan path + awaiting auditor; do not implement allowlist widen until SIGNOFF.

## Durable why (staged for PM backport)

**Target page:** `decisions/qa-comment-not-dupe.md` (or amend `decisions/player-feedback-gh-issue.md` if PM prefers one page)

- **Decision:** QA may append evidence to an existing open `player-feedback` Issue via allowlisted wrapper `comment` (and narrow list/view) after search/dedupe; create remains the path for novel problems. Completion `player/` stays create-only.
- **Why:** Create-only friction filing produced duplicate Issues for one defect (#599/#602/#604). Comment-after-dedupe keeps the board honest without giving QA close/edit/PR powers or widening completion player shell.
- **Consequences:** Implementors extend `create_issue.py` + skill + QA allowlist/instructions only; auditors fail the PR if `player/` gains comment, if shell allows lack repo pin, or if close/edit/`gh api` appear.

## Risks / open questions

- **Match quality** — agent judgment can miss or over-match. Mitigate with skill order (known `friction/` Issue # first) + require `gh issue view` before comment; false create is safer than commenting the wrong Issue — skill should say “if unsure, create” rather than guess.
- **Allowlist explosion** — list/comment flag-order variants mirror create/qa-list; keep the same finite set; do not add `gh search` unless list is blocked.
- **Wrapper allow already covers comment argv** — `python3 …/create_issue.py *` already matches `comment …`; still document and test; raw `gh issue comment` is optional.
- **OpenCode scanner** — comment body must stay single-argv (no heredoc); same lesson as #184/#566.
- **Auth** — comment uses the same ambient/local `gh` as create; do not introduce App-token wrap.
- **#575 `active-plan`** — currently on a player-feedback bug Issue; PM should clear when retargeting to #605.
- **Open `audit:` Issues** — treat as non-gates unless PM says otherwise.
