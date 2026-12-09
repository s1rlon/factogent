# Staging: ai-memory `decisions/player-ai-memory-opencode-join.md`

**Status:** staging for local/PM ingest (not yet written to ai-memory from this cloud-originated slice).  
**Target path:** `decisions/player-ai-memory-opencode-join.md` in workspace `default` / project `factogent`.  
**Seed:** plan [`plans/172-player-ai-memory-and-skills-join.md`](plans/172-player-ai-memory-and-skills-join.md) + implement PR for [#172](https://github.com/s1rlon/factogent/issues/172) / [#174](https://github.com/s1rlon/factogent/issues/174).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Player uses existing ai-memory via OpenCode plugin

**Decision:** Wire the locked-down OpenCode player to the **existing** local ai-memory instance (global plugin + [LLM Providers](https://github.com/akitaonrails/ai-memory/blob/main/docs/llm-providers.md)) under deny-`*` + minimal `memory_*` allow; join shipped skills so SI/learning/goal selection can use memory for continuity while critic and game facts stay live Factorio MCP. Keep [#99](https://github.com/s1rlon/factogent/issues/99) for a possible later player-only scope split.

**Why:** Consultant already runs the plugin against one instance; SI/learning need continuity without a second server or lockdown escape hatch; #174 must land with #172 so skills do not teach live-only forever after memory is available.

**Consequences:**

- Implementors widen player permissions only for `memory_*` (plus existing `factorio_*` and seven skill IDs); no secrets or base URLs in git.
- Cloud delivery remains git-only for memory — never tunnel LAN ai-memory.
- Skill authors must never let memory replace `get_state` / `get_inventory` / `observe*` for truth; `critic-check` stays live-snapshot only.
- Until #99 answers land, play continuity writes use non-`decisions/` paths in `default` / `factogent`.
