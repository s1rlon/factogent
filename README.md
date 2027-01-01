# factogent

An AI that plays Factorio. A human starts the **player harness** ([`player/`](player/)) and tells the AI to finish the game, and it does: mining, research, building, logistics, and defense, end to end, without hand-holding. Everything in this repo exists to move toward that.

The AI acts through a local **Factorio MCP server** ([`factorio-mcp/`](factorio-mcp/)) backed by the **`factogent-api`** RCON bridge mod ([`factorio-api/`](factorio-api/)), on the visible mod-managed agent character. Delivery agents build and verify the tooling; a coordinator-dispatched **QA** agent playtests it; a human **consultant** merges.

Start with [`AGENTS.md`](AGENTS.md) (rules) and [`docs/overview.md`](docs/overview.md) (system overview).

## How it fits together

| Piece | What it is |
|---|---|
| [`player/`](player/) | Human-launched primary completion-play harness **and** LAN-host-only coordinator-dispatched `victory-run` subagent (`instructions.md` + OpenCode config; never Cloud). No code. Local private RCON only. |
| [`factorio-mcp/`](factorio-mcp/) | The MCP server: read (ping/state/observe/observe_map/find_nearest/place_preview/get_item/get_research/get_production_stats…) and write (place/move/mine/craft/insert/take/rotate/flip/set_recipe…) tools over RCON. |
| [`factorio-api/`](factorio-api/) | The `factogent-api` mod (game-side bridge), minimal RCON client, server scripts, and LAN Docker Compose stack. |
| [`qa/`](qa/) | Coordinator-dispatched Factorio playtest workspace: `per-feature` verify-and-break (local or Cloud), or LAN-only coordinator-led `milestone-run` (one available milestone per fresh QA dispatch via `get_milestones`). |
| [`run-monitor/`](run-monitor/) | Human dashboard: world state, timings, and live MCP-call feed for watching a run. |
| [`world-state/`](world-state/) | Typed models + parsers for MCP read payloads. |
| [`factorio-mcp/mcp_milestones.py`](factorio-mcp/mcp_milestones.py) | The square-1 quest DAG (`spawn`→`victory`) behind SI ("what's next" / "did that work"), verified via the read-only `get_milestones` MCP tool (#813/#814 — the old `goal-stack/` + `critic/` dirs are retired). |
| [`skill-library/`](skill-library/) | OpenCode how-skills (mechanics only — never goals or strategy). |
| [`pm/`](pm/) [`plan/`](plan/) [`implement/`](implement/) [`review/`](review/) [`audit/`](audit/) | Role contracts for the agent delivery workflow. |
| [`scripts/`](scripts/) | Delivery-loop helpers (e.g. the `donotmakemistake` GitHub App token helper). |
| [`docs/`](docs/) | How the system works now: overview, architecture, operations, workflow, roles, memory, milestones, plans. |

## Delivery loop

GitHub Issues are the board. A slice goes: **Issue → plan** (`docs/plans/<n>-<slug>.md`, planner) **→ auditor signoff** on the plan PR **→ implementor** (after SIGNOFF) **→ different-agent review** → **consultant merges**. Agents never merge. Docs/process PRs skip the Issue gate but still need review.

Long-term memory across sessions and harnesses is [ai-memory](https://github.com/akitaonrails/ai-memory) (delivery scope `default`/`factogent`; `player` and `qa` have their own scopes). See [`docs/memory.md`](docs/memory.md) and [`docs/ai-memory-boolean-args.md`](docs/ai-memory-boolean-args.md).

## Install `factogent-api` (desktop)

The RCON bridge mod is **not** on the Factorio mod portal — “sync mods with server” cannot fetch it.

1. Download the latest `factogent-api_*.zip` from [Releases](https://github.com/s1rlon/factogent/releases).
2. Unzip / drop the `factogent-api_<version>/` folder into your desktop Factorio `mods/` directory and enable the mod.
3. Desktop Factorio must match the demo host `FACTORIO_VERSION` (default **2.1.28**) and Space Age expansion mods (`elevated-rails`, `quality`, `recycler`, `space-age`).

**Windows one-shot for steps 1–2:** [`factorio-api/scripts/install-factogent-api-mod.cmd`](factorio-api/scripts/install-factogent-api-mod.cmd) — double-click it or run it from cmd; it wraps [`install-factogent-api-mod.ps1`](factorio-api/scripts/install-factogent-api-mod.ps1) and handles the execution-policy flag for you. It resolves the latest release (highest version, sha256-verified) and installs it into `%APPDATA%\Factorio\mods`; pass `-Version` to pin, `-Force` to reinstall, `-ModsDir` to override the target:

```
install-factogent-api-mod.cmd
```

Direct PowerShell equivalent (the `-ExecutionPolicy Bypass` is required unless your machine's policy allows scripts):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\factorio-api\scripts\install-factogent-api-mod.ps1
```

Join-and-watch client prep and LAN Compose: [`docs/operations.md`](docs/operations.md#join-and-watch-demos-capability-gates). Automated Releases: push to `main` that touches the mod tree or `.github/workflows/release-factogent-api.yml` (version bump, or unchanged version with missing tag); optional Actions **workflow_dispatch** for the same recovery path.