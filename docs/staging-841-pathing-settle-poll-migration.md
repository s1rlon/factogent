# Staging: live-test settle polls gate on `not agent.get("moving")`, never `moving.pathing` (#841)

Intended ai-memory path: `decisions/live-tests-settle-poll-moving-gate.md` (PM backport).

## Decision

Every settle loop in `factorio-mcp/live_tests/` gates on
`if not agent.get("moving"):` — never on `moving.pathing`. #838 fixed the one
site with a live symptom; #841 migrated the last 10 `.get("pathing")` sites
(test_live_vision ×2, test_live_building ×2, test_live_production ×6) to the
consultant-endorsed shape already used by the belt tests,
`test_live_port_targets_and_place_metadata`, and `LiveTestCase.tearDown`.

## Why

`agent.moving_snippet()` (`factorio-api/mod/factogent-api/agent.lua`) sets
`pathing = true` **only** during async pathfinding (`storage.agent_pending_move`);
once the walk starts (`storage.agent_walk`) the `moving` snippet carries no
`pathing` key — so `.get("pathing")` polls exit on the first iteration while
the agent is still walking, and any position-dependent follow-up becomes
order/timing-dependent. #831's 12× speed made the latent exits visible.
Test-only change: no mod/MCP runtime, no pin bump (rule 9; #838 precedent).

## Consequences

- New live tests use the `not agent.get("moving")` settle shape (templates:
  belt tests, tearDown, #838's spill settle).
- Separate pre-existing flake found while gating (NOT #841 scope, files its
  own Issue): `test_craft_lab_credits_stats_and_unlocks_pack` asserts the #235
  craft-item unlock after a `_poll(0.5)` window (= 0.02 s real at 12× game
  speed); the unlock lands a few ticks later. Post-fail probe showed the
  recipe `enabled` + tech `researched`, and the failure reproduces identically
  on clean `origin/main` — intermittent on fresh worlds, unrelated to settle
  polls. Fix belongs to the #235 test's wait window, not here.