"""Shared constants for the Factorio MCP server."""

from __future__ import annotations

from typing import Any

SUPPORTED_PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
DEFAULT_PROTOCOL_VERSION = "2025-11-25"
SERVER_INFO = {"name": "factorio-mcp", "version": "0.3.127"}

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
        "Factorio MCP over local RCON on the orphan character. Place x,y is "
        "the entity-center aim (odd footprints prefer n.5; even prefer "
        "integers). Trust live MCP state over memory or achievements. Spatial "
        "reads by scale: Macro (find_patches surveys charted "
        "ore/water/factory clusters; find_nearest is the single nearest hit; "
        "ore_patch_details; get_factory_overview) -> Local 2D (observe_map "
        "default + tile_counts; prefer over deprecated inspect_terrain; "
        "cliffs are entities, type=cliff) -> Local structured "
        "(observe_counts, observe) -> Single entity (get_entity; "
        "get_entity_inventory Deprecated; charted fog -> not visible) -> "
        "Pre-build (place_preview; green != items+reach). trace_network "
        "follows connected pipes and belts. observe / observe_counts / "
        "get_entity use 3-tier FoW. Call wait instead of polling get_state; "
        "move, mine, and craft return at once. Labs: get_research / "
        "set_research; feed lab_input with insert inventory=input. set_recipe "
        "on assembling-machine. rotate / flip after place. get_item exposes "
        "orientation, fluid_ports_by_direction, move_speed, machine_stats. "
        "get_production_stats and get_milestones are read-only progress. "
        "Writes: place, place_line, place_tiles, insert, take, mine, "
        "pickup_items, craft, map_tag, chat. Blueprints: capture_blueprint, "
        "place_blueprint, build_ghosts. Every ok reply includes tick (60 "
        "ticks = 1s)."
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
    "x": {"type": "number", "description": "Target x."},
    "y": {"type": "number", "description": "Target y."},
    "item": {"type": "string", "description": "Item prototype name."},
    "inventory": {
        "type": "string",
        "description": "Inventory key: fuel, input, or output.",
        "enum": ["fuel", "input", "output"],
    },
    "name": {
        "type": "string",
        "description": "Optional entity name filter.",
    },
    "surface": {
        "type": "string",
        "description": "Surface (default nauvis).",
    },
}

