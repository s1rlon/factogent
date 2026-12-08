# Roadmap

Delivery slices as PRs toward the north star. **Writer ≠ reviewer; consultant merges.**

## Done

| PR | Slice |
|---|---|
| #1 | `docs/` + `factorio-api` RCON smoke (`ping` / `get_state`) |

## Near term (dev in this container)

Local Factorio under `.cache/`, `auto_pause: false`. Iterate here before the Windows validation host.

| Next | Slice | Done when |
|---|---|---|
| #2 | Housekeeping | ISSUES synced; roadmap present; `mod-list.json` normalized |
| #3 | `factorio-api` action surface | observe / mine / place / craft; multi-packet RCON; tests or smoke script |
| #4 | `world-state/` v0 | typed observations over the bridge |
| #5 | No-LLM vertical slice | connect → observe → mine one iron ore |
| #6 | Burner path skills | burner drill / furnace / fuel / plate loop |
| #7 | `repl/` + `agent/` skeleton | code-exec loop calling the API |
| #8 | `goal-stack/` + `critic/` v0 | red-science milestone; critic from live state |
| #9 | Phase-0 gate | automate red science on the agent save (local) |

## Later — final validation host

**Windows laptop** (Steam + Factorio + Space Age already installed), same LAN as the NAT’d agent box:

- Game + RCON bound on a LAN-reachable address (not loopback)
- `auto_pause: true` (sim runs while a human Steam client is connected)
- Consultant joins from Steam to watch progress
- Agent drives the server over RCON (`FACTOGENT_RCON_HOST`)

Not the next engineering slice; wire after the local red-science path is real.

## Standing / consultant-gated

- PII in git history (ISSUES #2): rewrite vs accept with rationale
- Optional second GitHub identity for formal APPROVE/REQUEST_CHANGES
