# Roadmap

**Delivery sequencing lives in GitHub Issues**, not in this file.

- Open slices / standing work: `gh issue list` (or the repo Issues tab)
- Prefer issue titles with a conventional-commit-style prefix (`feat:`, `docs:`, `fix:`, `chore:`, …).
- Each slice that needs implementation gets a plan file: `docs/plans/<issue-number>-<slug>.md` (see [`plans/README.md`](plans/README.md)).

Near-term open slices (seeded 2026-12-08; board may change):

| Issue | Slice |
|---|---|
| #22 | docs: PM cloud→ai-memory backport (done on main via #29; PM may close) |
| #25 | docs: role contracts cloud/git-only memory harness (done on main via #33; PM may close) |
| #18 | feat: Cursor Cloud env (done on main via #36; PM may close) |
| #19 | feat: Antigravity Remote Agents |
| #6 | feat: factorio-api action surface |
| #7 | feat: world-state v0 |
| #8 | feat: no-LLM mine-iron vertical slice |
| #9 | chore: PII in git history (consultant-gated) |
| #10 | feat: burner path skills |
| #11 | feat: player harness scaffold (local Agent SDK; active plan; Issue title still says `repl + agent`, retitle pending) |
| *(to open)* | feat: factorio MCP server (local RCON) — target game interface for the player |
| *(to open)* | feat: player model on basalt-ada (local Qwen4-35B-A3B, ~128k ctx, ~90 tok/s) |
| #12 | feat: goal-stack + critic v0 |
| #13 | feat: phase-0 red science (local) |

Windows final-validation host remains **later** (after local red-science); open a GitHub Issue when that slice is scheduled — do not treat an in-repo markdown table as the backlog.

This file is an **index pointer** only. Edit issues on GitHub; update the table here only when the PM wants a human-readable snapshot (optional).
