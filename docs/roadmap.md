# Roadmap

**Delivery sequencing lives in GitHub Issues**, not in this file.

- Open slices / standing work: `gh issue list` (or the repo Issues tab)
- Prefer issue titles with a conventional-commit-style prefix (`feat:`, `docs:`, `fix:`, `chore:`, …).
- Each slice that needs implementation gets a plan file: `docs/plans/<issue-number>-<slug>.md` (see [`plans/README.md`](plans/README.md)).

Near-term open slices (PM board hygiene snapshot 2026-12-08 after #49):

| Priority | Issue | Slice |
|---|---|---|
| P1 (next plan) | #6 | feat: Factorio MCP action surface (backed by factorio-api) |
| P2 | #7 | feat: world-state v0 |
| P3 | #8 | feat: no-LLM mine-iron vertical slice |
| P4 | #10 | feat: burner path skills |
| P5 | #12 | feat: goal-stack + critic v0 |
| P6 | #13 | feat: phase-0 red science (local) |
| Parallel | #50 | feat: player model on the local model host (OpenCode) |
| Parallel | #19 | feat: Antigravity Remote Agents |
| Consultant-gated | #9 | chore: PII in git history |
| P-low | #27 / #28 | audit utilization nits (decisions / reviewer memory) |
| P0 in this PR | #46 | scrub private model-host hostname from public docs |

Recently closed (do not re-open): #11/#18/#22/#25 (delivery), #45/#48 (audit gates consumed).

Windows final-validation host remains **later** (after local red-science); open a GitHub Issue when that slice is scheduled — do not treat an in-repo markdown table as the backlog.

This file is an **index pointer** only. Edit issues on GitHub; update the table here only when the PM wants a human-readable snapshot (optional).
