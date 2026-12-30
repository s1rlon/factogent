"""Shared constants for the Factorio MCP server."""

from __future__ import annotations

from typing import Any

SUPPORTED_PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
DEFAULT_PROTOCOL_VERSION = "2025-11-25"
SERVER_INFO = {"name": "factorio-mcp", "version": "0.3.122"}

# Vanilla character prototype (orphan create_entity name="character").
# Prototype field reach_resource_distance ↔ runtime resource_reach_distance.
CHARACTER_BUILD_DISTANCE = 10
CHARACTER_REACH_DISTANCE = 10
CHARACTER_RESOURCE_REACH_DISTANCE = 2.7
# F-like ground pickup radius (character prototype item_pickup_distance).
CHARACTER_ITEM_PICKUP_DISTANCE = 1.0
# running_speed tiles/tick; at 60 UPS ≈ 9 tiles/s (positions quantize to 1/256).
CHARACTER_RUNNING_SPEED_TILES_PER_TICK = 0.15
CHARACTER_RUNNING_SPEED_TILES_PER_SECOND_60UPS = 9.0

# Factorio 2.1 defines.direction names (16-way). Numbers are rejected.
PLACE_DIRECTION_NAMES = (
    "north",
    "northnortheast",
    "northeast",
    "eastnortheast",
    "east",
    "eastsoutheast",
    "southeast",
    "southsoutheast",
    "south",
    "southsouthwest",
    "southwest",
    "westsouthwest",
    "west",
    "westnorthwest",
    "northwest",
    "northnorthwest",
)
SERVER_INSTRUCTIONS = (
    "Factorio tools over local RCON on the visible mod-managed agent "
    "character. "
    "Spatial read tools by scale: "
    "Macro (find_patches, find_nearest, ore_patch_details, "
    "get_factory_overview) -> "
    "Local 2D (observe_map: default local 2D layout + terrain + tile_counts + "
    "ore + obstacles + footprints + orientations + drill drop markers; call "
    "before building/routing/laying out belts, pipes, drills, or checking "
    "water/cliffs; prefer over deprecated inspect_terrain) -> "
    "Local structured (observe_counts for cheap tallies, observe for filtered "
    "paginated detail) -> "
    "Single entity (get_entity; get_entity_inventory deprecated) -> "
    "Pre-build (place_preview). "
    "Other reads: ping, get_state, get_inventory, get_craft_queue, "
    "get_research, get_item, get_production_stats, get_milestones, wait. "
    "Writes: place, place_line, place_tiles, insert, take, mine, "
    "pickup_items, craft, "
    "set_research, set_recipe, rotate, flip, move, map_tag, chat, "
    "place_blueprint, build_ghosts. "
    "Blueprint workflow (#96): capture_blueprint captures an explored "
    "in-world box into a native 0eNr... blueprint string + BOM summary "
    "(read-only; store captured strings in player ai-memory layouts/); "
    "place_blueprint stamps GHOSTS only (build_mode.normal — no free "
    "entities; charted-only FoW; cardinal direction; no reach/items "
    "needed, cross-surface OK); build_ghosts revives entity/tile ghosts "
    "by hand within build_distance spending character-main items "
    "(pre-bot path; construction robots build stamped ghosts once "
    "unlocked) and fulfills to_be_upgraded() entities via "
    "apply_upgrade. "
    "place fast_replace=true upgrades compatible entities in place "
    "(engine can_fast_replace; spill+vacuum returns the old item). "
    "Use place_line for axis-aligned runs of belts, pipes, walls, poles, "
    "or rows of machines/inserters within build reach (one call, max 50 "
    "sites; belt travel / rail orientation auto-inferred when direction "
    "is omitted; stops with partial progress on blockers). "
    "Use place_tiles for stone-brick/concrete run-speed walkways, "
    "landfill, and Space Age ice-platform/foundation pads within build "
    "reach (one call, max 100 tiles per rectangle; replaced minable "
    "tiles refund). "
    "Every ok tool reply includes tick (60 ticks = 1s). "
    "Use chat to post a short intentional [Clanker] line into the in-game chat console "
    "(status/answers for co-present humans; never secrets/PII/RCON). "
    "Use map_tag for persistent named map bookmarks stored in the save "
    "(action set/delete/list; set requires an engine-charted chunk — "
    "headless zero-player forces never complete the chart scan (#468), "
    "so headless set fails uncharted and needs a connected client; "
    "list/delete are save reads and work headless; the agent blip is "
    "protected from list/delete; always-create — move/rename = delete "
    "then set; not auto-announced: a chart tag is already human-visible "
    "on the map). "
    "Use move to walk/explore; mine is time-gated; "
    "optional nested mine.move still walks then mines if in range; never teleport. "
    "move, mine, and craft return at once: overlap other work (craft while "
    "walking, observe_map while mining) or call wait(until=move|mine|craft|"
    "idle) instead of polling get_state in a loop. wait(until=mine) also "
    "covers the nested mine.move walk; wait(until=seconds, seconds=N) pauses "
    "for smelting or research. wait reason=timeout: call wait again if still "
    "progressing; ticks_elapsed=0 after an actual wait suggests a paused "
    "game. agent.last_error persists until the next accepted move or mine. "
    f"Vanilla run ≈{CHARACTER_RUNNING_SPEED_TILES_PER_TICK} tiles/tick "
    f"(≈{CHARACTER_RUNNING_SPEED_TILES_PER_SECOND_60UPS:g} tiles/s @ 60 UPS); "
    "path tiles / exoskeleton modify speed — do not treat 0.15 as tiles/s. "
    "get_state.agent.inventory is a compact {slots, free_slots, distinct} "
    "slot summary (no item rows); prefer get_inventory for full character "
    "inventory contents (all five inventories). "
    "Use insert/take for hand-reach machines; get_entity is the primary "
    "single-entity inspect (layout + live runtime + inventories incl. "
    "module; 3-tier FoW: uncharted -> error, charted fog -> static row "
    "only, visible -> full payload; never spawns); get_entity_inventory "
    "(deprecated) reads live-visible "
    "machines without hand-reach (5x5 character chunk window or engine live vision, "
    "cross-surface OK when visible; uncharted -> uncharted, charted fog -> not visible; "
    "burner drill fuel only; stone furnace fuel+input+output; lab input via lab_input; "
    "chests as output). "
    "omit insert count to fill the machine to capacity from hand (remainder "
    "stays in hand); omit take count to empty that item from the inventory "
    "(capped at 1000). "
    "Configure assembling-machine recipes with set_recipe (omit/empty recipe clears); "
    "smelt furnaces with insert (auto-recipe); compose move when out of range for writes "
    f"(vanilla character: place build_distance={CHARACTER_BUILD_DISTANCE}, "
    f"interact reach={CHARACTER_REACH_DISTANCE}, resource mine "
    f"≈{CHARACTER_RESOURCE_REACH_DISTANCE}). "
    "Wrong facing after place → rotate (absolute direction or relative step) / flip "
    "(absolute mirroring or relative horizontal) then re-observe ports — do not "
    "mine+replace by default. "
    "Crafter output is take-only — insert into furnace/assembler/silo output returns "
    "cannot insert; chests still use output as their inventory key. Feed labs with "
    "insert inventory=input; browse techs with get_research (filter current/queued/"
    "locked/researched/available — each row has prerequisites + science_cost, "
    "optional research_trigger for 2.1 / Space Age unlocks, and sparse "
    "unlocks_recipes / other_effects / successors / level+max_level-infinite; "
    "path_to=<tech> plans the full prereq chain in one call; search/unlocks/"
    "available_packs filter the list); "
    "queue "
    "with set_research; poll get_state.forces[] or get_research for progress. "
    "Browse items with get_item (case-insensitive substring query, AND filters "
    "unlocked/locked/placeable/hand-craftable/fuel/mineable/module/fluid, "
    "entity_type, "
    "group, ingredient, or batch exact name); fluid prototypes are browsable "
    "too (filter/type 'fluid'; rows carry type='fluid' + sparse "
    "default_temperature/max_temperature/mining); exact name returns full rows "
    "(detail=true default), browse returns compact rows with recipe_count "
    "(detail=true for full recipes/boxes); "
    "fuels may include sparse fuel (value_j / value_mj / categories / burnt_result); "
    "machine placeables may include sparse machine_stats (crafting_speed, mining_speed, "
    "belt_items_per_sec, max_energy_usage_w / max_energy_production_w, module_slots, ...) "
    "and type=module rows sparse module {category, effects}; "
    "full detail=true rows may include collision_box/selection_box plus "
    "orientation "
    "(fluid_ports_by_direction, inserter pickup/drop, belt items_move, electric_pole "
    "supply_area_distance/maximum_wire_distance) so clearance, place.direction, and pole "
    "spacing can be chosen before stamp; tile/equipment items may include sparse "
    "move_speed (walking_speed_modifier / movement_bonus) — compose "
    "get_research for tech prereqs/science_cost (not live craftable counts). "
    "Prefer observe_map for local 2D layout, terrain, water/cliffs, and "
    "charted tile_counts (not move probes; skips fog); inspect_terrain is "
    "deprecated (still functional; cliffs are entities — flags.cliff + "
    "capped cliffs sample under FoW, not tile-name alone). "
    "Find the nearest explored entity/resource/tile with find_nearest (vision/chart "
    "explored; empty hit when none in explored area — not a god-view / observe "
    "substitute; trees: filter type=tree — there is no entity named tree; cliffs: "
    "type=cliff, not name=cliff / force=player; water tiles: water=true or tile= — "
    "not type=water; nearest water tile ≠ offshore-pump green — compose "
    "observe_map / place_preview). "
    "Macro-survey ALL charted ore patches / water bodies / player factory "
    "clusters at once with find_patches (kind=resources|water|factory; "
    "charted-only per-chunk gate, nearest-first capped scan) — compare patch "
    "size/richness/distance/bearing or locate shores/factory zones; "
    "find_nearest stays the single-hit tool. "
    "Whole-surface functional view: get_factory_overview clusters "
    "force-player buildings into zones (bbox/center/machines + sparse "
    "recipes/problems/nearby chart tags; recipe/entity/status filters; "
    "cluster_radius 8-128; never spawns) — self-knowledge scan with no "
    "FoW gating; local coarse factory clusters stay find_patches"
    "(kind=factory); get_state.surfaces lists every surface with its "
    "player-force building count. "
    "Drill into ONE charted patch with ore_patch_details(x,y) — exact patch "
    "total_amount/tile_count/bbox/centroid/richness + optional row_runs "
    "(include_coords); FoW-honest: uncharted seed → found:false charted:false, "
    "fog-bounded patches report touches_fog. "
    "Trace a connected network in one call with trace_network(x,y) "
    "(optional name/fluidbox_index/surface). Fluid/pipe seeds: segment "
    "bbox/entity_count/pipe_count + non-pipe endpoints (production_type/"
    "filter, live fluid on visible only) + open unconnected_ports. "
    "Belt-family seeds (transport-belt/underground-belt/splitter/loaders, "
    "#786): kind='belt' section — belt_count/bbox + heads/tails/open_ends "
    "(dead-ended tails) + splitters/undergrounds + tile-matched "
    "feeders/consumers + visible-only contents.total. FoW-honest "
    "(uncharted seed → error; fogged neighbours → touches_fog; charted-only "
    "→ static topology with partial_visibility, no live fluid/contents); "
    "NODE_CAP 500 / PORT_CAP 40 / ENDPOINT_CAP 60 → truncated flags. "
    "Diagnoses dry boilers, 1-tile-off pipe joins, tank levels, dead-ended "
    "belt runs, and missing feeders/consumers without paging observe. "
    "Show valid placement sites with place_preview (green-box spirit / offshore-pump "
    "multi-site scan; engine can_place_entity, explored-only; single-point may include "
    "optional reason when placeable:false; compose observe_map → "
    "place_preview → move/place — green ≠ items+reach; inserter station wagon preview "
    "is not pump multi-site greens. Charted rows add snapped_position + world "
    "bounding_box + projected ports (drop_position/would_drop_on, "
    "pickup_position/would_pickup_from, fluid_ports, drill would_cover_resources); "
    "cover_tile/drop_at {x,y} filters scan hits (e.g. a furnace site catching a "
    "drill's drop_position). Omitted on fog.). "
    "Drills dump ore at drop_position (output port) onto ground or into "
    "chest/furnace/belt — observe/place/rotate expose drop_target + "
    "drop_target_kind ('ground' = spilling, needs a cover) so capture is "
    "engine-confirmed without coordinate math; take from that collector, "
    "clear ground "
    "piles with pickup_items (character-centered item_pickup_distance "
    f"≈{CHARACTER_ITEM_PICKUP_DISTANCE:g}; compose move first), or hand-mine "
    "resources/trees/buildings with mine (nil unit_number tick re-resolve); never take "
    "from drill output or aim take at ground piles. Prefer these over raw RCON. "
    "Prefer get_craft_queue over the capped get_state.agent.crafting_queue snippet "
    "when the full craft queue matters. "
    "observe and observe_counts enforce 3-tier FoW (uncharted hidden; charted fog "
    "shows static entities/resources with visibility='charted' and omits live status/"
    "health/belt_contents/fluid levels/ground piles/moving enemies/live link "
    "targets/status_counts; "
    "visible 5x5 character window or live engine vision returns full live detail). "
    "observe entity rows also carry unit_number identity and, on crafting "
    "machines, recipe (charted fog: player-force crafters/ghosts only). "
    "Prefer observe_counts for tallies/status; use observe with offset/limit and page "
    "until has_more and resource_has_more are false for positions/ghosts; "
    "use observe_map for a compact 2D charted ASCII tile grid (default r=10, "
    "max 16) with aligned x/y rulers, tile_counts (top-24 charted tile "
    "names), footprints, directional arrows, @@ agent, oo uncovered drill "
    "drops, ?? fog, and capped legend. "
    "observe_schematic renders the same window as an opt-in image/png "
    "content block + compact text legend for vision-capable models "
    "(text-only models: stay on observe_map — zero image-token overhead). "
    "Read live production/consumption throughput (science/sec, item rates + "
    "totals) with get_production_stats (window 5s/1m/10m/1h; surface 'all' "
    "default; name/type/prefix filters; explicit name always returns the "
    "requested items even at zero flow). "
    "Track quests with get_milestones (square-1 DAG: sticky recommended + "
    "available/done/locked + progress/missing; science quests need produced "
    "AND consumed — #818; hand-crafts share production stats — #235)."
)

