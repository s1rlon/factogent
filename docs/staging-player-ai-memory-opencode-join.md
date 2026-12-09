# Staging: ai-memory `decisions/player-ai-memory-opencode-join.md`

**Status:** staging for local/PM ingest (not yet written to ai-memory from this cloud-originated slice).  
**Target path:** `decisions/player-ai-memory-opencode-join.md` in workspace `default` / project `factogent` (delivery wiki — *why* for the wiring).  
**Seed:** plan [`plans/172-player-ai-memory-and-skills-join.md`](plans/172-player-ai-memory-and-skills-join.md) + implement PR for [#172](https://github.com/s1rlon/factogent/issues/172) / [#174](https://github.com/s1rlon/factogent/issues/174).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Player uses existing ai-memory via OpenCode plugin (player/session1)

**Decision:** Wire the locked-down OpenCode player to the **existing** local ai-memory instance (global plugin + [LLM Providers](https://github.com/akitaonrails/ai-memory/blob/main/docs/llm-providers.md)) under deny-`*` + minimal `memory_*` allow, scoped to **`player` / `session1`** (wipe by bumping project id), via `player/.ai-memory.toml` nearest-marker pin while cwd is `player/`. Join shipped skills so SI/learning/goal selection can use that player memory for continuity while critic and game facts stay live Factorio MCP. Delivery roles keep `default` / `factogent`.

**Why:** Consultant rejected writing play tools into the delivery wiki ([#99](https://github.com/s1rlon/factogent/issues/99) / hold on [#180](https://github.com/s1rlon/factogent/pull/180)). Same instance + plugin is enough; a separate `(workspace, project)` pair isolates learning without a second server. #174 must land with #172 so skills do not teach live-only forever after memory is available.

**Consequences:**

- Implementors widen player permissions only for `memory_*` (plus existing `factorio_*` and seven skill IDs); pin scope in `player/.ai-memory.toml`; never point player `memory_*` at `default` / `factogent`.
- No secrets or base URLs in git; Cloud remains git-only for memory.
- Skill authors must never let memory replace `get_state` / `get_inventory` / `observe*` for truth; `critic-check` stays live-snapshot only.
- Wipe play memory by bumping `project` to `session2`+; remaining #99 ★ (write-matrix / handoff / consolidation) stay design-open.
