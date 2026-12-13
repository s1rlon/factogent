# ai-memory boolean tool arguments — harness gotcha (#688)

**Applies to every agent** (player, qa, coordinator) calling any `ai-memory_*` MCP tool under OpenCode.

## The gotcha

OpenCode's tool-argument pipeline mangles JSON booleans on the way to MCP servers: emitting `"create_only": true` arrives server-side as the Python-style string `"True"`, and strict schemas reject the call (`Expected boolean`). Reproduced on OpenCode v2.5.1 with `memory_write_page.create_only` ([#688](https://github.com/s1rlon/factogent/issues/688)); filed upstream as [anomalyco/opencode#70561](https://github.com/anomalyco/opencode/issues/70561). The ai-memory server and `factorio-mcp` are not at fault.

Other boolean parameters (`pinned`, `include_expired`, `dry_run`, …) may hit the same path — treat **all** MCP boolean arguments as unreliable until upstream fixes it.

## Sanctioned workaround

**Do not pass boolean arguments.** Reproduce the guarantee in two steps instead:

1. **Confirm the precondition** — e.g. for `create_only`, check the path is fresh with `memory_read_page` (expect *not found*) or `memory_recent` / `memory_query`.
2. **Plain write** — call `memory_write_page` with no boolean flags. If the precondition check and the write race with another writer, the plain write supersedes — acceptable for QA friction/run pages (paths are timestamped/issue-scoped); for pinned pages, verify salience afterward with `memory_read_page`.

If a tool call is rejected with `Expected boolean`, **do not retry with a quoted string** (`"true"`) — the schema wants a real boolean and the harness is what corrupts it; drop the argument and follow the two-step pattern.

## Scope notes

- Root `AGENTS.md` carries a one-line pointer to this page under Ground rules.
- `qa/instructions.md` friction/run-page tables use the two-step pattern (no `create_only`).
- When upstream lands the fix, re-test one boolean call and retire this page.
