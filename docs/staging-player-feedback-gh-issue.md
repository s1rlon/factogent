# Staging: ai-memory `decisions/player-feedback-gh-issue.md`

**Status:** staging for local/PM ingest (not yet written to ai-memory from this cloud-originated slice).  
**Target path:** `decisions/player-feedback-gh-issue.md` in workspace `default` / project `factogent`.  
**Seed:** plan [`plans/184-player-feedback-gh-issue-skill.md`](plans/184-player-feedback-gh-issue-skill.md) + implement PR for [#184](https://github.com/s1rlon/factogent/issues/184).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Player feedback via allowlisted gh issue create

**Decision:** Player feedback/bugs go to GitHub Issues via an allowlisted OpenCode client skill (`file-player-feedback`) that runs only `gh issue create --repo s1rlon/factogent …` under deny-`*`, with label `player-feedback` (+ `bug`/`enhancement`), using local play-host `gh` auth — not GitHub MCP, not Cloud/App delivery tokens, not Issue comment/PR/merge from the player.

**Why:** OpenCode has no GitHub MCP; the consultant needs the red-science player to leave durable board feedback when instructions/tools fail; a narrow shell allow is smaller than adding MCP surface or relaxing lockdown to general shell/web.

**Consequences:**

- Implementors add one skill + two permission rules and thin docs; must not widen to `gh *` or QA agent (#185) in the same PR.
- Auditors fail the PR if Cloud tokens are prescribed for the player or if shell allow is broader than the `--repo s1rlon/factogent` create prefix.
- [#185](https://github.com/s1rlon/factogent/issues/185) builds on this channel after it ships.
