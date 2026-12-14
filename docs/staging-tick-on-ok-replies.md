# Staging: game `tick` on every ok MCP tool reply — #800 decision

**Intended ai-memory path:** `decisions/tick-on-ok-replies.md` (new page;
complements `decisions/ping-exposes-loaded-mod-version.md` and
`decisions/observe-counts-and-pages.md` envelope notes).
**Origin:** plan [#800](https://github.com/s1rlon/factogent/issues/800) — plan PR
[#801](https://github.com/s1rlon/factogent/pull/801) (signoff: Tree PASS /
`Plan signoff: SIGNOFF` at `88d1693`). Staged by the implementor session for PM
backport.

## Decision

Every `ok` MCP tool reply carries a top-level integer `tick` (the game tick,
60 ticks = 1s):

- **Mod:** `util.ok_result(extra)` stamps `extra.tick = game.tick` unless the
  caller already set one — the single source of truth for all ~25 endpoints
  routed through it. Redundant per-endpoint `tick = game.tick` removed from
  `inventory.lua` / `entity_inventory.lua` (wire format unchanged). `ping`
  carries an explicit `tick = game.tick`; `get_state` keeps its explicit read.
- **MCP:** `decode_ping_result` forwards the mod `tick` when it is an int;
  `ping_success_payload` includes `"tick"` only when not `None` — so the
  plain-`pong` and RCON-down paths (and every existing full-dict ping assert)
  stay byte-identical. `util.err_result` error replies stay plain and tick-free.
- Pins bumped sequentially per repo convention: mod **0.3.80 → 0.3.81**, then
  MCP `SERVER_INFO` **0.3.79 → 0.3.80**.

## Why

- Agents need continuous elapsed-in-game-time awareness across every tool
  call — especially after context compaction, during async `move`/`mine`/
  `craft`/research polling, and for stall detection between consecutive
  `observe` calls — at ~4 tokens per reply.
- Injecting in `util.ok_result` (not per-endpoint) keeps one stamping site and
  removes the existing redundant duplicates; the omit-when-`None` ping design
  keeps the full-dict `assertEqual` ping tests (RCON-down #335, plain-pong
  #266) green untouched.
- Additive top-level field: envelope consumers (world-state `parse.py`,
  run-monitor collector, trace log/tail, critic predicates, smokes) were
  verified tolerant of unknown keys — no consumer changes needed.

## Consequences

- Consumers may rely on `tick` being present on every `ok` reply and on
  error replies / RCON-down ping **not** carrying it (never invented).
- `tick` is map-wide game time (`LuaGameScript.tick`, uint32, 60 ticks/s at
  speed 1.0); it is not per-entity or per-surface time.
- Future ok-envelope fields should follow the same additive, consumer-tolerant
  pattern; breaking envelope changes remain a plan-level decision (see
  `decisions/observe-counts-and-pages.md`).