# Staging: ai-memory `decisions/ping-exposes-loaded-mod-version.md`

**Status:** staging for local/PM ingest.  
**Target:** `decisions/ping-exposes-loaded-mod-version.md` (`default` / `factogent`).  
**Seed:** [`plans/266-mod-version-drift.md`](plans/266-mod-version-drift.md) / [#266](https://github.com/s1rlon/factogent/issues/266) / signoff [#280](https://github.com/s1rlon/factogent/issues/280).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

---

# Ping exposes loaded mod version

**Decision:** The loaded `factogent-api` mod version is exposed only via the **`ping` tool result** (`mod_version` from `script.active_mods`), alongside existing `mcp_version`. QA Start compares both to checkout pins. Missing remotes map to `loaded mod too old — missing <fn>`. Ping does not hard-fail on mismatch.

**Why:** Factorio does not hot-reload mods; MCP-process identity (#224) cannot detect a stale game process. Opaque `action reply was not JSON` turned environment staleness into false product findings (research/craft) on a cheatless QA run.

**Consequences:** Implementors bump `info.json` when mod remotes/behavior change and bump `SERVER_INFO` when MCP ping/decode changes; operators restart Factorio after mod updates; `qa` treats mod/MCP pin mismatch (or missing `mod_version`) as blocking before trusting other tools. Auto-reload and `get_state` version fields stay future/out of scope.