ERR_UNREACHABLE = "rcon unreachable"
ERR_AUTH = "rcon auth failed"
ERR_PASSWORD = "rcon password file missing"
# Ping success field when Factorio/RCON is unreachable (#335) — not an isError.
RCON_NOT_CONNECTED = "not connected"
ERR_EMPTY = "empty reply (is factogent-api loaded?)"
ERR_NOT_JSON = "get_state reply was not JSON"
ERR_RCON = "rcon error"
ERR_ARGS = "invalid arguments"
ERR_ACTION = "action error"
ERR_ACTION_NOT_JSON = "action reply was not JSON"
ERR_QUEUE_INCOMPLETE = "craft queue incomplete"
ERR_INVENTORY_INCOMPLETE = "inventory incomplete"
# observe_schematic render failure fails closed as text (no broken image
# block, #736).
ERR_SCHEMATIC = "schematic render error"


def err_mod_too_old(fn: str) -> str:
    """Fixed isError when factogent.<fn> is absent on a stale loaded mod (#266)."""
    return f"loaded mod too old — missing {fn}"[:120]

# Max byte size for a JSON argument; keeps the console command manageable.
ARG_MAX_BYTES = 4096
# place_blueprint carries a native 0eNr... blueprint string: the args cap
# lifts to this bound for that one tool (#96). Every other tool keeps
# ARG_MAX_BYTES.
BLUEPRINT_ARG_MAX_BYTES = 16384
# Blueprint string byte cap (plan #96): base64-ish payload, ≤15872 bytes.
BLUEPRINT_STRING_MAX_BYTES = 15872

ACTION_TOOLS = frozenset(
    {
        "observe",
        "observe_counts",
        "observe_map",
        "inspect_terrain",
        "find_nearest",
        "find_patches",
        "get_factory_overview",
        "ore_patch_details",
        "trace_network",
        "place_preview",
        "get_entity",
        "place",
        "place_line",
        "place_tiles",
        "capture_blueprint",
        "place_blueprint",
        "build_ghosts",
        "insert",
        "take",
        "mine",
        "pickup_items",
        "craft",
        "get_research",
        "get_item",
        "get_production_stats",
        "set_research",
        "set_recipe",
        "rotate",
        "flip",
        "move",
        "map_tag",
    }
)

_RESEARCH_FILTER_ENUM = (
    "current",
    "queued",
    "locked",
    "researched",
    "available",
)

_ITEM_FILTER_ENUM = (
    "unlocked",
    "locked",
    "placeable",
    "hand-craftable",
    "fuel",
    "mineable",
    "module",
    "fluid",
)

_ENTITY_INV_WRITE_BASE: dict[str, Any] = {
    "x": {"type": "number", "description": "Target entity x coordinate."},
    "y": {"type": "number", "description": "Target entity y coordinate."},
    "item": {"type": "string", "description": "Item prototype name to move."},
    "inventory": {
        "type": "string",
        "description": "Machine inventory key: fuel, input, or output.",
        "enum": ["fuel", "input", "output"],
    },
    "name": {
        "type": "string",
        "description": "Optional entity prototype name filter.",
    },
    "surface": {
        "type": "string",
        "description": "Surface name (default nauvis).",
    },
}

_ENTITY_INV_INSERT_PROPERTIES: dict[str, Any] = {
    **_ENTITY_INV_WRITE_BASE,
    "count": {
        "type": "integer",
        "minimum": 1,
        "maximum": 1000,
        "description": (
            "Items to move (max 1000). Omit to fill the machine to capacity "
            "from character main; the remainder stays in hand."
        ),
    },
}

_ENTITY_INV_TAKE_PROPERTIES: dict[str, Any] = {
    **_ENTITY_INV_WRITE_BASE,
    "count": {
        "type": "integer",
        "minimum": 1,
        "maximum": 1000,
        "description": (
            "Items to move (max 1000). Omit to take all available of that item "
            "in the targeted machine inventory (capped at 1000)."
        ),
    },
}

_STRING_OR_STRING_ARRAY: dict[str, Any] = {
    "oneOf": [
        {"type": "string"},
        {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 1,
            "maxItems": 32,
        },
    ]
}

_OBSERVE_FILTER_PROPERTIES: dict[str, Any] = {
    "x": {"type": "number", "description": "Center x coordinate."},
    "y": {"type": "number", "description": "Center y coordinate."},
    "radius": {
        "type": "number",
        "description": "Scan radius in tiles (default 16, max 64).",
    },
    "surface": {
        "type": "string",
        "description": "Surface name (default nauvis).",
    },
    "type": {
        **_STRING_OR_STRING_ARRAY,
        "description": (
            "Entity type filter (string or short array; OR within key). "
            "Use type=tree for any living tree — not name=tree. "
            "Use type=cliff for cliffs (many cliff-* prototypes; usually neutral — "
            "do not force=player)."
        ),
    },
    "name": {
        **_STRING_OR_STRING_ARRAY,
        "description": (
            "Entity prototype name filter (string or short array; OR within key). "
            "Exact prototypes only (e.g. tree-05, dry-hairy-tree) — no entity named tree. "
            "Cliffs: prefer type=cliff over name=cliff."
        ),
    },
    "ghost_name": {
        **_STRING_OR_STRING_ARRAY,
        "description": "Ghost inner prototype filter (string or short array).",
    },
    "ghost": {
        "type": "boolean",
        "description": "true = only ghosts; false = exclude ghosts; omit = both.",
    },
    "force": {
        "type": "string",
        "description": "Optional force name filter (no default force restriction).",
    },
    "resource_name": {
        **_STRING_OR_STRING_ARRAY,
        "description": "Resource-side name filter (string or short array).",
    },
    "status": {
        **_STRING_OR_STRING_ARRAY,
        "description": "Post-filter on stable entity status names (string or short array).",
    },
}

# Shared by get_entity and the machine-inventory tools (#965).
_AIM_GUIDANCE = (
    "An aim on a building's tiles picks that building. A nearer vehicle, "
    "robot, rock, land mine or pile can still win or block: pass `name`, "
    "and check `name` in the reply. "
)

# Shared by the four tools that aim at a machine inventory (#770).
_NO_ENTITY_GUIDANCE = _AIM_GUIDANCE + (
    "On `no entity (nearest: X)`, retry with `name` set to the machine you "
    "want, not X. If X is what you were aiming at, it has no "
    "fuel/input/output inventory, so a retry cannot help."
)

