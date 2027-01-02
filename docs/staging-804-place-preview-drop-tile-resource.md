# Staging: `place_preview` mining-drill `drop_tile_resource` (#804)

> **PM backport note:** backport into `default` / `factogent` `decisions/` (suggest `decisions/place-preview-drop-tile-resource.md`) on the next local PM session. Cloud delivery agents stay git-only.

**Intended ai-memory path:** `decisions/place-preview-drop-tile-resource.md`
**Origin:** plan [`plans/804-place-preview-drop-tile-resource.md`](plans/804-place-preview-drop-tile-resource.md) (plan PR [#1037](https://github.com/s1rlon/factogent/pull/1037), auditor **Plan signoff: SIGNOFF**). Staged by the implementor session (git-only) for PM backport.

## Decision

Keep `would_drop_on` as catchable-receiver (`"ground"` or entity ref). Add sparse mining-drill `drop_tile_resource: {name, amount}` when the charted projected drop tile holds a resource.

## Why

`#733` skips `resource` in port lookup, so `"ground"` hid ore on the chute. Agents could not see that from preview. Live Factorio 2.1.28 still drops one item onto that ore tile and then stalls, same as clean ground; folding `"resource-blocked"` into `would_drop_on` would mis-state both inserters and the first drop.

## Consequences

Preview stays read-only; `place` still succeeds; pile / ghost / stall-reason work stays later; skills read the new field and keep `"ground"` honesty. Pins: mod **0.3.118 → 0.3.119**, MCP **0.3.128 → 0.3.129**. `LIVE_TEST_COUNT` stays **91**. Restart Factorio (mods do not hot-reload) and start a fresh MCP process.
