# Plan: AI actor is connected player Clanker (map like a human)

**GitHub issue:** [#133](https://github.com/s1rlon/factogent/issues/133)
**After merge:** [#288](https://github.com/s1rlon/factogent/pull/288) @ `2e49ca1` (QA fresh world / #284). Tip of `main` at plan authoring.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Do not steal sole `active-plan` from [#290](https://github.com/s1rlon/factogent/issues/290)** (P1 curriculum craft+place assembling-machine-1). This Issue stays **`parallel` / P3** until the PM promotes it.

| Queue | Why separate |
|---|---|
| **#290 (current sole `active-plan`)** | P1 play-loop skill before `set_recipe` |
| **#133 (this plan)** | Consultant-gated map visibility → **connected player Clanker**; architecture reopen |
| #198 remainder | Tick stuck-walk / stale mine / place reach — orthogonal; still assumes *some* agent character |

When PM sequences this slice: make **#133** the sole `active-plan`, Status `Todo`, keep **`parallel`** only if still concurrent with unrelated work.

## Goal

Make the AI’s body a **real connected multiplayer `LuaPlayer` named exactly `Clanker`**, so join-and-watch humans see **Clanker** on the map/minimap with the **vanilla player name + circle** (`show_on_map`) — same as any other player. Done means: ops can keep Clanker joined beside a human observer; the mod drives **only** Clanker’s character; missing Clanker yields a clear error; docs/architecture/staging reflect the decision; chart tags / rendering fakes are **not** the product path. **Agents do not merge.**

## Consultant binding (locked)

- **Same as a human** — real connected player **`Clanker`**.
- **Reject** primary solutions based on `add_chart_tag` or `rendering` chart text/sprites.
- This **reopens** the #62 note that a dedicated agent `LuaPlayer` was deferred while orphan `character` + `LuaControl` worked headless.

## Today on `main` (`2e49ca1`)

| Piece | Behavior |
|---|---|
| Mod ([`info.json`](../../factorio-api/mod/factogent-api/info.json)) | **0.3.19** (confirm tip at implement time) |
| Actor | Orphan `surface.create_entity{name="character"}` in [`agent.lua`](../../factorio-api/mod/factogent-api/agent.lua); storage `agent_character_unit_number` |
| Bootstrap (#225) | `on_init` / first tick `bootstrap_if_needed` **spawns** orphan character without any `LuaPlayer` |
| Map | Orphan character has **no** `LuaPlayer.name` / `show_on_map` → no vanilla map blip |
| Compose | Headless **server only** ([`factorio-api/compose/`](../../factorio-api/compose/)); no Clanker client service |
| Staging | [`staging-headless-character-actor.md`](../staging-headless-character-actor.md) still says connected agent `LuaPlayer` is **not** required |

### Root cause (binding)

Vanilla map name/circle require a **`LuaPlayer`**. Factorio 2.1 cannot create or rename players from Lua (`name` read-only; no `game.create_player`). A script-spawned character therefore cannot appear as a named player on the map. The product fix is an **always-joined client** whose username is **`Clanker`**, with the mod binding to that player.

## Contract (binding for implementor)

### 1. Identity

- Constant player name **`Clanker`** (exact string; document in mod + ops).
- Prefer `game.get_player("Clanker")` (or equivalent Factorio 2.1 lookup).
- Require `player.connected` and a valid `player.character` for write tools / agent SoT.
- On Clanker connect (or first ensure while connected): set **`player.show_on_map = true`** (and optionally a distinct `player.color` — nice-to-have, not required for Done when).

### 2. Mod actor SoT — Clanker’s character

Rewrite [`agent.find_agent_character`](../../factorio-api/mod/factogent-api/agent.lua) / [`ensure_agent_character`](../../factorio-api/mod/factogent-api/agent.lua) (and bootstrap) so:

| Path | Behavior |
|---|---|
| **Find** | Resolve Clanker → return `character` if connected+valid; else `nil`. May still cache `unit_number`/position for snippets, but **lookup SoT is the named player**, not “any character with stored unit”. |
| **Ensure** | If Clanker connected and has no character → `player.create_character()` (or Factorio 2.1 equivalent that attaches a character while online). If Clanker **not** connected → **do not** `create_entity` orphan; return error e.g. **`Clanker not connected`** (exact string documented; MCP surfaces it). |
| **Bootstrap** | **Stop** world-ready orphan spawn. Bootstrap may only `show_on_map` / sync storage when Clanker is already present; otherwise wait (no silent orphan). |
| **Starters (#102)** | Keep create-only freeplay grant on **first** character create for Clanker (not on every reconnect if inventory already exists — preserve “no re-grant on healthy load” spirit via existing `agent_starters_granted` or player-index-aware flag). |
| **Observer safety** | Never assign tools to any other connected player’s character. |
| **Legacy orphan** | On Clanker connect, if an old mod-owned orphan character still exists, **destroy it** (or leave it inert and stop targeting it) so humans are not confused by two bodies. Prefer destroy once + log. |

Bump mod patch version one step past tip of `main` at implement time; MCP version only if decoder/error strings require it (prefer mod-only if MCP just passes through error text).

### 3. Ops — how Clanker joins

Factorio **headless server binary cannot** be the Clanker client. Need a **full/standalone Factorio client** with isolated write-data:

1. `player-data.json` containing `"service-username": "Clanker"` (standalone/non-Steam so the name sticks; Steam account name must not override — document).
2. Same `factogent-api` mod version as the server enabled in that client’s mod dir.
3. Launch: `factorio --config … --mod-directory … --mp-connect <server-host>:34197` (password if configured).

**In this slice (minimum):**

- Document the recipe in [`docs/operations.md`](../operations.md) join-and-watch + [`factorio-api/compose/README.md`](../../factorio-api/compose/README.md) (placeholders only; no hostname/PII).
- Add a small helper script under `factorio-api/scripts/` (e.g. `start-clanker-client.sh`) that prepares isolated config/player-data and prints the launch command / runs it when `FACTORIO_CLIENT_BIN` (full client) is set — **does not** require installing Factorio on the Compose host OS if the operator runs the client from another LAN machine or a documented volume.
- Server settings already allow `max_players` ≥ 2; ensure templates stay ≥ **3** if needed (Clanker + observer + spare) — bump template only if current floor is too low; do not clobber existing `.cache` files.

**Compose auto-service for Clanker (full client + Xvfb inside Docker):** optional if it stays ≪ reviewable; otherwise **file a follow-up Issue** from the feature PR and keep manual/scripted client as Done when for #133. Do **not** block SIGNOFF on a giant client image if the documented join path works on the LAN demo host.

### 4. Docs + durable why

- Amend [`docs/architecture.md`](../architecture.md) **Headless actor** section: actor is connected **`Clanker`**, not orphan create-if-missing; human observer still separate.
- Replace/amend [`docs/staging-headless-character-actor.md`](../staging-headless-character-actor.md) (or add `docs/staging-clanker-connected-player.md`) with Decision/Why/Consequences for PM ai-memory backport — **connected Clanker supersedes “LuaPlayer not required”**.
- Update [`docs/factorio-api.md`](../factorio-api.md) Agent character paragraph: errors, bootstrap change, map visibility via player.
- Touch player/qa instructions only if they claim orphan auto-spawn without Clanker.

### 5. Tests

- **Offline:** Lua source guards — `ensure` / find reference Clanker / `show_on_map`; bootstrap no longer unconditional `create_entity` orphan; error string present; offline discovers stay green (Offline CI).
- **Live / join-and-watch (LAN):** with Clanker client connected + human observer, map shows **Clanker**; `move`/`get_state` target that body; second player is not driven. Without Clanker, write tool → `Clanker not connected` (or documented string).
- **Cloud `FACTOGENT_LIVE` / in-VM QA:** today headless-only — either (a) document **broken/skipped** until a Clanker client exists in that environment and open a **follow-up Issue**, or (b) if a minimal Xvfb client is already feasible in-slice without ballooning the PR, include it. **Do not** reintroduce orphan fallback as the silent product path.

## In scope

- Mod bind to connected **Clanker** + `show_on_map`; remove orphan actor SoT; legacy orphan cleanup; starters/bootstrap adjust; clear error.
- Ops docs + small Clanker client launch helper; server `max_players` floor if needed.
- Architecture / factorio-api / staging decision amend.
- Offline guards + LAN verification notes.
- One reviewable feature PR after auditor `SIGNOFF` (target ≪ 500 lines net; split Compose-in-Docker Clanker image to a follow-up if it threatens that).

## Out of scope

- Chart tag / rendering map fakes as primary UX.
- Hijacking the human observer.
- Fog/chart filter (#66); combat (#97); #198 tick reliability remainder; #290 curriculum skill.
- Vendoring factorio-codex or other third-party bots.
- Public Factorio listing / public RCON.
- Requiring Steam auth for Clanker (prefer standalone username).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** and PM has made #133 `active-plan` (or explicitly parallelized).
2. Implement agent lookup/ensure/bootstrap against Clanker; `show_on_map`; destroy legacy orphan; starters; mod version bump; offline Lua guards.
3. Add ops recipe + `start-clanker-client.sh` (or equivalent); adjust compose/server docs; architecture + staging + factorio-api docs.
4. Live/LAN note or smoke: Clanker on map; missing Clanker error. File Cloud Clanker follow-up Issue if in-VM client not in this PR.
5. Open feature PR referencing #133 + this plan/signoff; different-agent review; **consultant merges**. Do not implement in the planning session. Do not merge.

## Done when

- [ ] Auditor `Plan signoff: SIGNOFF` on this plan (implementor waits).
- [ ] With Clanker connected, join-and-watch observer sees **Clanker** on map/minimap like a normal player (`show_on_map`).
- [ ] MCP/mod tools drive **only** Clanker’s character; never the observer.
- [ ] Clanker absent → documented hard error; **no** product-path orphan `create_entity` actor.
- [ ] Ops docs (+ helper script) explain how to join/keep Clanker connected beside an observer.
- [ ] Architecture + staging decision amended (connected Clanker supersedes orphan-only headless actor claim).
- [ ] Offline CI green for touched unittest discovers; conventional commits; feature PR reviewable; **agents do not merge**.

## Durable why (staged for PM backport)

- **Decision:** The AI actor is a **connected multiplayer player named `Clanker`**. Map/minimap visibility uses vanilla `LuaPlayer.show_on_map` / player name. Orphan script characters and chart-tag/rendering fakes are rejected for this product requirement.
- **Why:** Consultants need the same map affordances as watching another human. Factorio does not allow creating or renaming `LuaPlayer` from mods; only a real join provides the name **Clanker**.
- **Consequences:** Play and join-and-watch require a Clanker client process (full Factorio client, not headless-only). Headless Cloud/QA must grow a Clanker join path or stay explicitly unsupported until a follow-up. Bootstrap must not spawn a second orphan body. Observer coexistence remains: tools never hijack non-Clanker players.

## Risks / open questions

- **Full client on Compose host:** “Docker Compose only / no host OS Factorio” vs needing a GUI client — prefer client on another LAN box or a follow-up Compose+Xvfb service; do not install Steam on the demo host as the default.
- **Steam vs standalone username:** Steam may force account name — document standalone / `service-username` requirement.
- **Cloud/QA breakage:** live tests that assumed orphan auto-spawn will fail until Clanker joins — call out in PR; follow-up Issue if not fixed here.
- **#225 bootstrap semantics:** reads-before-writes honesty now means “Clanker must be connected,” not “orphan exists after tick 1” — update those docs/tests carefully.
- **Two `active-plan` labels:** keep #290 sole until PM retargets; this plan is audit-ready without blocking P1.
- **Issue Status `Todo`:** Cloud tokens often lack Projects Status write — **PM/consultant** set Status when promoting #133.
