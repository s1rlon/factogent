# Plan: Join-and-watch demo gates (pattern + move/mine first)

**GitHub issue:** [#93](https://github.com/s1rlon/factogent/issues/93)
**After merge:** [#92](https://github.com/s1rlon/factogent/pull/92) @ `7d6cbab` (standalone MCP `move` on `main`). Prerequisites: visible agent character [#76](https://github.com/s1rlon/factogent/pull/76); mine/move smokes on tree (#8 / #89 paths).

## Goal

Establish **join-and-watch demos** as the standing **milestone verification gate**: when a capability lands, a demo proves it in a world the consultant can **join and observe**. This Issue bootstraps that **open-ended pattern** and ships the **first concrete gates** for capabilities already on `main` — **`move`** and **`mine`** — with RCON kept private.

Done means: docs describe the repeatable pattern (examples + room for more); a join recipe exists; no-LLM MCP demo(s) exercise **both** `move` and `mine` while a human can see the AI character (barren-map exception below); later gates (build, shoot, ship, planet, …) are named as examples only and deferred to future Issues.

## Standing pattern (product rule)

Not a one-off. For each **capability milestone** (open-ended list — we do not have every milestone yet):

1. Capability ships (MCP/mod as needed).
2. A **join-and-watch demo** slice verifies it with a human observer.
3. Reuse the shared **join recipe** (local/LAN; **RCON private**).
4. Demo script drives the **mod-managed AI character**; human joins on their own character and **watches**.

**Example gates (non-exhaustive):** move · mine · build/place · shoot/combat · go on a ship · move to a different planet · *(add more as milestones appear)*. Early through late-game — same pattern.

**This slice’s feature PR (after SIGNOFF) implements only:** pattern docs + join recipe + **move/mine** first demo(s). (This plan PR is docs-only.)

## In scope

- **Docs — standing pattern:**
  - Short section (prefer `docs/operations.md` and a pointer from `docs/architecture.md` / `factorio-mcp/README.md`) that states: join-and-watch = consultant verification gate per capability; list is open-ended; examples include move, mine, build, shoot, ship, planet; new gates get their own Issues when capabilities land.
  - Explicit **distinct from** Cloud headless e2e ([`docs/cursor-cloud.md`](../cursor-cloud.md#live-mcp-tests-e2e)) and from `player/`/OpenCode (#50).
- **Join recipe + minimal safe ops knobs:**
  - Default `start-server.sh` today: `--bind 127.0.0.1`, RCON localhost, template `max_players: 0`, no LAN/public visibility.
  - Smallest knobs so a human can join: e.g. `max_players` ≥ 2; optional game bind / LAN for remote client; **prefer same-machine `127.0.0.1` join first**.
  - **RCON stays localhost/private** — never public; never Cloud-exposed; password never in demo output/docs examples.
  - Do not silently overwrite existing gitignored `.cache/server-settings.json` (keep “edit or delete to refresh”).
  - Coexistence: tools always target the mod-managed agent character; never the human’s character (shipped — document for the demo path).
- **First demo script loop(s)** under `factorio-mcp/` (new small module — do not grow `server.py`):
  - No-LLM; MCP stdio `McpSession` / `tools/call` (same pattern as `smoke_mine_iron.py` / `smoke_move.py`).
  - Cover **both** **move** and **mine** (one combined loop or two entrypoints/flags is fine): e.g. explore waypoints + iron/coal mine cycle; reuse smoke helpers where practical. On a barren map with no nearby ore, a clear non-zero mine failure **plus** a successful watchable `move` explore still satisfies Done when (document that fallback).
  - Human-facing entrypoint (documented command); do not redefine Cloud `FACTOGENT_LIVE` unittest recipe as the observer story.
  - Redacted stdout (tick, position, inventory snippet, loop count) — never password or absolute host paths.
  - Thin offline test for loop/MCP call sequence.
- **Why one reviewable PR:** pattern docs + join knobs + one move/mine demo module + thin tests. Expected **≪ 350 lines net**. No new MCP tools; no mod binding changes unless a tiny coexistence bug blocks visibility (fix narrowly or follow-up Issue).

## Out of scope

- Demo implementations for **build**, **shoot**, **ship**, **planet**, or any other future capability — **file new Issues** when those milestones land (pattern docs may only list them as examples).
- Cloud join sessions / Factorio MCP as a Cloud agent tool; expanding Cloud e2e narrative.
- `player/` OpenCode / local-model play turns — [#50](https://github.com/s1rlon/factogent/issues/50).
- New MCP tools or reopening mine/move/craft bindings ([#62](https://github.com/s1rlon/factogent/issues/62), [#77](https://github.com/s1rlon/factogent/issues/77), [#89](https://github.com/s1rlon/factogent/issues/89)).
- Fog/chart [#66](https://github.com/s1rlon/factogent/issues/66); burner [#10](https://github.com/s1rlon/factogent/issues/10); goal-stack/critic [#12](https://github.com/s1rlon/factogent/issues/12); red science [#13](https://github.com/s1rlon/factogent/issues/13) as demo subjects.
- Public Factorio listing / public RCON.
- Replacing [#8](https://github.com/s1rlon/factogent/issues/8) mine-iron vertical proof — keep that path; this Issue adds **observer verification** packaging for move/mine.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan.
2. Write standing-pattern + join recipe docs; add minimal join knobs to start-server/settings template (or documented env profile) without public RCON.
3. Add `factorio-mcp/demo_*.py` (or equivalent) for **move + mine** loops; offline sequence test; document consultant-facing run command.
4. Cross-link architecture / MCP / player README; keep Cloud e2e and OpenCode clearly separate.
5. Open a small `feat:` / `docs:` PR referencing #93. Different-agent review; consultant merges. Do not implement in the planning session. Do not merge.

## Done when

- [ ] Docs describe the **standing join-and-watch gate pattern** (open-ended; examples include move/mine/build/shoot/ship/planet; room for more).
- [ ] Documented **join recipe** lets the consultant join local/LAN Factorio and observe; **RCON remains private**.
- [ ] Demo script(s) exercise **both** current **move** and **mine** via Factorio MCP stdio (no-LLM) — combined loop or two entrypoints; barren-map fallback: watchable `move` + explicit mine failure message still counts.
- [ ] AI character is **visible** to the joined human; tools do not drive the human’s character.
- [ ] Docs distinguish this path from **Cloud headless e2e** and from **`player/`/OpenCode**.
- [ ] Later gates explicitly deferred (not implemented in the feature PR).
- [ ] No new MCP tool required; `server.py` stays thin; feature PR ≪ 500 lines net (target ≪ 350); conventional commits; auditor **`SIGNOFF`** consumed before coding.

## Follow-ups

- New Issues per future capability demo gate (build, shoot, ship, planet, …) when those milestones exist — do not pre-file a closed list unless PM wants placeholders.
- [#50](https://github.com/s1rlon/factogent/issues/50) — LLM play while a human watches (same join recipe).
- [#8](https://github.com/s1rlon/factogent/issues/8) — iron vertical proof remains; cross-link from demo docs if useful.

## Durable why (staged for PM backport)

- **Decision:** Consultant verification of capabilities uses a **standing join-and-watch demo gate** (local/LAN observe + MCP scripted demos). The capability set is **open-ended**; each new milestone gets its own demo slice. First bootstrap is **move + mine**. RCON stays private even when the game port is joinable. This path is separate from Cloud in-VM e2e and from the OpenCode player harness.
- **Why:** Human observation of the visible AI character is how the consultant signs off that a capability “works in the world,” from early actions through late-game (ship/planet and whatever follows). Cloud VMs cannot host private LAN join sessions; the LLM player is a different harness.
- **Consequences:** Ops/docs own the shared join recipe; each capability Issue (or a linked demo Issue) must include a join-and-watch done-when when the PM schedules that gate; Cloud docs stay e2e-only for live tests.

## Risks / open questions

- **Existing `.cache/server-settings.json`:** operators may have `max_players: 0` — docs + non-clobbering refresh behavior.
- **LAN bind security:** keep `visibility.public: false`; document trust boundary; never bind RCON publicly for demos.
- **Map/resources:** mine loops may fail on barren maps — clear non-zero failure message; successful `move` explore remains a watchable fallback that still meets Done when with that explicit mine failure.
- **Open-ended list vs roadmap:** do not turn the example table into a fake milestone schedule in `docs/roadmap.md`; keep live sequencing on GitHub Issues.
- **Issue Status `Todo`:** label `active-plan` on #93. Cloud tokens often lack project Status write — **PM/consultant** set Status if needed.
- **Parallel to #8:** #93 is `parallel`; consultant may prioritize this gate ahead of other play-loop work — PM sequences; do not silently block #8 unless instructed.
