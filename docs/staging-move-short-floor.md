# Staging: move 1-tile floor + stop-distance (#508 / #633)

**Ingest as:** `decisions/move-short-floor.md` (PM backport when ai-memory reachable).

**Decision:** `move` enforces a **1-tile floor**: goals with Euclidean distance **`< 1`** may sync short-circuit as `status=arrived` with fixed `reason=already_there` (optional `distance`); goals **`≥ 1`** (including exactly 1.0) must path and settle within a stop / `request_path` radius **strictly `< 1`** (binding default **`PATH_GOAL_RADIUS = 0.5`**). No travel teleport; under-1 micro-walks are not required.

**Why:** Consultant binding 2026-12-11 + QA on seed 284042001 (#508 short-goal thrash; #633 walks stop ~1–2 short / sub-2-tile vanish). Prior `#387` kept path arrival at 1.5 while already-there used `≤ 1.0`, so 1-tile aims short-circuited or were swallowed by path slack, and longer walks undershot.

**Consequences:** Player/QA/`coordinates-and-terrain` document the floor (how-only). #633 closes with the same feature PR when live gates pass. Broader anti-micro skill rewrite stays #484. Cliff visibility (#630) and fog-gap (#627) stay separate.