_ENTITY_INV_INSERT_PROPERTIES: dict[str, Any] = {
    **_ENTITY_INV_WRITE_BASE,
    "count": {
        "type": "integer",
        "minimum": 1,
        "maximum": 1000,
        "description": (
                "Items to move (max 1000). Omit to fill the machine to capacity from "
                "character main; remainder stays in hand."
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
                "Items to move (max 1000). Omit to take all available of that item in "
                "the targeted inventory (capped at 1000)."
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
    "x": {"type": "number", "description": "Center x."},
    "y": {"type": "number", "description": "Center y."},
    "radius": {
        "type": "number",
        "description": "Scan radius in tiles (default 16, max 64).",
    },
    "surface": {
        "type": "string",
        "description": "Surface (default nauvis).",
    },
    "type": {
        **_STRING_OR_STRING_ARRAY,
        "description": (
                "Entity type(s). Use type=tree for living trees; type=cliff for "
                "cliffs (usually neutral — do not force=player)."
        ),
    },
    "name": {
        **_STRING_OR_STRING_ARRAY,
        "description": (
                "Exact prototype name(s). no entity named tree — use type=tree. "
                "Cliffs: type=cliff, not name=cliff."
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
            "RCON ping. Success JSON: ok=pong, mcp_version (running "
            "SERVER_INFO.version), mod_version, factorio_version, plus seed and "
            "seed_source. RCON down still succeeds with mcp_version and "
            'rcon="not connected".'
        ),
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "get_state",
        "description": (
            "Compact live game state. surfaces[] lists each surface and "
            "player-force building count. Optional agent inventory slot summary "
            "{slots, free_slots, distinct}, capped crafting_queue/mining, and "
            "live stats mining_speed, crafting_speed, "
            "running_speed_tiles_per_sec, reach_distance, resource_reach_distance "
            "when the character exists."
        ),
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "get_inventory",
        "description": (
            "Full uncapped character inventories (main, guns, ammo, armor, "
            "trash). SoT for held items; get_state.agent.inventory is only a slot "
            "summary. Does not spawn the character."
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
            "get_entity: unified single-entity inspect (layout + live runtime + "
            "inventories incl. module). 3-tier FoW; never spawns; no hand-reach. "
            "Uncharted → uncharted; charted fog → static row; visible → full "
            "payload incl. recipe_rates, shared_probability, sparse own quality, "
            "electric_network_id (LuaElectricSubNetwork.id + 1), "
            "max_production_w, sparse connections and fluid_connections. Aim on a "
            "building's tiles picks that building. A nearer vehicle, robot, rock, "
            "land mine or pile can still win or block: pass `name`, and check "
            "`name` in the reply."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Aim x."},
                "y": {"type": "number", "description": "Aim y."},
                "name": {
                    "type": "string",
                    "description": "Optional entity name filter.",
                },
                "surface": {
                    "type": "string",
                    "description": "Surface (default nauvis).",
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
            "Deprecated — use get_entity. Live-visible inventories only "
            "(5x5 window or engine vision; uncharted seed → uncharted; charted "
            "fog → not visible). Aim on a building's tiles picks "
            "that building. A nearer vehicle, robot, rock, land mine or pile "
            "can still win or block: pass `name`, and check `name` in the "
            "reply. "
            "On `no "
            "entity (nearest: X)`, retry with `name` set to the machine "
            "you want. "
            "If X is what you were aiming at, it has no fuel/input/output "
            "inventory, so a retry cannot help."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Target x."},
                "y": {"type": "number", "description": "Target y."},
                "name": {
                    "type": "string",
                    "description": "Optional entity name filter.",
                },
                "surface": {
                    "type": "string",
                    "description": "Surface (default nauvis).",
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
            "Cheap area aggregates: matched counts, status_counts (visible only), "
            "optional ghost/resource tallies. 3-tier FoW. No entity rows — use "
            "observe for positions."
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
            "Filtered paginated area detail with 3-tier FoW (visibility='charted' "
            "omits live status/health/belt_contents/fluids/piles/moving enemies). "
            "Rows include unit_number, recipe, drop_position, pickup_position, "
            "drop_target, drop_target_kind, belt_neighbours, tile_width, "
            "target_position, filter, flow_direction, stack, move_speed, "
            "belt_contents via get_transport_line. Page until has_more and "
            "resource_has_more are false."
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
            "Place one entity, spending the matching item. Within build_distance "
            "10 else out of range — compose move first, stand off the footprint. "
            "Success vacuums covered piles into main and returns bounding_box, "
            "drop_target, belt_neighbours. Rejects: cannot place: character on "
            "footprint / occupied by <name> / water|cliff|terrain / "
            "no resource in mining area. Optional "
            "fast_replace upgrades a compatible occupant."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Entity prototype name."},
                "x": {"type": "number", "description": "x."},
                "y": {"type": "number", "description": "y."},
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
                    "description": "Surface (default nauvis).",
                },
                "force": {
                    "type": "string",
                    "description": "Force (default player).",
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
            "Axis-aligned line place from (x1,y1) to (x2,y2), max 50 sites. Same "
            "place invariants (reach, inventory, vacuum). Omit direction to infer "
            "belt travel / straight-rail orientation. Partial progress on "
            "blockers."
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
                    "description": "Surface (default nauvis).",
                },
                "force": {
                    "type": "string",
                    "description": "Force (default player).",
                },
            },
            "required": ["name", "x1", "y1", "x2", "y2"],
            "additionalProperties": False,
        },
    },
    {
        "name": "place_tiles",
        "description": (
            "Place a tile item across an inclusive rectangle, max 100 tiles. "
            "Reach per tile center; missing items stop with partial progress. "
            "Collision rules enforced; replaced minable tiles refund. Compose "
            "move first."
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
                    "description": "Surface (default nauvis).",
                },
                "force": {
                    "type": "string",
                    "description": "Force (default player).",
                },
            },
            "required": ["name", "x1", "y1", "x2", "y2"],
            "additionalProperties": False,
        },
    },
    {
        "name": "insert",
        "description": (
            "Insert items from character main into a reachable machine (reach "
            "10). Uncharted seed → uncharted. Omit count to fill the "
            "machine to "
            "capacity; remainder stays. Explicit count is all-or-nothing. "
            "Crafter output is take-only. Aim on a building's tiles "
            "picks that building. A nearer vehicle, robot, rock, land mine or "
            "pile can still win or block: pass "
            "`name`, and check `name` in the reply. On `no entity (nearest: X)`, "
            "retry with `name` set to the machine you want. If X is what "
            "you were aiming at, it has no fuel/input/output inventory, so a "
            "retry cannot help."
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
            "Take items from a reachable machine inventory into character main "
            "(reach 10). Uncharted seed → uncharted. Omit count to take all "
            "available (capped at 1000). ground piles use "
            "pickup_items, not take. Aim on a building's tiles picks that "
            "building. A nearer vehicle, robot, rock, land mine or pile can "
            "still win or block: pass `name`, and check `name` in the "
            "reply. On `no entity (nearest: X)`, retry with `name` set to the "
            "machine you want. If X is what you were aiming at, it has no "
            "fuel/input/output inventory, so a retry cannot help."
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
            "Time-gated mine of one entity at (x,y): resources, trees, "
            "item-on-ground piles, and placed minable buildings "
            "(building-deconstruct / pickup; no separate tool). Prefer "
            "pickup_items for loose piles. duration default 10 (tree-safe gate; "
            "floors to 10; max 30). Do not remine *-stump. Reach ≈2.7 for "
            "ore/trees/rocks; 10 for buildings/piles; else out of range — compose "
            "move. Blocked piles → blocked by entity. Aim on a building's tiles "
            "picks that building. Uses unit_number. Optional name must be a real "
            "prototype, not type id tree."
               ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Mine target x coordinate."},
                "y": {"type": "number", "description": "Mine target y coordinate."},
                "name": {
                    "type": "string",
                    "description": (
                            "Optional entity/resource prototype (not a type id; e.g. tree-07)."
                    ),
                },
                "surface": {
                    "type": "string",
                    "description": "Surface (default nauvis).",
                },
                "duration": {
                    "type": "number",
                    "default": 10,
                    "description": (
                            "Seconds (default 10 = tree-safe gate, not wall-clock fell time; "
                            "trees floor to 10; max 30)."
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
            "F-like collect of loose piles near the character "
            "(item_pickup_distance ≈1). No aim. remaining = piles still in "
            "radius. Compose move first."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "surface": {
                    "type": "string",
                    "description": "Surface (default nauvis).",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "craft",
        "description": (
            "Queue character crafts via begin_crafting (real time and "
            "ingredients). Returns at once; settle with wait until=craft. "
            "count default 1, max 50."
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
                    "description": "Surface (default nauvis).",
                },
            },
            "required": ["recipe"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_research",
        "description": (
            "List technologies. filter "
            "current/queued/locked/researched/available. path_to plans "
            "missing_prerequisites + total_science_cost + blocking_triggers "
            "(exclusive with name). Browse filters "
            "search/unlocks/available_packs. Rows include prerequisites, "
            "science_cost, sparse unlocks_recipes/other_effects/successors, "
            "level/max_level. Omitted limit with locked caps at 50 + truncated."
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
            "Browse item/fluid prototypes (need a selector). Exact name returns "
            "full rows: recipes with energy and crafted_in, "
            "collision_box/selection_box, tile_width, orientation "
            "(fluid_ports_by_direction, inserter, belt, electric_pole "
            "maximum_wire_distance), move_speed "
            "(walking_speed_modifier/movement_bonus), fuel (value_j/value_mj), "
            "machine_stats (belt_items_per_sec, module_slots, energy), module, "
            "mining. Browse rows are compact. Not live craftable counts."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {
                    "description": (
                            "Exact item/fluid id, or a short array (max 10) for batch lookup."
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
                        "Case-insensitive plain substring of the item name."
                    ),
                },
                "filter": {
                    "description": (
                            "AND filter tokens: unlocked, locked, placeable, hand-craftable, "
                            "fuel, mineable, module, fluid."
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
                        "Prototype type filter."
                    ),
                },
                "entity_type": {
                    **_STRING_OR_STRING_ARRAY,
                    "description": (
                            "place_result.type filter (e.g. 'mining-drill', 'assembling-machine', "
                            "'furnace', 'transport-belt'; string or short array, OR within key)."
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
                            "Full vs compact rows. Default true with name, false in browse."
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
            "Live produced_per_sec/consumed_per_sec plus totals. window "
            "5s/1m/10m/1h. Filter name/type/prefix. An explicit name always "
            "returns requested items even at zero flow. Does not spawn."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {
                    **_STRING_OR_STRING_ARRAY,
                    "description": (
                            "Exact item prototype id(s). Requested items always return, even at "
                            "zero flow."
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
                            "Keep all-zero rows (default false). Ignored when name is set — "
                            "requested items always return."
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
            "Square-1 quest DAG spawn..victory, read-only vs live stats + "
            "entities. Sticky recommended + summary. filter "
            "available/done/locked/all; id= one quest; path_to= remaining chain. "
            "Science quests need produced AND consumed. Rate gates use max(live "
            "1m, peak_1m)."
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
            "Manage force research queue (no researched=true cheats). action "
            "queue (default)/prioritize/cancel/clear. Feed labs with insert "
            "inventory=input; poll get_research."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["queue", "prioritize", "cancel", "clear"],
                    "description": (
                            "queue (default), prioritize, cancel, or clear. queue appends; "
                            "prioritize moves name to the front."
                    ),
                },
                "name": {
                    "type": "string",
                    "description": (
                            "Technology id. Required for queue/prioritize; optional for cancel."
                    ),
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "set_recipe",
        "description": (
            'Set or clear an assembling-machine recipe (omit/"" clears). Furnaces '
            "stay auto-recipe via insert. Reach 10. Uncharted seed → "
            "uncharted. "
            "Aim on a building's tiles picks that building. A nearer vehicle, "
            "robot, rock, land mine or pile can still win or block: pass "
            "`name`, and check `name` in the "
            "reply. On `no entity (nearest: X)`, retry with `name` set to the "
            "machine you want. If X is what you were aiming at, it has no "
            "fuel/input/output inventory, so a retry cannot help."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Target x."},
                "y": {"type": "number", "description": "Target y."},
                "recipe": {
                    "type": "string",
                    "description": (
                            "Recipe id to set. Omit or empty string clears the recipe."
                    ),
                },
                "name": {
                    "type": "string",
                    "description": "Optional entity name filter (e.g. assembling-machine-1).",
                },
                "surface": {
                    "type": "string",
                    "description": "Surface (default nauvis).",
                },
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
    },
    {
        "name": "rotate",
        "description": (
            "Reorient a reachable entity after place. Absolute direction or "
            "relative rotate (optional reverse). Aim on a building's tiles "
            "picks that building. Success echoes drop_target, belt_neighbours. "
            "Silent no-op → cannot rotate."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Target x."},
                "y": {"type": "number", "description": "Target y."},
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
                    "description": "Surface (default nauvis).",
                },
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
    },
    {
        "name": "flip",
        "description": (
            "Flip/mirror a reachable entity. Absolute mirroring or relative "
            "horizontal. Aim on a building's tiles picks that building. Success "
            "echoes drop_target. Silent no-op → cannot flip."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Target x."},
                "y": {"type": "number", "description": "Target y."},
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
                    "description": "Surface (default nauvis).",
                },
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
    },
    {
        "name": "observe_map",
        "description": (
            "Default local 2D charted ASCII map with rulers, tile_counts, "
            "footprints, arrows, @@ agent, oo uncovered drill drops, ?? fog. "
            "3-tier FoW. Omit x/y to center on the character. radius default 10, "
            "max 16."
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
                    "description": "Surface (default nauvis).",
                },
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "observe_schematic",
        "description": (
            "observe_schematic: opt-in PNG of the observe_map window plus a text "
            "legend for vision models. Same args/FoW as observe_map. Text-only "
            "models: prefer observe_map."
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
                    "description": "Surface (default nauvis).",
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
            "tile_counts.) Charted tile/walkability summary. cliffs are entities "
            "(type=cliff); flags.cliff + capped cliffs sample. Unexplored → empty "
            "ok payload."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Center x."},
                "y": {"type": "number", "description": "Center y."},
                "radius": {
                    "type": "number",
                    "description": "Scan radius in tiles (default 8, max 16).",
                },
                "surface": {
                    "type": "string",
                    "description": "Surface (default nauvis).",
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
            "Nearest charted entity/resource/tile from (x,y). Need "
            "name/type/resource_name/tile/water. Trees: type=tree (no entity "
            "named tree). Cliffs: type=cliff. Water: water=true or tile= — not "
            "type=water. Resource hits report charted patch total in hit.amount + "
            "hit.tile_count (Map UI); sparse touches_fog/truncated. Use "
            "ore_patch_details or find_patches for more. Empty explored area → "
            "hit omitted."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Search origin x (world tiles)."},
                "y": {"type": "number", "description": "Search origin y (world tiles)."},
                "name": {
                    **_STRING_OR_STRING_ARRAY,
                    "description": (
                            "Exact prototype name(s). no entity named tree — use type=tree. "
                            "Cliffs: type=cliff, not name=cliff."
                    ),
                },
                "type": {
                    **_STRING_OR_STRING_ARRAY,
                    "description": (
                            "Entity type(s). Use type=tree for living trees; type=cliff for "
                            "cliffs. Water tiles: water=true or tile=, not type=water."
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
                            "When true, match charted water tiles. Omit when unused; false is "
                            "rejected."
                    ),
                },
                "max_radius": {
                    "type": "number",
                    "description": "Search budget in tiles (default 256, max 1024).",
                },
                "surface": {
                    "type": "string",
                    "description": "Surface (default nauvis).",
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
            "Cluster all charted ore patches, water bodies, or factory clusters "
            "(kind=resources|water|factory). Charted-only. Compare "
            "size/richness/distance/bearing. find_nearest stays the single-hit "
            "tool."
               ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {
                    "type": "string",
                    "enum": ["resources", "water", "factory"],
                    "description": 
                                       "Cluster kind: resources, water, or factory (default resources)."
                                   ,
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
                    "description": "Surface (default nauvis).",
                },
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "get_factory_overview",
        "description": (
            "Whole-surface functional zones of player-force buildings: machines + "
            "sparse recipes/problems/tags. Filters recipe/entity/status; "
            "cluster_radius 8-128. Self-knowledge scan, no per-chunk FoW, never "
            "spawns. Local coarse clusters stay find_patches(kind=factory)."
               ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "surface": {
                    "type": "string",
                    "description": "Surface (default nauvis).",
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
                            "Filter to buildings whose entity_status name equals this."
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
            "Flood-fill one charted ore patch from (x,y): total_amount, "
            "tile_count, bbox, centroid, mining_time, optional row_runs. "
            "Uncharted seed → found:false. Fog-bounded → touches_fog."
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
                    "description": "Surface (default nauvis).",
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
            "One-call connected trace from a pipe/fluid or belt-family seed. "
            "Aim on a building's tiles picks that building. "
            "Fluid: bbox, endpoints, unconnected_ports, live fluid if visible. "
            "Belt: heads/tails/open_ends, feeders/consumers, visible contents. "
            "3-tier FoW; never spawns. fluidbox_index picks boiler water=1 vs "
            "steam=2."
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
                    "description": "Surface (default nauvis).",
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
            "Charted green-box placeability scan (can_place_entity). radius 0 = "
            "single-point with optional reason. Scan valid[] rows are snapped "
            "centers + projected ports. cover_tile/drop_at filter hits. "
            "Placeability only: does not vacuum piles (vacuum is on place). Green "
            "≠ items+reach."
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
                    "description": "Surface (default nauvis).",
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
                            "Keep candidates whose bounding_box covers this tile. A drill "
                            "drop_position finds a furnace/chest catch site."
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
                            "Keep candidates whose projected drop tile matches this target."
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
            "Walk to (x,y); no travel teleport. Ensures goal chunk with FoW "
            "expand and a start→goal chunk corridor (no corridor chart). Bad "
            "exact goals → sync invalid destination. Distance <1 → arrived + "
            "already_there; ≥1 must path and settle within PATH_GOAL_RADIUS=0.5. "
            "Async unreachable / unreachable (cliffs) (at most one walk escape) / "
            "stuck (tree|rock|cliffs|<name>). running_speed 0.15 tiles/tick ≈ 9 "
            "tiles/s — do not treat 0.15 as tiles/s. Mid-walk cancel "
            "micro-unsticks to a pathable start."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Goal x coordinate."},
                "y": {"type": "number", "description": "Goal y coordinate."},
                "surface": {
                    "type": "string",
                    "description": "Surface (default nauvis).",
                },
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_craft_queue",
        "description": (
            "Full character craft queue (index/recipe/count/prerequisite). Prefer "
            "over the capped get_state snippet. Does not spawn."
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
            "Post a short [Clanker] chat line for connected humans. Never "
            "secrets/PII/RCON. Avoid apostrophes (invalid arguments). Independent "
            "of FACTOGENT_ANNOUNCE telemetry."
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
            "In-save chart-tag bookmarks (set/delete/list). set needs an "
            "ENGINE-charted chunk; headless set fails uncharted; list/delete work "
            "headless. Always-create; move/rename = delete then set. Agent blip "
            "protected."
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
                    "description": "Surface (default nauvis).",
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
            "Block in-process until move/mine/craft/idle settle, or pause "
            "until=seconds. Use instead of polling get_state. timeout → wait "
            "again; error → read agent.last_error. Max 45 s. Read-only."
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
            "Read-only capture of an explored box into a 0eNr... blueprint string "
            "+ BOM. Store strings in player layouts/, never the backpack. "
            "Uncharted → error."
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
                    "description": "Surface (default nauvis).",
                },
                "force": {
                    "type": "string",
                    "description": "Force (default player).",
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
            "Stamp a captured string as ghosts only (build_mode.normal). Cardinal "
            "direction; charted-only; no reach/items needed. Revive with "
            "build_ghosts or construction bots."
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
                    "description": "Surface (default nauvis).",
                },
                "force": {
                    "type": "string",
                    "description": "Force (default player).",
                },
            },
            "required": ["blueprint_string", "x", "y"],
            "additionalProperties": False,
        },
    },
    {
        "name": "build_ghosts",
        "description": (
            "Pre-bot revive of ghosts within build_distance, spending real items. "
            "Also fulfills in-reach to_be_upgraded marks (underground pairs spend "
            "two). Bots take over once unlocked."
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
                    "description": "Surface (default nauvis).",
                },
                "force": {
                    "type": "string",
                    "description": "Force (default player).",
                },
            },
            "additionalProperties": False,
        },
    },
]