TOOLS: list[dict[str, Any]] = [
    {
        "name": "ping",
        "description": (
            "Call factogent.ping over RCON; on success returns compact JSON "
            "with ok=pong, mcp_version (running SERVER_INFO.version / MCP "
            "process), mod_version (loaded factogent-api from "
            "script.active_mods), and factorio_version (running Factorio "
            "engine from script.active_mods[\"base\"]). "
            "Every success path also carries seed + seed_source (#703): the "
            "launcher-recorded map seed from the sidecar file (FACTOGENT_SEED_FILE, "
            "else FACTOGENT_CACHE/map-seed); seed_source is \"launcher-recorded\" "
            "when present, else both null (absent, malformed, or no filesystem "
            "route into the world). The sidecar is the seed of the last save "
            "create — provenance, not live game truth; never console-read. "
            "When RCON is down, still succeeds with mcp_version, "
            "mod_version null, factorio_version null, and "
            "rcon=\"not connected\" (does not hang or isError). "
            "QA compares all three versions to checkout pins; mismatch means "
            "rebuild/restart Factorio and/or relaunch MCP — ping itself does "
            "not hard-fail on drift."
        ),
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "get_state",
        "description": (
            "Call factogent.get_state over RCON; compact JSON game state "
            "(surfaces[] lists every surface with its player-force building "
            "count — #822), plus optional agent inventory slot summary "
            "{slots, free_slots, distinct}, capped crafting_queue/mining "
            "and live effective character stats (mining_speed, "
            "crafting_speed, running_speed_tiles_per_sec, reach_distance, "
            "resource_reach_distance) when the character exists."
        ),
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "get_inventory",
        "description": (
            "Full uncapped inventories for the mod-managed agent character "
            "(main, guns, ammo, armor, trash — every stack); SoT for held "
            "items (get_state.agent.inventory is only a compact slot "
            "summary). Does not spawn the character."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "get_entity",
        "description": (
            "Unified single-entity inspect (#771, supersedes "
            "get_entity_inventory): nearest valid non-character entity "
            "within 1 tile of (x, y) (optional name filter) returns static "
            "layout (direction/mirroring, bounding_box, ports, collision/"
            "selection boxes, fluidboxes, belt_contents, drop/pickup "
            "targets) + live runtime (recipe, crafting_progress, effective "
            "crafting_speed, effects bonuses, mining_progress/mining_target, "
            "burner, energy, connected_to_electric_network, "
            "electric_network_id, module_slots) + "
            "electric_network_id is LuaEntity.electric_network_id "
            "on poles and wired machines; matching IDs confirm "
            "direct copper-wire connectivity (power switches bridge "
            "separate sub-networks). Live Factorio 2.1.28: this id "
            "is LuaElectricSubNetwork.id + 1 — compare get_entity "
            "ids to each other. Visible "
            "electric-pole rows also carry electric_network: id, "
            "max_production_w, max_consumption_w, transfer_w, "
            "satisfaction, production_load, window, production_w, "
            "consumption_w, sparse producers[]/consumers[], sparse "
            "accumulator_energy_j/accumulator_capacity_j (visible "
            "tier only; a statistics-only fallback may omit the "
            "flow_last_tick fields) + "
            "sparse recipe_rates (#844: effective inputs/outputs per sec "
            "{name, per_sec} from the active recipe — crafting_speed, "
            "recipe energy and productivity factored in, catalyst-aware; "
            "products with a non-trivial shared_probability roll range are "
            "excluded; omitted when idle/unconfigured) + "
            "sparse own quality (#906: the entity's tier name only "
            "when non-normal; omitted for normal/unsupported) + "
            "machine inventories (fuel/input/output/module — player-force "
            "entities only). 3-tier FoW (agent.chunk_visibility, find-only, "
            "never spawns): uncharted -> error 'uncharted' (fail closed, "
            "never reveals existence); charted fog -> static row only "
            "(visibility='charted'; no inventories / live runtime; moving "
            "non-player units + ground piles hidden); visible -> full live "
            "payload. Visible tier adds sparse connections (reverse "
            "topology: feeders in/out + held, fluid_connections per-port "
            "neighbours, logistic_network cells/robots, circuit_connections "
            "red/green wire neighbours; omitted when empty, capped lists "
            "flag truncated). Every ok reply carries tick. "
            + _AIM_GUIDANCE.rstrip()
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Aim x coordinate."},
                "y": {"type": "number", "description": "Aim y coordinate."},
                "name": {
                    "type": "string",
                    "description": "Optional entity prototype name filter.",
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "get_entity_inventory",
        "description": (
            "Deprecated — use get_entity (#771). Read fuel/input/output "
            "(+ module where present) inventories on a live-visible "
            "player-force machine nearest (x, y) — 5x5 character chunk "
            "window or engine live vision (cross-surface OK when visible; "
            "deny uncharted -> 'uncharted', charted fog -> 'not visible'). "
            "Omits nil inventories (burner drill: fuel only — no "
            "input/output; ore dumps at drop_position). Does not spawn; no "
            "hand-reach. Insert/take still need reach on the entity surface. "
            + _NO_ENTITY_GUIDANCE
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Target entity x coordinate."},
                "y": {"type": "number", "description": "Target entity y coordinate."},
                "name": {
                    "type": "string",
                    "description": "Optional entity prototype name filter.",
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "observe_counts",
        "description": (
            "Cheap area aggregates only: matched entity counts, status_counts "
            "(live-visible chunks only), optional ghost_counts / resource_counts / "
            "resource_amounts. Enforces 3-tier FoW (uncharted hidden; charted fog "
            "includes static entities/resources, hides moving enemies/ground piles, "
            "and excludes status_counts). No entity or resource rows. "
            "Use for machine-health / ghost tallies; use observe (+ paging) for positions."
        ),
        "inputSchema": {
            "type": "object",
            "properties": dict(_OBSERVE_FILTER_PROPERTIES),
            "required": ["x", "y"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "observe",
        "description": (
            "Filtered, paginated area detail with 3-tier FoW visibility "
            "(uncharted hidden; charted map-fog returns resources and static "
            "entities with visibility='charted' and static layout only — omitting "
            "status, health_ratio, belt_contents, fluid name/amount, ground piles, "
            "moving enemies, live link targets, and recipe of non-player forces; "
            "visible 5x5 character "
            "window "
            "or engine live vision omits visibility and returns full live "
            "detail): entity rows "
            "(type/ghost/status/health; unit_number identity; recipe on "
            "crafting machines — charted fog: player-force crafters/ghosts "
            "only; live direction+mirroring; "
            "drop_position/pickup_position ports; live "
            "drop_target/pickup_target "
            "compact links {unit_number?,name,position} with drop_target_kind "
            "'entity'|'ground' on drills/inserters, belt-family "
            "belt_neighbours "
            "{inputs?,outputs?}; fluidboxes (nested "
            "box→connections; optional filter/flow_direction/target_position abut "
            "tile + connection target link); tile_width/tile_height; "
            "collision_box/selection_box (rotated "
            "for cardinal direction only; mirroring not applied); catalog "
            "orientation (fluid_ports_by_direction, inserter, belt, electric_pole) "
            "matching get_item placeables; tile-ghost may include "
            "move_speed.walking_speed_modifier; item-on-ground / item-entity rows "
            "may include stack {name,count} for pile identity before mine; live "
            "belt-family rows may include belt_contents "
            "{lanes[{index,side,items[{name,count}]}],total[]} from "
            "get_transport_line) and resource patches. Same offset/limit applied "
            "independently to both lists; page until has_more and "
            "resource_has_more are false (nothing silently dropped). "
            "Tallies live on observe_counts. Find ore here (then world-state) before mine."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                **_OBSERVE_FILTER_PROPERTIES,
                "offset": {
                    "type": "integer",
                    "minimum": 0,
                    "description": (
                        "Page offset (default 0), applied independently to entities and resources."
                    ),
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                    "description": "Page size only (default 50, max 100).",
                },
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "place",
        "description": (
            "Place one entity by spending the matching item from the mod-managed "
            "agent character inventory (fails with missing items if empty). "
            "On success, vacuums item-on-ground piles inside the new footprint "
            "into character main (inventory-full leaves remainder). "
            "Success payload carries unit_number, mirroring, world "
            "bounding_box, "
            "tile_width/tile_height, and live ports + link targets "
            "(drop_position/drop_target/drop_target_kind, pickup_position/"
            "pickup_target, fluidboxes with connection targets, "
            "belt_neighbours — "
            "sparse by entity type), so place responses can confirm drill/"
            "inserter/belt/pipe connections without a follow-up observe. "
            "Engine cannot-place rejects classify as "
            "'cannot place: character on footprint' / "
            "'cannot place: occupied by <name>' / "
            "'cannot place: water|cliff|terrain' / bare 'cannot place'. "
            "Occupied skips character / item-on-ground / ghosts / corpses / "
            "resource (ore patches); living trees, rocks, machines count. "
            f"Requires the tile within character build_distance "
            f"(vanilla {CHARACTER_BUILD_DISTANCE}); otherwise out of "
            "range — compose move first (stand off the footprint). No teleport. "
            "Optional fast_replace (default false): when true, engine "
            "can_fast_replace + create_entity{fast_replace=true, spill=true} "
            "upgrades a compatible occupant in place, vacuums spilled items, "
            "and returns the replaced building item to character main "
            "(sparse fast_replaced / replaced_name). When can_fast_replace "
            "is false, falls back to empty-tile place."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Entity prototype name."},
                "x": {"type": "number", "description": "Position x."},
                "y": {"type": "number", "description": "Position y."},
                "direction": {
                    "type": "string",
                    "description": (
                        "Factorio 2.1 defines.direction name "
                        "(default north). Numbers are rejected."
                    ),
                    "enum": list(PLACE_DIRECTION_NAMES),
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
                "force": {
                    "type": "string",
                    "description": "Force name (default player).",
                },
                "fast_replace": {
                    "type": "boolean",
                    "description": (
                        "If true, attempt engine fast-replace on a "
                        "compatible occupant (default false)."
                    ),
                },
            },
            "required": ["name", "x", "y"],
            "additionalProperties": False,
        },
    },
    {
        "name": "place_line",
        "description": (
            "Place an axis-aligned line of entities from (x1, y1) to "
            "(x2, y2) in one call — drag-build mirror (max 50 sites). "
            "Requires x1 == x2 or y1 == y2 (single point valid); diagonal "
            "lines are rejected. Every site obeys the place invariants: "
            "real build_distance (out of range stops the line), real "
            "inventory spend (missing items stops with partial progress), "
            "real can_place_entity(..., manual), footprint vacuum. "
            "Omit direction: transport-belt lines auto-infer travel "
            "(x2 > x1 -> east, x2 < x1 -> west, y2 > y1 -> south, "
            "y2 < y1 -> north); straight-rail lines infer orientation "
            "(horizontal -> east, vertical -> north); else north. "
            "Omit step: default = oriented footprint span along the "
            "travel axis (belt/pipe/wall/inserter 1, furnace/rail 2, "
            "drill/assembler 3); explicit step (> 0) supports spaced "
            "layouts (e.g. small-electric-pole step=7). "
            "skip_existing=true skips sites already holding a same-name "
            "entity (extend lines without re-spending). "
            "Synchronous within build_distance — no walk/teleport; "
            "compose move for lines longer than reach. "
            "Returns placed_count / skipped_count / remaining_count / "
            "placed[{x, y, unit_number?}] / stopped_at?."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Entity prototype name."},
                "x1": {"type": "number", "description": "Start x."},
                "y1": {"type": "number", "description": "Start y."},
                "x2": {"type": "number", "description": "End x."},
                "y2": {"type": "number", "description": "End y."},
                "direction": {
                    "type": "string",
                    "description": (
                        "Factorio 2.1 defines.direction name "
                        "(omit to auto-infer belts/rails, else north). "
                        "Numbers are rejected."
                    ),
                    "enum": list(PLACE_DIRECTION_NAMES),
                },
                "step": {
                    "type": "number",
                    "description": (
                        "Spacing between sites (> 0; omit for the "
                        "oriented footprint span along the travel axis)."
                    ),
                },
                "skip_existing": {
                    "type": "boolean",
                    "description": (
                        "Skip sites that already hold a same-name "
                        "entity (default false)."
                    ),
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
                "force": {
                    "type": "string",
                    "description": "Force name (default player).",
                },
            },
            "required": ["name", "x1", "y1", "x2", "y2"],
            "additionalProperties": False,
        },
    },
    {
        "name": "place_tiles",
        "description": (
            "Place a tile item (walkways, landfill, Space Age platforms) "
            "across an integer tile rectangle from (x1, y1) to (x2, y2) "
            "(inclusive; max 100 tiles) — one call for 1-wide/2-wide/"
            "3-wide walkways and rectangular pads. Real build_distance "
            "per tile center (out-of-range tiles are blocked, the "
            "rectangle still paves what is reachable), real inventory "
            "spend (missing items stops with partial progress), Factorio "
            "tile collision rules enforced here (forbidden collision mask "
            "+ allowed source-tile list: e.g. concrete blocked on water, "
            "landfill blocked on land), already-matching tiles skipped "
            "without spend, and replaced minable tiles refund their "
            "products (stone-path -> stone-brick). Synchronous within "
            "build_distance — compose move first. Returns placed_count / "
            "skipped_count / blocked_count / remaining_count / "
            "refunded? / stopped_reason?."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": (
                        "Tile-placing item prototype name "
                        "(stone-brick, concrete, landfill, ice-platform)."
                    ),
                },
                "x1": {"type": "number", "description": "Rectangle start x."},
                "y1": {"type": "number", "description": "Rectangle start y."},
                "x2": {"type": "number", "description": "Rectangle end x."},
                "y2": {"type": "number", "description": "Rectangle end y."},
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
                "force": {
                    "type": "string",
                    "description": "Force name (default player).",
                },
            },
            "required": ["name", "x1", "y1", "x2", "y2"],
            "additionalProperties": False,
        },
    },
    {
        "name": "insert",
        "description": (
            "Move items from the agent character main inventory into a reachable "
            "player-force machine inventory (fuel / input / output). "
            "Optional count: omit to fill the machine to capacity from "
            "character main (remainder stays in hand); explicit count is "
            "all-or-nothing (max 1000). "
            f"Compose move first when out of range "
            f"(vanilla reach_distance {CHARACTER_REACH_DISTANCE}). "
            "No teleport; no free items. " + _NO_ENTITY_GUIDANCE
        ),
        "inputSchema": {
            "type": "object",
            "properties": dict(_ENTITY_INV_INSERT_PROPERTIES),
            "required": ["x", "y", "item", "inventory"],
            "additionalProperties": False,
        },
    },
    {
        "name": "take",
        "description": (
            "Move items from a reachable player-force machine inventory "
            f"(vanilla reach_distance {CHARACTER_REACH_DISTANCE}) "
            "(fuel / input / output) into the agent character main inventory. "
            "Optional count: omit to take all available of that item in the "
            "inventory (capped at 1000); explicit count is all-or-nothing. "
            "Machine inventories only — ground piles use pickup_items (preferred) "
            "or mine; resources / trees use mine — not take (aiming at a pile "
            "returns no entity). Compose move first when out of range. No teleport. "
            + _NO_ENTITY_GUIDANCE
        ),
        "inputSchema": {
            "type": "object",
            "properties": dict(_ENTITY_INV_TAKE_PROPERTIES),
            "required": ["x", "y", "item", "inventory"],
            "additionalProperties": False,
        },
    },
    {
        "name": "mine",
        "description": (
            "Time-gated progressive mining_state of one real entity at (x, y) — "
            "resources, trees, item-on-ground piles, and placed minable buildings "
            "(belts, inserters, poles, pipes, machines, …; loot → character main). "
            "Prefer pickup_items for loose ground piles (F-like, character-centered). "
            "Mining a placed entity is expected building pickup/deconstruct when "
            "rearranging — no separate building-deconstruct tool. Pile/resource whose "
            "position sits inside another player-force building collision → sync "
            "'blocked by entity (<name>)' (do not start mining); intentional "
            "pickup uses name=<building prototype> or an aim that selects the "
            "building. duration is seconds "
            "(default 10 = tree-safe one-call gate, not a 10s wall-clock ritual; "
            "trees usually fell in a few seconds; max 30); trees floor short "
            "explicit duration to 10. Overlap other work or call "
            "wait(until=mine), which also covers a nested move; "
            "after a fell mining stops "
            "quietly (no last_error) — verify wood via get_inventory; do not "
            "remine *-stump (expected no resource; pick another living tree). "
            "Optional name must be a real entity prototype (not type id like "
            "tree). Mid-job identity prefers unit_number when set; else name + "
            "near last position (nil unit_number on Factorio 2.1 "
            "resources/trees/piles). Requires can_reach_entity else out of range "
            f"(vanilla resource_reach ≈{CHARACTER_RESOURCE_REACH_DISTANCE} for "
            f"ore/trees/rocks; reach_distance {CHARACTER_REACH_DISTANCE} for "
            "buildings/piles) — compose move first. Optional move {x,y} is a shim over "
            "shared walk then mines if in range (prefer standalone move for "
            "explore; same sync invalid destination check). No teleport; no "
            "amount/loot count. Find coords with observe → world-state first."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Mine target x coordinate."},
                "y": {"type": "number", "description": "Mine target y coordinate."},
                "name": {
                    "type": "string",
                    "description": (
                        "Optional entity/resource prototype filter "
                        "(not type id; e.g. tree-07)."
                    ),
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
                "duration": {
                    "type": "number",
                    "default": 10,
                    "description": (
                        "Mine duration in seconds (default 10 = one-call tree-safe "
                        "gate, not wall-clock fell time; trees floor to 10; max 30)."
                    ),
                },
                "move": {
                    "type": "object",
                    "description": (
                        "Optional walk-to before mining (compat shim over shared path/walk; "
                        "prefer standalone move). No teleport."
                    ),
                    "properties": {
                        "x": {"type": "number"},
                        "y": {"type": "number"},
                    },
                    "required": ["x", "y"],
                    "additionalProperties": False,
                },
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
    },
    {
        "name": "pickup_items",
        "description": (
            "Sync F-like collect of loose item-on-ground / item-entity piles near "
            "the agent character (vanilla item_pickup_distance "
            f"≈{CHARACTER_ITEM_PICKUP_DISTANCE:g} tile; live prototype when readable). "
            "No (x,y) aim, no duration, no mining_state — inserts into character "
            "main; inventory-full leaves remainder on the ground. Empty area → ok "
            "with empty picked. Buildings / resources / trees are untouched "
            "(use mine for those). Compose move first so the character stands "
            "within ≈1 tile of the piles. remaining = still-present pile count "
            "in the same radius after the call."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "craft",
        "description": (
            "Queue crafting on the agent character via begin_crafting "
            "(real craft time, ingredients, queue). count is queue depth (default 1, max 50). "
            "Errors: unknown recipe, recipe locked, not hand-craftable, "
            "missing ingredients, bad arguments."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "recipe": {"type": "string", "description": "Recipe prototype name."},
                "count": {
                    "type": "number",
                    "description": "Crafts to queue (default 1, max 50).",
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
            },
            "required": ["recipe"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_research",
        "description": (
            "List force-player technologies with filter current/queued/locked/"
            "researched/available (string or array; OR across values; default "
            "current+queued+available). path_to=<tech> plans the full "
            "prerequisite chain in one call: topologically ordered "
            "missing_prerequisites (each with available + science_cost), "
            "summed total_science_cost, and blocking_triggers (mutually "
            "exclusive with name). Browse filters (AND-combined): search = "
            "case-insensitive substring on tech name / unlocked recipe / "
            "space location; unlocks = exact unlocked recipe or "
            "space-location name; available_packs = keep techs whose "
            "science_cost ingredients are all in the list (search/unlocks "
            "without filter search all states). limit caps the list (1-200); "
            "omitted limit with locked included caps at 50 with truncated + "
            "matched=total. Each row includes prerequisites and "
            "science_cost (count/energy/ingredients); optional "
            "research_trigger "
            "(type + item/entity/count as the engine exposes) for 2.1 / "
            "Space Age "
            "trigger techs; sparse unlocks_recipes (sorted) + other_effects "
            "(compact non-recipe modifiers) + successors (sorted forward "
            "edges); "
            "level/max_level/infinite on multi-level or infinite techs only "
            "(omitted when empty / single-level). Optional name narrows to "
            "one tech. Prefer over guessing the tech tree; progress also on "
            "get_state."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "filter": {
                    "description": (
                        "Technology filter: current, queued, locked, researched, "
                        "or available (string or short array; OR within filter)."
                    ),
                    "oneOf": [
                        {
                            "type": "string",
                            "enum": list(_RESEARCH_FILTER_ENUM),
                        },
                        {
                            "type": "array",
                            "items": {
                                "type": "string",
                                "enum": list(_RESEARCH_FILTER_ENUM),
                            },
                            "minItems": 1,
                            "maxItems": 5,
                            "uniqueItems": True,
                        },
                    ],
                },
                "name": {
                    "type": "string",
                    "description": "Optional technology prototype id to inspect.",
                },
                "path_to": {
                    "type": "string",
                    "minLength": 1,
                    "description": (
                        "Technology id to plan: one-call topological "
                        "prerequisite chain (missing_prerequisites + "
                        "total_science_cost + blocking_triggers); mutually "
                        "exclusive with name."
                    ),
                },
                "search": {
                    "type": "string",
                    "minLength": 1,
                    "description": (
                        "Case-insensitive substring on tech name, unlocked "
                        "recipe names, or unlocked space-location names."
                    ),
                },
                "unlocks": {
                    "type": "string",
                    "minLength": 1,
                    "description": (
                        "Exact unlocked recipe or space-location name (which "
                        "tech unlocks it)."
                    ),
                },
                "available_packs": {
                    "type": "array",
                    "items": {"type": "string", "minLength": 1},
                    "minItems": 1,
                    "description": (
                        "Keep only techs whose science_cost ingredients are "
                        "all in this pack list (trigger techs with no "
                        "ingredients are included)."
                    ),
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 200,
                    "description": (
                        "Cap the returned technologies. Omitted with locked "
                        "included: default cap 50 + truncated + matched=total."
                    ),
                },
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "get_item",
        "description": (
            "Browse item and fluid prototypes with unlock path + "
            "craft/build cost (#731; fluids #807). "
            "Requires at least one selector: name, query, filter, type, "
            "entity_type, group, or ingredient (no full-catalog dump). "
            "query: case-insensitive plain substring of the item/fluid "
            "name. "
            "filter: AND (intersection) across tokens unlocked, locked, "
            "placeable, hand-craftable, fuel, mineable (resource prototypes), "
            "module, fluid (fluid rows only); type filters prototype type "
            "(string or short "
            "array, OR within key, AND across keys; 'fluid' matches fluid "
            "rows); entity_type matches "
            "place_result.type (e.g. mining-drill, assembling-machine, "
            "furnace, transport-belt; fluid rows never match); group matches "
            "the prototype group name "
            "(logistics, production, intermediate-products, combat, space); "
            "ingredient is a reverse recipe lookup (items and fluids whose "
            "producing "
            "recipes consume that item/fluid ingredient). name: exact id — "
            "string or short array (max 10, unique; item namespace first, "
            "then fluid); batch rows come in "
            "requested order with missing [...] for names that matched "
            "nothing (unknown item only when ALL names are missing; single "
            "string miss = unknown item). detail: exact-name lookups return "
            "full rows by default; browse returns compact rows (name/type/"
            "group/stack_size, unlock flags, place_result + type, "
            "tile_width/tile_height, "
            "recipe_count, sparse fuel (value_j / value_mj), machine_stats "
            "(crafting_speed, mining_speed, belt_items_per_sec, module_slots, "
            "…), module, mining — no recipes/boxes/orientation/place_cost); "
            "fluid rows carry type='fluid' + sparse default_temperature / "
            "max_temperature / fuel / mining and never "
            "stack_size/place_result/machine_stats/module (hand_craftable "
            "always false); "
            "pass detail=true for full rows: recipes (cap 8; each with "
            "energy = craft seconds at speed 1, unlock_path, and sparse "
            "crafted_in = sorted crafter entity names that can build the "
            "recipe), place_cost, "
            "optional collision_box/selection_box (left_top/right_bottom), "
            "optional orientation (fluid_ports_by_direction, inserter "
            "pickup/drop, belt items_move=place_direction, electric_pole "
            "supply_area_distance/supply_area_span/maximum_wire_distance), "
            "optional move_speed (walking_speed_modifier for place_as_tile / "
            "movement_bonus for movement-bonus equipment), optional sparse "
            "fuel (value_j Joules, value_mj, categories, burnt_result) when "
            "fuel_value > 0. Page browse with offset/limit (default 50, "
            "max 100), sorted by name. Compose get_research for tech "
            "prereqs; not live craftable counts."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {
                    "description": (
                        "Exact item or fluid prototype id — single string, "
                        "or a short "
                        "array (max 10, unique) for batch lookup; batch rows "
                        "stay in requested order and missing [...] lists the "
                        "names that matched nothing."
                    ),
                    "oneOf": [
                        {"type": "string", "minLength": 1},
                        {
                            "type": "array",
                            "items": {"type": "string", "minLength": 1},
                            "minItems": 1,
                            "maxItems": 10,
                            "uniqueItems": True,
                        },
                    ],
                },
                "query": {
                    "type": "string",
                    "minLength": 1,
                    "description": (
                        "Case-insensitive plain substring of the item name "
                        "(e.g. 'drill' finds burner-mining-drill and "
                        "electric-mining-drill)."
                    ),
                },
                "filter": {
                    "description": (
                        "Item/fluid filter — AND (intersection) across "
                        "tokens: "
                        "unlocked, locked, placeable, hand-craftable, fuel, "
                        "mineable (raw resource prototypes), module, fluid "
                        "(string "
                        "or short array)."
                    ),
                    "oneOf": [
                        {
                            "type": "string",
                            "enum": list(_ITEM_FILTER_ENUM),
                        },
                        {
                            "type": "array",
                            "items": {
                                "type": "string",
                                "enum": list(_ITEM_FILTER_ENUM),
                            },
                            "minItems": 1,
                            "maxItems": 8,
                            "uniqueItems": True,
                        },
                    ],
                },
                "type": {
                    **_STRING_OR_STRING_ARRAY,
                    "description": (
                        "Prototype type filter (LuaItemPrototype.type for "
                        "items, e.g. "
                        "'item', 'tool', 'ammo', 'gun', 'module'; 'fluid' "
                        "selects fluid prototype rows; string or short "
                        "array, OR within key)."
                    ),
                },
                "entity_type": {
                    **_STRING_OR_STRING_ARRAY,
                    "description": (
                        "place_result.type filter (e.g. 'mining-drill', "
                        "'assembling-machine', 'furnace', 'transport-belt'; "
                        "string or short array, OR within key). Items without "
                        "a place_result never match."
                    ),
                },
                "group": {
                    **_STRING_OR_STRING_ARRAY,
                    "description": (
                        "Item group name filter (e.g. 'logistics', "
                        "'production', 'intermediate-products', 'combat'; "
                        "string or short array, OR within key)."
                    ),
                },
                "ingredient": {
                    "type": "string",
                    "minLength": 1,
                    "description": (
                        "Reverse recipe lookup: items and fluids with at "
                        "least one "
                        "producing recipe whose ingredients contain this "
                        "name (item or fluid ingredient)."
                    ),
                },
                "detail": {
                    "type": "boolean",
                    "description": (
                        "Full rows vs compact browse rows. Default true with "
                        "name (exact lookup), false in browse mode; "
                        "detail=true in browse returns recipes/boxes/"
                        "orientation/place_cost."
                    ),
                },
                "offset": {
                    "type": "integer",
                    "minimum": 0,
                    "description": "List-mode page offset (default 0).",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                    "description": "List-mode page size (default 50, max 100).",
                },
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "get_production_stats",
        "description": (
            "Read live item production/consumption throughput from Factorio "
            "2.1 flow statistics: produced_per_sec / consumed_per_sec for "
            "the window (5s/1m/10m/1h, default 1m) plus cumulative "
            "produced_total / consumed_total. Filter by exact name, "
            "prototype type (e.g. 'item' for science packs), and/or "
            "case-sensitive prefix (AND across keys, including name); "
            "surface 'all' (default) sums every "
            "surface or name one. include_zero (default false) keeps "
            "all-zero rows; an explicit name always returns the requested "
            "items even with zero flow (include_zero ignored for explicit "
            "names). Page with offset/limit (default 50, max 100). Does "
            "not spawn the character. Errors: bad arguments, unknown item, "
            "unknown surface."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {
                    **_STRING_OR_STRING_ARRAY,
                    "description": (
                        "Exact item prototype id(s) (string or short array; "
                        "OR within key). Requested items are always "
                        "returned, even with zero flow."
                    ),
                },
                "type": {
                    **_STRING_OR_STRING_ARRAY,
                    "description": (
                        "LuaItemPrototype.type filter (string or short "
                        "array, OR within key; e.g. 'item' for science "
                        "packs)."
                    ),
                },
                "prefix": {
                    "type": "string",
                    "minLength": 1,
                    "description": (
                        "Item name must start with this (case-sensitive)."
                    ),
                },
                "window": {
                    "type": "string",
                    "enum": ["5s", "1m", "10m", "1h"],
                    "description": (
                        "Averaging window for *_per_sec (default 1m)."
                    ),
                },
                "surface": {
                    "type": "string",
                    "description": (
                        "Surface name or 'all' (default 'all' = sum across "
                        "all surfaces)."
                    ),
                },
                "include_zero": {
                    "type": "boolean",
                    "description": (
                        "Keep all-zero rows (default false). Ignored when "
                        "name is explicit — requested items always return."
                    ),
                },
                "offset": {
                    "type": "integer",
                    "minimum": 0,
                    "description": "Page offset (default 0).",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                    "description": "Page size (default 50, max 100).",
                },
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "get_milestones",
        "description": (
            "Square-1 milestone quest DAG (#813): bite-sized single-goal "
            "quests spawn..victory, evaluated read-only against live "
            "production stats + placed entities (never spawns). Returns "
            "sticky recommended quest + summary {done, available, locked, "
            "total}. Browse: filter available/done/locked/all (default "
            "available); include_optional=false drops side-quests (browse "
            "only). id=<quest> = one quest detail; path_to=<quest> = "
            "ordered remaining chain (modes mutually exclusive — bad "
            "arguments). Each row includes a short expected-outcome hint; "
            "incomplete rows carry progress 0.0..1.0 + "
            "missing[]. Science quests need produced AND consumed flow "
            "(#818 anti-hand-feed); agent hand-crafts credit the same "
            "production stats (#235). Throughput/science gates are "
            "rate-only above hand-craft + 1 factory and read "
            "max(live 1m rate, latched peak_1m) so a backed-up belt "
            "never un-completes them (#873)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {
                    "type": "string",
                    "minLength": 1,
                    "description": (
                        "Exact quest id for single-quest detail; mutually "
                        "exclusive with filter/path_to."
                    ),
                },
                "filter": {
                    "type": "string",
                    "enum": ["available", "done", "locked", "all"],
                    "description": (
                        "Browse filter (default available when neither id "
                        "nor path_to is set)."
                    ),
                },
                "path_to": {
                    "type": "string",
                    "minLength": 1,
                    "description": (
                        "Quest id to plan: ordered remaining chain "
                        "(incomplete prerequisites + target); mutually "
                        "exclusive with id/filter."
                    ),
                },
                "include_optional": {
                    "type": "boolean",
                    "description": (
                        "Include optional side-quests in browse mode "
                        "(default true)."
                    ),
                },
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "idempotentHint": True},
    },
    {
        "name": "set_research",
        "description": (
            "Queue / manage force player research via LuaForce queue APIs "
            "(no researched=true cheats). action=queue (default) appends "
            "name; prioritize moves name to the queue front; cancel stops "
            "current research (omit name) or removes a queued tech; clear "
            "empties the queue (name rejected). Response keeps "
            "name/queued/current_research/research_progress and adds "
            "action/queue. Feed labs with insert inventory=input; browse "
            "with get_research; poll get_state.forces[] or get_research for "
            "current_research / research_progress. "
            "Errors: bad arguments, unknown technology, cannot research, "
            "already researched, cannot queue, not queued."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["queue", "prioritize", "cancel", "clear"],
                    "description": (
                        "Research action (default queue): queue appends name "
                        "to the research queue; prioritize moves name to the "
                        "front; cancel cancels current research (omit name) "
                        "or removes a queued tech; clear empties the queue "
                        "(name must be omitted)."
                    ),
                },
                "name": {
                    "type": "string",
                    "description": (
                        "Technology prototype id (e.g. automation). Required "
                        "for queue/prioritize; optional for cancel; rejected "
                        "for clear."
                    ),
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "set_recipe",
        "description": (
            "Set or clear the recipe on a reachable player-force assembling-machine "
            "(AssemblingMachine set_recipe only). Omit recipe or pass \"\" to clear. "
            "Furnaces stay auto-recipe via insert — aiming a furnace returns "
            "not assembling-machine. Compose move when out of range "
            f"(vanilla reach_distance {CHARACTER_REACH_DISTANCE}). No quality arg; "
            "no cheat unlocks. Errors: bad arguments, no entity, wrong force, "
            "out of range, not assembling-machine, unknown recipe, recipe locked, "
            "cannot set recipe. " + _NO_ENTITY_GUIDANCE
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Target entity x coordinate."},
                "y": {"type": "number", "description": "Target entity y coordinate."},
                "recipe": {
                    "type": "string",
                    "description": (
                        "Recipe prototype id to set (e.g. iron-gear-wheel). "
                        "Omit or empty string clears the recipe."
                    ),
                },
                "name": {
                    "type": "string",
                    "description": "Optional entity name filter (e.g. assembling-machine-1).",
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
    },
    {
        "name": "rotate",
        "description": (
            "Reorient a reachable player-force entity after place (fluid ports, "
            "inserters, belts, …). Absolute mode: pass direction (Factorio 2.1 string "
            "name). Relative mode: omit direction to call engine rotate once; optional "
            "reverse=true for reverse step. Do not pass direction and reverse together. "
            "Success echoes live direction + mirroring + world "
            "bounding_box + live "
            "ports / link targets (drop_position/drop_target/drop_target_kind, "
            "pickup_position/pickup_target, fluidboxes, "
            "belt_neighbours — sparse by "
            "entity type). Silent engine no-ops → "
            "cannot rotate. Errors: bad arguments, no entity, wrong force, out of "
            "range, cannot rotate."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Target entity x coordinate."},
                "y": {"type": "number", "description": "Target entity y coordinate."},
                "direction": {
                    "type": "string",
                    "description": (
                        "Absolute Factorio 2.1 defines.direction name. "
                        "When set, reverse must be omitted."
                    ),
                    "enum": list(PLACE_DIRECTION_NAMES),
                },
                "reverse": {
                    "type": "boolean",
                    "description": (
                        "Relative rotate reverse flag (default false). "
                        "Only valid when direction is omitted."
                    ),
                },
                "name": {
                    "type": "string",
                    "description": "Optional entity name filter (e.g. boiler).",
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
    },
    {
        "name": "flip",
        "description": (
            "Flip / mirror a reachable player-force entity after place. Absolute mode: "
            "pass mirroring boolean. Relative mode: omit mirroring and pass required "
            "horizontal boolean to call engine flip. Do not pass mirroring and "
            "horizontal together. Success echoes live direction + mirroring (flips can "
            "change facing) + world bounding_box + live ports / link targets "
            "(drop_position/drop_target/drop_target_kind, pickup_position/"
            "pickup_target, fluidboxes, "
            "belt_neighbours — sparse by entity type). "
            "Silent engine no-ops → cannot flip. Errors: bad arguments, "
            "no entity, wrong force, out of range, cannot flip."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Target entity x coordinate."},
                "y": {"type": "number", "description": "Target entity y coordinate."},
                "mirroring": {
                    "type": "boolean",
                    "description": (
                        "Absolute mirroring value. When set, horizontal must be omitted."
                    ),
                },
                "horizontal": {
                    "type": "boolean",
                    "description": (
                        "Relative flip axis (required when mirroring is omitted)."
                    ),
                },
                "name": {
                    "type": "string",
                    "description": "Optional entity name filter (e.g. chemical-plant).",
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
    },
    {
        "name": "observe_map",
        "description": (
            "Preferred local 2D layout & terrain view: render a compact 2D "
            "charted-only ASCII tile map (2 chars/tile, 1 space between "
            "columns) with aligned x/y coordinate rulers, tile_counts "
            "(top-24 charted tile prototype counts in the window, empty on "
            "fog), terrain/ore/obstacle layers, multi-tile entity footprints, "
            "directional arrows (B/U/I + ^>v<), @@ agent marker, uncovered "
            "drill drop tiles (oo), and capped legend (LEGEND_CAP=60). "
            "Enforces #66 3-tier FoW: uncharted -> ??; charted fog -> static "
            "terrain/ore/buildings only (hides ** piles, moving enemies, live "
            "status/drop_target; marks visibility='charted'); visible -> full "
            "live detail. Omit both x and y to center on the agent character. "
            "Default radius 10 (21x21), min 1, clamped max 16 (33x33)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {
                    "type": "number",
                    "description": (
                        "Optional center x coordinate (provide both x and y, or omit "
                        "both to center on the agent character)."
                    ),
                },
                "y": {
                    "type": "number",
                    "description": (
                        "Optional center y coordinate (provide both x and y, or omit "
                        "both to center on the agent character)."
                    ),
                },
                "radius": {
                    "type": "number",
                    "description": (
                        "Half-width in tiles (default 10 -> 21x21, min 1, max 16 -> "
                        "33x33)."
                    ),
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "observe_schematic",
        "description": (
            "Opt-in top-down schematic PNG (observe_schematic) of the charted "
            "observe_map window for vision-capable models (e.g. Grok / "
            "Qwen-VL): returns an MCP "
            "image/png content block (base64) plus a compact text legend "
            "(center, radius, bounds, agent_tile, legend rows with "
            "unit_numbers) so a VLM has exact coordinates alongside the "
            "image. Same arguments, defaults, and validation as observe_map; "
            "inherits its 3-tier FoW (charted-only — no god-view) and is "
            "rendered by a 100% stdlib PNG rasterizer (zlib+struct, headless-"
            "safe, deterministic). Text-only models: prefer observe_map (zero "
            "image-token overhead)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {
                    "type": "number",
                    "description": (
                        "Optional center x coordinate (provide both x and y, or omit "
                        "both to center on the agent character)."
                    ),
                },
                "y": {
                    "type": "number",
                    "description": (
                        "Optional center y coordinate (provide both x and y, or omit "
                        "both to center on the agent character)."
                    ),
                },
                "radius": {
                    "type": "number",
                    "description": (
                        "Half-width in tiles (default 10 -> 21x21, min 1, max 16 -> "
                        "33x33)."
                    ),
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "inspect_terrain",
        "description": (
            "(Deprecated — prefer observe_map, which includes 2D layout and "
            "tile_counts.) "
            "Read a compact explored-only tile/walkability summary around (x, y) "
            "(default radius 8, max 16). Skips unexplored chunks (force player "
            "vision/chart explored) — no god-view beyond fog. Returns counts, "
            "walkable/blocked tallies (tile collision only — same spirit as move "
            "validate_goal), flags.water / flags.cliff, capped tile sample (≤20), "
            "and when charted cliffs exist: cliff_count plus capped cliffs[{x,y,name}] "
            "(≤20, nearest-first; omit when empty). Cliffs are entities (type=cliff); "
            "flags.cliff is FoW-gated entity SoT (tile-name heuristic secondary). "
            "Prefer observe_map over probing move for water/cliffs. "
            "Unexplored-only queries return an empty charted payload (ok), "
            "not an error."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Center x coordinate."},
                "y": {"type": "number", "description": "Center y coordinate."},
                "radius": {
                    "type": "number",
                    "description": "Scan radius in tiles (default 8, max 16).",
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "find_nearest",
        "description": (
            "Return the nearest matching entity, resource, and/or tile from (x, y) "
            "that force player has explored (engine charted or orphan vision) within "
            "max_radius (default 256, hard max 1024). Requires at least one of "
            "name / type / resource_name / tile / water. Unified nearest across "
            "requested filters. Trees: use type=tree (many prototypes; no entity "
            "named tree — name=tree misses). Cliffs: use type=cliff (many cliff-* "
            "prototypes; usually neutral — omit force or do not force=player; "
            "name=cliff misses). Water / tile composition: use water=true (tile "
            "names containing 'water', same heuristic as inspect_terrain "
            "flags.water) or tile= exact prototype (e.g. water, deepwater) — do "
            "NOT use type=water (type stays entity-type and will miss). Tile hits "
            "have kind=tile (omit type/unit_number/amount/tile_count). "
            "Resource hits report the charted patch total in hit.amount plus "
            "hit.tile_count, matching Factorio's Map UI; sparse touches_fog / "
            "truncated appear when the patch is bounded by fog or a scan cap. "
            "Use ore_patch_details for full bbox/centroid/row_runs or "
            "find_patches to compare all patches. Nearest water tile ≠ "
            "offshore-pump green — compose local inspect_terrain / place_preview "
            "offshore-pump for the land edge. Unexplored chunks never contribute "
            "hits. No match in explored area → ok with hit omitted (stable "
            "empty/none), not an error. Compact hit only — not a full observe "
            "page. Distinct from observe (≤64 local) and "
            "world-state.nearest_resource (in-box over one observe payload)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Search origin x (world tiles)."},
                "y": {"type": "number", "description": "Search origin y (world tiles)."},
                "name": {
                    **_STRING_OR_STRING_ARRAY,
                    "description": (
                        "Entity prototype name filter (string or short array). "
                        "Exact prototypes only (e.g. tree-05) — no entity named tree. "
                        "Cliffs: prefer type=cliff over name=cliff."
                    ),
                },
                "type": {
                    **_STRING_OR_STRING_ARRAY,
                    "description": (
                        "Entity type filter (string or short array). "
                        "Use type=tree for any living tree; type=cliff for cliffs "
                        "(usually neutral — do not force=player). "
                        "Not water tiles — use water=true or tile=."
                    ),
                },
                "resource_name": {
                    **_STRING_OR_STRING_ARRAY,
                    "description": "Resource name filter (string or short array).",
                },
                "tile": {
                    **_STRING_OR_STRING_ARRAY,
                    "description": (
                        "Exact tile prototype name filter (string or short array), "
                        "e.g. water, deepwater. Charted tiles only."
                    ),
                },
                "water": {
                    "type": "boolean",
                    "description": (
                        "When true, match charted tiles whose name contains "
                        "'water' (same heuristic as inspect_terrain flags.water). "
                        "Omit when unused; false is rejected."
                    ),
                },
                "max_radius": {
                    "type": "number",
                    "description": "Search budget in tiles (default 256, max 1024).",
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "find_patches",
        "description": (
            "Charted macro map overview: cluster ore patches (kind=resources, "
            "default), water bodies (kind=water), or player factory clusters "
            "(kind=factory) across force-player explored chunks. Every scanned "
            "chunk is gated via agent.is_chunk_explored BEFORE engine "
            "queries — "
            "uncharted strictly hidden; nearest-first chunk scan capped at 400 "
            "(scan_truncated when more explored chunks exist); WATER_TILE_CAP "
            "20000 clean stop. Clusters: resources — name/total_amount/"
            "tile_count/bbox/centroid/nearest_tile/distance/bearing (optional "
            "resource_name filter); water — tile_count/bbox/centroid/"
            "nearest_tile/distance/bearing; factory — entity_count/"
            "top_entities (top 5 {name,count})/bbox/centroid/"
            "nearest_entity/distance/bearing "
            "+ optional ghost_count (ghosts counted, not clustered). "
            "Sorted distance asc; truncated when > limit. Distinct from "
            "find_nearest (single hit) and observe (local ≤64)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {
                    "type": "string",
                    "enum": ["resources", "water", "factory"],
                    "description": "Cluster kind (default resources).",
                },
                "resource_name": {
                    **_STRING_OR_STRING_ARRAY,
                    "description": (
                        "Resource prototype name filter (string or short "
                        "array) "
                        "— kind=resources only; passing with other kinds is "
                        "rejected."
                    ),
                },
                "x": {
                    "type": "number",
                    "description": (
                        "Origin x (provide both x and y, or omit both to "
                        "origin on the agent character; fallback 0,0)."
                    ),
                },
                "y": {
                    "type": "number",
                    "description": "Origin y (must pair with x).",
                },
                "max_radius": {
                    "type": "number",
                    "description": (
                        "Search radius in tiles (default 256, max 512)."
                    ),
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 30,
                    "description": (
                        "Max clusters returned (default 20, max 30)."
                    ),
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "get_factory_overview",
        "description": (
            "Whole-surface functional zone overview (#822): cluster "
            "force-player non-ghost functional buildings (assemblers/"
            "furnaces/drills/labs/power/storage/turrets/…) into spatial "
            "zones — each zone: bbox/center/entity_count/machines + sparse "
            "recipes (entity_runtime recipe), problems (non-healthy "
            "entity_status counts), nearby player chart tags (agent blip "
            "excluded). Optional recipe/entity/status filters + "
            "cluster_radius (default 28, clamped 8-128). Self-knowledge "
            "force='player' scan — player-built entities only, no "
            "terrain/resource reads, no per-chunk FoW gating (unlike "
            "find_patches); ENTITY_SCAN_CAP 5000 / ZONES_CAP 40 / totals "
            "top-24 → truncated flags; never spawns. Complementary, not "
            "duplicative: local/nearby coarse factory clusters → "
            "find_patches(kind=factory) (charted-only, radius-capped); "
            "whole-surface functional overview (where is recipe X made / "
            "which sub-factory is stalled) → this."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
                "recipe": {
                    "type": "string",
                    "description": (
                        "Filter to buildings currently configured with "
                        "this recipe (crafting machines via get_recipe; "
                        "furnaces smelting it)."
                    ),
                },
                "entity": {
                    "type": "string",
                    "description": (
                        "Filter to this exact entity prototype name "
                        "(queries the name directly instead of the "
                        "functional type list)."
                    ),
                },
                "status": {
                    "type": "string",
                    "description": (
                        "Filter to buildings whose entity_status name "
                        "equals this (e.g. no_power, no_fuel, "
                        "no_ingredients, full_output, no_recipe)."
                    ),
                },
                "cluster_radius": {
                    "type": "number",
                    "description": (
                        "Zone merge radius in tiles (default 28, "
                        "clamped 8-128)."
                    ),
                },
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "idempotentHint": True},
    },
    {
        "name": "ore_patch_details",
        "description": (
            "Single charted ore patch deep readout: flood-fill the connected "
            "resource patch from (x, y) in one Lua call — exact name/"
            "resource_category/mining_time (seconds at speed 1; plus "
            "required_fluid/fluid_amount when the resource needs mining fluid)/"
            "total_amount/tile_count/min_amount/max_amount/"
            "bbox/centroid/touches_fog/truncated. FoW-honest: the seed must "
            "sit on a charted resource (uncharted seed → found:false "
            "charted:false; charted empty tile → found:false charted:true); "
            "every neighbor chunk is gated via agent.is_chunk_explored BEFORE "
            "engine queries — uncharted strictly hidden, fog-bounded patches "
            "report touches_fog:true. Solid ores: 8-connected tile BFS with "
            "chunk-cached loads (TILE_CAP 2000 / CHUNK_CAP 64 → truncated). "
            "Fluid resources (crude-oil): spot clusters within a 12-tile link "
            "radius over a bounded window; tile_count counts spots. "
            "include_coords:true adds row_runs [{y,x_min,x_max}] (solid, cap "
            "200) or spots [{x,y,amount}] (fluid, cap 400) + "
            "coords_truncated. Complements find_patches (macro overview of "
            "ALL charted patches) and find_nearest (single nearest hit)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {
                    "type": "number",
                    "description": (
                        "Seed x on (or within ~0.6 tiles of) a charted "
                        "resource tile."
                    ),
                },
                "y": {
                    "type": "number",
                    "description": "Seed y (must pair with x).",
                },
                "include_coords": {
                    "type": "boolean",
                    "description": (
                        "Include row_runs (solid ores) / spots (fluid "
                        "resources) tile coords (default false; capped — "
                        "coords_truncated when exceeded)."
                    ),
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "trace_network",
        "description": (
            "One-call connected network trace from a seed, dispatched by "
            "entity type. kind='fluid' (pipe/fluid-bearing seeds): bounded "
            "BFS over (entity, fluidbox_index) states (NODE_CAP 500 → "
            "truncated) returning segment bbox/entity_count/pipe_count, "
            "non-pipe endpoints[] (unit_number/name/type/position/"
            "fluidbox_index + production_type/filter; live fluid "
            "{name,amount,temperature?} on visible nodes only; ENDPOINT_CAP "
            "60 → endpoints_truncated), open unconnected_ports[] "
            "(connection without engine target; PORT_CAP 40 → "
            "unconnected_ports_truncated), and a fluid summary when any "
            "node is visible (2.1 segment APIs, per-entity sum fallback; "
            "omitted when dry or all-charted). kind='belt' "
            "(transport-belt/underground-belt/splitter/loader seeds, #786): "
            "bounded BFS over belt_neighbours + underground_belt_neighbour "
            "pairs (NODE_CAP 500 → truncated) returning belt_count/bbox + "
            "heads/tails/open_ends (dead-ended tails; cap 20) + "
            "splitters/undergrounds (cap 40) + feeders/consumers matched by "
            "drop/pickup position tile over the bbox+3 area "
            "(mining-drill/inserter; ENDPOINT_CAP 60 → "
            "feeders_truncated/consumers_truncated; source/target machine "
            "refs on visible rows only) + aggregated contents.total from "
            "visible transport lines. FoW-honest 3-tier agent.chunk_"
            "visibility: uncharted seed → error uncharted; fogged nodes → "
            "touches_fog (never traversed); charted-only → static topology "
            "+ partial_visibility, no live fluid/contents. fluidbox_index "
            "selects the fluid seed box (boiler water=1 vs steam=2; default "
            "1; ignored for belt seeds). Read-only, find-only — never "
            "spawns. Diagnoses dry boilers, 1-tile-off pipe joins, tank "
            "levels, dead-ended belt runs, and missing feeders/consumers "
            "without paging observe."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {
                    "type": "number",
                    "description": (
                        "Seed x on a charted/visible pipe, fluid-bearing "
                        "entity, or belt-family entity."
                    ),
                },
                "y": {
                    "type": "number",
                    "description": "Seed y (must pair with x).",
                },
                "name": {
                    "type": "string",
                    "description": (
                        "Optional entity prototype name filter when multiple "
                        "entities are near (x, y)."
                    ),
                },
                "fluidbox_index": {
                    "type": "integer",
                    "minimum": 1,
                    "description": (
                        "Seed fluidbox on multi-fluidbox machines (boiler "
                        "water=1 vs steam=2; default 1; fluid seeds only — "
                        "ignored for belt kinds)."
                    ),
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "place_preview",
        "description": (
            "Show valid placement sites (vanilla green-box spirit) — happy path is "
            "a bounded scan of valid {x,y,direction} hits around a focus (radius>0, "
            "max 16; cap 20 nearest-first), especially for multi-site greens like "
            "offshore-pump (and Space Age thruster). Engine can_place_entity with "
            "manual build_check_type; explored-only for every candidate — fog never "
            "peeks the engine. radius 0 = secondary single-point checks[] with "
            "optional reason on charted placeable:false (character on footprint / "
            "occupied by … / water / cliff / terrain; omit when unclassified; "
            "fog stays reason-less). Scan omits reasons. "
            "directions=cardinals sweeps N/E/S/W (mutually exclusive with direction). "
            "Charted rows add snapped bounds + projected ports (#733): "
            "snapped_position, bounding_box, drop/pickup_position + would_drop_on/"
            "would_pickup_from, fluid_ports, drill would_cover_resources; "
            "omitted on fog / uncharted. "
            "cover_tile/drop_at {x,y} scan filters: keep candidates whose "
            "bounding_box covers the tile (point or [floor,floor+1) overlap) / "
            "whose projected drop tile matches — e.g. a furnace/belt site that "
            "catches a drill's drop_position. "
            "Does not check inventory or build_distance — green ≠ place will succeed. "
            "Placeability only: does not vacuum ground piles (vacuum is on place "
            "success). Compose inspect_terrain → place_preview → move/place. "
            "Inserters near train stops use wagon-position preview "
            "(not pump multi-site greens)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Entity prototype name (e.g. offshore-pump).",
                },
                "x": {"type": "number", "description": "Check center / scan origin x."},
                "y": {"type": "number", "description": "Check center / scan origin y."},
                "direction": {
                    "type": "string",
                    "description": (
                        "Factorio 2.1 defines.direction name (default north). "
                        "Mutually exclusive with directions=cardinals."
                    ),
                    "enum": list(PLACE_DIRECTION_NAMES),
                },
                "directions": {
                    "type": "string",
                    "description": (
                        "Omit, or 'cardinals' for N/E/S/W sweep "
                        "(mutually exclusive with direction)."
                    ),
                    "enum": ["cardinals"],
                },
                "radius": {
                    "type": "number",
                    "description": (
                        "0 (default) = single-point; >0 = scan radius in tiles "
                        "(max 16)."
                    ),
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
                "force": {
                    "type": "string",
                    "description": "Would-be entity owner force (default player).",
                },
                "cover_tile": {
                    "type": "object",
                    "properties": {
                        "x": {"type": "number"},
                        "y": {"type": "number"},
                    },
                    "required": ["x", "y"],
                    "additionalProperties": False,
                    "description": (
                        "Filter: keep candidates whose bounding_box covers this "
                        "tile ([floor,floor+1) overlap). E.g. a "
                        "drill's drop_position finds a furnace/chest catch site."
                    ),
                },
                "drop_at": {
                    "type": "object",
                    "properties": {
                        "x": {"type": "number"},
                        "y": {"type": "number"},
                    },
                    "required": ["x", "y"],
                    "additionalProperties": False,
                    "description": (
                        "Filter: keep candidates whose projected drop tile "
                        "(floor x, floor y) matches this target. E.g. "
                        "drop_at=chest tile finds an inserter dropping onto it."
                    ),
                },
            },
            "required": ["name", "x", "y"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "move",
        "description": (
            "Walk the agent character to (x, y) via pathfinder + walking_state "
            "(AAI-style; no travel teleport). Ensures goal-chunk generation with FoW "
            "frontier expand (#604); before request_path also generates a start→goal "
            "chunk corridor (Bresenham + lateral 0–1; soft-fail; no corridor chart — "
            "#627) so long fog legs can path. Rejects invalid destinations sync "
            "(water/cliff/void/occupied exact goals → invalid destination; rare "
            "post-ensure gen failure) before pathing. Distance <1 tile → sync "
            "status=arrived with reason=already_there (no path / no micro-walk). "
            "Distance ≥1 tile must path (1-tile floor #508); settle within "
            "PATH_GOAL_RADIUS=0.5 of goal (#633). Else status=moving; overlap "
            "other work or call wait(until=move), then read its "
            "agent.position / last_error "
            "(unreachable / unreachable (cliffs) / stuck / stuck (tree|rock|"
            "cliffs|<name>) async after accept). Walk stuck gate may name a "
            "nearby collider (#642; type priority tree>rock>cliff>other; bare "
            "stuck when none) — not a running_speed change. Cliff-pocket path "
            "fail near type=cliff entities → last_error='unreachable (cliffs)' "
            "and at most one bounded walk escape to a standable tile outside "
            "the local cliff cluster (#630; distinct from stuck (cliffs); no "
            "travel teleport; #626 ≤2-tile unstick unchanged). "
            "For displacement (step off footprint), aim ≥1 (often ≥2) away. "
            f"Vanilla running_speed {CHARACTER_RUNNING_SPEED_TILES_PER_TICK} "
            f"tiles/tick ≈ {CHARACTER_RUNNING_SPEED_TILES_PER_SECOND_60UPS:g} "
            "tiles/s @ 60 UPS (path tiles / exoskeleton modify; do not treat "
            "0.15 as tiles/s). Cancels in-flight walk or mine only after the "
            "goal validates; after cancel, ensures a pathable start "
            "(≤2-tile micro-unstick) before re-path (#626). Compose move then "
            "place/mine when in range; prefer inspect_terrain for water."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Goal x coordinate."},
                "y": {"type": "number", "description": "Goal y coordinate."},
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_craft_queue",
        "description": (
            "Full crafting queue for the mod-managed agent character "
            "(every entry with index/recipe/count/prerequisite; not the capped "
            "get_state.agent.crafting_queue snippet). Does not spawn the character."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "chat",
        "description": (
            "Post an intentional message into the Factorio chat console for all "
            "connected players (game.print via factogent.announce). Prints as "
            "[Clanker] <message>, length-capped (UTF-8 bytes); independent of "
            "FACTOGENT_ANNOUNCE. Use for short status or answers to humans — never "
            "secrets, PII, RCON, or host paths. Avoid apostrophes (') — RCON arg "
            "encoding rejects them as invalid arguments (#200). Distinct from "
            "automatic [factogent] tool telemetry (#262)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "message": {
                    "type": "string",
                    "description": "Short chat text (prefixed with [Clanker] if missing).",
                },
            },
            "required": ["message"],
            "additionalProperties": False,
        },
    },
    {
        "name": "map_tag",
        "description": (
            "Persistent in-save Factorio chart tags — named map bookmarks "
            "stored in the save itself (set/delete/list; #823). set: finite "
            "x/y + non-empty text (trimmed, ≤80 UTF-8 bytes) on an "
            "ENGINE-charted chunk (official add_chart_tag rule; uncharted → "
            "error, never charts fog). Headless zero-player forces never "
            "complete the engine chart scan (#468), so set needs a connected "
            "client (join-and-watch); list/delete are save reads and work "
            "headless. Optional icon = item/fluid/virtual-signal prototype "
            "name (unknown → error). Always-create: repeated set yields "
            "duplicate tags — move/rename = delete then set. list: "
            "tag_number-ascending rows {tag_number, position, text, icon?}, "
            "agent blip excluded, TAGS_CAP=100 → truncated. delete: "
            "positive-integer tag_number (agent blip refused; absent → "
            "unknown tag). Never spawns the character; force player."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["set", "delete", "list"],
                    "description": (
                        "Required: set (create tag), delete (by tag_number), "
                        "list (surface tags, agent blip excluded)."
                    ),
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
                "x": {
                    "type": "number",
                    "description": "Tag x (set; finite).",
                },
                "y": {
                    "type": "number",
                    "description": "Tag y (set; finite; must pair with x).",
                },
                "text": {
                    "type": "string",
                    "description": (
                        "Tag text (set; required, trimmed, ≤80 chars)."
                    ),
                },
                "icon": {
                    "type": "string",
                    "description": (
                        "Optional icon prototype name (set; resolved "
                        "against item/fluid/virtual_signal)."
                    ),
                },
                "tag_number": {
                    "type": "number",
                    "description": (
                        "Tag id (delete; required, positive integer)."
                    ),
                },
            },
            "required": ["action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "wait",
        "description": (
            "Wait inside the MCP server until the agent settles (#981), "
            "replacing get_state polling loops. until: move (walking done), "
            "mine (walking and mining done, covers nested mine.move), craft "
            "(crafting_queue empty), idle (default; all three done), or "
            "seconds (fixed pause). Returns {ok, tick, until, reason, "
            "waited_s, ticks_elapsed, polls, agent}. reason=completed; "
            "error (agent.last_error after move/mine/idle, or the character "
            "vanished mid-wait); timeout (call wait again if still "
            "progressing). last_error persists until the next accepted move "
            "or mine, so read agent.last_error with reason. ticks_elapsed=0 "
            "after an actual wait (waited_s >= 1) suggests a paused game; "
            "0 is normal on an immediate return or a very short timer. "
            "No character yet: immediate completed with agent=null. "
            "Read-only; never spawns. Max 45 s per call."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "until": {
                    "type": "string",
                    "enum": ["move", "mine", "craft", "idle", "seconds"],
                    "description": "Condition to wait for (default idle).",
                },
                "seconds": {
                    "type": "number",
                    "exclusiveMinimum": 0,
                    "maximum": 45,
                    "description": (
                        "Pause length in seconds; required for, and only "
                        "valid with, until=seconds."
                    ),
                },
                "timeout_s": {
                    "type": "number",
                    "minimum": 1,
                    "maximum": 45,
                    "description": (
                        "Max wait in seconds for move/mine/craft/idle "
                        "(default 30); not valid with until=seconds."
                    ),
                },
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "idempotentHint": True},
    },
    {
        "name": "capture_blueprint",
        "description": (
            "Capture an explored in-world bounding box into a native "
            "Factorio 2.1 blueprint string (#96). Read-only, find-only "
            "(never spawns); every chunk overlapping the box must be "
            "explored (uncharted -> error). Box is normalized "
            "(min <= max); degenerate (zero width/height) or oversized "
            "(> 4096 tiles) boxes are rejected. Returns the standard "
            "0eNr... blueprint_string (<= 15872 bytes) plus a compact "
            "summary: width/height, entity_count, tile_count, entities "
            "{name: count}, optional tiles / recipes / cost_to_build "
            "BOM {item: count} / label. Store captured strings in "
            "player ai-memory layouts/<slug>.md for the RSI loop — "
            "never in the character backpack (no blueprint books in "
            "v0). Errors: bad arguments, unknown surface, unknown "
            "force, uncharted, empty blueprint, blueprint too large."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x1": {"type": "number", "description": "Box corner x1."},
                "y1": {"type": "number", "description": "Box corner y1."},
                "x2": {"type": "number", "description": "Box corner x2."},
                "y2": {"type": "number", "description": "Box corner y2."},
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
                "force": {
                    "type": "string",
                    "description": "Force name (default player).",
                },
                "include_tiles": {
                    "type": "boolean",
                    "description": (
                        "Always include blueprintable tiles (default "
                        "false)."
                    ),
                },
                "include_modules": {
                    "type": "boolean",
                    "description": "Include modules (default true).",
                },
                "include_station_names": {
                    "type": "boolean",
                    "description": "Include train stop names (default false).",
                },
                "label": {
                    "type": "string",
                    "description": (
                        "Optional blueprint label (trimmed, <= 80 bytes, "
                        "no apostrophes)."
                    ),
                },
            },
            "required": ["x1", "y1", "x2", "y2"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "place_blueprint",
        "description": (
            "Stamp a captured 0eNr... blueprint string as GHOSTS ONLY "
            "(#96): defines.build_mode.normal — zero free entities, zero "
            "force-build, no deconstruction markers. Import runs through "
            "a temporary script inventory (character backpack untouched); "
            "no build_distance, character presence, or items required "
            "(cross-surface map-view ghost stamping OK). Charted-only FoW "
            "gate on the rotated bounding box (uncharted -> error). "
            "direction is cardinal-only (north/east/south/west; default "
            "north; 16-way directions rejected). Blueprint strings over "
            "15872 bytes or non-base64 payloads are rejected. Returns "
            "entity_ghosts / tile_ghosts / total_ghosts / ghost_counts / "
            "stamped world bbox / cost_to_build BOM, or a clear collision "
            "error (cannot place blueprint: blocked by <name> at (x,y)), "
            "or already_present when every site holds an identical "
            "entity. Ghosts are NOT finished buildings — revive by hand "
            "with build_ghosts (pre-bot) or let construction robots "
            "build once unlocked. Errors: bad arguments, invalid "
            "blueprint string, not a blueprint, empty blueprint, "
            "uncharted, cannot place blueprint: …."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "blueprint_string": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": BLUEPRINT_STRING_MAX_BYTES,
                    "description": (
                        "Native blueprint string (0eNr...; base64-ish, "
                        "cap 15872 bytes)."
                    ),
                },
                "x": {"type": "number", "description": "Anchor x."},
                "y": {"type": "number", "description": "Anchor y."},
                "direction": {
                    "type": "string",
                    "enum": ["north", "east", "south", "west"],
                    "description": (
                        "Cardinal stamp direction (default north). "
                        "16-way directions are rejected."
                    ),
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
                "force": {
                    "type": "string",
                    "description": "Force name (default player).",
                },
            },
            "required": ["blueprint_string", "x", "y"],
            "additionalProperties": False,
        },
    },
    {
        "name": "build_ghosts",
        "description": (
            "Early-game pre-bot construction (#96): revive entity and "
            "tile ghosts within normal character build_distance by "
            "spending REAL items from character main inventory (the "
            "authentic left-click-over-ghosts equivalent — zero cheat; "
            "no update_connections). Omit x/y to center on the agent "
            "character; radius default 10 (min 1, clamped max 16); "
            "optional name filter (ghost_name, e.g. transport-belt). "
            "Ghost item costs resolve from ghost_prototype "
            "items_to_place_this (place_item_for_entity fallback); "
            "missing items are tallied, not spent; failed revivals "
            "refund. After ghost revival, fulfills in-reach "
            "to_be_upgraded() entities via get_upgrade_target + "
            "apply_upgrade(nil, inv), including underground-belt pairs "
            "(underground_belt_neighbour; spend 2 when a partner "
            "exists). Once construction robots unlock, bots build "
            "stamped ghosts and queued upgrades automatically — this "
            "is the pre-bot path. "
            "Returns built_count / built_entities / built_tiles / "
            "built{name: count}? / missing_items_count / missing_items? "
            "/ out_of_range_count / blocked_count / remaining_ghosts / "
            "upgraded_count? / upgraded{name: count}? / "
            "remaining_upgrades?. "
            "Errors: bad arguments, unknown surface, unknown force, "
            "character on different surface."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {
                    "type": "number",
                    "description": (
                        "Center x (provide both x and y, or omit both "
                        "to center on the agent character)."
                    ),
                },
                "y": {
                    "type": "number",
                    "description": "Center y (must pair with x).",
                },
                "radius": {
                    "type": "number",
                    "description": (
                        "Scan radius in tiles (default 10, min 1, "
                        "clamped max 16)."
                    ),
                },
                "name": {
                    "type": "string",
                    "description": (
                        "Optional ghost_name filter (e.g. transport-belt)."
                    ),
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
                "force": {
                    "type": "string",
                    "description": "Force name (default player).",
                },
            },
            "additionalProperties": False,
        },
    },
]
