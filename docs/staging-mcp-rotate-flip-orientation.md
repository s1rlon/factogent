# Staging: MCP rotate + flip orientation (#501)

**Target ai-memory page:** `decisions/mcp-rotate-flip-orientation.md`  
**Issue:** [#501](https://github.com/s1rlon/factogent/issues/501)  
**Folds:** [#254](https://github.com/s1rlon/factogent/issues/254) (rotate-only remainder)

## Decision

Ship MCP/mod **`rotate`** and **`flip`** for reachable player-force entities (absolute direction/mirroring **or** relative engine rotate/flip). Deliver under **#501**; **fold/close #254** (rotate-only leftover) rather than a second plan.

## Why

`place.direction` is create-time only; steam/fluid QA and mid-build recovery need post-place orientation without mine+replace. Observe already exposes `direction`/`mirroring` (#363) and is growing fluidbox detail (#491/#500) — write path must catch up. #501 is the player-feedback Issue that explicitly requires flip; #254’s rotate remainder is a subset.

## Consequences

- Two write tools + version bump (mod **0.3.43** / MCP **0.3.39**).
- Skills teach rotate/flip then re-observe; #254 leaves the board.
- Fluid observe Issues stay separate read work.
- Targeting is **not** inventory-gated (`find_entity_target` would skip belts / pipe-to-ground).
