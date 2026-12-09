# Staging: ai-memory `decisions/burner-skills-opencode-client.md`

**Status:** staging for local/PM ingest (not yet written to ai-memory from this cloud-originated slice).  
**Target path:** `decisions/burner-skills-opencode-client.md` in workspace `default` / project `factogent`.  
**Seed:** plan [`plans/10-burner-path-skills.md`](plans/10-burner-path-skills.md) + implement PR for [#10](https://github.com/s1rlon/factogent/issues/10).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Burner path skills are OpenCode client skills

**Decision:** Burner path procedures ship as **OpenCode client skills** under `skill-library/`, thin over existing Factorio MCP tools (including `#135` insert/take/read). No new composite MCP tools in this slice.

**Why:** Matches `#10` player-facing interface; keeps one game API (`factorio-mcp`); fits the locked-down player (allowlisted `skill` IDs + `factorio_*`); aligns with Voyager-shaped `skill-library/` without growing the MCP surface.

**Consequences:**

- Implementors must widen `player` permissions for those skill IDs only (`setup-burner-drill`, `smelt-in-stone-furnace`, `burner-iron-plates`).
- Other MCP clients reuse the same markdown as docs/procedures until a later Issue exposes skills another way.
- `#12` / `#13` compose these skills rather than re-teaching the loop in prompts.
