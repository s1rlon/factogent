#!/usr/bin/env python3
"""Offline tests for factorio-mcp (no Factorio required)."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from typing import Any
from unittest import mock

from mcp_test_support import (
    ROOT,
    McpSession,
    free_port,
    load_factorio_version_pin,
    load_mod_info,
    load_server,
    version_pins,
)


class TestServer(unittest.TestCase):
    def test_offline_version_pins(self) -> None:
        """Single shared pin site (#240 / #673): no hardcoded literals."""
        pins = version_pins()
        self.assertRegex(pins["mod"], r"^\d+\.\d+\.\d+$")
        self.assertRegex(pins["mcp"], r"^\d+\.\d+\.\d+$")
        self.assertRegex(pins["factorio"], r"^\d+\.\d+\.\d+$")
        self.assertEqual(load_mod_info()["version"], pins["mod"])
        mod = load_server()
        self.assertEqual(mod.SERVER_INFO["version"], pins["mcp"])
        self.assertEqual(load_factorio_version_pin(), pins["factorio"])
        install_sh = (ROOT / ".cursor" / "install.sh").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            f'FACTORIO_VERSION="${{FACTORIO_VERSION:-{pins["factorio"]}}}"',
            install_sh,
        )

    def test_handshake_tools_errors(self) -> None:
        session = McpSession()
        try:
            reply = session.initialize("2025-06-18")
            self.assertEqual(reply["result"]["protocolVersion"], "2025-06-18")
            self.assertEqual(reply["result"]["capabilities"], {"tools": {}})
            self.assertEqual(reply["result"]["serverInfo"]["name"], "factorio-mcp")

            fallback = McpSession()
            try:
                self.assertEqual(
                    fallback.initialize("2099-01-01")["result"]["protocolVersion"],
                    "2025-11-25",
                )
            finally:
                fallback.close()

            session.notify("notifications/initialized")
            tools = session.request("tools/list")["result"]["tools"]
            # Tool order SoT (#135 / #229 / #258 / #293 / #253 / #582).
            self.assertEqual(
                [t["name"] for t in tools],
                [
                    "ping",
                    "get_state",
                    "get_inventory",
                    "get_entity",
                    "get_entity_inventory",
                    "observe_counts",
                    "observe",
                    "place",
                    "place_line",
                    "place_tiles",
                    "insert",
                    "take",
                    "mine",
                    "pickup_items",
                    "craft",
                    "get_research",
                    "get_item",
                    "get_production_stats",
                    "get_milestones",
                    "set_research",
                    "set_recipe",
                    "rotate",
                    "flip",
                    "observe_map",
                    "observe_schematic",
                    "inspect_terrain",
                    "find_nearest",
                    "find_patches",
                    "get_factory_overview",
                    "ore_patch_details",
                    "trace_network",
                    "place_preview",
                    "move",
                    "get_craft_queue",
                    "chat",
                    "map_tag",
                    "wait",
                    "capture_blueprint",
                    "place_blueprint",
                    "build_ghosts",
                ],
            )
            # readOnly: ping/get_state/get_inventory/get_entity/
            # get_entity_inventory/observe_counts/observe/observe_map/
            # inspect_terrain/find_nearest/find_patches/
            # get_factory_overview/ore_patch_details/
            # trace_network/place_preview/get_craft_queue/get_research/
            # get_item; writes NOT.
            tool_map = {t["name"]: t for t in tools}
            self.assertTrue(tool_map["ping"]["annotations"]["readOnlyHint"])
            self.assertTrue(tool_map["get_state"]["annotations"]["readOnlyHint"])
            self.assertTrue(tool_map["get_inventory"]["annotations"]["readOnlyHint"])
            self.assertTrue(tool_map["get_entity"]["annotations"]["readOnlyHint"])
            self.assertTrue(tool_map["get_entity_inventory"]["annotations"]["readOnlyHint"])
            self.assertTrue(tool_map["observe_counts"]["annotations"]["readOnlyHint"])
            self.assertTrue(tool_map["observe"]["annotations"]["readOnlyHint"])
            self.assertTrue(tool_map["observe_map"]["annotations"]["readOnlyHint"])
            self.assertTrue(
                tool_map["observe_schematic"]["annotations"]["readOnlyHint"]
            )
            self.assertTrue(tool_map["inspect_terrain"]["annotations"]["readOnlyHint"])
            self.assertTrue(tool_map["find_nearest"]["annotations"]["readOnlyHint"])
            self.assertTrue(
                tool_map["find_patches"]["annotations"]["readOnlyHint"]
            )
            self.assertTrue(
                tool_map["get_factory_overview"]["annotations"]["readOnlyHint"]
            )
            self.assertTrue(
                tool_map["get_factory_overview"]["annotations"][
                    "idempotentHint"
                ]
            )
            self.assertTrue(
                tool_map["ore_patch_details"]["annotations"]["readOnlyHint"]
            )
            self.assertTrue(
                tool_map["trace_network"]["annotations"]["readOnlyHint"]
            )
            self.assertTrue(tool_map["place_preview"]["annotations"]["readOnlyHint"])
            self.assertTrue(tool_map["get_craft_queue"]["annotations"]["readOnlyHint"])
            self.assertTrue(tool_map["get_research"]["annotations"]["readOnlyHint"])
            self.assertTrue(tool_map["get_item"]["annotations"]["readOnlyHint"])
            self.assertTrue(
                tool_map["get_production_stats"]["annotations"]["readOnlyHint"]
            )
            self.assertTrue(
                tool_map["get_milestones"]["annotations"]["readOnlyHint"]
            )
            self.assertTrue(
                tool_map["get_milestones"]["annotations"]["idempotentHint"]
            )
            self.assertTrue(tool_map["wait"]["annotations"]["readOnlyHint"])
            self.assertTrue(
                tool_map["capture_blueprint"]["annotations"]["readOnlyHint"]
            )
            inv_schema = tool_map["get_inventory"]["inputSchema"]
            self.assertEqual(inv_schema.get("properties"), {})
            self.assertFalse(inv_schema.get("additionalProperties", True))
            entity_inv_schema = tool_map["get_entity_inventory"]["inputSchema"]
            self.assertEqual(entity_inv_schema["required"], ["x", "y"])
            self.assertFalse(entity_inv_schema.get("additionalProperties", True))
            self.assertNotIn("inventory", entity_inv_schema["properties"])
            self.assertNotIn("module", entity_inv_schema["properties"])
            # get_entity (#771): x,y required; name/surface optional; closed.
            get_entity_schema = tool_map["get_entity"]["inputSchema"]
            self.assertEqual(get_entity_schema["required"], ["x", "y"])
            self.assertFalse(get_entity_schema.get("additionalProperties", True))
            self.assertIn("name", get_entity_schema["properties"])
            self.assertIn("surface", get_entity_schema["properties"])
            self.assertIn("get_entity", tool_map["get_entity"]["description"])
            import mcp_constants as consts
            self.assertIn("get_entity", consts.SERVER_INSTRUCTIONS)
            self.assertIn("Deprecated", tool_map["get_entity_inventory"]["description"])
            cq_schema = tool_map["get_craft_queue"]["inputSchema"]
            self.assertEqual(cq_schema.get("properties"), {})
            self.assertFalse(cq_schema.get("additionalProperties", True))
            counts_schema = tool_map["observe_counts"]["inputSchema"]
            self.assertFalse(counts_schema.get("additionalProperties", True))
            self.assertEqual(counts_schema["required"], ["x", "y"])
            self.assertNotIn("offset", counts_schema["properties"])
            self.assertNotIn("limit", counts_schema["properties"])
            for key in ("type", "name", "ghost_name", "ghost", "force", "resource_name", "status"):
                self.assertIn(key, counts_schema["properties"])
            obs_schema = tool_map["observe"]["inputSchema"]
            self.assertFalse(obs_schema.get("additionalProperties", True))
            self.assertEqual(obs_schema["required"], ["x", "y"])
            self.assertIn("offset", obs_schema["properties"])
            self.assertIn("limit", obs_schema["properties"])
            self.assertEqual(obs_schema["properties"]["limit"].get("maximum"), 100)
            for key in ("type", "name", "ghost_name", "ghost", "force", "resource_name", "status"):
                self.assertIn(key, obs_schema["properties"])
            for write_name in (
                "place",
                "place_line",
                "place_tiles",
                "insert",
                "take",
                "mine",
                "pickup_items",
                "craft",
                "set_research",
                "set_recipe",
                "rotate",
                "flip",
                "move",
                "chat",
                "map_tag",
                "place_blueprint",
                "build_ghosts",
            ):
                self.assertFalse(
                    tool_map[write_name].get("annotations", {}).get("readOnlyHint", False)
                )
            pickup_schema = tool_map["pickup_items"]["inputSchema"]
            self.assertFalse(pickup_schema.get("additionalProperties", True))
            self.assertEqual(set(pickup_schema.get("properties", {}).keys()), {"surface"})
            self.assertNotIn("required", pickup_schema)
            self.assertNotIn("x", pickup_schema.get("properties", {}))
            self.assertNotIn("y", pickup_schema.get("properties", {}))
            rotate_schema = tool_map["rotate"]["inputSchema"]
            self.assertEqual(rotate_schema["required"], ["x", "y"])
            self.assertFalse(rotate_schema.get("additionalProperties", True))
            self.assertEqual(
                set(rotate_schema["properties"].keys()),
                {"x", "y", "direction", "reverse", "name", "surface"},
            )
            flip_schema = tool_map["flip"]["inputSchema"]
            self.assertEqual(flip_schema["required"], ["x", "y"])
            self.assertFalse(flip_schema.get("additionalProperties", True))
            self.assertEqual(
                set(flip_schema["properties"].keys()),
                {"x", "y", "mirroring", "horizontal", "name", "surface"},
            )
            # #737: ore_patch_details seed x/y required; include_coords/surface optional.
            opatch_schema = tool_map["ore_patch_details"]["inputSchema"]
            self.assertEqual(opatch_schema["required"], ["x", "y"])
            self.assertFalse(opatch_schema.get("additionalProperties", True))
            self.assertEqual(
                set(opatch_schema["properties"].keys()),
                {"x", "y", "include_coords", "surface"},
            )
            # #823: map_tag action required (set/delete/list); closed schema;
            # write tool → no annotations (mine/place precedent).
            map_tag_schema = tool_map["map_tag"]["inputSchema"]
            self.assertEqual(map_tag_schema["required"], ["action"])
            self.assertFalse(map_tag_schema.get("additionalProperties", True))
            self.assertEqual(
                set(map_tag_schema["properties"].keys()),
                {"action", "surface", "x", "y", "text", "icon", "tag_number"},
            )
            self.assertEqual(
                map_tag_schema["properties"]["action"]["enum"],
                ["set", "delete", "list"],
            )
            self.assertNotIn("annotations", tool_map["map_tag"])
            # #523: take/insert share required keys; count optional with distinct omit semantics.
            for write_name in ("insert", "take"):
                schema = tool_map[write_name]["inputSchema"]
                self.assertEqual(schema["required"], ["x", "y", "item", "inventory"])
                self.assertIn("count", schema["properties"])
                self.assertNotIn("count", schema["required"])
            insert_count = tool_map["insert"]["inputSchema"]["properties"]["count"]
            take_count = tool_map["take"]["inputSchema"]["properties"]["count"]
            # #880: insert omit = fill-to-capacity (remainder in hand); take
            # omit keeps all-available semantics.
            self.assertIn("Omit to fill the machine", insert_count["description"])
            self.assertIn("Omit to take all available", take_count["description"])
            self.assertIn("all available", tool_map["take"]["description"])
            self.assertIn(
                "fill the machine to capacity", tool_map["insert"]["description"]
            )
            self.assertNotIn("defaults to 1", tool_map["insert"]["description"])
            set_recipe_schema = tool_map["set_recipe"]["inputSchema"]
            self.assertEqual(set_recipe_schema["required"], ["x", "y"])
            self.assertFalse(set_recipe_schema.get("additionalProperties", True))
            self.assertEqual(
                set(set_recipe_schema["properties"].keys()),
                {"x", "y", "recipe", "name", "surface"},
            )
            terrain_schema = tool_map["inspect_terrain"]["inputSchema"]
            self.assertEqual(terrain_schema["required"], ["x", "y"])
            self.assertFalse(terrain_schema.get("additionalProperties", True))
            self.assertEqual(
                set(terrain_schema["properties"].keys()),
                {"x", "y", "radius", "surface"},
            )
            nearest_schema = tool_map["find_nearest"]["inputSchema"]
            self.assertEqual(nearest_schema["required"], ["x", "y"])
            self.assertFalse(nearest_schema.get("additionalProperties", True))
            self.assertEqual(
                set(nearest_schema["properties"].keys()),
                {
                    "x",
                    "y",
                    "name",
                    "type",
                    "resource_name",
                    "tile",
                    "water",
                    "max_radius",
                    "surface",
                },
            )
            # Tree find tip: type=tree, not name=tree (no entity named tree).
            self.assertIn(
                "type=tree",
                tool_map["find_nearest"]["description"],
            )
            # Water/tile: water=true or tile= — not type=water (#570).
            self.assertIn("water=true", tool_map["find_nearest"]["description"])
            self.assertIn("type=water", tool_map["find_nearest"]["description"])
            # #863: resource hits report the charted patch total.
            nearest_desc = tool_map["find_nearest"]["description"]
            for phrase in (
                "charted patch total",
                "hit.amount",
                "hit.tile_count",
                "touches_fog",
                "truncated",
                "Map UI",
                "ore_patch_details",
                "find_patches",
            ):
                self.assertIn(phrase, nearest_desc)
            self.assertEqual(nearest_schema["properties"]["water"]["type"], "boolean")
            self.assertIn("tile", nearest_schema["properties"])
            self.assertIn(
                "no entity named tree",
                nearest_schema["properties"]["name"]["description"],
            )
            self.assertIn(
                "type=tree",
                nearest_schema["properties"]["type"]["description"],
            )
            # #735 find_patches: all-optional schema; kind enum; cap docs.
            patches_schema = tool_map["find_patches"]["inputSchema"]
            self.assertNotIn("required", patches_schema)
            self.assertFalse(patches_schema.get("additionalProperties", True))
            self.assertEqual(
                set(patches_schema["properties"].keys()),
                {
                    "kind",
                    "resource_name",
                    "x",
                    "y",
                    "max_radius",
                    "limit",
                    "surface",
                },
            )
            kind_prop = patches_schema["properties"]["kind"]
            self.assertEqual(
                kind_prop["enum"], ["resources", "water", "factory"]
            )
            self.assertIn("default resources", kind_prop["description"])
            self.assertIn(
                "256", patches_schema["properties"]["max_radius"]["description"]
            )
            self.assertIn(
                "512", patches_schema["properties"]["max_radius"]["description"]
            )
            limit_prop = patches_schema["properties"]["limit"]
            self.assertEqual(limit_prop["minimum"], 1)
            self.assertEqual(limit_prop["maximum"], 30)
            observe_name = tool_map["observe"]["inputSchema"]["properties"]["name"]
            self.assertIn("no entity named tree", observe_name["description"])
            place_preview_schema = tool_map["place_preview"]["inputSchema"]
            self.assertEqual(place_preview_schema["required"], ["name", "x", "y"])
            self.assertFalse(place_preview_schema.get("additionalProperties", True))
            self.assertEqual(
                set(place_preview_schema["properties"].keys()),
                {
                    "name",
                    "x",
                    "y",
                    "direction",
                    "directions",
                    "radius",
                    "surface",
                    "force",
                    "cover_tile",
                    "drop_at",
                },
            )
            self.assertEqual(
                place_preview_schema["properties"]["directions"].get("enum"),
                ["cardinals"],
            )
            # #733 scan filters: {x, y} objects, both coords required.
            for filter_name in ("cover_tile", "drop_at"):
                fschema = place_preview_schema["properties"][filter_name]
                self.assertEqual(fschema.get("type"), "object")
                self.assertEqual(fschema.get("required"), ["x", "y"])
                self.assertFalse(fschema.get("additionalProperties", True))
                self.assertEqual(
                    set(fschema["properties"].keys()), {"x", "y"}
                )
            get_research_schema = tool_map["get_research"]["inputSchema"]
            self.assertFalse(get_research_schema.get("additionalProperties", True))
            self.assertEqual(
                set(get_research_schema["properties"].keys()),
                {
                    "filter",
                    "name",
                    "path_to",
                    "search",
                    "unlocks",
                    "available_packs",
                    "limit",
                },
            )
            filter_schema = get_research_schema["properties"]["filter"]
            self.assertIn("oneOf", filter_schema)
            # #781: path_to planner + browse query filters.
            for query_name in ("path_to", "search", "unlocks"):
                qs = get_research_schema["properties"][query_name]
                self.assertEqual(qs.get("type"), "string", query_name)
                self.assertEqual(qs.get("minLength"), 1, query_name)
            packs_schema = get_research_schema["properties"]["available_packs"]
            self.assertEqual(packs_schema.get("type"), "array")
            self.assertEqual(packs_schema.get("minItems"), 1)
            self.assertEqual(
                packs_schema["items"].get("type"), "string"
            )
            limit_schema = get_research_schema["properties"]["limit"]
            self.assertEqual(limit_schema.get("type"), "integer")
            self.assertEqual(limit_schema.get("minimum"), 1)
            self.assertEqual(limit_schema.get("maximum"), 200)
            get_item_schema = tool_map["get_item"]["inputSchema"]
            self.assertFalse(get_item_schema.get("additionalProperties", True))
            # #731: prefix out; query/entity_type/group/ingredient/detail in.
            self.assertEqual(
                set(get_item_schema["properties"].keys()),
                {
                    "name",
                    "query",
                    "filter",
                    "type",
                    "entity_type",
                    "group",
                    "ingredient",
                    "detail",
                    "offset",
                    "limit",
                },
            )
            self.assertNotIn("prefix", get_item_schema["properties"])
            item_filter = get_item_schema["properties"]["filter"]
            self.assertIn("oneOf", item_filter)
            item_filter_enums = {
                token
                for branch in item_filter["oneOf"]
                for token in (
                    branch.get("enum")
                    or (branch.get("items") or {}).get("enum")
                    or []
                )
            }
            self.assertIn("fuel", item_filter_enums)
            # #731: mineable + module filter tokens.
            self.assertIn("mineable", item_filter_enums)
            self.assertIn("module", item_filter_enums)
            # #807: fluid filter token.
            self.assertIn("fluid", item_filter_enums)
            array_branch = next(
                b for b in item_filter["oneOf"] if b.get("type") == "array"
            )
            self.assertEqual(array_branch.get("maxItems"), 8)
            # #731: batch name (string or array max 10, unique).
            name_schema = get_item_schema["properties"]["name"]
            name_array = next(
                b for b in name_schema["oneOf"] if b.get("type") == "array"
            )
            self.assertEqual(name_array.get("maxItems"), 10)
            self.assertTrue(name_array.get("uniqueItems"))
            # #731: query / ingredient plain strings; detail boolean.
            query_schema = get_item_schema["properties"]["query"]
            self.assertEqual(query_schema.get("type"), "string")
            self.assertEqual(query_schema.get("minLength"), 1)
            ingredient_schema = get_item_schema["properties"]["ingredient"]
            self.assertEqual(ingredient_schema.get("type"), "string")
            self.assertEqual(ingredient_schema.get("minLength"), 1)
            self.assertEqual(
                get_item_schema["properties"]["detail"].get("type"), "boolean"
            )
            for key in ("entity_type", "group"):
                self.assertIn("oneOf", get_item_schema["properties"][key])
            self.assertEqual(get_item_schema["properties"]["limit"].get("maximum"), 100)
            ps_schema = tool_map["get_production_stats"]["inputSchema"]
            self.assertFalse(ps_schema.get("additionalProperties", True))
            self.assertNotIn("required", ps_schema)
            self.assertEqual(
                set(ps_schema["properties"].keys()),
                {
                    "name",
                    "type",
                    "prefix",
                    "window",
                    "surface",
                    "include_zero",
                    "offset",
                    "limit",
                },
            )
            self.assertEqual(
                ps_schema["properties"]["window"]["enum"],
                ["5s", "1m", "10m", "1h"],
            )
            self.assertEqual(
                ps_schema["properties"]["limit"].get("maximum"), 100
            )
            # Pinned #717 include_zero decision: explicit name always returns
            # requested items even with zero flow (documented in description).
            ps_desc = tool_map["get_production_stats"]["description"]
            self.assertIn("explicit name", ps_desc)
            self.assertIn("zero flow", ps_desc)
            self.assertIn(
                "always return",
                ps_schema["properties"]["include_zero"]["description"],
            )
            set_research_schema = tool_map["set_research"]["inputSchema"]
            # #780: name optional (mod validates per action); action enum.
            self.assertNotIn("name", set_research_schema.get("required", []))
            self.assertFalse(set_research_schema.get("additionalProperties", True))
            self.assertEqual(
                set(set_research_schema["properties"].keys()),
                {"name", "action"},
            )
            self.assertEqual(
                set_research_schema["properties"]["action"]["enum"],
                ["queue", "prioritize", "cancel", "clear"],
            )
            place_dir = tool_map["place"]["inputSchema"]["properties"]["direction"]
            self.assertEqual(place_dir["type"], "string")
            self.assertEqual(place_dir["enum"], list(load_server().PLACE_DIRECTION_NAMES))
            self.assertNotEqual(place_dir["enum"], [0, 2, 4, 6])
            for legacy in (0, 2, 4, 6, 8, 12):
                self.assertNotIn(legacy, place_dir["enum"])
            for write_name in ("insert", "take"):
                write_schema = tool_map[write_name]["inputSchema"]
                self.assertEqual(
                    write_schema["required"], ["x", "y", "item", "inventory"]
                )
                self.assertFalse(write_schema.get("additionalProperties", True))
                self.assertEqual(
                    write_schema["properties"]["inventory"]["enum"],
                    ["fuel", "input", "output"],
                )
                self.assertNotIn("module", write_schema["properties"]["inventory"]["enum"])
                self.assertNotIn("move", write_schema["properties"])
                self.assertNotIn("teleport", write_schema["properties"])
            # mine: duration + optional move; no amount/loot knob; no teleport field.
            mine_props = tool_map["mine"]["inputSchema"]["properties"]
            self.assertNotIn("amount", mine_props)
            self.assertNotIn("teleport", mine_props)
            self.assertIn("duration", mine_props)
            self.assertIn("move", mine_props)
            self.assertEqual(mine_props["move"]["required"], ["x", "y"])
            self.assertEqual(tool_map["mine"]["inputSchema"]["required"], ["x", "y"])
            # #390: default duration string is tree-safe 10s (not 1s).
            self.assertIn("default 10", mine_props["duration"]["description"])
            self.assertIn("default 10", tool_map["mine"]["description"])
            self.assertEqual(tool_map["craft"]["inputSchema"]["required"], ["recipe"])
            # standalone move: x,y required; optional surface; no teleport.
            move_schema = tool_map["move"]["inputSchema"]
            self.assertEqual(move_schema["required"], ["x", "y"])
            self.assertIn("surface", move_schema["properties"])
            self.assertNotIn("teleport", move_schema["properties"])
            self.assertNotIn("amount", move_schema["properties"])

            self.assertEqual(session.request("server/discover")["error"]["code"], -32601)
            self.assertEqual(session.raw_line("{not-json")["error"]["code"], -32700)
            self.assertEqual(session.request("ping").get("result"), {})
        finally:
            session.close()

    def test_ping_closed_port_hides_sentinel(self) -> None:
        """RCON down: ping still succeeds with mcp_version + rcon not connected (#335).

        Also carries the seed fields (#703): null/null when the sidecar is absent —
        FACTOGENT_SEED_FILE is pinned to a nonexistent tmp path for determinism.
        """
        closed = free_port()
        sentinel = "SENTINEL_PASSWORD_SHOULD_NEVER_APPEAR_xyzzy"
        with tempfile.TemporaryDirectory() as td:
            session = McpSession(
                env={
                    "FACTOGENT_RCON_HOST": "127.0.0.1",
                    "FACTOGENT_RCON_PORT": str(closed),
                    "FACTOGENT_RCON_PASSWORD": sentinel,
                    "FACTOGENT_SEED_FILE": os.path.join(td, "map-seed"),
                }
            )
            try:
                session.initialize()
                result = session.request("tools/call", {"name": "ping", "arguments": {}})["result"]
                self.assertFalse(result.get("isError", False))
                body = json.loads(result["content"][0]["text"])
                pins = version_pins()
                self.assertEqual(
                    body,
                    {
                        "ok": "pong",
                        "mcp_version": pins["mcp"],
                        "mod_version": None,
                        "factorio_version": None,
                        "rcon": "not connected",
                        "seed": None,
                        "seed_source": None,
                    },
                )
                self.assertTrue(load_server()._ping_ok(result))
            finally:
                session.close()
            self.assertNotIn(sentinel, session.stdout_blob + session.stderr_blob)

    def test_decode_ping_enriches_mcp_version(self) -> None:
        """Ping enrich: plain pong + mod/factorio versions (#224/#266/#673).

        Seed fields (#703) are null/null throughout: FACTOGENT_SEED_FILE is
        pinned to a nonexistent tmp path so full-dict asserts are deterministic.
        """
        mod = load_server()
        pins = version_pins()
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.dict(
                os.environ,
                {"FACTOGENT_SEED_FILE": os.path.join(td, "map-seed")},
            ):
                # Pre-#266 mod: plain pong -> null mod/factorio versions.
                result = mod._decode_ping_result("pong")
                self.assertFalse(result.get("isError", False))
                body = json.loads(result["content"][0]["text"])
                self.assertEqual(
                    body,
                    {
                        "ok": "pong",
                        "mcp_version": pins["mcp"],
                        "mod_version": None,
                        "factorio_version": None,
                        "seed": None,
                        "seed_source": None,
                    },
                )
                self.assertTrue(mod._ping_ok(result))

                # Current mod: JSON from Lua with mod/factorio versions + tick.
                mod_json = json.dumps(
                    {
                        "ok": "pong",
                        "mod_version": pins["mod"],
                        "factorio_version": pins["factorio"],
                        "tick": 777,
                    },
                    separators=(",", ":"),
                )
                enriched = mod._decode_ping_result(mod_json)
                self.assertFalse(enriched.get("isError", False))
                enriched_body = json.loads(enriched["content"][0]["text"])
                self.assertEqual(
                    enriched_body,
                    {
                        "ok": "pong",
                        "mcp_version": pins["mcp"],
                        "mod_version": pins["mod"],
                        "factorio_version": pins["factorio"],
                        "seed": None,
                        "seed_source": None,
                        "tick": 777,
                    },
                )
                self.assertTrue(mod._ping_ok(enriched))

                # Pre-#673 mod / Lua nil key omitted -> factorio_version null.
                no_fv_json = json.dumps(
                    {"ok": "pong", "mod_version": pins["mod"]},
                    separators=(",", ":"),
                )
                no_fv = json.loads(
                    mod._decode_ping_result(no_fv_json)["content"][0]["text"]
                )
                self.assertEqual(
                    no_fv,
                    {
                        "ok": "pong",
                        "mcp_version": pins["mcp"],
                        "mod_version": pins["mod"],
                        "factorio_version": None,
                        "seed": None,
                        "seed_source": None,
                    },
                )

                # Non-string factorio_version -> null (defensive guard).
                for bad in ("21", "true", "null", "{}", "[]"):
                    bad_json = (
                        '{"ok":"pong","mod_version":"'
                        + pins["mod"]
                        + '","factorio_version":'
                        + bad
                        + "}"
                    )
                    bad_body = json.loads(
                        mod._decode_ping_result(bad_json)["content"][0]["text"]
                    )
                    self.assertIsNone(
                        bad_body["factorio_version"], f"fv={bad}"
                    )

                unexpected = mod._decode_ping_result("not-pong")
                self.assertFalse(unexpected.get("isError", False))
                self.assertEqual(unexpected["content"][0]["text"], "not-pong")
                self.assertFalse(mod._ping_ok(unexpected))

                error_result = {"content": [{"type": "text", "text": "rcon unreachable"}], "isError": True}
                self.assertFalse(mod._ping_ok(error_result))

    def test_ping_seed_sidecar_fields(self) -> None:
        """Ping seed fields: sidecar present/absent/malformed + cache default (#703).

        read_recorded_seed() rule: FACTOGENT_SEED_FILE wins; else
        ${FACTOGENT_CACHE:-<repo>/.cache}/map-seed. Any OSError/ValueError →
        None — never invented, never console-read.
        """
        mod = load_server()
        with tempfile.TemporaryDirectory() as td:
            seed_file = os.path.join(td, "map-seed")

            # Absent sidecar → null/null.
            with mock.patch.dict(os.environ, {"FACTOGENT_SEED_FILE": seed_file}):
                payload = mod._ping_success_payload(None)
            self.assertIsNone(payload["seed"])
            self.assertIsNone(payload["seed_source"])

            # Present → int + "launcher-recorded".
            with open(seed_file, "w", encoding="utf-8") as fh:
                fh.write("12345\n")
            with mock.patch.dict(os.environ, {"FACTOGENT_SEED_FILE": seed_file}):
                payload = mod._ping_success_payload(None)
            self.assertEqual(payload["seed"], 12345)
            self.assertEqual(payload["seed_source"], "launcher-recorded")

            # Malformed → null/null (ping never hard-fails on the sidecar).
            with open(seed_file, "w", encoding="utf-8") as fh:
                fh.write("not-an-int\n")
            with mock.patch.dict(os.environ, {"FACTOGENT_SEED_FILE": seed_file}):
                payload = mod._ping_success_payload("0.3.69")
            self.assertIsNone(payload["seed"])
            self.assertIsNone(payload["seed_source"])

            # Default cache path: no FACTOGENT_SEED_FILE → ${FACTOGENT_CACHE}/map-seed.
            cache_dir = os.path.join(td, "cache-default")
            os.makedirs(cache_dir)
            with open(os.path.join(cache_dir, "map-seed"), "w", encoding="utf-8") as fh:
                fh.write("999\n")
            with mock.patch.dict(
                os.environ,
                {"FACTOGENT_SEED_FILE": "", "FACTOGENT_CACHE": cache_dir},
            ):
                payload = mod._ping_success_payload(None)
            self.assertEqual(payload["seed"], 999)
            self.assertEqual(payload["seed_source"], "launcher-recorded")

            # FACTOGENT_SEED_FILE wins over FACTOGENT_CACHE (here: malformed wins → null).
            with mock.patch.dict(
                os.environ,
                {"FACTOGENT_SEED_FILE": seed_file, "FACTOGENT_CACHE": cache_dir},
            ):
                payload = mod._ping_success_payload(None)
            self.assertIsNone(payload["seed"])
            self.assertIsNone(payload["seed_source"])

    def test_read_recorded_seed_remote_suppression(self) -> None:
        """Remote host / FACTOGENT_DISABLE_LOCAL_SEED suppress cache (#752)."""
        mod = load_server()
        with tempfile.TemporaryDirectory() as td:
            cache_dir = os.path.join(td, "cache")
            os.makedirs(cache_dir)
            cache_seed = os.path.join(cache_dir, "map-seed")
            with open(cache_seed, "w", encoding="utf-8") as fh:
                fh.write("1111111111\n")
            explicit = os.path.join(td, "explicit-seed")
            with open(explicit, "w", encoding="utf-8") as fh:
                fh.write("424242\n")

            base_env = {
                "FACTOGENT_SEED_FILE": "",
                "FACTOGENT_CACHE": cache_dir,
                "FACTOGENT_DISABLE_LOCAL_SEED": "",
                "FACTOGENT_RCON_HOST": "",
            }

            # Loopback / unset RCON host keeps default local cache behavior.
            for host in ("", "127.0.0.1", "localhost", "LOCALHOST", "::1"):
                env = {**base_env, "FACTOGENT_RCON_HOST": host}
                with mock.patch.dict(os.environ, env, clear=False):
                    payload = mod._ping_success_payload(None)
                self.assertEqual(payload["seed"], 1111111111, f"host={host!r}")
                self.assertEqual(payload["seed_source"], "launcher-recorded")

            # Non-loopback RCON host suppresses local cache sidecar -> None.
            for host in ("factorio", "demo.lan", "192.0.2.10"):
                env = {**base_env, "FACTOGENT_RCON_HOST": host}
                with mock.patch.dict(os.environ, env, clear=False):
                    payload = mod._ping_success_payload(None)
                self.assertIsNone(payload["seed"], f"host={host!r}")
                self.assertIsNone(payload["seed_source"])

            # FACTOGENT_DISABLE_LOCAL_SEED truthy suppresses even on 127.0.0.1.
            for flag in ("1", "true", "YES", " True "):
                env = {
                    **base_env,
                    "FACTOGENT_RCON_HOST": "127.0.0.1",
                    "FACTOGENT_DISABLE_LOCAL_SEED": flag,
                }
                with mock.patch.dict(os.environ, env, clear=False):
                    payload = mod._ping_success_payload(None)
                self.assertIsNone(payload["seed"], f"flag={flag!r}")
                self.assertIsNone(payload["seed_source"])

            # Non-truthy flag values do not suppress loopback.
            for flag in ("0", "false", "no", ""):
                env = {
                    **base_env,
                    "FACTOGENT_RCON_HOST": "127.0.0.1",
                    "FACTOGENT_DISABLE_LOCAL_SEED": flag,
                }
                with mock.patch.dict(os.environ, env, clear=False):
                    payload = mod._ping_success_payload(None)
                self.assertEqual(payload["seed"], 1111111111, f"flag={flag!r}")

            # Explicit FACTOGENT_SEED_FILE wins over both remote host and flag.
            env = {
                **base_env,
                "FACTOGENT_SEED_FILE": explicit,
                "FACTOGENT_RCON_HOST": "factorio",
                "FACTOGENT_DISABLE_LOCAL_SEED": "1",
            }
            with mock.patch.dict(os.environ, env, clear=False):
                payload = mod._ping_success_payload(None)
            self.assertEqual(payload["seed"], 424242)
            self.assertEqual(payload["seed_source"], "launcher-recorded")

    def test_ping_tick_forwarding(self) -> None:
        """Ping carries the mod game tick when present; omits when None (#800).

        Full-dict ping asserts (#266/#335/#703 tests) stay green because the
        RCON-down and plain-pong paths pass tick=None → key omitted, never
        invented. decode_ping_result forwards an int tick from the mod JSON;
        missing / non-int / bool ticks degrade to omitted.
        """
        mod = load_server()
        with tempfile.TemporaryDirectory() as td:
            seed_file = os.path.join(td, "map-seed")
            env = {"FACTOGENT_SEED_FILE": seed_file}
            with mock.patch.dict(os.environ, env):
                # Explicit int tick → forwarded onto the success body.
                payload = mod._ping_success_payload("0.3.81", tick=4242)
                self.assertEqual(payload["tick"], 4242)
                # None → omitted (plain-pong / RCON-down full-dict compat).
                payload = mod._ping_success_payload(None)
                self.assertNotIn("tick", payload)

                # Mod JSON with tick → decode forwards it.
                mod_json = json.dumps(
                    {"ok": "pong", "mod_version": "0.3.81", "tick": 777},
                    separators=(",", ":"),
                )
                result = mod._decode_ping_result(mod_json)
                self.assertFalse(result.get("isError", False))
                body = json.loads(result["content"][0]["text"])
                self.assertEqual(body["tick"], 777)

                # Mod JSON without tick (pre-#800 mod) → omitted.
                mod_json = json.dumps(
                    {"ok": "pong", "mod_version": "0.3.81"},
                    separators=(",", ":"),
                )
                body = json.loads(
                    mod._decode_ping_result(mod_json)["content"][0]["text"]
                )
                self.assertNotIn("tick", body)

                # Non-int / bool tick → not forwarded (never invented).
                for bad in ('"777"', "true", "null", "{}"):
                    mod_json = (
                        '{"ok":"pong","mod_version":"0.3.81","tick":'
                        + bad
                        + "}"
                    )
                    body = json.loads(
                        mod._decode_ping_result(mod_json)["content"][0]["text"]
                    )
                    self.assertNotIn("tick", body, f"tick={bad}")

    def test_ok_result_tick_lua_contract(self) -> None:
        """Static guard: util.ok_result stamps game.tick; ping has it (#800).

        util.ok_result is the single source of truth: inventory.lua /
        entity_inventory.lua no longer set their own tick; control.lua ping
        and get_state keep their explicit game.tick reads.
        """
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        util_lua = (mod_dir / "util.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        inv_lua = (mod_dir / "inventory.lua").read_text(encoding="utf-8")
        ei_lua = (mod_dir / "entity_inventory.lua").read_text(encoding="utf-8")
        # ok_result injects game.tick unless the caller already set one.
        ok_fn = util_lua.find("function util.ok_result")
        self.assertGreater(ok_fn, 0)
        next_fn = util_lua.find("function util.", ok_fn + 1)
        ok_body = util_lua[ok_fn:next_fn if next_fn > 0 else ok_fn + 400]
        self.assertIn("extra.tick = game.tick", ok_body)
        self.assertIn("extra.tick == nil", ok_body)
        # ping payload carries mod_version, factorio_version, and tick.
        ping_fn = control_lua.find("ping = function")
        announce_fn = control_lua.find("announce = function")
        self.assertGreater(ping_fn, 0)
        self.assertGreater(announce_fn, ping_fn)
        ping_body = control_lua[ping_fn:announce_fn]
        self.assertIn("tick = game.tick", ping_body)
        self.assertIn(
            'mod_version = script.active_mods["factogent-api"]', ping_body
        )
        self.assertIn(
            'factorio_version = script.active_mods["base"]', ping_body
        )
        # Redundant per-endpoint tick removed — ok_result is the SoT.
        self.assertNotIn("tick = game.tick", inv_lua)
        self.assertNotIn("tick = game.tick", ei_lua)

    def test_missing_remote_maps_to_mod_too_old(self) -> None:
        """Unknown factogent.<fn> → loaded mod too old — missing <fn> (#266)."""
        mod = load_server()
        from mcp_constants import err_mod_too_old

        # Non-JSON Factorio-style throw (fallback mapper).
        raw = 'Cannot execute command. Error: No such function get_research in interface factogent'
        result = mod._decode_action_result(raw, fn="get_research")
        self.assertTrue(result.get("isError", False))
        self.assertEqual(result["content"][0]["text"], err_mod_too_old("get_research"))

        # JSON envelope already produced by the RCON wrap.
        wrapped = json.dumps(
            {"ok": False, "error": err_mod_too_old("set_research")},
            separators=(",", ":"),
        )
        result2 = mod._decode_action_result(wrapped, fn="set_research")
        self.assertTrue(result2.get("isError", False))
        self.assertEqual(result2["content"][0]["text"], err_mod_too_old("set_research"))

        # True garbage stays ERR_ACTION_NOT_JSON.
        garbage = mod._decode_action_result("not json at all", fn="craft")
        self.assertTrue(garbage.get("isError", False))
        self.assertEqual(garbage["content"][0]["text"], mod.ERR_ACTION_NOT_JSON)

        # Console command builder names the missing remote.
        from mcp_rcon import _remote_call_cmd

        cmd = _remote_call_cmd("get_research")
        self.assertIn('i["get_research"]', cmd)
        self.assertIn("loaded mod too old — missing get_research", cmd)

    def test_real_lua_errors_not_mapped_as_mod_too_old(self) -> None:
        """Broad Lua throws must stay ERR_ACTION_NOT_JSON — not mod-too-old (#281 review)."""
        mod = load_server()
        from mcp_actions import map_missing_remote_body
        from mcp_constants import err_mod_too_old

        for raw in (
            "attempt to call field 'x' (a nil value)",
            "table index is nil: does not contain key foo",
            "Lua error: attempt to index global 'storage' (a nil value)",
        ):
            result = mod._decode_action_result(raw, fn="craft")
            self.assertTrue(result.get("isError", False), raw)
            self.assertEqual(result["content"][0]["text"], mod.ERR_ACTION_NOT_JSON, raw)
            self.assertNotEqual(result["content"][0]["text"], err_mod_too_old("craft"), raw)
            self.assertIsNone(map_missing_remote_body(raw, "craft"), raw)

    def test_get_craft_queue_closed_port_hides_sentinel(self) -> None:
        closed = free_port()
        sentinel = "SENTINEL_PASSWORD_SHOULD_NEVER_APPEAR_xyzzy"
        session = McpSession(
            env={
                "FACTOGENT_RCON_HOST": "127.0.0.1",
                "FACTOGENT_RCON_PORT": str(closed),
                "FACTOGENT_RCON_PASSWORD": sentinel,
            }
        )
        try:
            session.initialize()
            result = session.request(
                "tools/call", {"name": "get_craft_queue", "arguments": {}}
            )["result"]
            self.assertTrue(result["isError"])
            self.assertEqual(result["content"][0]["text"], "rcon unreachable")
        finally:
            session.close()
        self.assertNotIn(sentinel, session.stdout_blob + session.stderr_blob)

    def test_get_inventory_closed_port_hides_sentinel(self) -> None:
        closed = free_port()
        sentinel = "SENTINEL_PASSWORD_SHOULD_NEVER_APPEAR_xyzzy"
        session = McpSession(
            env={
                "FACTOGENT_RCON_HOST": "127.0.0.1",
                "FACTOGENT_RCON_PORT": str(closed),
                "FACTOGENT_RCON_PASSWORD": sentinel,
            }
        )
        try:
            session.initialize()
            result = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            self.assertTrue(result["isError"])
            self.assertEqual(result["content"][0]["text"], "rcon unreachable")
        finally:
            session.close()
        self.assertNotIn(sentinel, session.stdout_blob + session.stderr_blob)

    def test_get_entity_inventory_closed_port_hides_sentinel(self) -> None:
        closed = free_port()
        sentinel = "SENTINEL_PASSWORD_SHOULD_NEVER_APPEAR_xyzzy"
        session = McpSession(
            env={
                "FACTOGENT_RCON_HOST": "127.0.0.1",
                "FACTOGENT_RCON_PORT": str(closed),
                "FACTOGENT_RCON_PASSWORD": sentinel,
            }
        )
        try:
            session.initialize()
            result = session.request(
                "tools/call",
                {"name": "get_entity_inventory", "arguments": {"x": 0, "y": 0}},
            )["result"]
            self.assertTrue(result["isError"])
            self.assertEqual(result["content"][0]["text"], "rcon unreachable")
        finally:
            session.close()
        self.assertNotIn(sentinel, session.stdout_blob + session.stderr_blob)

    def test_write_tools_closed_port_hides_sentinel(self) -> None:
        """place/insert/take/mine/craft/get_research/get_item/set_research/
        set_recipe/rotate/flip/inspect_terrain/find_nearest/find_patches/
        ore_patch_details/place_preview/move closed-port."""
        closed = free_port()
        sentinel = "SENTINEL_PASSWORD_SHOULD_NEVER_APPEAR_xyzzy"
        calls = (
            ("place", {"name": "stone-furnace", "x": 0, "y": 0}),
            (
                "insert",
                {"x": 0, "y": 0, "item": "coal", "inventory": "fuel"},
            ),
            (
                "take",
                {"x": 0, "y": 0, "item": "iron-plate", "inventory": "output"},
            ),
            ("mine", {"x": 0, "y": 0}),
            ("craft", {"recipe": "iron-plate"}),
            ("get_research", {"filter": "available"}),
            ("get_item", {"name": "iron-gear-wheel"}),
            ("set_research", {"name": "automation"}),
            (
                "set_recipe",
                {"x": 0, "y": 0, "recipe": "iron-gear-wheel"},
            ),
            ("rotate", {"x": 0, "y": 0, "direction": "east"}),
            ("flip", {"x": 0, "y": 0, "mirroring": True}),
            ("inspect_terrain", {"x": 0, "y": 0}),
            ("find_nearest", {"x": 0, "y": 0, "resource_name": "iron-ore"}),
            ("find_patches", {"kind": "resources"}),
            ("ore_patch_details", {"x": 0, "y": 0}),
            ("place_preview", {"name": "stone-furnace", "x": 0, "y": 0}),
            ("move", {"x": 1, "y": 1}),
        )
        for tool_name, arguments in calls:
            session = McpSession(
                env={
                    "FACTOGENT_RCON_HOST": "127.0.0.1",
                    "FACTOGENT_RCON_PORT": str(closed),
                    "FACTOGENT_RCON_PASSWORD": sentinel,
                }
            )
            try:
                session.initialize()
                result = session.request(
                    "tools/call",
                    {"name": tool_name, "arguments": arguments},
                )["result"]
                self.assertTrue(result["isError"], tool_name)
                self.assertEqual(result["content"][0]["text"], "rcon unreachable", tool_name)
            finally:
                session.close()
            self.assertNotIn(sentinel, session.stdout_blob + session.stderr_blob)

    def test_error_mapping_unit(self) -> None:
        mod = load_server()
        self.assertEqual(mod._map_exception(SystemExit("missing")), mod.ERR_PASSWORD)
        self.assertEqual(mod._map_exception(ConnectionRefusedError()), mod.ERR_UNREACHABLE)
        self.assertEqual(
            mod._map_exception(mod.RconError("RCON authentication failed")),
            mod.ERR_AUTH,
        )
        self.assertEqual(mod._map_exception(mod.RconError("RCON command rejected")), mod.ERR_RCON)
        self.assertEqual(mod._map_exception(mod.RconError("RCON connection closed")), mod.ERR_RCON)

    def test_injection_safe_args(self) -> None:
        """Args with single quotes return ERR_ARGS and never reach RCON."""
        mod = load_server()
        # Directly test _validate_args_json.
        self.assertEqual(mod._validate_args_json('{"name":"ok"}'), None)
        self.assertEqual(mod._validate_args_json('{"name":"it\'s bad"}'), mod.ERR_ARGS)
        # Oversize arg.
        big = "x" * (mod._ARG_MAX_BYTES + 1)
        self.assertEqual(mod._validate_args_json(big), mod.ERR_ARGS)

    def test_injection_safe_via_server(self) -> None:
        """Action tools with a single-quote string arg return isError invalid arguments."""
        closed = free_port()
        session = McpSession(
            env={
                "FACTOGENT_RCON_HOST": "127.0.0.1",
                "FACTOGENT_RCON_PORT": str(closed),
                "FACTOGENT_RCON_PASSWORD": "dummy",
            }
        )
        try:
            session.initialize()
            # observe with a surface name containing a single quote.
            result = session.request(
                "tools/call",
                {"name": "observe", "arguments": {"x": 0, "y": 0, "surface": "nau'vis"}},
            )["result"]
            self.assertTrue(result["isError"])
            self.assertEqual(result["content"][0]["text"], "invalid arguments")
            # place with a name containing a single quote.
            result2 = session.request(
                "tools/call",
                {"name": "place", "arguments": {"name": "stone'-furnace", "x": 0, "y": 0}},
            )["result"]
            self.assertTrue(result2["isError"])
            self.assertEqual(result2["content"][0]["text"], "invalid arguments")
            # mine / craft injection guards.
            result3 = session.request(
                "tools/call",
                {"name": "mine", "arguments": {"x": 0, "y": 0, "name": "iron'-ore"}},
            )["result"]
            self.assertTrue(result3["isError"])
            self.assertEqual(result3["content"][0]["text"], "invalid arguments")
            result4 = session.request(
                "tools/call",
                {"name": "craft", "arguments": {"recipe": "iron'-plate"}},
            )["result"]
            self.assertTrue(result4["isError"])
            self.assertEqual(result4["content"][0]["text"], "invalid arguments")
            result5 = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 0, "y": 0, "surface": "nau'vis"}},
            )["result"]
            self.assertTrue(result5["isError"])
            self.assertEqual(result5["content"][0]["text"], "invalid arguments")
        finally:
            session.close()

    def test_action_result_decoder_unit(self) -> None:
        """Unit-test _decode_action_result for all branches."""
        mod = load_server()
        # ok=true case.
        ok_raw = json.dumps({"ok": True, "name": "stone-furnace", "position": {"x": 0, "y": 0}})
        result = mod._decode_action_result(ok_raw)
        self.assertFalse(result.get("isError", False))
        parsed = json.loads(result["content"][0]["text"])
        self.assertTrue(parsed["ok"])
        self.assertEqual(parsed["name"], "stone-furnace")

        # ok=false with short error.
        err_raw = json.dumps({"ok": False, "error": "cannot place"})
        result2 = mod._decode_action_result(err_raw)
        self.assertTrue(result2["isError"])
        self.assertEqual(result2["content"][0]["text"], "cannot place")

        # Non-JSON body.
        result3 = mod._decode_action_result("not json at all")
        self.assertTrue(result3["isError"])
        self.assertEqual(result3["content"][0]["text"], mod.ERR_ACTION_NOT_JSON)

        # JSON but not an object with 'ok'.
        result4 = mod._decode_action_result('"just a string"')
        self.assertTrue(result4["isError"])
        self.assertEqual(result4["content"][0]["text"], mod.ERR_ACTION_NOT_JSON)

        # Empty body.
        result5 = mod._decode_action_result("   ")
        self.assertTrue(result5["isError"])
        self.assertEqual(result5["content"][0]["text"], mod.ERR_EMPTY)

    def test_create_only_starter_contract_in_agent_lua(self) -> None:
        """Offline guard for #338/#341: gated orphan create_entity project starters."""
        agent_lua = (ROOT / "factorio-api" / "mod" / "factogent-api" / "agent.lua").read_text(
            encoding="utf-8"
        )
        self.assertIn("CREATED_ITEMS", agent_lua)
        self.assertNotIn("FALLBACK_CREATED_ITEMS", agent_lua)
        self.assertIn('["wood"] = 1', agent_lua)
        self.assertIn('["burner-mining-drill"] = 1', agent_lua)
        self.assertIn('["stone-furnace"] = 1', agent_lua)
        self.assertIn('["pistol"] = 1', agent_lua)
        self.assertIn('["firearm-magazine"] = 2', agent_lua)
        self.assertNotIn("iron-plate", agent_lua)
        self.assertNotIn("get_created_items", agent_lua)
        self.assertNotIn('remote.call("freeplay"', agent_lua)
        self.assertIn("character_guns", agent_lua)
        self.assertIn("character_ammo", agent_lua)
        self.assertIn("starters granted", agent_lua)
        self.assertIn("agent_starters_granted", agent_lua)
        self.assertIn("function agent.bootstrap_if_needed", agent_lua)
        self.assertIn("agent_world_bootstrapped", agent_lua)
        self.assertIn('agent.CLANKER_NAME = "Clanker"', agent_lua)
        # Product path is orphan create_entity (not connected-player create_character).
        ensure_fn = agent_lua.find("function agent.ensure_agent_character")
        find_fn = agent_lua.find("function agent.find_agent_character")
        bootstrap_fn = agent_lua.find("function agent.bootstrap_if_needed")
        self.assertGreater(ensure_fn, 0)
        self.assertGreater(find_fn, 0)
        self.assertGreater(bootstrap_fn, 0)
        ensure_body = agent_lua[ensure_fn:bootstrap_fn]
        self.assertIn('name = "character"', ensure_body)
        self.assertIn("create_entity", ensure_body)
        self.assertNotIn("create_character", ensure_body)
        create_idx = ensure_body.find("create_entity")
        grant_call_idx = ensure_body.find("grant_starter_inventory(character)")
        self.assertGreater(create_idx, 0)
        self.assertGreater(grant_call_idx, create_idx)
        self.assertIn("not storage.agent_starters_granted", ensure_body)
        self.assertNotIn("grant_starter_inventory", agent_lua[find_fn:ensure_fn])

    def test_orphan_clanker_actor_lua_contract(self) -> None:
        """Offline guard #341: orphan SoT, chart-tag, no connected-Clanker bind."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        agent_lua = (mod_dir / "agent.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        tick_lua = (mod_dir / "tick.lua").read_text(encoding="utf-8")

        # Anti-#324: product path never binds get_player("Clanker") / destroy_legacy / wait-join.
        ensure_fn = agent_lua.find("function agent.ensure_agent_character")
        find_fn = agent_lua.find("function agent.find_agent_character")
        bootstrap_fn = agent_lua.find("function agent.bootstrap_if_needed")
        self.assertGreater(find_fn, 0)
        self.assertGreater(ensure_fn, find_fn)
        self.assertGreater(bootstrap_fn, ensure_fn)
        product_body = agent_lua[find_fn:]
        self.assertNotIn("game.get_player", product_body)
        self.assertNotIn("get_clanker_player", agent_lua)
        self.assertNotIn("destroy_legacy_orphan", agent_lua)
        self.assertNotIn("CLANKER_NOT_CONNECTED", agent_lua)
        self.assertNotIn("Clanker not connected", agent_lua)
        self.assertNotIn("function agent.on_player_joined", agent_lua)
        self.assertNotIn("on_player_joined_game", control_lua)
        self.assertNotIn("show_on_map", agent_lua)

        # Orphan ensure + optional chart-tag blip + ongoing vision chart (#366).
        self.assertIn('create_entity({\n    name = "character"', agent_lua)
        self.assertIn("add_chart_tag", agent_lua)
        self.assertIn("sync_chart_tag", agent_lua)
        self.assertIn("maybe_sync_chart_tag", tick_lua)
        self.assertIn("function agent.chart_vision", agent_lua)
        self.assertIn("function agent.maybe_chart_vision", agent_lua)
        self.assertIn("function agent.is_chunk_explored", agent_lua)
        self.assertIn("function agent.mark_vision_chunks_explored", agent_lua)
        self.assertIn("agent_explored_chunks", agent_lua)
        self.assertIn("VISION_CHART_CHUNK_RADIUS = 2", agent_lua)
        self.assertIn("5×5 chunks", agent_lua)
        self.assertNotIn("VISION_CHART_RADIUS = 64", agent_lua)
        # Freeplay one-shot starting chart (#591) — distinct from continuous vision.
        self.assertIn("function agent.chart_starting_area", agent_lua)
        self.assertIn("STARTING_CHART_DISTANCE = 200", agent_lua)
        self.assertIn("agent_starting_chart_done", agent_lua)
        self.assertIn("agent.chart_starting_area", agent_lua[ensure_fn:bootstrap_fn])
        self.assertIn("agent.chart_starting_area", agent_lua[bootstrap_fn:])
        # Throttled tick path must not re-chart the ±200 AABB every call.
        self.assertNotIn("chart_starting_area", tick_lua)
        self.assertIn("maybe_chart_vision", tick_lua)
        self.assertIn("agent.chart_vision", tick_lua)
        # Generate-with-FoW (#604) + headless bookkeep before force.chart (#468).
        self.assertIn("function agent.ensure_chunks_generated", agent_lua)
        self.assertIn("request_to_generate_chunks", agent_lua)
        self.assertIn("force_generate_chunk_requests", agent_lua)
        chart_fn = agent_lua.find("function agent.chart_vision")
        chart_end = agent_lua.find("function agent.maybe_chart_vision", chart_fn)
        chart_body = agent_lua[chart_fn:chart_end]
        ensure_idx = chart_body.find("ensure_chunks_generated")
        mark_idx = chart_body.find("mark_vision_chunks_explored")
        force_chart_idx = chart_body.find("force.chart")
        self.assertGreater(ensure_idx, 0)
        self.assertGreater(mark_idx, ensure_idx)
        self.assertGreater(force_chart_idx, mark_idx)
        start_fn = agent_lua.find("function agent.chart_starting_area")
        start_end = agent_lua.find("function agent.chart_vision", start_fn)
        start_body = agent_lua[start_fn:start_end]
        start_mark = start_body.find("mark_chunk_explored")
        start_chart = start_body.find("force.chart")
        self.assertGreater(start_mark, 0)
        self.assertGreater(start_chart, start_mark)
        bootstrap_body = agent_lua[bootstrap_fn:]
        self.assertIn("ensure_agent_character", bootstrap_body)

    def test_world_ready_bootstrap_lua_contract(self) -> None:
        """Offline guard #225/#341: bootstrap in on_init/tick; reads stay find-only."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        agent_lua = (mod_dir / "agent.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        tick_lua = (mod_dir / "tick.lua").read_text(encoding="utf-8")
        inv_lua = (mod_dir / "inventory.lua").read_text(encoding="utf-8")
        cq_lua = (mod_dir / "craft_queue.lua").read_text(encoding="utf-8")

        self.assertIn("bootstrap_if_needed", control_lua)
        self.assertIn("bootstrap_if_needed", tick_lua)
        self.assertIn("agent_world_bootstrapped", tick_lua)
        # on_load must not create / ensure / bootstrap entities.
        on_load_idx = control_lua.find("script.on_load")
        on_cfg_idx = control_lua.find("script.on_configuration_changed")
        self.assertGreater(on_load_idx, 0)
        self.assertGreater(on_cfg_idx, on_load_idx)
        on_load_body = control_lua[on_load_idx:on_cfg_idx]
        self.assertNotIn("bootstrap_if_needed", on_load_body)
        self.assertNotIn("ensure_agent_character", on_load_body)
        self.assertNotIn("create_entity", on_load_body)

        # get_state body stays find-only (bootstrap lives in on_init, not get_state).
        get_state_idx = control_lua.find("get_state = function")
        observe_idx = control_lua.find("observe = function")
        self.assertGreater(get_state_idx, 0)
        self.assertGreater(observe_idx, get_state_idx)
        get_state_body = control_lua[get_state_idx:observe_idx]
        self.assertIn("find_agent_character", get_state_body)
        self.assertNotIn("ensure_agent_character", get_state_body)
        self.assertNotIn("bootstrap_if_needed", get_state_body)

        self.assertIn("find_agent_character", inv_lua)
        self.assertNotIn("ensure_agent_character", inv_lua)
        self.assertNotIn("bootstrap_if_needed", inv_lua)
        self.assertIn("find_agent_character", cq_lua)
        self.assertNotIn("ensure_agent_character", cq_lua)
        self.assertNotIn("bootstrap_if_needed", cq_lua)
        # Orphan create_entity is the product actor path (#341).
        self.assertIn('create_entity({\n    name = "character"', agent_lua)
        self.assertNotIn("Clanker not connected", agent_lua)

    def test_craft_queue_decoder_unit(self) -> None:
        """decode_craft_queue_result: full payload, truncate reject, empty {}, missing char."""
        mod = load_server()
        # 25-entry full payload — proves no MCP-side QUEUE_CAP / first-N.
        items_25 = [
            {
                "index": i + 1,
                "recipe": "iron-gear-wheel" if i % 2 == 0 else "pipe",
                "count": 1,
                "prerequisite": False,
            }
            for i in range(25)
        ]
        ok_raw = json.dumps(
            {
                "ok": True,
                "entries": 25,
                "size": 25,
                "progress": 0.0,
                "total_count": 25,
                "items": items_25,
            }
        )
        result = mod._decode_craft_queue_result(ok_raw)
        self.assertFalse(result.get("isError", False))
        parsed = json.loads(result["content"][0]["text"])
        self.assertEqual(len(parsed["items"]), 25)
        self.assertEqual(parsed["entries"], 25)

        # Truncated: entries claims 25 but only 10 items.
        trunc = json.dumps(
            {
                "ok": True,
                "entries": 25,
                "size": 25,
                "progress": 0.0,
                "total_count": 10,
                "items": items_25[:10],
            }
        )
        result2 = mod._decode_craft_queue_result(trunc)
        self.assertTrue(result2["isError"])
        self.assertEqual(result2["content"][0]["text"], mod.ERR_QUEUE_INCOMPLETE)

        # Missing items / entries.
        missing_items = json.dumps(
            {"ok": True, "entries": 1, "size": 1, "progress": 0, "total_count": 1}
        )
        result3 = mod._decode_craft_queue_result(missing_items)
        self.assertTrue(result3["isError"])
        self.assertEqual(result3["content"][0]["text"], mod.ERR_QUEUE_INCOMPLETE)

        missing_entries = json.dumps(
            {"ok": True, "size": 0, "progress": 0, "total_count": 0, "items": []}
        )
        result4 = mod._decode_craft_queue_result(missing_entries)
        self.assertTrue(result4["isError"])
        self.assertEqual(result4["content"][0]["text"], mod.ERR_QUEUE_INCOMPLETE)

        # Empty queue: Lua helpers.table_to_json encodes {} for empty items.
        empty_obj = json.dumps(
            {
                "ok": True,
                "entries": 0,
                "size": 0,
                "progress": 0,
                "total_count": 0,
                "items": {},
            }
        )
        result5 = mod._decode_craft_queue_result(empty_obj)
        self.assertFalse(result5.get("isError", False))
        empty_parsed = json.loads(result5["content"][0]["text"])
        self.assertEqual(empty_parsed["items"], [])
        self.assertEqual(empty_parsed["entries"], 0)

        # Missing character.
        no_char = json.dumps({"ok": False, "error": "no agent character"})
        result6 = mod._decode_craft_queue_result(no_char)
        self.assertTrue(result6["isError"])
        self.assertEqual(result6["content"][0]["text"], "no agent character")

    def test_craft_queue_lua_contract(self) -> None:
        """Static guard: uncapped craft_queue.lua + control registration; no spawn."""
        cq_lua = (ROOT / "factorio-api" / "mod" / "factogent-api" / "craft_queue.lua").read_text(
            encoding="utf-8"
        )
        control_lua = (
            ROOT / "factorio-api" / "mod" / "factogent-api" / "control.lua"
        ).read_text(encoding="utf-8")
        self.assertNotIn("QUEUE_CAP", cq_lua)
        self.assertIn("find_agent_character", cq_lua)
        self.assertNotIn("ensure_agent_character", cq_lua)
        self.assertIn("get_craft_queue", control_lua)
        self.assertIn('require("craft_queue")', control_lua)

    def test_inventory_decoder_unit(self) -> None:
        """decode_inventory_result: ≥60 rows, {}→[], mismatches, missing char."""
        mod = load_server()
        inv_keys = ("main", "guns", "ammo", "armor", "trash")

        def empty_inv(*, distinct: int = 0, count: int = 0, items: Any = None) -> dict:
            if items is None:
                items = []
            return {
                "slots": 0,
                "free_slots": 0,
                "distinct": distinct,
                "count": count,
                "items": items,
            }

        # ≥60 distinct main rows + gun/ammo — proves no MCP-side INV_CAP / first-N.
        main_items = [
            {"name": f"very-long-prototype-name-for-payload-{i:03d}", "count": 1}
            for i in range(60)
        ]
        gun_items = [{"name": "pistol", "count": 1}]
        ammo_items = [{"name": "firearm-magazine", "count": 10}]
        inventories = {
            "main": {
                "slots": 80,
                "free_slots": 20,
                "distinct": 60,
                "count": 60,
                "items": main_items,
            },
            "guns": {
                "slots": 3,
                "free_slots": 2,
                "distinct": 1,
                "count": 1,
                "items": gun_items,
            },
            "ammo": {
                "slots": 3,
                "free_slots": 2,
                "distinct": 1,
                "count": 10,
                "items": ammo_items,
            },
            "armor": empty_inv(),
            "trash": empty_inv(),
        }
        ok_raw = json.dumps(
            {"ok": True, "unit_number": 42, "tick": 100, "inventories": inventories}
        )
        self.assertGreaterEqual(len(ok_raw), 4096)
        result = mod._decode_inventory_result(ok_raw)
        self.assertFalse(result.get("isError", False), result)
        parsed = json.loads(result["content"][0]["text"])
        self.assertEqual(len(parsed["inventories"]["main"]["items"]), 60)
        self.assertEqual(parsed["inventories"]["main"]["distinct"], 60)
        self.assertEqual(parsed["inventories"]["guns"]["items"][0]["name"], "pistol")
        self.assertEqual(parsed["inventories"]["ammo"]["items"][0]["count"], 10)

        # Empty items encoded as {} → [].
        empty_obj_inv = {
            "main": empty_inv(items={}),
            "guns": empty_inv(items={}),
            "ammo": empty_inv(items={}),
            "armor": empty_inv(items={}),
            "trash": empty_inv(items={}),
        }
        empty_raw = json.dumps(
            {"ok": True, "unit_number": 1, "tick": 1, "inventories": empty_obj_inv}
        )
        result_empty = mod._decode_inventory_result(empty_raw)
        self.assertFalse(result_empty.get("isError", False), result_empty)
        empty_parsed = json.loads(result_empty["content"][0]["text"])
        for key in inv_keys:
            self.assertEqual(empty_parsed["inventories"][key]["items"], [])

        # One row dropped (len != distinct).
        dropped = json.loads(ok_raw)
        dropped["inventories"]["main"]["items"] = main_items[:59]
        result_drop = mod._decode_inventory_result(json.dumps(dropped))
        self.assertTrue(result_drop["isError"])
        self.assertEqual(result_drop["content"][0]["text"], mod.ERR_INVENTORY_INCOMPLETE)

        # One count off (sum != count).
        count_off = json.loads(ok_raw)
        count_off["inventories"]["main"]["count"] = 59
        result_count = mod._decode_inventory_result(json.dumps(count_off))
        self.assertTrue(result_count["isError"])
        self.assertEqual(result_count["content"][0]["text"], mod.ERR_INVENTORY_INCOMPLETE)

        # One of the five keys missing.
        missing_key = json.loads(ok_raw)
        del missing_key["inventories"]["trash"]
        result_key = mod._decode_inventory_result(json.dumps(missing_key))
        self.assertTrue(result_key["isError"])
        self.assertEqual(result_key["content"][0]["text"], mod.ERR_INVENTORY_INCOMPLETE)

        # Missing character.
        no_char = json.dumps({"ok": False, "error": "no agent character"})
        result_no = mod._decode_inventory_result(no_char)
        self.assertTrue(result_no["isError"])
        self.assertEqual(result_no["content"][0]["text"], "no agent character")

    def test_inventory_lua_contract(self) -> None:
        """Static guard: uncapped inventory.lua + control registration; no spawn."""
        inv_lua = (ROOT / "factorio-api" / "mod" / "factogent-api" / "inventory.lua").read_text(
            encoding="utf-8"
        )
        control_lua = (
            ROOT / "factorio-api" / "mod" / "factogent-api" / "control.lua"
        ).read_text(encoding="utf-8")
        self.assertNotIn("INV_CAP", inv_lua)
        self.assertNotIn("QUEUE_CAP", inv_lua)
        self.assertIn("find_agent_character", inv_lua)
        self.assertNotIn("ensure_agent_character", inv_lua)
        self.assertIn("get_inventory", control_lua)
        self.assertIn('require("inventory")', control_lua)
        self.assertIn("inventory error", control_lua)

    def test_inventory_slot_summary_contract(self) -> None:
        """Static guard (#810): capped inventory_summary/INV_CAP gone;
        get_state uses inventory_slot_summary; write tools stop echoing."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        for lua in sorted(mod_dir.glob("*.lua")):
            text = lua.read_text(encoding="utf-8")
            self.assertNotIn("inventory_summary", text, lua.name)
            self.assertNotIn("INV_CAP", text, lua.name)
        agent_lua = (mod_dir / "agent.lua").read_text(encoding="utf-8")
        self.assertIn(
            "function agent.inventory_slot_summary(character)", agent_lua
        )
        self.assertIn("count_empty_stacks", agent_lua)
        self.assertIn("slots = #inv", agent_lua)
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        self.assertIn(
            "inventory = agent.inventory_slot_summary(character)", control_lua
        )
        for name in (
            "move.lua",
            "place.lua",
            "mine.lua",
            "craft.lua",
            "pickup_items.lua",
            "entity_inventory.lua",
        ):
            text = (mod_dir / name).read_text(encoding="utf-8")
            self.assertNotIn("inventory_summary", text, name)
            self.assertNotIn("agent_inventory", text, name)
        mcp_src = (ROOT / "factorio-mcp" / "mcp_constants.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("agent_inventory", mcp_src)

    def test_entity_inventory_decoder_unit(self) -> None:
        """decode_entity_inventory_result: {}→[], completeness, unknown key reject."""
        mod = load_server()

        def inv(*, distinct: int = 0, count: int = 0, items: Any = None) -> dict:
            if items is None:
                items = []
            return {
                "slots": 1,
                "free_slots": 0 if distinct else 1,
                "distinct": distinct,
                "count": count,
                "items": items,
            }

        ok_raw = json.dumps(
            {
                "ok": True,
                "name": "stone-furnace",
                "position": {"x": 1.5, "y": 2.5},
                "unit_number": 42,
                "tick": 100,
                "inventories": {
                    "fuel": inv(distinct=1, count=5, items=[{"name": "coal", "count": 5}]),
                    "input": inv(items={}),
                    "output": inv(items={}),
                },
            }
        )
        result = mod._decode_entity_inventory_result(ok_raw)
        self.assertFalse(result.get("isError", False), result)
        parsed = json.loads(result["content"][0]["text"])
        self.assertEqual(parsed["inventories"]["fuel"]["items"][0]["name"], "coal")
        self.assertEqual(parsed["inventories"]["input"]["items"], [])
        self.assertEqual(parsed["inventories"]["output"]["items"], [])

        # Burner drill: fuel only (no aliased output/input).
        drill_raw = json.dumps(
            {
                "ok": True,
                "name": "burner-mining-drill",
                "position": {"x": 0, "y": 0},
                "unit_number": 7,
                "tick": 1,
                "inventories": {
                    "fuel": inv(items={}),
                },
            }
        )
        drill_result = mod._decode_entity_inventory_result(drill_raw)
        self.assertFalse(drill_result.get("isError", False), drill_result)
        drill_parsed = json.loads(drill_result["content"][0]["text"])
        self.assertNotIn("input", drill_parsed["inventories"])
        self.assertNotIn("output", drill_parsed["inventories"])
        self.assertEqual(drill_parsed["inventories"]["fuel"]["items"], [])

        # len != distinct
        dropped = json.loads(ok_raw)
        dropped["inventories"]["fuel"]["items"] = []
        result_drop = mod._decode_entity_inventory_result(json.dumps(dropped))
        self.assertTrue(result_drop["isError"])
        self.assertEqual(result_drop["content"][0]["text"], mod.ERR_INVENTORY_INCOMPLETE)

        # sum != count
        count_off = json.loads(ok_raw)
        count_off["inventories"]["fuel"]["count"] = 4
        result_count = mod._decode_entity_inventory_result(json.dumps(count_off))
        self.assertTrue(result_count["isError"])
        self.assertEqual(result_count["content"][0]["text"], mod.ERR_INVENTORY_INCOMPLETE)

        # #771: module key now ACCEPTED (read set includes module).
        with_module = json.loads(ok_raw)
        with_module["inventories"]["module"] = inv(items={})
        result_mod = mod._decode_entity_inventory_result(json.dumps(with_module))
        self.assertFalse(result_mod.get("isError", False), result_mod)
        mod_parsed = json.loads(result_mod["content"][0]["text"])
        self.assertEqual(mod_parsed["inventories"]["module"]["items"], [])

        # Truly unknown key rejected.
        with_banana = json.loads(ok_raw)
        with_banana["inventories"]["banana"] = inv(items={})
        result_banana = mod._decode_entity_inventory_result(json.dumps(with_banana))
        self.assertTrue(result_banana["isError"])
        self.assertEqual(
            result_banana["content"][0]["text"], mod.ERR_INVENTORY_INCOMPLETE
        )

        # Empty inventories map.
        empty_map = json.dumps(
            {
                "ok": True,
                "name": "x",
                "position": {"x": 0, "y": 0},
                "unit_number": 1,
                "tick": 1,
                "inventories": {},
            }
        )
        result_empty = mod._decode_entity_inventory_result(empty_map)
        self.assertTrue(result_empty["isError"])
        self.assertEqual(result_empty["content"][0]["text"], mod.ERR_INVENTORY_INCOMPLETE)

        no_char = json.dumps({"ok": False, "error": "no agent character"})
        result_no = mod._decode_entity_inventory_result(no_char)
        self.assertTrue(result_no["isError"])
        self.assertEqual(result_no["content"][0]["text"], "no agent character")

    def test_craft_error_taxonomy_lua_contract(self) -> None:
        """Static guard (#227): craft.lua discriminates locked / hand / ingredients."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        craft_lua = (mod_dir / "craft.lua").read_text(encoding="utf-8")
        self.assertIn('util.err_result("unknown recipe")', craft_lua)
        self.assertIn('util.err_result("recipe locked")', craft_lua)
        self.assertIn('util.err_result("not hand-craftable")', craft_lua)
        self.assertIn('util.err_result("missing ingredients")', craft_lua)
        self.assertIn("force.recipes[recipe]", craft_lua)
        self.assertIn("force_recipe.enabled", craft_lua)
        self.assertIn("is_hand_craftable", craft_lua)
        self.assertIn("get_hand_crafting_disabled_for_recipe", craft_lua)
        self.assertIn("crafting_categories", craft_lua)
        self.assertIn('entry.type == "fluid"', craft_lua)
        # Taxonomy must run before the craftable-count → missing-ingredients path.
        locked_idx = craft_lua.find('util.err_result("recipe locked")')
        hand_idx = craft_lua.find('util.err_result("not hand-craftable")')
        miss_idx = craft_lua.find('util.err_result("missing ingredients")')
        self.assertGreater(locked_idx, 0)
        self.assertGreater(hand_idx, locked_idx)
        self.assertGreater(miss_idx, hand_idx)
        self.assertIn("begin_crafting", craft_lua)
        self.assertIn("get_craftable_count", craft_lua)

    def test_craft_stats_production_credit_contract(self) -> None:
        """Static guard (#235): craft completion credits on_flow; cancel must not."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        stats_lua = (mod_dir / "craft_stats.lua").read_text(encoding="utf-8")
        craft_lua = (mod_dir / "craft.lua").read_text(encoding="utf-8")
        tick_lua = (mod_dir / "tick.lua").read_text(encoding="utf-8")
        self.assertIn("get_item_production_statistics", stats_lua)
        self.assertIn("on_flow", stats_lua)
        self.assertIn("craft_stats.arm", craft_lua)
        self.assertIn('require("craft_stats")', craft_lua)
        self.assertIn('require("craft_stats")', tick_lua)
        self.assertIn("craft_stats.tick", tick_lua)
        self.assertIn("craft_stats.clear", tick_lua)
        self.assertIn("craft_stats.is_armed", tick_lua)
        # Credit at completion watch, not only begin_crafting.
        self.assertIn("function craft_stats.tick", stats_lua)
        self.assertIn("function craft_stats.credit_recipe", stats_lua)
        # Completion signals only: inv_gain / near-done / same-recipe progress reset.
        # Cancel/unfinished head disappearance must NOT credit (no loose mid-progress branch).
        self.assertIn("looks_like_completion", stats_lua)
        self.assertIn("inv_gain", stats_lua)
        self.assertIn("prev_progress >= 0.98", stats_lua)
        self.assertIn(
            "head_still_same_recipe and curr_progress + 0.001 < prev_progress",
            stats_lua,
        )
        self.assertNotIn("prev_progress > 0.05", stats_lua)
        self.assertIn("skip non-complete", stats_lua)

    def test_entity_inventory_lua_contract(self) -> None:
        """Static guard: entity_inventory.lua type-gated inventories.

        #771: module READS join the read set (get_module_inventory,
        pcall-gated in read_all); module WRITES stay rejected (#163).
        """
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        ei_lua = (mod_dir / "entity_inventory.lua").read_text(encoding="utf-8")
        inv_lua = (mod_dir / "inventory.lua").read_text(encoding="utf-8")
        util_lua = (mod_dir / "util.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        self.assertIn("can_reach_entity", ei_lua)
        self.assertIn("get_fuel_inventory", ei_lua)
        self.assertIn("CRAFTER_INV_TYPES", ei_lua)
        self.assertIn("CHEST_TYPES", ei_lua)
        self.assertIn('["furnace"] = true', ei_lua)
        self.assertIn('["container"] = true', ei_lua)
        # Labs are not crafters: lab_input only (#229); never crafter_input fallback.
        self.assertNotIn('["lab"] = true', ei_lua)
        self.assertIn("lab_input", ei_lua)
        self.assertIn('entity.type == "lab"', ei_lua)
        self.assertNotIn("mining-drill", ei_lua)
        self.assertNotIn("pumpjack", ei_lua)
        self.assertIn("crafter_input", ei_lua)
        self.assertIn("inventory_contents", util_lua)
        self.assertIn("util.inventory_contents", inv_lua)
        self.assertNotIn("teleport", ei_lua)
        # #771: module READS via pcall-gated get_module_inventory() in the
        # read path (read_all / READ_KEY_ORDER); writes stay fuel/input/output.
        self.assertIn("get_module_inventory", ei_lua)
        self.assertIn("READ_KEY_ORDER", ei_lua)
        self.assertIn('if key == "module" then', ei_lua)
        self.assertIn("pcall", ei_lua)
        # Read path must find-only (never ensure/spawn); FoW-only (#559).
        get_fn = ei_lua.find("function entity_inventory.get")
        insert_fn = ei_lua.find("function entity_inventory.insert")
        take_fn = ei_lua.find("function entity_inventory.take")
        self.assertGreater(get_fn, 0)
        self.assertGreater(insert_fn, 0)
        self.assertGreater(take_fn, 0)
        get_body = ei_lua[get_fn:]
        write_body = ei_lua[insert_fn:get_fn]
        # #771: insert/take key validation still rejects "module" (writes = #163).
        self.assertIn(
            'inv_key ~= "fuel" and inv_key ~= "input" and inv_key ~= "output"',
            write_body,
        )
        charted_fn = ei_lua.find("local function resolve_charted_entity")
        self.assertGreater(charted_fn, 0)
        charted_body = ei_lua[charted_fn:get_fn]
        # get uses charted FoW resolve — not reach / same-surface character.
        self.assertIn("resolve_charted_entity(args)", get_body)
        self.assertNotIn("resolve_character_and_entity", get_body)
        self.assertNotIn("can_reach_entity", get_body)
        self.assertNotIn("find_agent_character", get_body)
        self.assertNotIn("ensure_agent_character", get_body)
        self.assertIn("chunk_visibility", charted_body)
        self.assertIn('"uncharted"', charted_body)
        self.assertIn('"not visible"', charted_body)
        self.assertNotIn("can_reach_entity", charted_body)
        self.assertNotIn("find_agent_character", charted_body)
        self.assertNotIn("ensure_agent_character", charted_body)
        # insert/take keep entity-surface reach (gate lives in shared write resolve).
        self.assertIn("resolve_character_and_entity(args, true)", write_body)
        reach_fn = ei_lua.find("local function resolve_character_and_entity")
        self.assertGreater(reach_fn, 0)
        reach_body = ei_lua[reach_fn:charted_fn]
        self.assertIn("can_reach_entity", reach_body)
        self.assertIn('"out of range"', reach_body)
        self.assertIn("find_agent_character", reach_body)
        self.assertIn("ensure_agent_character", reach_body)
        # #966: uncharted seed before lookup; entity chunk before wrong force.
        self.assertIn("function entity_inventory.aim_uncharted", ei_lua)
        self.assertIn("aim_uncharted", reach_body)
        seed_idx = reach_body.find("aim_uncharted")
        lookup_idx = reach_body.find("find_entity_target")
        force_idx = reach_body.find('"wrong force"')
        entity_gate = reach_body.find("aim_uncharted", seed_idx + 1)
        self.assertGreater(seed_idx, 0)
        self.assertGreater(lookup_idx, seed_idx)
        self.assertGreater(entity_gate, lookup_idx)
        self.assertGreater(force_idx, entity_gate)
        charted_seed = charted_body.find("aim_uncharted")
        charted_lookup = charted_body.find("find_entity_target")
        charted_force = charted_body.find('"wrong force"')
        charted_entity = charted_body.find("aim_uncharted", charted_seed + 1)
        self.assertGreater(charted_seed, 0)
        self.assertGreater(charted_lookup, charted_seed)
        self.assertGreater(charted_entity, charted_lookup)
        self.assertGreater(charted_force, charted_entity)
        self.assertIn("find_agent_character", ei_lua)
        self.assertIn("ensure_agent_character", ei_lua)
        self.assertIn("insert", control_lua)
        self.assertIn("take", control_lua)
        self.assertIn("get_entity_inventory", control_lua)
        self.assertIn('require("entity_inventory")', control_lua)
        self.assertIn("entity inventory error", control_lua)
        # #196: explicit-count partial capacity must undo destination then
        # fully restore source. #880 scoped this to explicit counts only:
        # no-count insert keeps the partial fill and returns the remainder.
        insert_body = ei_lua[insert_fn:take_fn]
        take_body = ei_lua[take_fn:get_fn]
        self.assertIn("inserted < count", insert_body)
        self.assertIn("inv.remove", insert_body)
        self.assertIn("main.insert({ name = item, count = count })", insert_body)
        self.assertIn('util.err_result("cannot insert")', insert_body)
        # #880: no-count split-to-fit — remainder computed from the actual
        # insert, payload reports the inserted count (truthful).
        self.assertIn("count - inserted", insert_body)
        self.assertIn(
            "success_payload(ctx.entity, inv_key, item, inserted)", insert_body
        )
        self.assertIn("inserted < count", take_body)
        self.assertIn("main.remove", take_body)
        self.assertIn("inv.insert({ name = item, count = count })", take_body)
        self.assertIn('util.err_result("cannot insert")', take_body)
        self.assertNotIn("remainder", take_body)
        # #523 take omit → all available (capped); #880 insert omit →
        # fill-to-capacity with NO request cap (machine capacity is the limit).
        self.assertIn("parse_explicit_count", ei_lua)
        self.assertIn("parse_explicit_count(args)", take_body)
        self.assertIn("inv.get_item_count(item)", take_body)
        self.assertIn("util.ENTITY_INV_COUNT_MAX", take_body)
        self.assertIn("count == nil", take_body)
        self.assertIn("parse_explicit_count(args)", insert_body)
        self.assertIn("main.get_item_count(item)", insert_body)
        self.assertNotIn("ENTITY_INV_COUNT_MAX", insert_body)
        self.assertIn("count == nil", insert_body)
        self.assertNotIn("parse_count(args)", insert_body)
        self.assertNotIn("parse_count", ei_lua)
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(encoding="utf-8")
        skill_smelt = (
            ROOT / "skill-library" / "smelting-and-furnaces" / "SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertIn("omit = all available", docs_api)
        self.assertIn("#523", docs_api)
        self.assertIn("#528", docs_api)
        # #880: insert docs carry the new fill-to-capacity wording (take rows
        # keep "omit = all available" above).
        self.assertIn("fill the machine to capacity", docs_api)
        self.assertIn("omit = all available", readme)
        self.assertIn("#528", readme)
        self.assertIn("fill the machine to capacity", readme)
        self.assertIn("omit `count` to take all available", skill_smelt)
        self.assertIn("Omit `count` fills the machine to capacity", skill_smelt)
        # #559 / #66: live-visible remote get vs hand-reach writes in docs/skills/MCP.
        self.assertIn("uncharted", docs_api)
        self.assertIn("not visible", docs_api)
        self.assertIn("#559", docs_api)
        self.assertIn("chunk_visibility", docs_api)
        self.assertIn("uncharted", readme)
        self.assertIn("not visible", readme)
        self.assertIn("#559", readme)
        mcp_mod = load_server()
        get_tool = next(
            t for t in mcp_mod.TOOLS if t["name"] == "get_entity_inventory"
        )
        self.assertIn("live-visible", get_tool["description"].lower())
        self.assertIn("uncharted", get_tool["description"].lower())
        self.assertIn("not visible", get_tool["description"].lower())
        self.assertNotIn("out of range", get_tool["description"].lower())
        skill_coords = (
            ROOT / "skill-library" / "coordinates-and-terrain" / "SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertIn("uncharted", skill_coords)
        self.assertIn("not visible", skill_coords)
        self.assertIn("3-tier FoW", skill_coords)
        self.assertIn("radar", skill_coords.lower())
        self.assertIn("roboport", skill_coords.lower())
        # Reach table must not group get with insert/take on one row.
        self.assertNotIn(
            "`insert`** / **`take`** / **`get_entity_inventory`",
            skill_coords,
        )
        skill_space = (
            ROOT / "skill-library" / "space-platform-basics" / "SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertIn("get_entity_inventory", skill_space)
        self.assertIn("not** on that surface", skill_space)
        # #208: crafter output insert rejected before character main.remove.
        self.assertIn('inv_key == "output" and CRAFTER_INV_TYPES[ctx.entity.type]', insert_body)
        self.assertIn("Crafter output is take-only (#208)", insert_body)
        gate_idx = insert_body.find(
            'inv_key == "output" and CRAFTER_INV_TYPES[ctx.entity.type]'
        )
        remove_idx = insert_body.find("main.remove")
        self.assertGreater(gate_idx, 0)
        self.assertGreater(remove_idx, gate_idx)

    def test_get_entity_lua_contract(self) -> None:
        """Static guard (#771): get_entity 3-tier fail-closed read, no spawn."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        ge_lua = (mod_dir / "get_entity.lua").read_text(encoding="utf-8")
        er_lua = (mod_dir / "entity_runtime.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        # No-spawn invariant (#559 / #66): find-only, never ensure/spawn.
        self.assertNotIn("ensure_agent_character", ge_lua)
        self.assertNotIn("teleport", ge_lua)
        self.assertIn("chunk_visibility", ge_lua)
        # Fail closed on the SEED chunk BEFORE the entity lookup: fogged
        # coordinates never reveal whether an entity exists.
        run_fn = ge_lua.find("function get_entity.run")
        self.assertGreater(run_fn, 0)
        run_body = ge_lua[run_fn:]
        seed_idx = run_body.find("seed_chunk")
        lookup_idx = run_body.find("find_target(")
        self.assertGreater(seed_idx, 0)
        self.assertGreater(lookup_idx, seed_idx)
        self.assertIn('"uncharted"', ge_lua)
        self.assertIn('"no entity"', ge_lua)
        # charted tier hides moving non-player units + ground piles (observe parity).
        self.assertIn("is_hidden_under_fog", ge_lua)
        # Composes the shared helpers (no duplicated domain logic).
        self.assertIn("entity_inventory.read_all", ge_lua)
        self.assertIn("entity_runtime.live_state", ge_lua)
        self.assertIn("prototype_stats.machine_stats", ge_lua)
        self.assertIn("bounding_box", ge_lua)
        # Inventories only on player-force entities (plan §2).
        self.assertIn("ent.force == chart_force", ge_lua)
        # live_state lives in entity_runtime.lua with pcall-guarded reads.
        self.assertIn("function entity_runtime.live_state", er_lua)
        self.assertIn("pcall_read", er_lua)
        # control.lua registration + pcall wrapper.
        self.assertIn('require("get_entity")', control_lua)
        self.assertIn("get_entity.run", control_lua)
        # Docs / skills / instructions gates (player-skills PASS, auditor #775).
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        self.assertIn("get_entity", docs_api)
        staging = (ROOT / "docs" / "staging-get-entity.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("get_entity", staging)
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(encoding="utf-8")
        self.assertIn("get_entity", readme)
        # Forty tools since #981 added wait (was Thirty-nine).
        self.assertIn("Forty tools", readme)
        player_md = (ROOT / "player" / "instructions.md").read_text(encoding="utf-8")
        self.assertIn("get_entity", player_md)
        qa_md = (ROOT / "qa" / "instructions.md").read_text(encoding="utf-8")
        self.assertIn("get_entity", qa_md)
        skill_coords = (
            ROOT / "skill-library" / "coordinates-and-terrain" / "SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertIn("get_entity", skill_coords)

    def test_entity_connections_lua_contract(self) -> None:
        """Static guard (#829): sparse reverse-topology `connections` block.

        entity_connections.lua: pcall dot-call reads, real 2.1 fluid/wire/
        logistic APIs, caps + truncated, no update_connections / spawn;
        get_entity.lua attaches only on the visible tier.
        """
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        ec_lua = (mod_dir / "entity_connections.lua").read_text(
            encoding="utf-8"
        )
        ge_lua = (mod_dir / "get_entity.lua").read_text(encoding="utf-8")
        # pcall-guarded reads only — no colon calls on LuaObject (#721/#891).
        self.assertIn("pcall(fn)", ec_lua)
        self.assertNotIn(":get_fluid_box_neighbours", ec_lua)
        self.assertNotIn(":get_wire_connectors", ec_lua)
        self.assertNotIn(":find_entities_filtered", ec_lua)
        # Caps + truncated flag (#772 precedent): an agent seeing exactly
        # CAP rows must be able to tell "24" from "capped".
        self.assertIn("FEEDERS_CAP", ec_lua)
        self.assertIn("FLUID_CONN_CAP", ec_lua)
        self.assertIn("CIRCUIT_CONN_CAP", ec_lua)
        self.assertIn("truncated", ec_lua)
        # Real 2.1 fluid API only — the 1.x shapes were removed in 2.0 and
        # must never reappear (issue #829's body carried the stale shape).
        self.assertIn("fluids_count", ec_lua)
        self.assertIn("get_fluid_box_neighbours", ec_lua)
        self.assertNotIn("LuaFluidBox", ec_lua)
        self.assertNotIn("ent.fluidbox", ec_lua)
        self.assertNotIn("get_connections", ec_lua)
        # Wires: get_wire_connectors(false) + real_connections .target.owner.
        self.assertIn("get_wire_connectors(false)", ec_lua)
        self.assertIn("real_connections", ec_lua)
        self.assertIn("circuit_red", ec_lua)
        self.assertIn("circuit_green", ec_lua)
        # Logistic: cells (never roboports — no such attribute) + robots.
        self.assertIn("logistic_network", ec_lua)
        self.assertIn("cells", ec_lua)
        self.assertIn("available_logistic_robots", ec_lua)
        self.assertNotIn("roboports", ec_lua)
        # Feeders: drop/pickup target matching + held stack + the
        # per-neighbour chunk-visibility gate (live entity state — plan §1
        # asymmetry: fluid/wire/logistic are static topology).
        self.assertIn("drop_target", ec_lua)
        self.assertIn("pickup_target", ec_lua)
        self.assertIn("held_stack", ec_lua)
        self.assertIn("chunk_visibility", ec_lua)
        self.assertIn('type = { "inserter", "mining-drill" }', ec_lua)
        # No spawn; no update_connections (#732 corruption guard).
        self.assertNotIn("ensure_agent_character", ec_lua)
        self.assertNotIn("create_entity", ec_lua)
        self.assertNotIn("update_connections", ec_lua)
        # get_entity attaches connections on the VISIBLE tier only: after
        # the charted branch's return (zero fog leak).
        self.assertIn('require("entity_connections")', ge_lua)
        charted_ret = ge_lua.find("return util.ok_result(row)")
        read_idx = ge_lua.find("entity_connections.read(")
        self.assertGreater(charted_ret, 0)
        self.assertGreater(read_idx, charted_ret)
        # Docs / tool-description sync (#829).
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("fluid_connections", docs_api)
        self.assertIn("circuit_connections", docs_api)
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("fluid_connections", readme)
        import mcp_constants as consts

        ge_desc = next(
            t["description"] for t in consts.TOOLS if t["name"] == "get_entity"
        )
        self.assertIn("connections", ge_desc)
        self.assertIn("fluid_connections", ge_desc)

    def test_get_entity_recipe_rates_contract(self) -> None:
        """Static guard (#844): sparse effective recipe_rates in live_state.

        entity_runtime.lua: real 2.1 product fields only (independent_
        probability read + non-trivial shared_probability exclusion — no
        bare probability field, no silent 1.0 default, #806 trap), LuaRecipe
        type discipline (no force-level productivity_bonus double-count;
        prototype-side maximum_productivity clamp), previous_recipe furnace
        fallback, visible-tier-only attach, empty-sub-list omission +
        emitted increment. Docs/description/skills stay in sync.
        """
        import re

        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        er_lua = (mod_dir / "entity_runtime.lua").read_text(encoding="utf-8")
        ge_lua = (mod_dir / "get_entity.lua").read_text(encoding="utf-8")
        # Real-field iteration (#806 trap: no fabricated fields).
        for field in (
            "independent_probability",
            "shared_probability",
            "amount_min",
            "amount_max",
            "ignored_by_productivity",
            "maximum_productivity",
            "previous_recipe",
        ):
            self.assertIn(field, er_lua)
        # Bare `probability` banned (word boundary — the independent_/
        # shared_-prefixed names are the real 2.1 fields and stay allowed).
        self.assertIsNone(re.search(r"(?<!\w)probability\b", er_lua))
        # Skip-path pin: the trivial {0,1} shared-range gate must exist —
        # non-trivial ranges exclude the product; a missing read must never
        # default to 1.0.
        self.assertIn("smin <= 0", er_lua)
        self.assertIn("smax >= 1", er_lua)
        # Consultant-review nit: an unreadable shared_probability must
        # exclude (comment says "non-trivial (or unreadable) → EXCLUDE") —
        # pin the else branch against comment/code drift.
        self.assertIn("emit = false", er_lua)
        # Banned helper name (#904): recipe_of does not exist.
        self.assertNotIn("recipe_of", er_lua)
        # LuaRecipe type discipline: never add the force-level recipe
        # productivity_bonus on top of ent.productivity_bonus.
        self.assertNotIn("rec.productivity_bonus", er_lua)
        self.assertNotIn("recipe.productivity_bonus", er_lua)
        # Userdata discipline (review finding #1, PR #918): rproto is a
        # LuaRecipePrototype LuaObject (userdata), never a plain table —
        # the nil-gate must stay and the table-type shapes must never
        # re-enter (they would silently kill every rate).
        self.assertIn("if rproto == nil then", er_lua)
        self.assertNotIn('type(rproto) ~= "table"', er_lua)
        self.assertNotIn('type(rname) == "table"', er_lua)
        self.assertNotIn('type(nested) == "table"', er_lua)
        # Dot-call get_recipe() inside pcall (#505/#728 discipline).
        self.assertIn("ent.get_recipe()", er_lua)
        # Sparse attach: recipe_rates set + emitted increment together.
        attach = er_lua.find("state.recipe_rates")
        self.assertGreater(attach, 0)
        self.assertIn("emitted = emitted + 1", er_lua[attach:attach + 300])
        # Empty sub-lists omitted (a recipe with one empty list must not
        # ship [] — whole rates key omitted when both lists are empty).
        self.assertIn("#inputs > 0", er_lua)
        # Visible-tier-only: get_entity composes live_state AFTER the
        # charted early return; recipe_rates never appears in get_entity.
        self.assertNotIn("recipe_rates", ge_lua)
        run_fn = ge_lua.find("function get_entity.run")
        self.assertGreater(run_fn, 0)
        run_body = ge_lua[run_fn:]
        charted_idx = run_body.find('if vis == "charted" then')
        live_idx = run_body.find("entity_runtime.live_state")
        self.assertGreater(charted_idx, 0)
        self.assertGreater(live_idx, charted_idx)
        # Doc sync: docs row + README + tool description + skills.
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("recipe_rates", docs_api)
        self.assertIn("shared_probability", docs_api)
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("recipe_rates", readme)
        import mcp_constants as consts

        ge_desc = next(
            t["description"] for t in consts.TOOLS if t["name"] == "get_entity"
        )
        self.assertIn("recipe_rates", ge_desc)
        self.assertIn("shared_probability", ge_desc)
        skill_craft = (
            ROOT / "skill-library" / "craft-place-crafting-machine" / "SKILL.md"
        ).read_text(encoding="utf-8")
        skill_packs = (
            ROOT / "skill-library" / "science-pack-crafting" / "SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertIn("recipe_rates", skill_craft)
        self.assertIn("recipe_rates", skill_packs)

    def test_get_entity_own_quality_contract(self) -> None:
        """Static guard (#906/#930): the dead effects.quality entry stays
        removed; live_state exposes the entity's OWN quality sparsely
        (item-row precedent: "normal" omitted as noise).
        """
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        er_lua = (mod_dir / "entity_runtime.lua").read_text(encoding="utf-8")
        # #806 trap: quality_bonus does not exist on LuaEntity in 2.1 —
        # the fabricated effects.quality read must never come back.
        self.assertNotIn("quality_bonus", er_lua)
        # Own-quality read: pcall-guarded ent.quality + prototype .name
        # hop (LuaPrototypeBase.name); non-normal tier names only.
        self.assertIn("return ent.quality", er_lua)
        self.assertIn("return quality.name", er_lua)
        self.assertIn('qname ~= "normal"', er_lua)
        # effects.quality had no consumer: only effects.productivity
        # feeds compute_recipe_rates (#844).
        self.assertIn(
            "compute_recipe_rates(ent, speed, effects.productivity)", er_lua
        )
        # Doc + tool-description sync.
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("sparse own `quality`", docs_api)
        import mcp_constants as consts

        ge_desc = next(
            t["description"] for t in consts.TOOLS if t["name"] == "get_entity"
        )
        self.assertIn("own quality", ge_desc)

    def test_get_entity_electric_network_contract(self) -> None:
        """Static guard (#984): pole network stats via the 2.1.28 path.

        electric_network.lua reads ent.electric_network
        (LuaElectricSubNetwork) under pcall_read, then parent_network
        (LuaElectricNetwork), then parent.flow_last_tick and
        parent.statistics. electric_network_statistics is a
        LuaFlowStatistics fallback only — never flow_last_tick on the
        sub-network or on statistics. 5s get_flow_count is dot-called;
        output = production, input = consumption, * 60.
        """
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        en_lua = (mod_dir / "electric_network.lua").read_text(
            encoding="utf-8"
        )
        er_lua = (mod_dir / "entity_runtime.lua").read_text(encoding="utf-8")
        ge_lua = (mod_dir / "get_entity.lua").read_text(encoding="utf-8")
        self.assertIn('require("electric_network")', er_lua)
        self.assertIn("electric_network.read_id", er_lua)
        self.assertIn("electric_network.read_pole_summary", er_lua)
        self.assertIn('etype == "electric-pole"', er_lua)
        # Visible-tier only: live_state is composed after charted return.
        run_fn = ge_lua.find("function get_entity.run")
        self.assertGreater(run_fn, 0)
        run_body = ge_lua[run_fn:]
        charted_idx = run_body.find('if vis == "charted" then')
        live_idx = run_body.find("entity_runtime.live_state")
        self.assertGreater(charted_idx, 0)
        self.assertGreater(live_idx, charted_idx)
        self.assertNotIn("electric_network", ge_lua)
        # Real 2.1.28 hierarchy, pcall-guarded.
        self.assertIn("return ent.electric_network", en_lua)
        self.assertIn("return sub.parent_network", en_lua)
        self.assertIn("return parent.flow_last_tick", en_lua)
        self.assertIn("return parent.statistics", en_lua)
        self.assertIn("return ent.electric_network_statistics", en_lua)
        self.assertIn("pcall_read", en_lua)
        # Never treat LuaElectricSubNetwork / LuaFlowStatistics as
        # LuaElectricNetwork: no flow_last_tick on those objects.
        self.assertNotIn("sub.flow_last_tick", en_lua)
        self.assertNotIn("ent.electric_network.flow_last_tick", en_lua)
        self.assertNotIn(
            "electric_network_statistics.flow_last_tick", en_lua
        )
        self.assertNotIn("stats.flow_last_tick", en_lua)
        # flow table guard before reading keys (pcall_read may be nil).
        self.assertIn('type(flow) ~= "table"', en_lua)
        for field in (
            "maximum_production",
            "maximum_consumption",
            "total_transfer",
            "consumption_satisfaction",
            "production_satisfaction",
        ):
            self.assertIn(field, en_lua)
        self.assertIn("stats.get_flow_count", en_lua)
        self.assertNotIn(":get_flow_count", en_lua)
        self.assertIn(
            "defines.flow_precision_index.five_seconds", en_lua
        )
        self.assertIn('category == "output"', en_lua)
        self.assertIn('"input"', en_lua)
        self.assertIn("* 60", en_lua)
        self.assertIn("output_quality_counts", en_lua)
        self.assertIn("input_quality_counts", en_lua)
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("electric_network.lua", docs_api)
        self.assertIn("electric_network_id", docs_api)
        self.assertIn("electric_network", docs_api)
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("electric_network_id", readme)
        self.assertIn("electric_network", readme)
        skill = (
            ROOT / "skill-library" / "power-poles-and-steam" / "SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertIn("electric_network_id", skill)
        self.assertIn("max_production_w", skill)
        self.assertIn("get_entity", skill)
        import mcp_constants as consts

        ge_desc = next(
            t["description"] for t in consts.TOOLS if t["name"] == "get_entity"
        )
        self.assertIn("electric_network_id", ge_desc)
        self.assertIn("electric_network", ge_desc)
        self.assertIn("max_production_w", ge_desc)
        self.assertIn("LuaElectricSubNetwork.id + 1", ge_desc)

    def test_get_entity_decoder_normalizes_empty_items(self) -> None:
        """decode_action_result normalizes inventories.*.items {} → [] (#771)."""
        mod = load_server()
        raw = json.dumps(
            {
                "ok": True,
                "name": "assembling-machine-1",
                "position": {"x": 0, "y": 0},
                "unit_number": 1,
                "tick": 100,
                "inventories": {
                    "input": {
                        "slots": 2,
                        "free_slots": 2,
                        "distinct": 0,
                        "count": 0,
                        "items": {},
                    }
                },
            }
        )
        result = mod._decode_action_result(raw, fn="get_entity")
        self.assertFalse(result.get("isError", False), result)
        parsed = json.loads(result["content"][0]["text"])
        self.assertEqual(parsed["inventories"]["input"]["items"], [])

    def test_set_research_lua_contract(self) -> None:
        """Static guard: research.lua get/set; add_research; no researched=true cheat."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        research_lua = (mod_dir / "research.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        self.assertIn("function research.set", research_lua)
        self.assertIn("function research.get", research_lua)
        self.assertIn("add_research", research_lua)
        self.assertIn("research_unit_ingredients", research_lua)
        self.assertIn("prerequisites", research_lua)
        self.assertIn("tech.prototype", research_lua)
        self.assertIn("proto.research_trigger", research_lua)
        self.assertIn("research_trigger", research_lua)
        self.assertIn("craft-item", research_lua)
        for filt in ("current", "queued", "locked", "researched", "available"):
            self.assertIn(filt, research_lua)
        self.assertIn('util.err_result("unknown technology")', research_lua)
        self.assertIn('util.err_result("cannot research")', research_lua)
        self.assertIn('util.err_result("bad arguments")', research_lua)
        # #779: sparse effects/unlocks + successors + multi-level metadata.
        self.assertIn("research.extract_effects", research_lua)
        self.assertIn("unlocks_recipes", research_lua)
        self.assertIn("other_effects", research_lua)
        self.assertIn("successors", research_lua)
        self.assertIn("max_level", research_lua)
        self.assertIn("4294967295", research_lua)
        self.assertIn("infinite", research_lua)
        # #780: action family over LuaForce queue APIs (queue default keeps
        # the pre-#780 path; prioritize/cancel/clear additive).
        for token in (
            "prioritize",
            "cancel_current_research",
            "research_queue",
            "already researched",
            "cannot queue",
            "not queued",
        ):
            self.assertIn(token, research_lua)
        # No cheat unlock writes (allow reads / == comparisons; ban assignment).
        import re

        self.assertIsNone(
            re.search(r"\.researched\s*=(?!=)", research_lua),
            "must not assign .researched (cheat unlock)",
        )
        self.assertIn('require("research")', control_lua)
        self.assertIn("get_research", control_lua)
        self.assertIn("set_research", control_lua)
        mod = load_server()
        self.assertIn("get_research", mod.ACTION_TOOLS)
        self.assertIn("set_research", mod.ACTION_TOOLS)
        self.assertIn("get_research", mod.SERVER_INSTRUCTIONS)
        self.assertIn("set_research", mod.SERVER_INSTRUCTIONS)
        self.assertIn("lab_input", mod.SERVER_INSTRUCTIONS)
        # #779: get_research tool description documents the new sparse fields.
        import mcp_constants as mc

        gr_desc = next(
            t["description"] for t in mc.TOOLS if t["name"] == "get_research"
        )
        for field in (
            "unlocks_recipes",
            "other_effects",
            "successors",
            "max_level",
        ):
            self.assertIn(field, gr_desc)
        # #781: description documents the path_to planner + query filters.
        for field in (
            "path_to",
            "missing_prerequisites",
            "total_science_cost",
            "blocking_triggers",
            "search",
            "unlocks",
            "available_packs",
            "truncated",
        ):
            self.assertIn(field, gr_desc)

    def test_research_query_lua_contract(self) -> None:
        """Static guard: research_query.lua path_to DFS + #781 predicates."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        research_lua = (mod_dir / "research.lua").read_text(encoding="utf-8")
        query_lua = (mod_dir / "research_query.lua").read_text(encoding="utf-8")

        # research.lua delegates query planning to the sibling module.
        self.assertIn('require("research_query")', research_lua)
        # Factorio forbids require outside the mod load phase: research.lua
        # binds its module table into research_query at load time.
        self.assertIn("research_query.bind(research)", research_lua)
        self.assertIn("function research_query.bind", query_lua)
        self.assertNotIn('require("research")', query_lua)
        self.assertIn("research_query.plan_path", research_lua)
        self.assertIn("research_query.matches_search", research_lua)
        self.assertIn("research_query.matches_unlocks", research_lua)
        self.assertIn("research_query.matches_packs", research_lua)
        # Shared extraction helpers are exposed for reuse, not re-implemented.
        self.assertIn("research.prereqs_met = prereqs_met", research_lua)
        self.assertIn("research.science_cost = science_cost", research_lua)
        self.assertIn(
            "research.research_trigger_row = research_trigger_row",
            research_lua,
        )

        # path_to: cycle-safe post-order DFS over prerequisites, alphabetical
        # tie-break, unresearched ancestors only.
        self.assertIn("function research_query.plan_path", query_lua)
        self.assertIn("function missing_order", query_lua)
        self.assertIn("tech.prerequisites", query_lua)
        self.assertIn("table.sort(prereqs)", query_lua)
        self.assertIn("visited[name]", query_lua)
        self.assertIn("tech.researched", query_lua)
        self.assertIn("missing_prerequisites", query_lua)
        self.assertIn("total_science_cost", query_lua)
        self.assertIn("blocking_triggers", query_lua)
        self.assertIn("already_researched", query_lua)
        # Predicates: row-based (consume tech_row / extract_effects output).
        self.assertIn("function research_query.matches_search", query_lua)
        self.assertIn("function research_query.matches_unlocks", query_lua)
        self.assertIn("function research_query.matches_packs", query_lua)
        self.assertIn("unlocks_recipes", query_lua)
        self.assertIn("space_location", query_lua)
        # Cap constants (limit 1..200, default 50 for locked dumps).
        self.assertIn("LIMIT_DEFAULT = 50", query_lua)
        self.assertIn("LIMIT_MAX = 200", query_lua)
        # No cheat unlock writes in the query module either.
        import re

        self.assertIsNone(
            re.search(r"\.researched\s*=(?!=)", query_lua),
            "must not assign .researched (cheat unlock)",
        )
        # research_query does not re-walk prototype effects directly; it
        # consumes row fields (extract_effects stays single-sourced).
        self.assertNotIn("proto.effects", query_lua)
        self.assertNotIn(".prototype.effects", query_lua)

    def test_inspect_terrain_lua_contract(self) -> None:
        """Static guard: inspect_terrain charted-only + walkability + cliffs (#358/#366/#468/#630)."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        terrain_lua = (mod_dir / "inspect_terrain.lua").read_text(encoding="utf-8")
        move_lua = (mod_dir / "move.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        import mcp_announce
        import mcp_constants as mod

        self.assertIn("function inspect_terrain.run", terrain_lua)
        self.assertIn("agent.is_chunk_explored", terrain_lua)
        self.assertNotIn("force.is_chunk_charted", terrain_lua)
        self.assertIn("MAX_RADIUS = 16", terrain_lua)
        self.assertIn("DEFAULT_RADIUS = 8", terrain_lua)
        self.assertIn("SAMPLE_CAP = 20", terrain_lua)
        self.assertIn("CLIFF_SAMPLE_CAP = 20", terrain_lua)
        self.assertIn('type = "cliff"', terrain_lua)
        self.assertIn("find_entities_filtered", terrain_lua)
        self.assertIn("payload.cliffs", terrain_lua)
        self.assertIn("cliff_count", terrain_lua)
        # walkable/blocked stay tile collision — do not fold entity blockers (#603 OOS).
        self.assertIn("move.tile_blocks_player", terrain_lua)
        self.assertNotIn("walkable = walkable - cliff", terrain_lua)
        self.assertIn("charted_tiles", terrain_lua)
        self.assertNotIn("force = args.force", terrain_lua)
        self.assertIn("function move.tile_blocks_player", move_lua)
        self.assertIn('require("inspect_terrain")', control_lua)
        self.assertIn("inspect_terrain = function", control_lua)
        self.assertIn("inspect_terrain", mod.ACTION_TOOLS)
        self.assertIn("inspect_terrain", mod.SERVER_INSTRUCTIONS)
        self.assertIn("type=cliff", mod.SERVER_INSTRUCTIONS)
        self.assertNotIn("inspect_terrain", mcp_announce.ANNOUNCE_TOOLS)
        terrain_desc = next(
            t["description"] for t in mod.TOOLS if t["name"] == "inspect_terrain"
        )
        self.assertIn("cliffs", terrain_desc)
        self.assertIn("type=cliff", terrain_desc)

    def test_find_nearest_lua_contract(self) -> None:
        """Static guard: find_nearest charted-only + empty miss (#367/#468)."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        nearest_lua = (mod_dir / "find_nearest.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        import mcp_announce
        import mcp_constants as mod

        self.assertIn("function find_nearest.run", nearest_lua)
        self.assertIn("agent.is_chunk_explored", nearest_lua)
        self.assertNotIn("force.is_chunk_charted", nearest_lua)
        self.assertIn("DEFAULT_MAX_RADIUS = 256", nearest_lua)
        self.assertIn("HARD_MAX_RADIUS = 1024", nearest_lua)
        self.assertIn("charted_chunks_searched", nearest_lua)
        self.assertIn('util.err_result("bad arguments")', nearest_lua)
        self.assertIn("resource_name", nearest_lua)
        self.assertIn("tile = true", nearest_lua)
        self.assertIn("water = true", nearest_lua)
        self.assertIn("find_tiles_filtered", nearest_lua)
        self.assertIn('kind = "tile"', nearest_lua)
        self.assertIn('string.find(name, "water", 1, true)', nearest_lua)
        self.assertIn("Miss: omit hit", nearest_lua)
        self.assertNotIn("is_chunk_visible", nearest_lua)
        self.assertNotIn("force = args.force", nearest_lua)
        # Hit position-chunk must be explored (not only the search-area chunk).
        self.assertIn("function position_chunk_charted", nearest_lua)
        self.assertIn("math.floor(pos.x / CHUNK)", nearest_lua)
        self.assertIn("math.floor(pos.y / CHUNK)", nearest_lua)
        self.assertIn(
            "if not position_chunk_charted(force, surface, pos) then",
            nearest_lua,
        )
        self.assertGreaterEqual(nearest_lua.count("agent.is_chunk_explored"), 2)
        self.assertIn('require("find_nearest")', control_lua)
        self.assertIn("find_nearest = function", control_lua)
        self.assertIn("find_nearest", mod.ACTION_TOOLS)
        self.assertIn("find_nearest", mod.SERVER_INSTRUCTIONS)
        self.assertNotIn("find_nearest", mcp_announce.ANNOUNCE_TOOLS)
        # Required-filter plumbing: reject when none of name/type/resource_name/tile/water.
        self.assertIn("search_entities", nearest_lua)
        self.assertIn("search_resources", nearest_lua)
        self.assertIn("search_tiles", nearest_lua)
        self.assertIn(
            "not search_entities and not search_resources and not search_tiles",
            nearest_lua,
        )
        # water=true only — false rejected.
        self.assertIn("args.water ~= true", nearest_lua)
        # #863: resource hits use the shared ore_patch_details flood-fill
        # through a control.lua hook (no circular require, no tile amount).
        patch_lua = (mod_dir / "ore_patch_details.lua").read_text(
            encoding="utf-8"
        )
        self.assertIn("function find_nearest.set_patch_summarizer", nearest_lua)
        self.assertIn(
            "find_nearest.set_patch_summarizer("
            "ore_patch_details.summarize_seed)",
            control_lua,
        )
        self.assertNotIn("ent.amount", nearest_lua)
        self.assertNotIn("best.amount", nearest_lua)
        self.assertNotIn('require("ore_patch_details")', nearest_lua)
        self.assertIn("cand._ent = ent", nearest_lua)
        self.assertIn(
            "patch_summarizer(surface, force, best._ent)", nearest_lua
        )
        self.assertIn("payload.hit.amount = summary.total_amount", nearest_lua)
        self.assertIn(
            "payload.hit.tile_count = summary.tile_count", nearest_lua
        )
        self.assertIn("payload.hit.touches_fog = true", nearest_lua)
        self.assertIn("payload.hit.truncated = true", nearest_lua)
        self.assertEqual(patch_lua.count("local function flood_fill_seed"), 1)
        self.assertNotIn("ore_patch_details.flood_fill_seed", patch_lua)
        self.assertIn("function ore_patch_details.summarize_seed", patch_lua)
        call = "flood_fill_seed(surface, force, seed)"
        for entry in ("run", "summarize_seed"):
            body = patch_lua.split(f"function ore_patch_details.{entry}(", 1)[1]
            body = body.split("\nend\n", 1)[0]
            self.assertEqual(body.count(call), 1, entry)
        summary_body = patch_lua.split(
            "function ore_patch_details.summarize_seed(", 1
        )[1].split("\nend\n", 1)[0]
        self.assertIn("if not seed or not seed.valid then", summary_body)
        self.assertLess(
            summary_body.index("agent.is_chunk_explored"),
            summary_body.index(call),
        )

    def test_find_patches_lua_contract(self) -> None:
        """Static guard: find_patches charted-only clusters + caps (#735)."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        patches_lua = (mod_dir / "find_patches.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        import mcp_announce
        import mcp_constants as mod

        self.assertIn("function find_patches.run", patches_lua)
        # FoW gate: agent.is_chunk_explored before engine queries; never live
        # visibility (charted-only per plan) and never raw engine chart check.
        self.assertIn("agent.is_chunk_explored", patches_lua)
        self.assertNotIn("force.is_chunk_charted", patches_lua)
        self.assertNotIn("is_chunk_visible", patches_lua)
        # Cap constants (auditor must-know #6).
        self.assertIn("CHUNK_SCAN_CAP = 400", patches_lua)
        self.assertIn("DEFAULT_LIMIT = 20", patches_lua)
        self.assertIn("MAX_LIMIT = 30", patches_lua)
        self.assertIn("WATER_TILE_CAP = 20000", patches_lua)
        self.assertIn("DEFAULT_MAX_RADIUS = 256", patches_lua)
        self.assertIn("HARD_MAX_RADIUS = 512", patches_lua)
        # Observable FoW gate + caps in payload.
        self.assertIn("charted_chunks_scanned", patches_lua)
        self.assertIn("scan_truncated", patches_lua)
        self.assertIn("truncated", patches_lua)
        self.assertIn("total_clusters", patches_lua)
        # Read-only: never update_connections (#732 corruption guard pattern).
        self.assertNotIn("update_connections", patches_lua)
        # Water query reuses find_nearest's proven tile-name predicate; the
        # plan's collision_mask="water_tile" id is unverified — forbid.
        self.assertIn("find_nearest.tile_matches", patches_lua)
        self.assertNotIn('collision_mask = "water_tile"', patches_lua)
        self.assertNotIn("collision_mask=\"water_tile\"", patches_lua)
        # Reused scan helpers (no forks) + clustering.
        self.assertIn("find_nearest.normalize_string_filter", patches_lua)
        self.assertIn("find_nearest.chunk_min_dist2", patches_lua)
        self.assertIn("find_nearest.filter_list_to_query", patches_lua)
        self.assertIn("components_of", patches_lua)
        # resource_name is resources-only; unknown kind rejected.
        self.assertIn('kind ~= "resources"', patches_lua)
        self.assertIn("KINDS", patches_lua)
        # Factory clusters stay static layout + top_entities (no live links,
        # lazy wiring per #732/#753); ghosts counted, not clustered.
        self.assertIn("top_entities", patches_lua)
        self.assertIn("entity_count", patches_lua)
        self.assertIn("ghost_count", patches_lua)
        self.assertIn('ent.type ~= "character"', patches_lua)
        # Fluid detection uses the runtime shape from the 2.1 docs cache
        # (LuaPrototypes has no resource table; data-stage .category is not a
        # runtime field): prototypes.entity[name] + resource_category
        # (#765 review — pcall-swallowed wrong lookups killed FLUID_CELL).
        self.assertIn("prototypes.entity[", patches_lua)
        self.assertIn("resource_category", patches_lua)
        self.assertNotIn("prototypes.resource", patches_lua)
        # Chunk-ownership guard: area queries return box-overlapping entities
        # whose position may sit in an adjacent chunk (uncharted overhang +
        # multi-tile double-count); both resources and factory loops guard
        # (#765 review, find_nearest.lua pattern).
        self.assertEqual(patches_lua.count("in_chunk(ent.position, ch)"), 2)
        self.assertIn('util.err_result("bad arguments")', patches_lua)
        self.assertIn('require("find_patches")', control_lua)
        self.assertIn("find_patches = function", control_lua)
        self.assertIn("find_patches", mod.ACTION_TOOLS)
        self.assertIn("find_patches", mod.SERVER_INSTRUCTIONS)
        self.assertNotIn("find_patches", mcp_announce.ANNOUNCE_TOOLS)

    def test_find_patches_docs_synced(self) -> None:
        """#735: tool docs/instructions/skills/staging synced in-PR."""
        for rel in (
            "factorio-mcp/server.py",
            "factorio-mcp/README.md",
            "docs/architecture.md",
            "docs/factorio-api.md",
            "docs/staging-find-patches.md",
            "player/instructions.md",
            "skill-library/coordinates-and-terrain/SKILL.md",
        ):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("find_patches", text, rel)

    def test_factory_overview_lua_contract(self) -> None:
        """Static guard: get_factory_overview whole-surface zones (#822)."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        overview_lua = (mod_dir / "factory_overview.lua").read_text(
            encoding="utf-8"
        )
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        import mcp_announce
        import mcp_constants as mod

        self.assertIn("function factory_overview.run", overview_lua)
        # Self-knowledge scan: strictly force="player" non-ghost, engine-side
        # limit on BOTH find_entities_filtered shapes (type list / name).
        self.assertIn('force = "player"', overview_lua)
        self.assertIn("limit = ENTITY_SCAN_CAP", overview_lua)
        self.assertIn("ENTITY_SCAN_CAP = 5000", overview_lua)
        self.assertIn("ZONES_CAP = 40", overview_lua)
        self.assertIn("TOTALS_CAP = 24", overview_lua)
        self.assertIn("CLUSTER_RADIUS_DEFAULT = 28", overview_lua)
        self.assertIn("CLUSTER_RADIUS_MIN = 8", overview_lua)
        self.assertIn("CLUSTER_RADIUS_MAX = 128", overview_lua)
        # Truncation flags observable in the payload.
        self.assertIn("truncated", overview_lua)
        self.assertIn("zones_truncated", overview_lua)
        self.assertIn("totals_truncated", overview_lua)
        self.assertIn("zone_count", overview_lua)
        self.assertIn("entity_count", overview_lua)
        # Agent chart-tag pin excluded from zone + top-level tags.
        self.assertIn("storage.agent_chart_tag_number", overview_lua)
        self.assertIn("find_chart_tags", overview_lua)
        # LuaCustomChartTag.icon is a SignalID table (official 2.1.28
        # runtime-api.json read_type: SignalID) or nil — never a number;
        # guard the fixed shape against regressions (#904 review).
        self.assertIn('type(icon) == "table"', overview_lua)
        self.assertNotIn('type(icon) == "number"', overview_lua)
        # Read-only / never spawns / no terrain-resource reads (self-knowledge
        # rationale: player-built entities only → no per-chunk FoW gating).
        self.assertNotIn("create_entity", overview_lua)
        self.assertNotIn("update_connections", overview_lua)
        self.assertNotIn("find_tiles_filtered", overview_lua)
        self.assertNotIn('require("agent")', overview_lua)
        self.assertIn('util.err_result("bad arguments")', overview_lua)
        # Shared helpers, no forks: recipes via entity_runtime.recipe_name,
        # statuses via observe_common.status_name (STATUS_NAMES reverse map).
        self.assertIn("entity_runtime.recipe_name", overview_lua)
        self.assertIn("observe_common.status_name", overview_lua)
        self.assertNotIn("recipe_of", overview_lua)
        # Canonical 2.1 functional types cluster; linear connectors must not
        # (a power-pole line / main bus must never merge the whole surface).
        for canonical in (
            "assembling-machine",
            "furnace",
            "mining-drill",
            "space-platform-hub",
            "logistic-container",
            "train-stop",
        ):
            self.assertIn(f'"{canonical}"', overview_lua)
        for connector in ("transport-belt", "electric-pole", "straight-rail"):
            self.assertNotIn(f'"{connector}"', overview_lua)
        # All 12 cited defines.entity_status problem names.
        for status in (
            "no_power",
            "low_power",
            "no_fuel",
            "no_ingredients",
            "full_output",
            "no_recipe",
            "no_minable_resources",
            "fluid_ingredient_shortage",
            "item_ingredient_shortage",
            "disabled_by_control_behavior",
            "frozen",
            "not_plugged_in_electric_network",
        ):
            self.assertIn(status, overview_lua)
        # control.lua wiring: remote + get_state.surfaces additive array.
        self.assertIn('require("factory_overview")', control_lua)
        self.assertIn("get_factory_overview = function", control_lua)
        self.assertIn(
            'count_entities_filtered({ force = "player" })', control_lua
        )
        self.assertIn("surface_count = #surfaces", control_lua)
        self.assertIn("surfaces = surfaces", control_lua)
        # MCP registration per the plan (mcp_constants.py site).
        self.assertIn("get_factory_overview", mod.ACTION_TOOLS)
        self.assertIn("get_factory_overview", mod.SERVER_INSTRUCTIONS)
        self.assertNotIn("get_factory_overview", mcp_announce.ANNOUNCE_TOOLS)

    def test_factory_overview_decoder_normalizes_empty_lists(self) -> None:
        """#822: empty Lua {} zones/tags decode to [] (empty-base zones: [])."""
        mod = load_server()
        raw = json.dumps({"ok": True, "zones": {}, "tags": {}})
        result = mod._decode_action_result(raw)
        self.assertFalse(result.get("isError", False))
        parsed = json.loads(result["content"][0]["text"])
        self.assertEqual(parsed["zones"], [])
        self.assertEqual(parsed["tags"], [])

    def test_factory_overview_docs_synced(self) -> None:
        """#822: tool docs/instructions/skills/staging synced in-PR."""
        for rel in (
            "factorio-mcp/server.py",
            "factorio-mcp/README.md",
            "docs/architecture.md",
            "docs/factorio-api.md",
            "docs/staging-factory-overview.md",
            "docs/memory.md",
            "player/instructions.md",
            "skill-library/coordinates-and-terrain/SKILL.md",
        ):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("get_factory_overview", text, rel)

    def test_map_tag_lua_contract(self) -> None:
        """Static guard: map_tag persistent chart tags (#823)."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        tag_lua = (mod_dir / "map_tag.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        import mcp_announce
        import mcp_constants as mod

        self.assertIn("function map_tag.run", tag_lua)
        # action REQUIRED — explicit set/delete/list, no default action.
        self.assertIn('ACTIONS = { set = true, delete = true, list = true }', tag_lua)
        self.assertIn('util.err_result("bad arguments")', tag_lua)
        # FoW gate: ENGINE charted predicate before add (official
        # add_chart_tag rule: "The chunk must be charted") — headless
        # zero-player forces never complete the chart scan (#468 / Rseding),
        # so headless `set` fails `uncharted` honestly (never the confusing
        # `tag not created`); never charts fog (no force.chart anywhere in
        # the module). The read-tool convention (agent.is_chunk_explored =
        # engine OR bookkeeping) is deliberately NOT used: bookkeeping can
        # never make the engine accept a tag (review finding 1).
        self.assertIn("force.is_chunk_charted(surface, chunk)", tag_lua)
        self.assertNotIn("agent.is_chunk_explored(force", tag_lua)
        self.assertIn('util.err_result("uncharted")', tag_lua)
        self.assertNotIn("force.chart(", tag_lua)
        self.assertNotIn(".chart(", tag_lua.replace("find_chart_tags", ""))
        # Agent blip protection: list filters + delete refuses the pin.
        self.assertIn("storage.agent_chart_tag_number", tag_lua)
        self.assertIn('util.err_result("cannot delete agent tag")', tag_lua)
        self.assertIn('util.err_result("unknown tag")', tag_lua)
        self.assertIn('util.err_result("unknown icon")', tag_lua)
        # Caps: TAGS_CAP=100 with observable truncated; TEXT_MAX=80 in
        # UTF-8 bytes (nit 7 — documented as bytes, chat #293 precedent).
        self.assertIn("TAGS_CAP = 100", tag_lua)
        self.assertIn("TEXT_MAX = 80", tag_lua)
        self.assertIn("UTF-8 bytes", tag_lua)
        self.assertIn("truncated = true", tag_lua)
        self.assertIn("count = #rows", tag_lua)
        # Row shape agrees with #904 (nit 5): unreadable text skips row.
        self.assertIn('type(text) ~= "string"', tag_lua)
        # icon_copy table check (nit 6 — #904 dead-code lesson: a number
        # check silently dropped every tagged icon).
        self.assertIn('type(icon) ~= "table"', tag_lua)
        # Native chart-tag API only (dot-called), under pcall; never spawns.
        self.assertIn("force.find_chart_tags(surface)", tag_lua)
        self.assertIn("force.add_chart_tag(surface, spec)", tag_lua)
        self.assertIn("tag.destroy()", tag_lua)
        self.assertNotIn("create_entity", tag_lua)
        self.assertNotIn("agent.ensure", tag_lua)
        self.assertNotIn("sync_chart_tag", tag_lua)
        # Icon resolution against item/fluid/virtual_signal prototypes.
        self.assertIn("prototypes.item", tag_lua)
        self.assertIn("prototypes.fluid", tag_lua)
        self.assertIn("prototypes.virtual_signal", tag_lua)
        # control.lua wiring: remote + require.
        self.assertIn('require("map_tag")', control_lua)
        self.assertIn("map_tag = function", control_lua)
        # MCP registration per the plan (mcp_constants.py site).
        self.assertIn("map_tag", mod.ACTION_TOOLS)
        self.assertIn("map_tag", mod.SERVER_INSTRUCTIONS)
        # Excluded from ANNOUNCE_TOOLS: a chart tag is already human-visible
        # on the map (same rationale as chat; README announce list unchanged).
        self.assertNotIn("map_tag", mcp_announce.ANNOUNCE_TOOLS)

    def test_map_tag_decoder_normalizes_empty_tags(self) -> None:
        """#823: empty Lua {} tags decode to [] on list payloads."""
        mod = load_server()
        raw = json.dumps({"ok": True, "count": 0, "tags": {}})
        result = mod._decode_action_result(raw)
        self.assertFalse(result.get("isError", False))
        parsed = json.loads(result["content"][0]["text"])
        self.assertEqual(parsed["tags"], [])
        self.assertEqual(int(parsed["count"]), 0)

    def test_map_tag_docs_synced(self) -> None:
        """#823: tool docs/instructions/skills/staging synced in-PR."""
        for rel in (
            "factorio-mcp/server.py",
            "factorio-mcp/README.md",
            "docs/factorio-api.md",
            "docs/staging-map-tag-tool.md",
            "docs/memory.md",
            "player/instructions.md",
            "skill-library/coordinates-and-terrain/SKILL.md",
        ):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("map_tag", text, rel)
        # Fix round (review finding 1): the headless story stays corrected —
        # README row + tool description + skill name the engine-charted gate
        # (never regress to "works headless via bookkeeping").
        self.assertIn(
            "engine-charted",
            (ROOT / "factorio-mcp" / "README.md").read_text(encoding="utf-8"),
        )
        self.assertIn(
            "ENGINE-charted",
            (ROOT / "factorio-mcp" / "mcp_constants.py").read_text(encoding="utf-8"),
        )
        self.assertIn(
            "engine-charted",
            (
                ROOT / "skill-library" / "coordinates-and-terrain" / "SKILL.md"
            ).read_text(encoding="utf-8"),
        )

    def test_ore_patch_details_lua_contract(self) -> None:
        """Static guard: ore_patch_details charted single-patch flood-fill (#737)."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        patch_lua = (mod_dir / "ore_patch_details.lua").read_text(encoding="utf-8")
        patches_lua = (mod_dir / "find_patches.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        import mcp_announce
        import mcp_constants as mod

        self.assertIn("function ore_patch_details.run", patch_lua)
        # FoW gate: agent.is_chunk_explored before engine queries; never live
        # visibility and never raw engine chart check.
        self.assertIn("agent.is_chunk_explored", patch_lua)
        self.assertGreaterEqual(patch_lua.count("agent.is_chunk_explored"), 3)
        self.assertNotIn("force.is_chunk_charted", patch_lua)
        self.assertNotIn("is_chunk_visible", patch_lua)
        # Cap constants (plan #737 §2.4).
        self.assertIn("TILE_CAP = 2000", patch_lua)
        self.assertIn("CHUNK_CAP = 64", patch_lua)
        self.assertIn("ROW_RUNS_CAP = 200", patch_lua)
        self.assertIn("SPOTS_CAP = 400", patch_lua)
        self.assertIn("FLUID_LINK_RADIUS = 12", patch_lua)
        # Payload honesty fields.
        self.assertIn("touches_fog", patch_lua)
        self.assertIn("truncated", patch_lua)
        self.assertIn("coords_truncated", patch_lua)
        self.assertIn("row_runs", patch_lua)
        self.assertIn("bbox", patch_lua)
        self.assertIn("centroid", patch_lua)
        self.assertIn("total_amount", patch_lua)
        self.assertIn("tile_count", patch_lua)
        # Read-only: never update_connections (#732 corruption guard pattern).
        self.assertNotIn("update_connections", patch_lua)
        # PR #749 auditor must-knows: property access wrapped in a pcall
        # closure; position-chunk overhang guard on seed + loaded entities.
        self.assertIn("pcall(function()", patch_lua)
        self.assertIn("resource_category", patch_lua)
        self.assertIn("position_chunk_of", patch_lua)
        self.assertIn("math.floor(pos.x / CHUNK)", patch_lua)
        # Fluid detection reuses find_patches' exported predicate (no fork).
        self.assertIn("find_patches.is_fluid_resource", patch_lua)
        self.assertIn("find_patches.is_fluid_resource = is_fluid_resource", patches_lua)
        self.assertIn('util.err_result("bad arguments")', patch_lua)
        self.assertIn('require("ore_patch_details")', control_lua)
        self.assertIn("ore_patch_details = function", control_lua)
        self.assertIn("ore_patch_details", mod.ACTION_TOOLS)
        self.assertIn("ore_patch_details", mod.SERVER_INSTRUCTIONS)
        self.assertNotIn("ore_patch_details", mcp_announce.ANNOUNCE_TOOLS)
        # Review #778 fixes: FIFO BFS queue (plan §2.4, no LIFO table.remove),
        # pop-marked counted sets feed row_runs/spots (coords match
        # tile_count/bbox under truncation), fluid window-truncation honesty.
        self.assertNotIn("table.remove(stack)", patch_lua)
        self.assertIn("q_head", patch_lua)
        self.assertIn("counted[entry.key] = true", patch_lua)
        self.assertIn("counted_spots[i] = true", patch_lua)
        self.assertIn("row_runs_of(counted, tiles)", patch_lua)
        self.assertNotIn("row_runs_of(visited, tiles)", patch_lua)
        self.assertIn("win_x0", patch_lua)
        self.assertIn("win_y1", patch_lua)
        # Fluid coord cap is checked BEFORE the append (finding 3 pattern).
        coord_blk = patch_lua[patch_lua.find("local coord_list = {}") :]
        self.assertGreater(coord_blk.find("if counted_spots[i] then"), 0)
        self.assertLess(
            coord_blk.find(">= SPOTS_CAP"),
            coord_blk.find("coord_list[#coord_list + 1]"),
        )

    def test_ore_patch_details_truncation_contract(self) -> None:
        """#737 review fixes 2+3: truncated coords == counted tiles exactly.

        Method (disclosed per review): the caps cannot be forced on the QA
        baseline live (largest charted patch ~633 tiles < TILE_CAP 2000; no
        crude oil within ±1500 of spawn), so this test simulates the fixed
        algorithm's visit sequence in Python (synthetic grid / spot counts)
        AND asserts the shipped Lua marks `counted` on pop and feeds
        row_runs/spots from it only.
        """
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        patch_lua = (mod_dir / "ore_patch_details.lua").read_text(encoding="utf-8")

        DIRS8 = (
            (-1, -1), (0, -1), (1, -1),
            (-1, 0), (1, 0),
            (-1, 1), (0, 1), (1, 1),
        )

        def solid_flood(tiles, seed, tile_cap):
            """Mirrors ore_patch_details.lua solid BFS: FIFO queue,
            visited-on-push, counted-on-pop, cap break with frontier check."""
            tiles = set(tiles)
            queue = [seed]
            q_head = 0
            visited = {seed}
            counted = []
            counted_set = set()
            truncated = False
            while q_head < len(queue):
                if len(counted) >= tile_cap:
                    truncated = True
                    break
                t = queue[q_head]
                q_head += 1
                counted.append(t)
                counted_set.add(t)
                for dx, dy in DIRS8:
                    nk = (t[0] + dx, t[1] + dy)
                    if nk in tiles and nk not in visited:
                        visited.add(nk)
                        queue.append(nk)
            return counted_set, visited, truncated

        def row_runs_of(counted):
            by_row: dict[int, list[int]] = {}
            for tx, ty in counted:
                by_row.setdefault(ty, []).append(tx)
            runs = []
            for y in sorted(by_row):
                xs = sorted(by_row[y])
                start = end = xs[0]
                for x in xs[1:]:
                    if x == end + 1:
                        end = x
                    else:
                        runs.append((y, start, end))
                        start = end = x
                runs.append((y, start, end))
            return runs

        def runs_tiles(runs):
            out = set()
            for y, x0, x1 in runs:
                for x in range(x0, x1 + 1):
                    out.add((x, y))
            return out

        # (2a) Solid corridor: 30-tile line, cap 10 → exactly 10 counted,
        # row_runs covers exactly those 10. The OLD visited-based emission
        # would leak the unpopped frontier tile (10, 0) — proven present.
        corridor = {(x, 0) for x in range(30)}
        counted, visited, truncated = solid_flood(corridor, (0, 0), 10)
        self.assertTrue(truncated)
        self.assertEqual(len(counted), 10)
        self.assertEqual(runs_tiles(row_runs_of(counted)), counted)
        self.assertEqual(visited - counted, {(10, 0)})

        # (2b) 2D plus shape, cap 5 → counted-only coords exact; visited
        # strictly larger (frontier pushed but never counted).
        plus = {
            (0, 0), (1, 0), (-1, 0), (0, 1), (0, -1),
            (1, 1), (-1, -1), (1, -1), (-1, 1),
        }
        counted, visited, truncated = solid_flood(plus, (0, 0), 5)
        self.assertTrue(truncated)
        self.assertEqual(len(counted), 5)
        self.assertEqual(runs_tiles(row_runs_of(counted)), counted)
        self.assertGreater(len(visited), len(counted))

        # (3) Fluid spots cap: exactly SPOTS_CAP=400 counted → NO
        # coords_truncated (old append-then-check falsely set it); 401 →
        # truncated with exactly 400 emitted (check-before-append).
        def fluid_coords(n_counted, spots_cap=400):
            coord_list = []
            coords_truncated = False
            for _ in range(n_counted):
                if len(coord_list) >= spots_cap:
                    coords_truncated = True
                    break
                coord_list.append(len(coord_list))
            return coord_list, coords_truncated

        coords, trunc = fluid_coords(400)
        self.assertEqual(len(coords), 400)
        self.assertFalse(trunc)
        coords, trunc = fluid_coords(401)
        self.assertEqual(len(coords), 400)
        self.assertTrue(trunc)

        # Source guards: shipped Lua marks counted on pop and feeds coords
        # from it (both branches).
        self.assertIn("counted[entry.key] = true", patch_lua)
        self.assertIn("counted_spots[i] = true", patch_lua)
        self.assertIn("row_runs_of(counted, tiles)", patch_lua)
        self.assertNotIn("row_runs_of(visited, tiles)", patch_lua)
        coord_blk = patch_lua[patch_lua.find("local coord_list = {}") :]
        self.assertIn("if counted_spots[i] then", coord_blk)
        self.assertLess(
            coord_blk.find(">= SPOTS_CAP"),
            coord_blk.find("coord_list[#coord_list + 1]"),
        )

    def test_ore_patch_details_docs_synced(self) -> None:
        """#737: tool docs/instructions/skills/staging synced in-PR."""
        for rel in (
            "factorio-mcp/server.py",
            "factorio-mcp/README.md",
            "docs/architecture.md",
            "docs/factorio-api.md",
            "docs/staging-ore-patch-details.md",
            "docs/memory.md",
            "player/instructions.md",
            "skill-library/setup-mining-drill/SKILL.md",
        ):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("ore_patch_details", text, rel)

    def test_trace_network_lua_contract(self) -> None:
        """Static guard: trace_network fluid-segment BFS + 3-tier FoW (#785)."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        trace_lua = (mod_dir / "trace_network.lua").read_text(encoding="utf-8")
        detail_lua = (mod_dir / "observe_entity_detail.lua").read_text(
            encoding="utf-8"
        )
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        import mcp_announce
        import mcp_constants as mod

        self.assertIn("function trace_network.run", trace_lua)
        # 3-tier #66 gate via agent.chunk_visibility; never raw engine chart
        # check, never live-visibility peek.
        self.assertIn("agent.chunk_visibility", trace_lua)
        self.assertGreaterEqual(trace_lua.count("agent.chunk_visibility"), 3)
        self.assertNotIn("force.is_chunk_charted", trace_lua)
        # Cap constants (plan #785 §2).
        self.assertIn("NODE_CAP = 500", trace_lua)
        self.assertIn("PORT_CAP = 40", trace_lua)
        self.assertIn("ENDPOINT_CAP = 60", trace_lua)
        # Fail-closed error taxonomy (plan §1/§2).
        self.assertIn('util.err_result("bad arguments")', trace_lua)
        self.assertIn('util.err_result("uncharted")', trace_lua)
        self.assertIn('util.err_result("no entity")', trace_lua)
        self.assertIn('util.err_result("not a network entity")', trace_lua)
        self.assertIn('util.err_result("invalid fluidbox_index")', trace_lua)
        # Read-only: never update_connections (#732 corruption guard).
        self.assertNotIn("update_connections", trace_lua)
        # LuaObject reads wrapped in pcall closures (#728 convention).
        self.assertIn("pcall(function()", trace_lua)
        # State keying: unit_number .. ":" .. fb_idx with position fallback
        # (plan Risks: multi-fluidbox machines never cross boxes).
        self.assertIn('unit .. ":" .. fb_idx', trace_lua)
        # 2.1 fluid APIs: per-box connections, segment summary + sum fallback.
        self.assertIn("get_fluid_box_pipe_connections", trace_lua)
        self.assertIn("target_fluidbox_index", trace_lua)
        self.assertIn("get_fluid_segment_fluid", trace_lua)
        self.assertIn("get_fluid_segment_capacity", trace_lua)
        self.assertIn("get_fluid_capacity", trace_lua)
        self.assertIn("fluids_count", trace_lua)
        # #891 consultant fix round: 2.1 LuaObject methods are self-baked
        # closures — a colon call shifts the entity into arg 1 and always
        # fails inside pcall, silently killing the fluid summary. Every
        # get_fluid* call must be a DOT call (and use the node's own fb_idx).
        self.assertNotIn(":get_fluid", trace_lua)
        # Payload honesty fields (plan §3).
        for field in (
            "kind",
            "entity_count",
            "pipe_count",
            "bbox",
            "endpoints",
            "unconnected_ports",
            "endpoints_truncated",
            "unconnected_ports_truncated",
            "touches_fog",
            "partial_visibility",
            "truncated",
        ):
            self.assertIn(field, trace_lua, field)
        # FIFO BFS queue with head pointer (ore_patch_details review #778
        # pattern: no LIFO table.remove on the queue).
        self.assertIn("queue[#queue + 1]", trace_lua)
        self.assertIn("head = head + 1", trace_lua)
        self.assertNotIn("table.remove(queue", trace_lua)
        # Endpoint prototype fields reuse observe_entity_detail exports
        # (no parallel pcall chain; entity_link_ref precedent #733).
        self.assertIn("observe_entity_detail.production_type_of", trace_lua)
        self.assertIn("observe_entity_detail.filter_of", trace_lua)
        self.assertIn(
            "observe_entity_detail.production_type_of = production_type_of",
            detail_lua,
        )
        self.assertIn(
            "observe_entity_detail.filter_of = filter_of", detail_lua
        )
        # Wiring: control.lua require + remote registration; MCP registry.
        self.assertIn('require("trace_network")', control_lua)
        self.assertIn("trace_network = function", control_lua)
        self.assertIn("trace_network", mod.ACTION_TOOLS)
        self.assertIn("trace_network", mod.SERVER_INSTRUCTIONS)
        self.assertNotIn("trace_network", mcp_announce.ANNOUNCE_TOOLS)

    def test_trace_network_decoder_normalizes_empty_lists(self) -> None:
        """#785: empty Lua {} endpoints/unconnected_ports decode to []."""
        mod = load_server()
        raw = json.dumps(
            {
                "ok": True,
                "kind": "fluid",
                "endpoints": {},
                "unconnected_ports": {},
            }
        )
        result = mod._decode_action_result(raw)
        self.assertFalse(result.get("isError", False))
        parsed = json.loads(result["content"][0]["text"])
        self.assertEqual(parsed["endpoints"], [])
        self.assertEqual(parsed["unconnected_ports"], [])

    def test_trace_network_docs_synced(self) -> None:
        """#785: tool docs/instructions/skills/staging synced in-PR."""
        for rel in (
            "factorio-mcp/server.py",
            "factorio-mcp/README.md",
            "docs/architecture.md",
            "docs/factorio-api.md",
            "docs/staging-trace-network.md",
            "docs/memory.md",
            "player/instructions.md",
            "qa/instructions.md",
            "skill-library/fluid-pipe-networks/SKILL.md",
            "skill-library/power-poles-and-steam/SKILL.md",
        ):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("trace_network", text, rel)

    def test_trace_network_belt_lua_contract(self) -> None:
        """Static guard: trace_network belt-section BFS + 3-tier FoW (#786)."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        belt_lua = (mod_dir / "trace_network_belt.lua").read_text(
            encoding="utf-8"
        )
        trace_lua = (mod_dir / "trace_network.lua").read_text(encoding="utf-8")
        detail_lua = (mod_dir / "observe_entity_detail.lua").read_text(
            encoding="utf-8"
        )

        self.assertIn("function trace_network_belt.trace", belt_lua)
        self.assertIn("function trace_network_belt.is_belt_family", belt_lua)
        # Dispatch: belt-family seeds route to the sibling module BEFORE the
        # fluidbox gate (belts have no fluids_count), and the fluid path +
        # error taxonomy stay intact (Slice-1 back-compat).
        self.assertIn('require("trace_network_belt")', trace_lua)
        self.assertIn("trace_network_belt.is_belt_family(seed)", trace_lua)
        self.assertIn(
            "trace_network_belt.trace(seed, surface, chart_force, char, {})",
            trace_lua,
        )
        self.assertLess(
            trace_lua.index("trace_network_belt.is_belt_family(seed)"),
            trace_lua.index("return seed.fluids_count"),
        )
        self.assertIn('kind = "fluid"', trace_lua)
        self.assertIn('util.err_result("not a network entity")', trace_lua)
        # Belt-family type set = TransportBeltConnectablePrototype children
        # (incl. hidden linked-belt / lane-splitter / loader-1x1).
        for btype in (
            "transport-belt",
            "underground-belt",
            "splitter",
            "loader",
            "loader-1x1",
            "linked-belt",
            "lane-splitter",
        ):
            self.assertIn(f'["{btype}"] = true', belt_lua, btype)
        # Cap constants (plan #786 §2 — payload bounds, not world counts).
        self.assertIn("NODE_CAP = 500", belt_lua)
        self.assertIn("ENDPOINT_CAP = 60", belt_lua)
        self.assertIn("ENDS_CAP = 20", belt_lua)
        self.assertIn("SPLITS_CAP = 40", belt_lua)
        # 2.1 traversal APIs: belt_neighbours + underground_belt_neighbour
        # pair (successor to the REMOVED LuaEntity.neighbours — a bare read
        # raises silently under pcall; the type gate must come first).
        self.assertIn("ent.belt_neighbours", belt_lua)
        self.assertIn("ent.underground_belt_neighbour", belt_lua)
        self.assertNotIn(".neighbours", belt_lua)
        self.assertNotIn("'neighbours'", belt_lua)
        self.assertNotIn('"neighbours"', belt_lua)
        self.assertLess(
            belt_lua.index('etype == "underground-belt" then'),
            belt_lua.index("ent.underground_belt_neighbour"),
        )
        # 3-tier #66 gate via agent.chunk_visibility; never raw engine chart
        # check, never live-visibility peek.
        self.assertIn("agent.chunk_visibility", belt_lua)
        self.assertNotIn("force.is_chunk_charted", belt_lua)
        # Read-only / find-only: never update_connections (#732), never
        # create_entity (no spawns).
        self.assertNotIn("update_connections", belt_lua)
        self.assertNotIn("create_entity", belt_lua)
        # LuaObject reads wrapped in pcall closures + DOT calls only (#891
        # fix-round lesson: a colon call shifts the entity into arg 1 and
        # fails silently inside pcall). The pcall_read helper itself is a
        # pcall wrapper.
        self.assertIn("local function pcall_read(fn)", belt_lua)
        self.assertIn("local ok, value = pcall(fn)", belt_lua)
        self.assertIn("pcall_read(function()", belt_lua)
        self.assertNotIn(":get_transport_line", belt_lua)
        self.assertNotIn(":get_contents", belt_lua)
        self.assertNotIn(":get_max_transport_line_index", belt_lua)
        # Transport-line contents aggregation reuses the observe export
        # (entity_link_ref / production_type_of precedent — no parallel
        # aggregation chain).
        self.assertIn("observe_entity_detail.contents_to_items", belt_lua)
        self.assertIn(
            "function observe_entity_detail.contents_to_items", detail_lua
        )
        self.assertIn(
            "local contents_to_items = observe_entity_detail.contents_to_items",
            detail_lua,
        )
        # Feeder/consumer tile matching: bbox+3 area scan, drop/pickup
        # positions vs belt_tiles (not lazy drop_target/pickup_target).
        self.assertIn('type = { "inserter", "mining-drill" }', belt_lua)
        self.assertIn("find_entities_filtered", belt_lua)
        self.assertIn("drop_position", belt_lua)
        self.assertIn("pickup_position", belt_lua)
        self.assertIn("belt_tiles", belt_lua)
        self.assertIn("consumed_tiles", belt_lua)
        # Payload honesty fields (plan §3).
        for field in (
            "kind",
            "belt_count",
            "bbox",
            "heads",
            "tails",
            "open_ends",
            "splitters",
            "undergrounds",
            "feeders",
            "consumers",
            "contents",
            "total",
            "touches_fog",
            "partial_visibility",
            "truncated",
            "feeders_truncated",
            "consumers_truncated",
        ):
            self.assertIn(field, belt_lua, field)
        # FIFO BFS queue with head pointer (ore_patch_details review #778
        # pattern: no LIFO table.remove on the queue).
        self.assertIn("queue[#queue + 1]", belt_lua)
        self.assertIn("head = head + 1", belt_lua)
        self.assertNotIn("table.remove(queue", belt_lua)

    def test_fixture_belt_line_items_validates_capacity_and_uses_insert_at(
        self,
    ) -> None:
        """#942: _fixture_belt_line_items caps 1..4/lane and uses insert_at."""
        from live_tests import support as lt_support

        for bad in (0, -1, 5, 30):
            with self.assertRaises(ValueError):
                lt_support._fixture_belt_line_items(0.0, 0.0, 1, "iron-ore", bad)

        sent: list[str] = []
        with mock.patch.object(
            lt_support, "_rcon_exec", side_effect=lambda cmd: (sent.append(cmd), "ok:3")[1]
        ):
            lt_support._fixture_belt_line_items(1.5, 2.5, 1, "iron-ore", 3)
        self.assertEqual(len(sent), 1)
        self.assertIn("line.insert_at(", sent[0])
        self.assertIn("line.get_item_count('iron-ore')", sent[0])
        self.assertNotIn("insert_at_back", sent[0])

    def test_trace_network_belt_decoder_normalizes_empty_lists(self) -> None:
        """#786: empty Lua {} belt arrays decode to []; contents.total too."""
        mod = load_server()
        raw = json.dumps(
            {
                "ok": True,
                "kind": "belt",
                "heads": {},
                "tails": {},
                "open_ends": {},
                "splitters": {},
                "undergrounds": {},
                "feeders": {},
                "consumers": {},
                "contents": {"total": {}},
            }
        )
        result = mod._decode_action_result(raw)
        self.assertFalse(result.get("isError", False))
        parsed = json.loads(result["content"][0]["text"])
        for key in (
            "heads",
            "tails",
            "open_ends",
            "splitters",
            "undergrounds",
            "feeders",
            "consumers",
        ):
            self.assertEqual(parsed[key], [], key)
        self.assertEqual(parsed["contents"]["total"], [])

    def test_trace_network_belt_docs_synced(self) -> None:
        """#786: belt-section docs/skills/staging synced in-PR."""
        for rel in (
            "factorio-mcp/mcp_constants.py",
            "factorio-mcp/README.md",
            "docs/architecture.md",
            "docs/factorio-api.md",
            "docs/staging-trace-network-belt.md",
            "docs/memory.md",
            "player/instructions.md",
            "qa/instructions.md",
        ):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("trace_network", text, rel)
        # Plan Player-skills section: both skills teach the belt-section call.
        for rel in (
            "skill-library/belt-lanes-and-splitters/SKILL.md",
            "skill-library/machine-to-machine-feed/SKILL.md",
        ):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("trace_network(x, y)", text, rel)

    def test_place_preview_lua_contract(self) -> None:
        """Static guard: place_preview charted-only single+scan + manual build_check (#369/#468)."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        place_preview_lua = (mod_dir / "place_preview.lua").read_text(encoding="utf-8")
        place_lua = (mod_dir / "place.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        import mcp_announce
        import mcp_constants as mod

        self.assertIn("function place_preview.run", place_preview_lua)
        self.assertIn("agent.is_chunk_explored", place_preview_lua)
        self.assertNotIn("force.is_chunk_charted", place_preview_lua)
        self.assertNotIn("chart_force.is_chunk_charted", place_preview_lua)
        self.assertIn("function position_chunk_charted", place_preview_lua)
        self.assertIn("MAX_RADIUS = 16", place_preview_lua)
        self.assertIn("DEFAULT_RADIUS = 0", place_preview_lua)
        self.assertIn("HIT_CAP = 20", place_preview_lua)
        self.assertIn("cardinals", place_preview_lua)
        self.assertIn("build_check_type.manual", place_preview_lua)
        self.assertIn("defines.build_check_type.manual", place_preview_lua)
        self.assertIn('util.err_result("unknown entity")', place_preview_lua)
        self.assertIn('util.err_result("bad arguments")', place_preview_lua)
        self.assertIn("charted_tiles_checked", place_preview_lua)
        self.assertIn("Charted-only gate before engine", place_preview_lua)
        # Uncharted single-point must never call engine placeability.
        single_idx = place_preview_lua.find("if radius == 0 then")
        self.assertGreater(single_idx, 0)
        single_block = place_preview_lua[single_idx : single_idx + 900]
        chart_idx = single_block.find("position_chunk_charted")
        engine_idx = single_block.find("engine_placeable")
        self.assertGreater(chart_idx, 0)
        self.assertGreater(engine_idx, chart_idx)
        self.assertIn("if charted then", single_block)
        # Scan path also gates before engine.
        self.assertIn(
            "if position_chunk_charted(chart_force, surface, tx, ty) then",
            place_preview_lua,
        )
        self.assertGreaterEqual(place_preview_lua.count("agent.is_chunk_explored"), 1)
        self.assertGreaterEqual(place_preview_lua.count("position_chunk_charted"), 2)
        # place.lua shares manual build_check_type.
        self.assertIn("build_check_type = defines.build_check_type.manual", place_lua)
        self.assertIn('require("place_preview")', control_lua)
        self.assertIn("place_preview = function", control_lua)
        self.assertIn("place_preview", mod.ACTION_TOOLS)
        self.assertIn("place_preview", mod.SERVER_INSTRUCTIONS)
        self.assertNotIn("place_preview", mcp_announce.ANNOUNCE_TOOLS)
        # #733: snapped bounds / projected ports / would_* / scan filters.
        self.assertIn("function validate_point_arg", place_preview_lua)
        self.assertIn("args.cover_tile", place_preview_lua)
        self.assertIn("args.drop_at", place_preview_lua)
        self.assertIn("cover_tile_match", place_preview_lua)
        self.assertIn("drop_at_match", place_preview_lua)
        self.assertIn("snapped_position", place_preview_lua)
        self.assertIn("bounding_box", place_preview_lua)
        self.assertIn("would_drop_on", place_preview_lua)
        self.assertIn("would_pickup_from", place_preview_lua)
        self.assertIn("would_cover_resources", place_preview_lua)
        self.assertIn("fluid_ports", place_preview_lua)
        # #804: sparse mining-drill drop_tile_resource; PORT_TARGET_SKIP
        # and would_drop_on stay catchable-receiver.
        self.assertIn("drop_tile_resource", place_preview_lua)
        self.assertIn("function drop_tile_resource_at", place_preview_lua)
        self.assertIn("resource = true", place_preview_lua)
        self.assertNotIn("resource-blocked", place_preview_lua)
        self.assertIn("is_mining_drill(eproto)", place_preview_lua)
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(
            encoding="utf-8"
        )
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("drop_tile_resource", docs_api)
        self.assertIn("drop_tile_resource", readme)
        self.assertNotIn("resource tiles reject", docs_api.lower())
        self.assertNotIn("resource tiles reject", readme.lower())
        # Geometry comes from placeable_orientation; link refs from the
        # shared #732 entity_link_ref (amendment 3 — no forked pcall chain).
        self.assertIn('require("placeable_orientation")', place_preview_lua)
        self.assertIn('require("observe_entity_detail")', place_preview_lua)
        self.assertIn("observe_entity_detail.entity_link_ref", place_preview_lua)
        orient_lua = (mod_dir / "placeable_orientation.lua").read_text(
            encoding="utf-8"
        )
        detail_lua = (mod_dir / "observe_entity_detail.lua").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            "function placeable_orientation.snap_position", orient_lua
        )
        self.assertIn(
            "function placeable_orientation.world_bounding_box", orient_lua
        )
        self.assertIn(
            "function placeable_orientation.drill_drop_offset", orient_lua
        )
        self.assertIn(
            "function placeable_orientation.rotate_offset", orient_lua
        )
        self.assertIn(
            "function observe_entity_detail.entity_link_ref", detail_lua
        )
        # No update_connections() in preview — same #732 corruption guard
        # rule as place.lua (amendment 2).
        self.assertNotIn(".update_connections(", place_preview_lua)

    def test_set_recipe_lua_contract(self) -> None:
        """Static guard: set_recipe.lua assembling-machine only; furnace rejected (#253)."""
        import re

        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        recipe_lua = (mod_dir / "set_recipe.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        self.assertIn("function set_recipe.run", recipe_lua)
        self.assertIn("entity.set_recipe", recipe_lua)
        self.assertIn('entity.type ~= "assembling-machine"', recipe_lua)
        self.assertIn('util.err_result("not assembling-machine")', recipe_lua)
        self.assertIn('util.err_result("unknown recipe")', recipe_lua)
        self.assertIn('util.err_result("recipe locked")', recipe_lua)
        self.assertIn('util.err_result("cannot set recipe")', recipe_lua)
        self.assertIn('util.err_result("bad arguments")', recipe_lua)
        self.assertIn("can_reach_entity", recipe_lua)
        self.assertIn("find_entity_target", recipe_lua)
        self.assertIn("spill_item_stack", recipe_lua)
        # #966: same uncharted fail-closed order as the inventory writes.
        self.assertIn("aim_uncharted", recipe_lua)
        rec_seed = recipe_lua.find("aim_uncharted")
        rec_lookup = recipe_lua.find("find_entity_target")
        rec_entity = recipe_lua.find("aim_uncharted", rec_seed + 1)
        rec_force = recipe_lua.find('"wrong force"')
        self.assertGreater(rec_seed, 0)
        self.assertGreater(rec_lookup, rec_seed)
        self.assertGreater(rec_entity, rec_lookup)
        self.assertGreater(rec_force, rec_entity)
        self.assertIn("force.recipes", recipe_lua)
        # No cheat unlock / researched assignment.
        self.assertIsNone(
            re.search(r"\.researched\s*=(?!=)", recipe_lua),
            "must not assign .researched (cheat unlock)",
        )
        self.assertIsNone(
            re.search(r"\.enabled\s*=\s*true", recipe_lua),
            "must not cheat-enable recipes",
        )
        self.assertIn('require("set_recipe")', control_lua)
        self.assertIn("set_recipe = function", control_lua)
        mod = load_server()
        self.assertIn("set_recipe", mod.ACTION_TOOLS)
        self.assertIn("set_recipe", mod.SERVER_INSTRUCTIONS)
        self.assertIn("assembling-machine", mod.SERVER_INSTRUCTIONS)

    def test_rotate_flip_lua_contract(self) -> None:
        """Static guard: rotate_flip.lua absolute/relative + read-back (#501)."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        orient_lua = (mod_dir / "rotate_flip.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        self.assertIn("function rotate_flip.rotate", orient_lua)
        self.assertIn("function rotate_flip.flip", orient_lua)
        self.assertIn("find_orient_target", orient_lua)
        self.assertNotIn("find_entity_target", orient_lua)
        self.assertIn("entity.rotate", orient_lua)
        self.assertIn("entity.flip", orient_lua)
        self.assertIn("entity.direction", orient_lua)
        self.assertIn("entity.mirroring", orient_lua)
        self.assertIn("util.resolve_direction", orient_lua)
        self.assertIn('util.err_result("cannot rotate")', orient_lua)
        self.assertIn('util.err_result("cannot flip")', orient_lua)
        self.assertIn('util.err_result("bad arguments")', orient_lua)
        self.assertIn("can_reach_entity", orient_lua)
        self.assertIn('require("rotate_flip")', control_lua)
        self.assertIn("rotate = function", control_lua)
        self.assertIn("flip = function", control_lua)
        mod = load_server()
        self.assertIn("rotate", mod.ACTION_TOOLS)
        self.assertIn("flip", mod.ACTION_TOOLS)
        self.assertIn("rotate", mod.SERVER_INSTRUCTIONS)
        self.assertIn("flip", mod.SERVER_INSTRUCTIONS)
        import mcp_announce

        self.assertIn("rotate", mcp_announce.ANNOUNCE_TOOLS)
        self.assertIn("flip", mcp_announce.ANNOUNCE_TOOLS)

    def test_get_item_lua_contract(self) -> None:
        """Static guard: item.lua get_item; no character spawn; filter + recipe cap."""
        import re

        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        item_lua = (mod_dir / "item.lua").read_text(encoding="utf-8")
        orient_lua = (mod_dir / "placeable_orientation.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        self.assertIn("function item.get", item_lua)
        self.assertIn('require("placeable_orientation")', item_lua)
        self.assertIn("placeable_orientation.build", item_lua)
        self.assertIn("placeable_orientation.entity_boxes", item_lua)
        self.assertIn("row.orientation", item_lua)
        self.assertIn("row.collision_box", item_lua)
        self.assertIn("row.selection_box", item_lua)
        self.assertIn('require("move_speed_modifiers")', item_lua)
        self.assertIn("move_speed_modifiers.from_item_prototype", item_lua)
        self.assertIn("row.move_speed", item_lua)
        ms_lua = (mod_dir / "move_speed_modifiers.lua").read_text(encoding="utf-8")
        self.assertIn("function move_speed_modifiers.from_item_prototype", ms_lua)
        self.assertIn("function move_speed_modifiers.from_observe", ms_lua)
        self.assertIn("place_as_tile_result", ms_lua)
        self.assertIn("place_as_equipment_result", ms_lua)
        self.assertIn("walking_speed_modifier", ms_lua)
        self.assertIn("get_movement_bonus", ms_lua)
        self.assertIn("tile-ghost", ms_lua)
        self.assertIn("function placeable_orientation.build", orient_lua)
        self.assertIn("function placeable_orientation.map_bounding_box", orient_lua)
        self.assertIn("function placeable_orientation.entity_boxes", orient_lua)
        self.assertIn("collision_box", orient_lua)
        self.assertIn("selection_box", orient_lua)
        self.assertIn("left_top", orient_lua)
        self.assertIn("right_bottom", orient_lua)
        # Cardinal-only box rotate (#550 review): 16-way / non-cardinal must not
        # nil-index; mirroring intentionally not applied to observe boxes.
        self.assertIn("CARDINAL_SET", orient_lua)
        self.assertIn("function is_cardinal", orient_lua)
        self.assertIn("is_cardinal(direction_name)", orient_lua)
        self.assertIn("16-way", orient_lua)
        self.assertIn("Mirroring is not applied", orient_lua)
        self.assertIn("non-cardinal", orient_lua)
        self.assertIn("fluidbox_prototypes", orient_lua)
        self.assertIn("fluid_ports_by_direction", orient_lua)
        self.assertIn("inserter_pickup_position", orient_lua)
        self.assertIn("inserter_drop_position", orient_lua)
        self.assertIn("belt_speed", orient_lua)
        self.assertIn('items_move = "place_direction"', orient_lua)
        self.assertIn("get_supply_area_distance", orient_lua)
        self.assertIn("get_max_wire_distance", orient_lua)
        self.assertIn("electric_pole", orient_lua)
        self.assertIn("supply_area_span", orient_lua)
        self.assertIn("wire_connects_within", orient_lua)
        self.assertIn("maximum_wire_distance", orient_lua)
        self.assertNotIn("wire_reach =", orient_lua)
        self.assertNotIn('.wire_reach', orient_lua)
        self.assertIn("reference_direction", orient_lua)
        self.assertIn("RECIPES_CAP", item_lua)
        self.assertIn("prototypes.entity[\"character\"]", item_lua)
        self.assertIn("crafting_categories", item_lua)
        self.assertIn("items_to_place_this", item_lua)
        self.assertIn("unlock-recipe", item_lua)
        self.assertIn("hand-craftable", item_lua)
        self.assertIn("place_result and place_result.name", item_lua)
        self.assertIn("proto.categories", item_lua)
        self.assertIn('proto.has_category("crafting")', item_lua)
        self.assertIn("primary_recipe_category", item_lua)
        for filt in (
            "unlocked",
            "locked",
            "placeable",
            "hand-craftable",
            "fuel",
            "mineable",
            "module",
            "fluid",
        ):
            self.assertIn(filt, item_lua)
        self.assertIn("fuel_value", item_lua)
        self.assertIn("value_mj", item_lua)
        self.assertIn("value_j", item_lua)
        self.assertIn("fuel_categories", item_lua)
        self.assertIn("burnt_result", item_lua)
        self.assertIn("row.fuel", item_lua)
        self.assertIn("function build_fuel", item_lua)
        # Factorio 2.1 uses fuel_categories; do not rely on sole 1.1 fuel_category.
        self.assertIsNone(
            re.search(r"iproto\.fuel_category\b", item_lua),
            "item.lua must use fuel_categories, not 1.1 fuel_category",
        )
        self.assertIn("type = iproto.type", item_lua)
        self.assertIn("place_result_type", item_lua)
        self.assertIn("normalize_types", item_lua)
        self.assertIn("type_set", item_lua)
        # #731 search/filter rework guards (item.lua).
        # prefix is removed outright (consultant decision on #731) — the
        # unknown-key guard then rejects it as bad arguments.
        self.assertNotIn("prefix", item_lua)
        for key in ("query", "entity_type", "group", "ingredient", "detail"):
            self.assertIn(f"{key} = true", item_lua)
        # Case-insensitive PLAIN substring: 4th-arg true mandatory so
        # hyphens ("iron-ore") are never Lua pattern modifiers.
        self.assertIn(
            "string.find(string.lower(iname), query_lower, 1, true)", item_lua
        )
        # mineable = direct resource type check, NOT the #893 mining helper.
        self.assertIn("function is_mineable", item_lua)
        self.assertIn('eproto.type == "resource"', item_lua)
        # group read under pcall (userdata __index raises for absent fields;
        # #807: shared prototype_group_name for item + fluid prototypes).
        self.assertIn("function prototype_group_name", item_lua)
        self.assertIn("proto.group", item_lua)
        # ingredient reverse recipe-lookup index.
        self.assertIn("function build_ingredient_index", item_lua)
        # #807 review nit-1: dual item/fluid ingredient match sets.
        self.assertIn("fluid_ingredient_set", item_lua)
        self.assertIn("item_matched", item_lua)
        self.assertIn("fluid_matched", item_lua)
        # #807: fluid support — dual product index, fluid row builder,
        # pcall-guarded fluid prototype reads, filter/type integration.
        self.assertIn("fluid = true", item_lua)
        self.assertIn("prototypes.fluid", item_lua)
        self.assertIn("function build_fluid_row", item_lua)
        self.assertIn("fluid_product_index", item_lua)
        self.assertIn('recipe_produces(proto, "item", iname)', item_lua)
        self.assertIn('recipe_produces(proto, "fluid", fname)', item_lua)
        self.assertIn("function fluid_number", item_lua)
        self.assertIn("fluid_cheap_passes", item_lua)
        self.assertIn("default_temperature", item_lua)
        self.assertIn("max_temperature", item_lua)
        self.assertIn('row.type ~= "fluid"', item_lua)
        self.assertIn("prototype_stats.resource_mining_for_fluid", item_lua)
        self.assertIn("hand_craftable = false", item_lua)
        # batch name: ordered list, cap, missing spelling.
        self.assertIn("function normalize_name_list", item_lua)
        self.assertIn("NAME_BATCH_MAX", item_lua)
        self.assertIn("missing", item_lua)
        # compact vs full rows + AND filters.
        self.assertIn("row.recipe_count", item_lua)
        self.assertIn("if compact then", item_lua)
        self.assertIn(
            "function matches_filters(iname, row, filters)", item_lua
        )
        # hand_craftable must not be gated on recipe enabled/unlocked state (#692).
        self.assertIsNone(
            re.search(
                r"if enabled then\b(?:(?!\bend\b).)*is_hand_craftable_recipe",
                item_lua,
                re.DOTALL,
            ),
            "item_flags must evaluate is_hand_craftable_recipe independently of enabled",
        )
        self.assertIn('util.err_result("unknown item")', item_lua)
        self.assertIn('util.err_result("bad arguments")', item_lua)
        self.assertNotIn("ensure_agent_character", item_lua)
        self.assertIsNone(
            re.search(r"require\([\"']agent[\"']\)", item_lua),
            "get_item must not pull agent (no spawn path)",
        )
        # Factorio 2.1 removed LuaRecipePrototype.category (#271).
        self.assertIsNone(
            re.search(r"proto\.category\b", item_lua),
            "item.lua must not read removed recipe proto.category",
        )
        # Factorio 2.1 place_result is userdata — forbid string/table type branches.
        self.assertIsNone(
            re.search(r'type\(.*place_result.*\)\s*==\s*"table"', item_lua),
            "place_result must not be treated as a Lua table",
        )
        self.assertIsNone(
            re.search(r'type\(.*place_result.*\)\s*==\s*"string"', item_lua),
            "place_result must not be treated as a string",
        )
        self.assertIn('require("item")', control_lua)
        self.assertIn("get_item", control_lua)
        mod = load_server()
        self.assertIn("get_item", mod.ACTION_TOOLS)
        self.assertIn("get_item", mod.SERVER_INSTRUCTIONS)
        self.assertIn("orientation", mod.SERVER_INSTRUCTIONS)
        self.assertIn("fluid_ports_by_direction", mod.SERVER_INSTRUCTIONS)
        self.assertIn("move_speed", mod.SERVER_INSTRUCTIONS)
        get_item_tool = next(t for t in mod.TOOLS if t["name"] == "get_item")
        self.assertIn("orientation", get_item_tool["description"])
        self.assertIn("fluid_ports_by_direction", get_item_tool["description"])
        self.assertIn("electric_pole", get_item_tool["description"])
        self.assertIn("maximum_wire_distance", get_item_tool["description"])
        self.assertIn("collision_box", get_item_tool["description"])
        self.assertIn("selection_box", get_item_tool["description"])
        self.assertIn("move_speed", get_item_tool["description"])
        self.assertIn("walking_speed_modifier", get_item_tool["description"])
        self.assertIn("movement_bonus", get_item_tool["description"])
        self.assertIn("value_mj", get_item_tool["description"])
        self.assertIn("value_j", get_item_tool["description"])
        self.assertIn("fuel", get_item_tool["description"])
        # #731: the get_item contract no longer exposes prefix.
        self.assertNotIn("prefix", get_item_tool["description"])
        import mcp_constants as consts

        self.assertIn("fuel", consts._ITEM_FILTER_ENUM)
        filter_schema = get_item_tool["inputSchema"]["properties"]["filter"]
        array_branch = next(
            b for b in filter_schema["oneOf"] if b.get("type") == "array"
        )
        self.assertEqual(array_branch.get("maxItems"), 8)
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        self.assertIn("fluid_ports_by_direction", docs_api)
        self.assertIn("items_move", docs_api)
        self.assertIn("electric_pole", docs_api)
        self.assertIn("supply_area_span", docs_api)
        self.assertIn("maximum_wire_distance", docs_api)
        self.assertIn("wire_connects_within", docs_api)
        self.assertIn("collision_box", docs_api)
        self.assertIn("selection_box", docs_api)
        self.assertIn("left_top", docs_api)
        self.assertIn("move_speed", docs_api)
        self.assertIn("walking_speed_modifier", docs_api)
        self.assertIn("movement_bonus", docs_api)
        self.assertIn("value_mj", docs_api)
        self.assertIn("fuel_categories", docs_api)
        self.assertNotIn('"wire_reach"', docs_api)
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(encoding="utf-8")
        self.assertIn("orientation", readme)
        self.assertIn("fluid_ports_by_direction", readme)
        self.assertIn("electric_pole", readme)
        self.assertIn("move_speed", readme)
        self.assertIn("value_mj", readme)
        self.assertIn("`fuel`", readme)

    def test_prototype_stats_lua_contract(self) -> None:
        """Static guard (#728): prototype_stats.lua + get_item energy/machine/module."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        ps_lua = (mod_dir / "prototype_stats.lua").read_text(encoding="utf-8")
        item_lua = (mod_dir / "item.lua").read_text(encoding="utf-8")

        # Shared domain module: sparse machine + module builders.
        self.assertIn("function prototype_stats.machine_stats", ps_lua)
        self.assertIn("function prototype_stats.module_stats", ps_lua)
        # Factorio 2.x prototype API facts (#728 plan verification).
        self.assertIn("get_crafting_speed", ps_lua)
        self.assertIn("get_max_energy_usage", ps_lua)
        self.assertIn("get_max_energy_production", ps_lua)
        self.assertIn("module_inventory_size", ps_lua)
        self.assertIn("module_effects", ps_lua)
        self.assertIn("max_underground_distance", ps_lua)
        self.assertIn("pumping_speed_per_sec", ps_lua)
        # Unit conversions: watts = energy/tick * 60; belt items/s = * 480.
        self.assertIn("480", ps_lua)
        self.assertIn("max_energy_usage_w", ps_lua)
        self.assertIn("max_energy_production_w", ps_lua)
        self.assertIn("belt_items_per_sec", ps_lua)
        # Every LuaObject read goes through the pcall-guarded read() helper
        # (userdata __index raises on absent fields).
        self.assertIn("pcall(fn)", ps_lua)
        self.assertGreaterEqual(ps_lua.count("read(function"), 10)

        # item.lua wiring: recipe energy + sparse machine_stats / module.
        self.assertIn('require("prototype_stats")', item_lua)
        self.assertIn("prototype_stats.machine_stats", item_lua)
        self.assertIn("prototype_stats.module_stats", item_lua)
        self.assertIn("proto.energy", item_lua)
        self.assertIn("row.energy", item_lua)
        self.assertIn("row.machine_stats", item_lua)
        self.assertIn("row.module", item_lua)

        mod = load_server()
        get_item_tool = next(t for t in mod.TOOLS if t["name"] == "get_item")
        self.assertIn("energy", get_item_tool["description"])
        self.assertIn("machine_stats", get_item_tool["description"])
        self.assertIn("module_slots", get_item_tool["description"])
        self.assertIn("belt_items_per_sec", get_item_tool["description"])
        self.assertIn("module", get_item_tool["description"])
        self.assertIn("get_item", mod.SERVER_INSTRUCTIONS)
        self.assertIn("machine_stats", mod.SERVER_INSTRUCTIONS)

        readme = (ROOT / "factorio-mcp" / "README.md").read_text(encoding="utf-8")
        self.assertIn("machine_stats", readme)
        self.assertIn("belt_items_per_sec", readme)
        self.assertIn("module_slots", readme)
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        self.assertIn("machine_stats", docs_api)
        self.assertIn("belt_items_per_sec", docs_api)
        self.assertIn("module_slots", docs_api)

        # Player skills (plan gate): 2 skill files reference the new fields.
        skill_craft = (
            ROOT / "skill-library" / "craft-place-crafting-machine" / "SKILL.md"
        ).read_text(encoding="utf-8")
        skill_science = (
            ROOT / "skill-library" / "science-pack-crafting" / "SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertIn("machine_stats", skill_craft)
        self.assertIn("energy", skill_craft)
        self.assertIn("machine_stats", skill_science)
        self.assertIn("energy", skill_science)

    def test_resource_mining_lua_contract(self) -> None:
        """Static guard (#802): resource mining helpers + sparse wiring."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        ps_lua = (mod_dir / "prototype_stats.lua").read_text(encoding="utf-8")
        item_lua = (mod_dir / "item.lua").read_text(encoding="utf-8")
        op_lua = (mod_dir / "ore_patch_details.lua").read_text(encoding="utf-8")

        # Shared domain helpers (#802 plan): entity + item-name builders.
        self.assertIn(
            "function prototype_stats.resource_mining_for_entity", ps_lua
        )
        self.assertIn(
            "function prototype_stats.resource_mining_for_item", ps_lua
        )
        # #807: fluid-name entry point + fluid product indexing.
        self.assertIn(
            "function prototype_stats.resource_mining_for_fluid", ps_lua
        )
        self.assertIn('prod.type == "fluid"', ps_lua)
        # Factorio 2.1 MineableProperties / resource facts (#802 plan
        # verification against runtime-api.json).
        self.assertIn("mineable_properties", ps_lua)
        self.assertIn("mining_time", ps_lua)
        self.assertIn("required_fluid", ps_lua)
        self.assertIn("fluid_amount", ps_lua)
        self.assertIn("resource_category", ps_lua)
        # Lazy product-index fallback (item name -> resource entity).
        self.assertIn("products", ps_lua)
        # pcall-guarded reads only — no colon calls on LuaObject (#891).
        self.assertIn("pcall(fn)", ps_lua)

        # item.lua wiring: sparse row.mining.
        self.assertIn("prototype_stats.resource_mining_for_item", item_lua)
        self.assertIn("row.mining", item_lua)

        # ore_patch_details.lua wiring: mining_time / required_fluid /
        # fluid_amount via the shared helper; seed.prototype pcall-wrapped.
        self.assertIn('require("prototype_stats")', op_lua)
        self.assertIn("resource_mining_for_entity", op_lua)
        self.assertIn("payload.mining_time", op_lua)
        self.assertIn("payload.required_fluid", op_lua)
        self.assertIn("payload.fluid_amount", op_lua)

        mod = load_server()
        get_item_tool = next(t for t in mod.TOOLS if t["name"] == "get_item")
        self.assertIn("mining", get_item_tool["description"])
        op_tool = next(t for t in mod.TOOLS if t["name"] == "ore_patch_details")
        self.assertIn("mining_time", op_tool["description"])

        readme = (
            ROOT / "factorio-mcp" / "README.md"
        ).read_text(encoding="utf-8")
        self.assertIn("mining_time", readme)
        self.assertIn("required_fluid", readme)
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("mining_time", docs_api)
        self.assertIn("required_fluid", docs_api)

        # Player skills (plan gate): setup-mining-drill ships the update in
        # the same PR (how-only: throughput + required_fluid check).
        skill_drill = (
            ROOT / "skill-library" / "setup-mining-drill" / "SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertIn("mining_time", skill_drill)
        self.assertIn("required_fluid", skill_drill)

    def test_get_item_crafted_in_contract(self) -> None:
        """Static guard (#842): crafters_for_recipe categories derivation."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        ps_lua = (mod_dir / "prototype_stats.lua").read_text(encoding="utf-8")
        item_lua = (mod_dir / "item.lua").read_text(encoding="utf-8")

        # Shared domain helper (#842 plan): lazy category -> crafter index.
        self.assertIn("function prototype_stats.crafters_for_recipe", ps_lua)
        self.assertIn("build_crafters_by_category", ps_lua)
        # Real 2.1 field shapes only: the derivation iterates the actual
        # rproto.categories array (never the removed 1.1 singular category
        # nor the never-existing additional_categories — #806 trap: a
        # fabricated field read under pcall fails silently).
        self.assertIn("rproto.categories", ps_lua)
        self.assertNotIn("rproto.category", ps_lua)
        self.assertNotIn("additional_categories", ps_lua)
        # Entity-side scan skips characters and hidden / unplaceable
        # internals (crafting_categories dictionary + items_to_place_this).
        self.assertIn('"character"', ps_lua)
        self.assertIn("eproto.hidden", ps_lua)
        self.assertIn("eproto.items_to_place_this", ps_lua)
        self.assertIn("eproto.crafting_categories", ps_lua)

        # item.lua wiring: sparse row.crafted_in inside the shared
        # recipe_payload_rows builder (full item rows + fluid full rows).
        self.assertIn("prototype_stats.crafters_for_recipe", item_lua)
        self.assertIn("row.crafted_in", item_lua)
        self.assertGreaterEqual(item_lua.count("recipe_payload_rows"), 3)
        # Banned-name discipline (#904): recipe_of stays out.
        self.assertNotIn("recipe_of", ps_lua)
        self.assertNotIn("recipe_of", item_lua)

        mod = load_server()
        get_item_tool = next(t for t in mod.TOOLS if t["name"] == "get_item")
        self.assertIn("crafted_in", get_item_tool["description"])

        readme = (ROOT / "factorio-mcp" / "README.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("crafted_in", readme)
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("crafted_in", docs_api)

    def test_character_stats_lua_contract(self) -> None:
        """Static guard (#805): prototype_stats.character_stats + get_state.agent.stats.

        Pure read-only builder over the live character + force objects, pcall-
        guarded dot reads (never colon calls, #891), prototype fallbacks, and
        additive composition gated live (stacking is a hypothesis, not memory).
        """
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        ps_lua = (mod_dir / "prototype_stats.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")

        # Shared domain helper (#805 plan §1).
        self.assertIn("function prototype_stats.character_stats", ps_lua)
        # Factorio 2.1 runtime facts (runtime-api.json / prototype-api.json
        # verified, not memory): LuaControl live fields (LuaEntity inherits
        # LuaControl) + LuaForce manual modifiers + CharacterPrototype
        # fallbacks. reach_resource_distance is the prototype spelling of the
        # runtime resource_reach_distance; no running_speed_tiles_per_sec in
        # 2.1 prototypes (running_speed * 60).
        self.assertIn("character_running_speed", ps_lua)
        self.assertIn("character_mining_speed_modifier", ps_lua)
        self.assertIn("character_crafting_speed_modifier", ps_lua)
        self.assertIn("manual_mining_speed_modifier", ps_lua)
        self.assertIn("manual_crafting_speed_modifier", ps_lua)
        self.assertIn("reach_resource_distance", ps_lua)
        self.assertIn("resource_reach_distance", ps_lua)
        # Additive composition hypothesis (live-gated, never documented from
        # memory): base * (1 + character_mod + force_mod).
        self.assertIn("(1 + char_mod + force_mod)", ps_lua)
        # pcall-guarded reads only — no colon calls on LuaObject (#891).
        self.assertIn("pcall(fn)", ps_lua)
        # Unit conversion: running speed tiles/tick -> * 60 tiles/sec.
        self.assertIn("TICKS_PER_SECOND", ps_lua)

        # control.lua wiring (#805 plan §2): require + attach agent_payload.stats
        # inside the existing character.valid block (find-only; never spawns).
        self.assertIn('require("prototype_stats")', control_lua)
        self.assertIn("prototype_stats.character_stats(character, force)", control_lua)
        self.assertIn("agent_payload.stats = stats", control_lua)

        # No new MCP tool (explicitly rejected): get_state stays the only
        # surface; the tool list must not grow a character-stats tool.
        mod = load_server()
        tool_names = [t["name"] for t in mod.TOOLS]
        self.assertNotIn("get_character_stats", tool_names)
        get_state_tool = next(t for t in mod.TOOLS if t["name"] == "get_state")
        for field in (
            "mining_speed",
            "crafting_speed",
            "running_speed_tiles_per_sec",
            "reach_distance",
            "resource_reach_distance",
        ):
            self.assertIn(field, get_state_tool["description"])

        # Docs (plan §3 / scope): get_state.agent.stats fields + units in the
        # README and docs/factorio-api.md (stacking documented only after the
        # live probe — the field list must be present either way).
        readme = (
            ROOT / "factorio-mcp" / "README.md"
        ).read_text(encoding="utf-8")
        self.assertIn("running_speed_tiles_per_sec", readme)
        self.assertIn("resource_reach_distance", readme)
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("running_speed_tiles_per_sec", docs_api)
        self.assertIn("resource_reach_distance", docs_api)

        # Player skills (plan gate): coordinates-and-terrain ships the update
        # in the same PR (how-only, surface-agnostic): live stats supersede the
        # ≈9 / ≈10 / ≈2.7 thumb rules when modifiers / tiles / exos change.
        skill = (
            ROOT / "skill-library" / "coordinates-and-terrain" / "SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertIn("agent.stats", skill)
        self.assertIn("running_speed_tiles_per_sec", skill)
        self.assertIn("resource_reach_distance", skill)

    def test_production_stats_lua_contract(self) -> None:
        """Static guard: production_stats.lua dot-calls flow stats; #717."""
        import re

        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        ps_lua = (mod_dir / "production_stats.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")

        # Engine API facts (#687 probes): dot-calls only; input = produced,
        # output = consumed (lab pack burn increments OUTPUT); rates are
        # items/min -> /60 per-second.
        self.assertIn("get_item_production_statistics", ps_lua)
        self.assertIn("stats.get_flow_count", ps_lua)
        self.assertIn("stats.get_input_count", ps_lua)
        self.assertIn("stats.get_output_count", ps_lua)
        self.assertIsNone(
            re.search(
                r"stats:(get_flow_count|get_input_count|get_output_count)",
                ps_lua,
            ),
            "LuaFlowStatistics methods must be dot-called (colon fails: "
            "self is not auto-bound)",
        )
        self.assertIn('category = "input"', ps_lua)
        self.assertIn('category = "output"', ps_lua)
        self.assertIn("/ 60", ps_lua)
        # Window map: never USE one_second (removed in Factorio 2.1.25);
        # the header comment may warn about it, code must not access it.
        self.assertNotIn(".one_second", ps_lua)
        self.assertNotIn('["one_second"]', ps_lua)
        for win in ("five_seconds", "one_minute", "ten_minutes", "one_hour"):
            self.assertIn(win, ps_lua)
        # Quality-aware summing with clean base-only fallback.
        self.assertIn("input_quality_counts", ps_lua)
        self.assertIn("output_quality_counts", ps_lua)
        # Pinned #717 decision: explicit name always returns requested items
        # even with zero flow (include_zero ignored for explicit names).
        self.assertIn("EXPLICIT_NAME_INCLUDES_ZERO", ps_lua)
        # #721 review fix: include_zero=true populates candidates from
        # prototypes (type/prefix filtered), not flow history — otherwise it
        # was a no-op in the filtered modes where it is allowed.
        self.assertIn("function prototype_candidates", ps_lua)
        iz = ps_lua.index("elseif include_zero then")
        iz_branch = ps_lua[iz:ps_lua.index("\n  else", iz)]
        self.assertIn("prototype_candidates()", iz_branch)
        self.assertNotIn("history_candidates(", iz_branch)
        # #721 review fix: quality-table reads are pcall-guarded (the
        # userdata __index raises for absent fields instead of nil).
        qt = ps_lua[ps_lua.index("local function quality_tables"):]
        qt = qt[:qt.index("\nend")]
        self.assertIn("pcall", qt)
        # #721 review nit: type/prefix filter applies to EVERY candidate
        # path (AND across keys, including explicit name).
        self.assertIn("if type_set or prefix then", ps_lua)
        self.assertGreater(ps_lua.index("candidates = filtered"), iz)
        # #717 (consultant review #722): get_flow_count's `name` takes the
        # FlowStatisticsID directly (string OR {name, quality}); there is
        # NO top-level quality parameter — Factorio silently ignores
        # unknown keys, so {name=id.name, quality=id.quality} would
        # double-count the normal rate for every extra quality tier.
        # Pin the passthrough; forbid the expansion shape.
        ai_body = ps_lua[ps_lua.index("local function aggregate_item"):]
        ai_body = ai_body[:ai_body.index("\nend")]
        self.assertIn("name = id,", ai_body)
        self.assertNotIn("id.name", ai_body)
        self.assertNotIn("id.quality", ai_body)
        self.assertNotIn("quality =", ai_body)
        # #717 fix (verified root cause): the quality tables are
        # QUALITY-FIRST — input_quality_counts[quality][item] = count
        # (live engine probe). The item-first misread made
        # history_candidates return quality names ("normal") as items and
        # flow_ids_for_item build {name=<quality>} ids, so get_input_count
        # threw "Unknown item name: normal" and EVERY broad query failed.
        self.assertNotIn(
            "tbl[item_name]",
            ps_lua,
            "quality tables are quality-first: never index tbl by item",
        )
        fi = ps_lua[ps_lua.index("local function flow_ids_for_item"):]
        fi = fi[:fi.index("\nend")]
        self.assertIn("for qname, per_item in pairs(tbl)", fi)
        self.assertIn("per_item[item_name]", fi)
        hc = ps_lua[ps_lua.index("local function history_candidates"):]
        hc = hc[:hc.index("\nend")]
        self.assertIn("for _, per_quality in pairs(tbl)", hc)
        self.assertIn("for item_name in pairs(per_quality)", hc)
        # No character spawn path.
        self.assertIsNone(
            re.search(r"require\([\"']agent[\"']\)", ps_lua),
            "production_stats must not pull agent (no spawn path)",
        )
        self.assertNotIn("ensure_agent_character", ps_lua)
        # Error taxonomy per plan.
        self.assertIn('util.err_result("bad arguments")', ps_lua)
        self.assertIn('util.err_result("unknown item")', ps_lua)
        self.assertIn('util.err_result("unknown surface")', ps_lua)
        # control.lua registration (pcall-wrapped).
        self.assertIn('require("production_stats")', control_lua)
        self.assertIn("get_production_stats", control_lua)

        mod = load_server()
        self.assertIn("get_production_stats", mod.ACTION_TOOLS)
        self.assertIn("get_production_stats", mod.SERVER_INSTRUCTIONS)
        tool = next(t for t in mod.TOOLS if t["name"] == "get_production_stats")
        self.assertTrue(tool["annotations"]["readOnlyHint"])

        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("get_production_stats", docs_api)
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("get_production_stats", readme)
        player_instructions = (ROOT / "player" / "instructions.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("get_production_stats", player_instructions)

    def test_production_stats_empty_list_normalization(self) -> None:
        """Lua {} empty lists decode to [] on get_production_stats payloads."""
        mod = load_server()
        raw = json.dumps(
            {
                "ok": True,
                "window": "1m",
                "surface": "all",
                "surfaces": {},
                "matched": 0,
                "offset": 0,
                "returned": 0,
                "has_more": False,
                "items": {},
            }
        )
        result = mod._decode_action_result(raw)
        self.assertFalse(result.get("isError", False))
        parsed = json.loads(result["content"][0]["text"])
        self.assertEqual(parsed["surfaces"], [])
        self.assertEqual(parsed["items"], [])

    def test_place_direction_string_contract(self) -> None:
        """Static guard: place.direction is Factorio 2.1 string names."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        place_lua = (mod_dir / "place.lua").read_text(encoding="utf-8")
        util_lua = (mod_dir / "util.lua").read_text(encoding="utf-8")
        mod = load_server()
        self.assertIn("function util.resolve_direction", util_lua)
        self.assertIn("defines.direction[name]", util_lua)
        self.assertIn("util.resolve_direction(args.direction)", place_lua)
        self.assertIn("direction = direction_name", place_lua)
        # Must not accept bare numeric direction anymore.
        self.assertNotIn('type(direction) ~= "number"', place_lua)
        self.assertNotIn("args.direction or 0", place_lua)
        names = list(mod.PLACE_DIRECTION_NAMES)
        self.assertEqual(len(names), 16)
        for cardinal in ("north", "east", "south", "west"):
            self.assertIn(cardinal, names)
        for octant in ("northeast", "southeast", "southwest", "northwest"):
            self.assertIn(octant, names)
        self.assertNotEqual(names, [0, 2, 4, 6])

    def test_character_lifecycle_tick_contract(self) -> None:
        """Static guard (#198): stuck walk, clear jobs, mine unit, place reach."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        tick_lua = (mod_dir / "tick.lua").read_text(encoding="utf-8")
        util_lua = (mod_dir / "util.lua").read_text(encoding="utf-8")
        mine_lua = (mod_dir / "mine.lua").read_text(encoding="utf-8")
        place_lua = (mod_dir / "place.lua").read_text(encoding="utf-8")
        mod = load_server()

        self.assertIn("WALK_STUCK_TICKS", util_lua)
        self.assertIn("WALK_PROGRESS_EPS", util_lua)
        self.assertIn("util.WALK_STUCK_TICKS = 300", util_lua)
        # #642: stuck finish uses move.stuck_last_error (named or bare stuck).
        self.assertIn("move.stuck_last_error(character, surface)", tick_lua)
        self.assertIn("move.cancel_jobs(nil)", tick_lua)
        self.assertIn('storage.agent_last_error = "no agent character"', tick_lua)
        self.assertIn("mine.find_job_target", tick_lua)
        self.assertIn("function mine.find_job_target", mine_lua)
        self.assertIn("job.unit_number", mine_lua)
        # #319: must not early-return solely on nil unit_number (resources/trees/piles).
        self.assertNotIn("job.unit_number == nil then", mine_lua)
        # #474: deplete/fell is quiet success — do not set last_error=no resource.
        self.assertIn("mine target depleted", tick_lua)
        self.assertNotIn('storage.agent_last_error = "no resource"', tick_lua)
        self.assertIn('storage.agent_last_error = "out of range"', tick_lua)
        # Place reach before spend; empty-tile uses build_distance.
        self.assertIn("build_distance", place_lua)
        self.assertIn('util.err_result("out of range")', place_lua)
        remove_idx = place_lua.find("inv.remove")
        reach_idx = place_lua.find('util.err_result("out of range")')
        self.assertGreater(remove_idx, 0)
        self.assertGreater(reach_idx, 0)
        self.assertLess(reach_idx, remove_idx)
        # MCP place prose mentions out of range / compose move.
        place_tool = next(t for t in mod.TOOLS if t["name"] == "place")
        self.assertIn("out of range", place_tool["description"])
        self.assertIn("compose move", place_tool["description"])

    def test_mine_selected_entity_not_position_pick(self) -> None:
        """Static guard (#632): progressive mine pins character.selected to target."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        mine_lua = (mod_dir / "mine.lua").read_text(encoding="utf-8")
        tick_lua = (mod_dir / "tick.lua").read_text(encoding="utf-8")
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        skill_coords = (
            ROOT / "skill-library" / "coordinates-and-terrain" / "SKILL.md"
        ).read_text(encoding="utf-8")
        skill_chop = (
            ROOT / "skill-library" / "chop-tree" / "SKILL.md"
        ).read_text(encoding="utf-8")
        import mcp_constants as consts

        self.assertIn("function mine.select_mining_target", mine_lua)
        self.assertIn("character.selected = target", mine_lua)
        self.assertIn("mine.select_mining_target", tick_lua)
        self.assertNotIn("update_selected_entity", mine_lua)
        self.assertNotIn("update_selected_entity", tick_lua)

        mine = next(t for t in consts.TOOLS if t["name"] == "mine")
        self.assertIn("ore/trees/rocks", mine["description"])
        self.assertIn("buildings/piles", mine["description"])

        self.assertIn("#632", docs_api)
        self.assertIn("character.selected", docs_api)
        self.assertIn("trees, rocks", skill_coords)
        self.assertIn("resource_reach_distance", skill_coords)
        self.assertIn("≈2.7", skill_chop)
        self.assertNotIn("reach ≈10", skill_chop)

    def test_character_reach_and_speed_constants(self) -> None:
        """Vanilla character reach/speed constants + skill/MCP prose pin."""
        import mcp_constants as consts

        self.assertEqual(consts.CHARACTER_BUILD_DISTANCE, 10)
        self.assertEqual(consts.CHARACTER_REACH_DISTANCE, 10)
        self.assertEqual(consts.CHARACTER_RESOURCE_REACH_DISTANCE, 2.7)
        self.assertEqual(consts.CHARACTER_ITEM_PICKUP_DISTANCE, 1.0)
        self.assertEqual(consts.CHARACTER_RUNNING_SPEED_TILES_PER_TICK, 0.15)
        self.assertEqual(consts.CHARACTER_RUNNING_SPEED_TILES_PER_SECOND_60UPS, 9.0)

        place = next(t for t in consts.TOOLS if t["name"] == "place")
        mine = next(t for t in consts.TOOLS if t["name"] == "mine")
        set_recipe = next(t for t in consts.TOOLS if t["name"] == "set_recipe")
        move = next(t for t in consts.TOOLS if t["name"] == "move")
        self.assertIn("10", place["description"])
        self.assertIn("2.7", mine["description"])
        self.assertIn("ore/trees/rocks", mine["description"])
        self.assertIn("out of range", mine["description"])
        self.assertIn("10", set_recipe["description"])
        self.assertIn("0.15", move["description"])
        self.assertIn("tiles/s", move["description"])

        skill = (
            ROOT / "skill-library" / "coordinates-and-terrain" / "SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertIn("build_distance", skill)
        self.assertIn("≈2.7", skill)
        self.assertIn("trees, rocks", skill)
        self.assertIn("item_pickup_distance", skill)
        self.assertIn("pickup_items", skill)
        self.assertIn("0.15 tiles/tick", skill)
        self.assertIn("Exoskeleton", skill)
        self.assertIn("concrete / hazard concrete +40%", skill)
        self.assertIn("move_speed.walking_speed_modifier", skill)
        self.assertIn("move_speed.movement_bonus", skill)
        observe = next(t for t in consts.TOOLS if t["name"] == "observe")
        self.assertIn("move_speed", observe["description"])

    def test_mine_nil_unit_number_re_resolve_contract(self) -> None:
        """Static guard (#319): nil unit_number jobs re-resolve by name+near position.

        Covers resource / item-on-ground / tree identity for mine mid-job.
        Loose piles prefer pickup_items (#582); mine still accepts uncovered piles.
        """
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        mine_lua = (mod_dir / "mine.lua").read_text(encoding="utf-8")
        inv_lua = (mod_dir / "entity_inventory.lua").read_text(encoding="utf-8")
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(encoding="utf-8")
        skill_drill = (
            ROOT / "skill-library" / "setup-mining-drill" / "SKILL.md"
        ).read_text(encoding="utf-8")
        mod = load_server()

        # Prefer unit_number when present; nil path uses job.position + MINE_RADIUS.
        self.assertIn("job.unit_number ~= nil", mine_lua)
        self.assertIn("job.position", mine_lua)
        self.assertIn("util.MINE_RADIUS", mine_lua)
        self.assertIn("job_candidate_ok", mine_lua)
        self.assertIn('ent.type == "resource"', mine_lua)
        self.assertIn("mineable_properties", mine_lua)
        # Must not cancel every nil-unit job at the gate.
        self.assertNotIn("or job.unit_number == nil", mine_lua)
        self.assertNotIn("job.unit_number == nil then", mine_lua)

        # take must not snap piles to nearby machines as missing items.
        self.assertIn('["item-entity"] = "pile"', inv_lua)
        self.assertIn('["resource"] = "natural"', inv_lua)
        self.assertIn('["tree"] = "natural"', inv_lua)
        # A pile vetoes on a tie too, with no footprint exception (#770).
        self.assertRegex(
            inv_lua,
            r"pile = function\(d2, machine_d2\)\s+"
            r"return d2 <= machine_d2\s+end",
        )

        # Docs + MCP: mine still covers nil-identity piles; preferred path is pickup_items.
        self.assertIn("item-on-ground", docs_api)
        self.assertIn("nil", docs_api.lower())
        self.assertIn("#319", docs_api)
        self.assertIn("Piles → `pickup_items`", docs_api)
        self.assertIn("item-on-ground", readme)
        mine_tool = next(t for t in mod.TOOLS if t["name"] == "mine")
        self.assertIn("item-on-ground", mine_tool["description"])
        self.assertIn("unit_number", mine_tool["description"])
        self.assertIn("pickup_items", mine_tool["description"])
        self.assertIn("building-deconstruct", mine_tool["description"].lower())
        take_tool = next(t for t in mod.TOOLS if t["name"] == "take")
        self.assertIn("ground piles", take_tool["description"])
        self.assertIn("pickup_items", [t["name"] for t in mod.TOOLS])
        self.assertNotIn("collect", [t["name"] for t in mod.TOOLS])

        # Skills: adjacent ore / drop_position piles — never under the drill.
        self.assertIn("never", skill_drill.lower())
        self.assertIn("under the drill", skill_drill)
        self.assertIn("drop_position", skill_drill)
        self.assertIn("Piles → **`pickup_items`**", skill_drill)

    def test_write_aim_shares_get_entity_scan_contract(self) -> None:
        """Static guard (#770): one aim scan; blocker named only in vision."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        inv_lua = (mod_dir / "entity_inventory.lua").read_text(encoding="utf-8")
        ge_lua = (mod_dir / "get_entity.lua").read_text(encoding="utf-8")
        recipe_lua = (mod_dir / "set_recipe.lua").read_text(encoding="utf-8")

        def body(name: str) -> str:
            start = inv_lua.index(f"function entity_inventory.{name}(")
            return inv_lua[start:inv_lua.index("\nend\n", start)]

        self.assertIn("entity_inventory.scan_aim(", ge_lua)
        self.assertNotIn("find_entities_filtered", ge_lua)
        self.assertIn("entity_inventory.scan_aim(", body("find_entity_target"))
        self.assertEqual(inv_lua.count("find_entities_filtered"), 1)
        # Fog gate before the name, at all three call sites.
        error = body("no_entity_error")
        self.assertIn("agent.chunk_visibility(", error)
        self.assertLess(
            error.index("chunk_visibility"), error.index("(nearest: ")
        )
        self.assertEqual(inv_lua.count("entity_inventory.no_entity_error("), 3)
        self.assertIn("entity_inventory.no_entity_error(", recipe_lua)
        self.assertNotIn('"no entity"', recipe_lua)
        mod = load_server()
        for name in ("insert", "take", "set_recipe", "get_entity_inventory"):
            tool = next(t for t in mod.TOOLS if t["name"] == name)
            self.assertIn("no entity (nearest: X)", tool["description"], name)

    def test_aim_prefers_covering_building_contract(self) -> None:
        """Static guard (#965): the scan checks whose tiles the aim is on."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        inv_lua = (mod_dir / "entity_inventory.lua").read_text(encoding="utf-8")

        def body(head: str) -> str:
            start = inv_lua.index(head)
            return inv_lua[start:inv_lua.index("\nend\n", start)]

        self.assertIn(
            "covers(ent, x, y)", body("function entity_inventory.scan_aim(")
        )
        covers = body("local function covers(")
        for needle in (
            "tile_width", "tile_height", "placeable-off-grid",
            "ghost_prototype",
        ):
            self.assertIn(needle, covers)
        mod = load_server()
        for name in (
            "get_entity", "insert", "take", "set_recipe",
            "get_entity_inventory",
        ):
            tool = next(t for t in mod.TOOLS if t["name"] == name)
            self.assertIn("A nearer vehicle", tool["description"], name)
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(
            encoding="utf-8"
        )
        row = next(
            line for line in readme.splitlines()
            if line.startswith("| `insert` |")
        )
        self.assertIn("electric inserter", row)

    def test_covering_aim_mine_rotate_trace_contract(self) -> None:
        """Static guard (#971): mine/rotate/trace reuse scan_aim / covers."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        inv_lua = (mod_dir / "entity_inventory.lua").read_text(
            encoding="utf-8"
        )
        mine_lua = (mod_dir / "mine.lua").read_text(encoding="utf-8")
        orient_lua = (mod_dir / "rotate_flip.lua").read_text(
            encoding="utf-8"
        )
        trace_lua = (mod_dir / "trace_network.lua").read_text(
            encoding="utf-8"
        )
        self.assertIn("entity_inventory.scan_aim(", orient_lua)
        self.assertIn("entity_inventory.scan_aim(", trace_lua)
        self.assertTrue(
            "entity_inventory.covers" in mine_lua
            or "entity_inventory.scan_aim(" in mine_lua
        )
        self.assertIn("covering_building", mine_lua)
        self.assertIn("blocked by entity", mine_lua)
        self.assertIn("entity_inventory.covers = covers", inv_lua)
        covers = inv_lua[
            inv_lua.index("local function covers("):
            inv_lua.index("\nend\n", inv_lua.index("local function covers("))
        ]
        for needle in (
            "tile_width", "tile_height", "placeable-off-grid",
        ):
            self.assertIn(needle, covers)
        self.assertIn("chunk_visibility", trace_lua)
        self.assertIn('util.err_result("uncharted")', trace_lua)

    def test_pickup_items_contract(self) -> None:
        """Static guard (#582): F-like character-centered pickup_items."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        pickup_lua = (mod_dir / "pickup_items.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(encoding="utf-8")
        skill_coords = (
            ROOT / "skill-library" / "coordinates-and-terrain" / "SKILL.md"
        ).read_text(encoding="utf-8")
        skill_pickup = (
            ROOT / "skill-library" / "pickup-placed-entities" / "SKILL.md"
        ).read_text(encoding="utf-8")
        import mcp_announce

        mod = load_server()
        consts = __import__("mcp_constants")

        self.assertIn('require("pickup_items")', control_lua)
        self.assertIn("pickup_items = function", control_lua)
        self.assertIn("function pickup_items.run", pickup_lua)
        self.assertIn("item_pickup_distance", pickup_lua)
        self.assertIn('type = "item-entity"', pickup_lua)
        self.assertIn("mining_state", pickup_lua)  # mentioned only as "no mining_state"
        self.assertIn("no mining_state", pickup_lua)
        self.assertNotIn("update_selected_entity", pickup_lua)
        self.assertIn("remaining", pickup_lua)
        self.assertIn("DEFAULT_RADIUS = 1.0", pickup_lua)

        self.assertIn("pickup_items", mod.ACTION_TOOLS)
        self.assertIn("pickup_items", mcp_announce.ANNOUNCE_TOOLS)
        self.assertEqual(consts.CHARACTER_ITEM_PICKUP_DISTANCE, 1.0)
        tool = next(t for t in mod.TOOLS if t["name"] == "pickup_items")
        self.assertIn("item_pickup_distance", tool["description"])
        self.assertIn("remaining", tool["description"])
        self.assertNotIn("x", tool["inputSchema"].get("properties", {}))
        self.assertIn("pickup_items", docs_api)
        self.assertIn("#582", docs_api)
        self.assertIn("remaining", docs_api)
        self.assertIn("pickup_items", readme)
        self.assertIn("pickup_items", skill_coords)
        self.assertIn("item_pickup_distance", skill_coords)
        self.assertIn("pickup_items", skill_pickup)
        self.assertIn("no separate building-deconstruct", skill_pickup.lower())
        self.assertIn('require("ground_items")', pickup_lua)
        self.assertIn("ground_items.collect_pile", pickup_lua)

    def test_place_vacuum_ground_piles_contract(self) -> None:
        """Static guard (#598): place vacuums footprint piles; preview stays dry-run."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        place_lua = (mod_dir / "place.lua").read_text(encoding="utf-8")
        preview_lua = (mod_dir / "place_preview.lua").read_text(encoding="utf-8")
        ground_lua = (mod_dir / "ground_items.lua").read_text(encoding="utf-8")
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(encoding="utf-8")
        skill_coords = (
            ROOT / "skill-library" / "coordinates-and-terrain" / "SKILL.md"
        ).read_text(encoding="utf-8")
        skill_ghost = (
            ROOT / "skill-library" / "ghost-placement" / "SKILL.md"
        ).read_text(encoding="utf-8")
        skill_drill = (
            ROOT / "skill-library" / "setup-mining-drill" / "SKILL.md"
        ).read_text(encoding="utf-8")
        mod = load_server()

        self.assertIn("function ground_items.collect_pile", ground_lua)
        self.assertIn("function ground_items.collect_in_area", ground_lua)
        self.assertIn("never free-delete", ground_lua)
        self.assertIn('type = "item-entity"', ground_lua)

        self.assertIn('require("ground_items")', place_lua)
        self.assertIn("ground_items.collect_in_area", place_lua)
        self.assertIn("entity.bounding_box", place_lua)
        self.assertIn("#598", place_lua)
        # Vacuum only after successful create_entity.
        create_idx = place_lua.find("surface.create_entity")
        collect_idx = place_lua.find("ground_items.collect_in_area")
        self.assertGreater(create_idx, 0)
        self.assertGreater(collect_idx, create_idx)

        # place_preview: placeability-only — no vacuum / ground_items.
        self.assertNotIn("ground_items", preview_lua)
        self.assertNotIn("collect_pile", preview_lua)
        self.assertNotIn("collect_in_area", preview_lua)
        self.assertNotIn("vacuum", preview_lua.lower())

        place_tool = next(t for t in mod.TOOLS if t["name"] == "place")
        preview_tool = next(t for t in mod.TOOLS if t["name"] == "place_preview")
        self.assertIn("vacuums", place_tool["description"].lower())
        self.assertIn("vacuum", preview_tool["description"].lower())
        self.assertIn("placeability", preview_tool["description"].lower())

        self.assertIn("#598", docs_api)
        self.assertIn("vacuum", docs_api.lower())
        self.assertIn("place_preview", docs_api)
        # Product name: retired can_place only as migration, not as live call site.
        self.assertNotRegex(
            docs_api,
            r"(?m)^\*\*`can_place`",
            "docs must not resurrect product tool heading can_place",
        )
        self.assertIn("retired", docs_api.lower())
        self.assertIn("#598", readme)
        self.assertIn("vacuum", readme.lower())

        self.assertIn("vacuum", skill_coords.lower())
        self.assertNotIn("does **not** vacuum", skill_coords)
        self.assertIn("vacuum", skill_ghost.lower())
        self.assertNotIn("does **not** vacuum", skill_ghost)
        self.assertIn("place_preview", skill_ghost)
        self.assertIn("footprint overlap", skill_drill.lower())
        self.assertIn("drop_tile_resource", skill_drill)
        self.assertNotIn("reject drill", skill_drill.lower())

    def test_place_cannot_place_reasons_contract(self) -> None:
        """Static guard (#506): place classifier priority + preview reason + skills."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        helper_lua = (mod_dir / "place_cannot_place.lua").read_text(encoding="utf-8")
        place_lua = (mod_dir / "place.lua").read_text(encoding="utf-8")
        preview_lua = (mod_dir / "place_preview.lua").read_text(encoding="utf-8")
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(encoding="utf-8")
        skill_coords = (
            ROOT / "skill-library" / "coordinates-and-terrain" / "SKILL.md"
        ).read_text(encoding="utf-8")
        skill_ghost = (
            ROOT / "skill-library" / "ghost-placement" / "SKILL.md"
        ).read_text(encoding="utf-8")
        mod = load_server()

        self.assertIn("function place_cannot_place.reason", helper_lua)
        self.assertIn("function place_cannot_place.place_error", helper_lua)
        self.assertIn("function place_cannot_place.predicted_area", helper_lua)
        self.assertIn("character on footprint", helper_lua)
        self.assertIn("occupied by ", helper_lua)
        self.assertIn('return "water"', helper_lua)
        self.assertIn('return "cliff"', helper_lua)
        self.assertIn('return "terrain"', helper_lua)
        self.assertIn('["item-entity"] = true', helper_lua)
        self.assertIn('["entity-ghost"] = true', helper_lua)
        self.assertIn("corpse = true", helper_lua)
        self.assertIn("resource = true", helper_lua)
        self.assertIn("ERR_MAX = 120", helper_lua)
        # Priority order inside reason(): character → occupied → water/cliff/terrain.
        reason_fn = helper_lua.find("function place_cannot_place.reason")
        self.assertGreater(reason_fn, 0)
        reason_body = helper_lua[reason_fn:]
        char_idx = reason_body.find('return "character on footprint"')
        occ_idx = reason_body.find('return "occupied by "')
        water_idx = reason_body.find('return "water"')
        cliff_idx = reason_body.find('return "cliff"')
        terrain_idx = reason_body.find('return "terrain"')
        self.assertGreater(char_idx, 0)
        self.assertGreater(occ_idx, char_idx)
        self.assertGreater(water_idx, occ_idx)
        self.assertGreater(cliff_idx, water_idx)
        self.assertGreater(terrain_idx, cliff_idx)
        self.assertIn("no resource in mining area", helper_lua)
        ore_idx = reason_body.find('return "no resource in mining area"')
        self.assertGreater(ore_idx, terrain_idx)
        nil_idx = reason_body.find("-- 5. Unclassified engine reject.")
        self.assertGreater(nil_idx, ore_idx)
        self.assertIn("require_resources_to_place", helper_lua)
        self.assertIn("get_mining_drill_radius", helper_lua)
        self.assertIn("chart_force", helper_lua)

        self.assertIn('require("place_cannot_place")', place_lua)
        self.assertIn("place_cannot_place.place_error", place_lua)
        self.assertIn("#506", place_lua)
        self.assertNotIn('util.err_result("cannot place")', place_lua)

        self.assertIn('require("place_cannot_place")', preview_lua)
        self.assertIn("place_cannot_place.reason", preview_lua)
        self.assertIn("row.reason = reason", preview_lua)
        # Scan path must not attach reasons.
        scan_idx = preview_lua.find("-- Bounded scan")
        self.assertGreater(scan_idx, 0)
        self.assertNotIn("reason", preview_lua[scan_idx:])

        place_tool = next(t for t in mod.TOOLS if t["name"] == "place")
        preview_tool = next(t for t in mod.TOOLS if t["name"] == "place_preview")
        self.assertIn("character on footprint", place_tool["description"])
        self.assertIn("occupied by", place_tool["description"])
        self.assertIn("no resource in mining area", place_tool["description"])
        self.assertIn("optional reason", preview_tool["description"].lower())

        self.assertIn("#506", docs_api)
        self.assertIn("character on footprint", docs_api)
        self.assertIn("occupied by", docs_api)
        self.assertIn("#655", docs_api)
        self.assertRegex(
            docs_api,
            r"Occupied skips[^\n]*resource",
            "docs must list resource among occupied skips",
        )
        self.assertIn("require_resources_to_place", docs_api)
        self.assertIn("no resource in mining area", docs_api)
        self.assertIn("must be placed on ore", docs_api)
        self.assertIn("#506", readme)
        self.assertIn("#655", readme)
        self.assertIn("no resource in mining area", readme)
        self.assertIn("character on footprint", skill_coords)
        self.assertIn("occupied by", skill_coords)
        self.assertIn("resource", skill_coords.lower())
        self.assertIn("no resource in mining area", skill_coords)
        self.assertIn("character on footprint", skill_ghost)
        self.assertIn("reason", skill_ghost)
        self.assertIn("resource", skill_ghost.lower())
        self.assertIn("no resource in mining area", skill_ghost)
        skill_drill = (
            ROOT / "skill-library" / "setup-mining-drill" / "SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertIn("occupied by", skill_drill)
        self.assertTrue(
            ("*-ore" in skill_drill) or ("resource" in skill_drill.lower()),
            "setup-mining-drill should note ore is not occupied",
        )
        self.assertIn("require_resources_to_place", skill_drill)
        self.assertIn("must be placed on ore", skill_drill)
        self.assertIn("no resource in mining area", skill_drill)
        skill_oil = (
            ROOT / "skill-library" / "oil-processing-basics" / "SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertIn("no resource in mining area", skill_oil)
        self.assertIn("pumpjack", skill_oil)

    def test_place_line_lua_contract(self) -> None:
        """Static guard (#910): axis-aligned line walk mirrors place invariants."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        line_lua = (mod_dir / "place_line.lua").read_text(encoding="utf-8")
        place_lua = (mod_dir / "place.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(encoding="utf-8")
        import mcp_announce

        mod = load_server()

        # Registration: control.lua + MCP constants + announce parity with place.
        self.assertIn('require("place_line")', control_lua)
        self.assertIn("place_line = function", control_lua)
        self.assertIn("pcall(place_line.run", control_lua)
        self.assertIn("place_line", mod.ACTION_TOOLS)
        self.assertIn("place_line", mod.SERVER_INSTRUCTIONS)
        self.assertIn("place_line", mcp_announce.ANNOUNCE_TOOLS)
        line_tool = next(t for t in mod.TOOLS if t["name"] == "place_line")
        self.assertFalse(
            line_tool.get("annotations", {}).get("readOnlyHint", False)
        )

        # Schema: requireds + closed properties per the plan.
        schema = line_tool["inputSchema"]
        self.assertEqual(
            schema["required"], ["name", "x1", "y1", "x2", "y2"]
        )
        self.assertFalse(schema.get("additionalProperties", True))
        self.assertEqual(
            set(schema["properties"].keys()),
            {
                "name",
                "x1",
                "y1",
                "x2",
                "y2",
                "direction",
                "step",
                "skip_existing",
                "surface",
                "force",
            },
        )

        # Static Lua contract: axis-aligned gate + hard cap.
        self.assertIn("requires an axis-aligned line", line_lua)
        self.assertIn("place_line.MAX_SITES = 50", line_lua)
        self.assertIn("line exceeds max 50 placements", line_lua)
        # Per-site walk mirrors place.lua: reach -> inventory -> engine ->
        # spend -> create -> vacuum; never update_connections (#732).
        self.assertIn("build_distance", line_lua)
        self.assertIn("util.dist2(character.position, pos)", line_lua)
        self.assertIn("inv.remove", line_lua)
        self.assertIn("can_place_entity", line_lua)
        self.assertIn("defines.build_check_type.manual", line_lua)
        self.assertIn("ground_items.collect_in_area", line_lua)
        self.assertIn("place_cannot_place.place_error", line_lua)
        # No update_connections (#732): strip -- comments first (the module
        # documents the corruption guard in prose, like place.lua).
        line_code = "\n".join(
            line.split("--", 1)[0] for line in line_lua.splitlines()
        )
        self.assertNotIn("update_connections", line_code)
        self.assertIn('require("place")', line_lua)
        self.assertIn("place.place_item_for_entity", line_lua)
        self.assertIn(
            "place.place_item_for_entity = place_item_for_entity", place_lua
        )
        # Direction inference: belt travel + straight-rail orientation.
        self.assertIn('"transport-belt"', line_lua)
        self.assertIn('"straight-rail"', line_lua)
        self.assertIn('return "east"', line_lua)
        self.assertIn('return "north"', line_lua)
        # skip_existing counts same-name place_force entities at the site.
        self.assertIn("count_entities_filtered", line_lua)
        self.assertIn("skipped_count", line_lua)
        # Fail-closed parity: nothing placed + nothing skipped + stop reason.
        self.assertIn("util.err_result(stopped_at.reason)", line_lua)
        # stopped_at carries the blocking site coordinate (review nit).
        self.assertIn(
            "stopped_at = { reason = reason, x = pos.x, y = pos.y }", line_lua
        )

        # Decoder: empty Lua placed {} normalizes to [] (#910).
        raw = json.dumps({"ok": True, "placed": {}})
        result = mod._decode_action_result(raw)
        self.assertFalse(result.get("isError", False))
        parsed = json.loads(result["content"][0]["text"])
        self.assertEqual(parsed["placed"], [])

        # Docs synced in-PR.
        self.assertIn("place_line", docs_api)
        self.assertIn("place_line", readme)

    def test_place_tiles_lua_contract(self) -> None:
        """Static guard (#914): tile rectangle walk + legality gate."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        tiles_lua = (mod_dir / "place_tiles.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(encoding="utf-8")
        import mcp_announce
        import re

        mod = load_server()

        # Registration: control.lua + MCP constants + announce parity.
        self.assertIn('require("place_tiles")', control_lua)
        self.assertIn("place_tiles = function", control_lua)
        self.assertIn("pcall(place_tiles.run", control_lua)
        self.assertIn("place_tiles", mod.ACTION_TOOLS)
        self.assertIn("place_tiles", mod.SERVER_INSTRUCTIONS)
        self.assertIn("place_tiles", mcp_announce.ANNOUNCE_TOOLS)
        tiles_tool = next(t for t in mod.TOOLS if t["name"] == "place_tiles")
        self.assertFalse(
            tiles_tool.get("annotations", {}).get("readOnlyHint", False)
        )

        # Schema: requireds + closed properties per the plan.
        schema = tiles_tool["inputSchema"]
        self.assertEqual(
            schema["required"], ["name", "x1", "y1", "x2", "y2"]
        )
        self.assertFalse(schema.get("additionalProperties", True))
        self.assertEqual(
            set(schema["properties"].keys()),
            {"name", "x1", "y1", "x2", "y2", "surface", "force"},
        )

        # Static Lua contract: item lookup + hard cap + honest mechanics.
        self.assertIn("place_as_tile_result", tiles_lua)
        self.assertIn("place_tiles.MAX_TILES = 100", tiles_lua)
        self.assertIn("rectangle exceeds max 100 tiles", tiles_lua)
        self.assertIn("unknown item", tiles_lua)
        self.assertIn("item cannot be placed as tile", tiles_lua)
        self.assertIn("build_distance", tiles_lua)
        self.assertIn("util.dist2(character.position, center)", tiles_lua)
        self.assertIn("inv.remove", tiles_lua)
        self.assertIn("surface.set_tiles(to_place, true)", tiles_lua)
        self.assertIn("mineable_properties", tiles_lua)
        # Runtime-stage API pins (review #921 findings 1-4/#6): the
        # control-stage `prototypes.*` global returns RUNTIME prototypes
        # (runtime-api.json 2.1.25 + live 2.1.28 runtime pages):
        # LuaItemPrototype.place_as_tile_result -> PlaceAsTileResult
        # {result :: LuaTilePrototype, condition :: CollisionMask,
        # tile_condition :: array[LuaTilePrototype] — 2.1 changelog:
        # "arrays of LuaPrototypes instead of arrays of strings"},
        # LuaTilePrototype.mineable_properties {minable :: boolean,
        # products :: array[Product]}, LuaTile.collides_with(layer).
        # The DATA stage uses different names (ItemPrototype.place_as_tile
        # with TileID strings; TilePrototype.minable :: MinableProperties
        # result/results/count) — reading those here would nil every
        # access. Shipped runtime precedents: move_speed_modifiers.lua
        # (iproto.place_as_tile_result), prototype_stats.lua / mine.lua
        # (mineable_properties.minable/.products).
        self.assertIn('"minable"', tiles_lua)
        self.assertIn('"products"', tiles_lua)
        _code_only = re.sub(r"--[^\n]*", "", tiles_lua)
        # Ban the data-stage accessor in code (comments may document it).
        self.assertNotRegex(_code_only, r"place_as_tile(?!_result)")
        self.assertIn("skipped_count", tiles_lua)
        self.assertIn("blocked_count", tiles_lua)
        self.assertIn("remaining_count", tiles_lua)
        self.assertIn("stopped_reason", tiles_lua)

        # Legality is enforced here — set_tiles is a raw setter:
        # forbidden mask (collides_with) + allowed-source (tile_condition)
        # + invert reject, in that order.
        self.assertIn("collides_with", tiles_lua)
        self.assertIn("tile_condition", tiles_lua)
        self.assertIn("unsupported tile condition", tiles_lua)
        # No ghost-based tile validation path (#806 invented-field trap
        # class): the module must not reference either token, even in
        # comments (whole-file assert — no comment stripping).
        self.assertNotIn("tile-ghost", tiles_lua)
        self.assertNotIn("inner_name", tiles_lua)

        # Docs synced in-PR.
        self.assertIn("place_tiles", docs_api)
        self.assertIn("place_tiles", readme)

    def test_mine_cover_reject_and_observe_stack_contract(self) -> None:
        """Static guard (#575): cover-reject + observe pile stack + skills."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        mine_lua = (mod_dir / "mine.lua").read_text(encoding="utf-8")
        detail_lua = (mod_dir / "observe_entity_detail.lua").read_text(encoding="utf-8")
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(encoding="utf-8")
        skill_coords = (
            ROOT / "skill-library" / "coordinates-and-terrain" / "SKILL.md"
        ).read_text(encoding="utf-8")
        skill_pickup = (
            ROOT / "skill-library" / "pickup-placed-entities" / "SKILL.md"
        ).read_text(encoding="utf-8")
        skill_drill = (
            ROOT / "skill-library" / "setup-mining-drill" / "SKILL.md"
        ).read_text(encoding="utf-8")
        mod = load_server()

        self.assertIn("function mine.covering_building", mine_lua)
        self.assertIn("function mine.cover_reject_error", mine_lua)
        self.assertIn('ttype ~= "item-entity" and ttype ~= "resource"', mine_lua)
        self.assertIn("blocked by entity", mine_lua)
        # Sync + pending-mine both guard.
        self.assertIn("mine.covering_building(surface, force, target)", mine_lua)
        self.assertIn(
            "mine.covering_building(surface, character.force, target)", mine_lua
        )
        self.assertIn("mine.cover_reject_error(cover)", mine_lua)

        self.assertIn('etype == "item-entity"', detail_lua)
        self.assertIn("row.stack", detail_lua)
        self.assertIn("valid_for_read", detail_lua)

        self.assertIn("blocked by entity", docs_api)
        self.assertIn("stack:", docs_api)
        self.assertIn("#575", docs_api)
        self.assertIn("blocked by entity", readme)
        self.assertIn("stack", readme)

        mine_tool = next(t for t in mod.TOOLS if t["name"] == "mine")
        observe_tool = next(t for t in mod.TOOLS if t["name"] == "observe")
        self.assertIn("blocked by entity", mine_tool["description"])
        self.assertIn("stack", observe_tool["description"])

        self.assertIn("blocked by entity", skill_coords)
        self.assertIn("stack", skill_coords)
        self.assertIn("blocked by entity", skill_pickup)
        self.assertIn("assembler", skill_pickup.lower())
        self.assertIn("blocked by entity", skill_drill)

    def test_observe_belt_contents_contract(self) -> None:
        """Static guard (#583): belt_contents enrichment + skill honesty."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        detail_lua = (mod_dir / "observe_entity_detail.lua").read_text(encoding="utf-8")
        counts_lua = (mod_dir / "observe_counts.lua").read_text(encoding="utf-8")
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(encoding="utf-8")
        skill_belts = (
            ROOT / "skill-library" / "belt-lanes-and-splitters" / "SKILL.md"
        ).read_text(encoding="utf-8")
        skill_feed = (
            ROOT / "skill-library" / "machine-to-machine-feed" / "SKILL.md"
        ).read_text(encoding="utf-8")
        skill_inserter = (
            ROOT / "skill-library" / "inserter-mechanics" / "SKILL.md"
        ).read_text(encoding="utf-8")
        mod = load_server()

        self.assertIn("get_max_transport_line_index", detail_lua)
        self.assertIn("get_transport_line", detail_lua)
        self.assertIn("get_contents", detail_lua)
        self.assertIn("belt_contents", detail_lua)
        self.assertIn("defines.transport_line", detail_lua)
        self.assertIn("left_underground", detail_lua)
        self.assertIn("secondary_left", detail_lua)
        # observe_counts must stay free of belt item tallies (Option E OOS).
        self.assertNotIn("belt_contents", counts_lua)
        self.assertNotIn("get_transport_line", counts_lua)

        self.assertIn("belt_contents", docs_api)
        self.assertIn("#583", docs_api)
        self.assertIn("belt_contents", readme)

        observe_tool = next(t for t in mod.TOOLS if t["name"] == "observe")
        self.assertIn("belt_contents", observe_tool["description"])
        self.assertIn("get_transport_line", observe_tool["description"])

        self.assertIn("belt_contents", skill_belts)
        self.assertNotIn("verify with **`observe`** (items on the belt)", skill_belts)
        self.assertNotIn("use observe for items-on-belt", skill_belts)
        self.assertIn("belt_contents", skill_feed)
        self.assertNotIn("observe-only belt flow", skill_feed)
        self.assertNotIn("plus **`observe`** items on belts", skill_feed)
        self.assertIn("belt_contents", skill_inserter)

    def test_move_destination_validation_contract(self) -> None:
        """Static guard (#321/#387/#389/#508/#633): tight sync accept + 1-tile floor."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        move_lua = (mod_dir / "move.lua").read_text(encoding="utf-8")
        mine_lua = (mod_dir / "mine.lua").read_text(encoding="utf-8")
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(encoding="utf-8")
        memory = (ROOT / "docs" / "memory.md").read_text(encoding="utf-8")
        player = (ROOT / "player" / "instructions.md").read_text(encoding="utf-8")
        qa = (ROOT / "qa" / "instructions.md").read_text(encoding="utf-8")
        skill = (
            ROOT / "skill-library" / "coordinates-and-terrain" / "SKILL.md"
        ).read_text(encoding="utf-8")
        mod = load_server()

        # Mod/MCP version equality lives in test_offline_version_pins (#240).
        self.assertIn("function move.validate_goal", move_lua)
        self.assertIn("move.PATH_GOAL_RADIUS = 0.5", move_lua)
        self.assertNotIn("move.PATH_GOAL_RADIUS = 1.5", move_lua)
        self.assertIn("move.VALIDATE_STAND_RADIUS = 0.5", move_lua)
        self.assertIn("move.ALREADY_THERE_RADIUS = 1.0", move_lua)
        self.assertIn("function move.is_already_there", move_lua)
        self.assertIn("function move.finish_arrived", move_lua)
        self.assertIn('status = "arrived"', move_lua)
        self.assertIn('reason = "already_there"', move_lua)
        # Strict < already-there (exactly 1.0 must path) — not ≤.
        already_fn = move_lua.find("function move.is_already_there")
        already_end = move_lua.find("function move.finish_arrived", already_fn)
        already_body = move_lua[already_fn:already_end]
        self.assertIn(
            ") < (move.ALREADY_THERE_RADIUS * move.ALREADY_THERE_RADIUS)",
            already_body,
        )
        self.assertNotIn(
            ") <= (move.ALREADY_THERE_RADIUS * move.ALREADY_THERE_RADIUS)",
            already_body,
        )
        self.assertIn("find_non_colliding_position", move_lua)
        self.assertIn("move.VALIDATE_STAND_RADIUS,", move_lua)
        self.assertIn("is_chunk_generated", move_lua)
        self.assertIn("move.VALIDATE_GENERATE_CHUNK_RADIUS = 0", move_lua)
        self.assertIn("agent.ensure_chunks_generated", move_lua)
        self.assertIn("tile_blocks_player", move_lua)
        self.assertIn("surface.get_tile(goal.x, goal.y)", move_lua)
        self.assertIn('util.err_result("invalid destination")', move_lua)
        self.assertIn("move.validate_goal(surface, goal, character)", move_lua)
        # Ensure before hard reject on ungenerated (#604) — no prison-only gate.
        validate_fn = move_lua.find("function move.validate_goal")
        validate_end = move_lua.find("function move.request_walk", validate_fn)
        validate_body = move_lua[validate_fn:validate_end]
        ensure_call = validate_body.find("agent.ensure_chunks_generated")
        first_is_gen = validate_body.find("is_chunk_generated")
        self.assertGreater(first_is_gen, 0)
        self.assertGreater(ensure_call, first_is_gen)
        # Must not return false solely on the first is_chunk_generated check.
        early_reject = validate_body[
            first_is_gen : ensure_call
        ]
        self.assertNotIn("return false", early_reject)
        # Validate before cancel; already-there before begin_walk in move.run.
        validate_idx = move_lua.find('util.err_result("invalid destination")')
        cancel_idx = move_lua.find("move.cancel_jobs(character)", validate_idx)
        arrived_idx = move_lua.find("move.is_already_there(character, goal)", cancel_idx)
        begin_idx = move_lua.find("move.begin_walk", arrived_idx)
        self.assertGreater(validate_idx, 0)
        self.assertGreater(cancel_idx, validate_idx)
        self.assertGreater(arrived_idx, cancel_idx)
        self.assertGreater(begin_idx, arrived_idx)
        # Nested mine.move shares validate + already-there skip.
        self.assertIn("move.validate_goal(surface, walk_goal, character)", mine_lua)
        self.assertIn('util.err_result("invalid destination")', mine_lua)
        self.assertIn("move.is_already_there(character, walk_goal)", mine_lua)
        mine_validate_idx = mine_lua.find('util.err_result("invalid destination")')
        mine_cancel_idx = mine_lua.find("move.cancel_jobs(character)", mine_validate_idx)
        self.assertGreater(mine_validate_idx, 0)
        self.assertGreater(mine_cancel_idx, mine_validate_idx)
        # Docs + MCP tool prose list sync arrived + invalid destination vs async.
        self.assertIn("invalid destination", docs_api)
        self.assertIn("arrived", docs_api)
        self.assertIn("already_there", docs_api)
        self.assertIn("VALIDATE_STAND_RADIUS", docs_api)
        self.assertIn("ALREADY_THERE_RADIUS", docs_api)
        self.assertIn("PATH_GOAL_RADIUS` = 0.5", docs_api)
        self.assertIn("ensure_chunks_generated", docs_api)
        self.assertIn("generate-with-FoW", docs_api)
        self.assertIn("unreachable", docs_api)
        self.assertIn("stuck", docs_api)
        self.assertIn("invalid destination", readme)
        self.assertIn("arrived", readme)
        self.assertIn("already_there", readme)
        self.assertIn("PATH_GOAL_RADIUS=0.5", readme)
        self.assertIn("generate-with-FoW", readme)
        self.assertIn("staging-move-goal-validation-polish.md", memory)
        self.assertIn("decisions/move-goal-validation-polish.md", memory)
        self.assertIn("staging-move-chunk-frontier-fow.md", memory)
        self.assertIn("decisions/move-chunk-frontier-fow.md", memory)
        self.assertIn("staging-move-short-floor.md", memory)
        self.assertIn("decisions/move-short-floor.md", memory)
        self.assertIn("1-tile floor", player)
        self.assertIn("already_there", player)
        self.assertIn("PATH_GOAL_RADIUS=0.5", player)
        self.assertIn("already_there", qa)
        self.assertIn("PATH_GOAL_RADIUS=0.5", qa)
        self.assertIn("1-tile floor", skill)
        self.assertIn("already_there", skill)
        self.assertIn("PATH_GOAL_RADIUS=0.5", skill)
        move_tool = next(t for t in mod.TOOLS if t["name"] == "move")
        self.assertIn("invalid destination", move_tool["description"])
        self.assertIn("arrived", move_tool["description"])
        self.assertIn("already_there", move_tool["description"])
        self.assertIn("PATH_GOAL_RADIUS=0.5", move_tool["description"])
        self.assertIn("unreachable", move_tool["description"])
        self.assertIn("FoW", move_tool["description"])
        self.assertNotIn("ungenerated/occupied", move_tool["description"])

    def test_move_mid_walk_retarget_unstick_contract(self) -> None:
        """Static guard (#626): path-start ensure before request_path; ≤2-tile only."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        move_lua = (mod_dir / "move.lua").read_text(encoding="utf-8")
        mine_lua = (mod_dir / "mine.lua").read_text(encoding="utf-8")
        tick_lua = (mod_dir / "tick.lua").read_text(encoding="utf-8")
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        memory = (ROOT / "docs" / "memory.md").read_text(encoding="utf-8")
        skill = (
            ROOT / "skill-library" / "coordinates-and-terrain" / "SKILL.md"
        ).read_text(encoding="utf-8")
        mod = load_server()

        self.assertIn("function move.ensure_pathable_start", move_lua)
        self.assertIn("function move.path_start_is_clear", move_lua)
        self.assertIn("move.PATH_START_UNSTICK_RADIUS = 2.0", move_lua)
        self.assertIn("move.PATH_START_UNSTICK_PRECISION = 0.25", move_lua)
        # Ensure runs inside request_walk before surface.request_path.
        req_fn = move_lua.find("function move.request_walk")
        req_end = move_lua.find("function move.begin_walk", req_fn)
        req_body = move_lua[req_fn:req_end]
        ensure_idx = req_body.find("move.ensure_pathable_start")
        path_idx = req_body.find("surface.request_path")
        self.assertGreater(ensure_idx, 0)
        self.assertGreater(path_idx, ensure_idx)
        # Micro teleport only inside ensure_pathable_start (not travel/goal warp).
        ensure_fn = move_lua.find("function move.ensure_pathable_start")
        ensure_end = move_lua.find("function move.request_walk", ensure_fn)
        ensure_body = move_lua[ensure_fn:ensure_end]
        self.assertIn("character.teleport(stand)", ensure_body)
        self.assertEqual(move_lua.count("character.teleport("), 1)
        self.assertNotIn("character.teleport(goal)", move_lua)
        # begin_walk → request_walk; PATH_TRY_AGAIN + mine.move share request_walk.
        self.assertIn("move.request_walk(character, surface, force, goal)", move_lua)
        self.assertIn("move.request_walk(", tick_lua)
        self.assertIn("storage.agent_pending_move", tick_lua)
        self.assertIn("move.begin_walk(character, surface, force, walk_goal)", mine_lua)
        # Docs / skill / MCP / staging for PM backport.
        self.assertIn("ensure_pathable_start", docs_api)
        self.assertIn("PATH_START_UNSTICK_RADIUS", docs_api)
        self.assertIn("micro-unstick", docs_api)
        self.assertIn("staging-move-mid-walk-retarget.md", memory)
        self.assertIn("decisions/move-mid-walk-retarget.md", memory)
        self.assertIn("micro-unstick", skill)
        self.assertIn("mid-walk", skill)
        move_tool = next(t for t in mod.TOOLS if t["name"] == "move")
        self.assertIn("micro-unstick", move_tool["description"])
        self.assertIn("pathable start", move_tool["description"])

    def test_move_long_fog_corridor_contract(self) -> None:
        """Static guard (#627): corridor generate before request_path; no chart."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        agent_lua = (mod_dir / "agent.lua").read_text(encoding="utf-8")
        move_lua = (mod_dir / "move.lua").read_text(encoding="utf-8")
        tick_lua = (mod_dir / "tick.lua").read_text(encoding="utf-8")
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        memory = (ROOT / "docs" / "memory.md").read_text(encoding="utf-8")
        skill = (
            ROOT / "skill-library" / "coordinates-and-terrain" / "SKILL.md"
        ).read_text(encoding="utf-8")
        staging = (
            ROOT / "docs" / "staging-move-long-fog-corridor.md"
        ).read_text(encoding="utf-8")
        mod = load_server()

        self.assertIn("function agent.ensure_corridor_generated", agent_lua)
        self.assertIn("move.CORRIDOR_LATERAL_CHUNK_RADIUS = 1", move_lua)
        # Lateral binding 0–1 (clamp rejects fat corridors).
        corr_fn = agent_lua.find("function agent.ensure_corridor_generated")
        corr_end = agent_lua.find("\nend\n", corr_fn)
        self.assertGreater(corr_end, corr_fn)
        corr_body = agent_lua[corr_fn : corr_end + len("\nend\n")]
        self.assertIn("lat > 1", corr_body)
        self.assertIn("lat = 1", corr_body)
        self.assertIn("request_to_generate_chunks", corr_body)
        self.assertIn("force_generate_chunk_requests", corr_body)
        # No corridor chart / explore mark inside the helper (calls, not comments).
        self.assertNotIn("force.chart(", corr_body)
        self.assertNotIn("mark_vision_chunks_explored", corr_body)
        self.assertNotIn("mark_chunk_explored", corr_body)
        # Bresenham-style chunk line (not a full AABB dump).
        self.assertIn("err * 2", corr_body)
        self.assertNotIn("bounding box", corr_body.lower())

        # Wired in request_walk before surface.request_path (shared callers).
        req_fn = move_lua.find("function move.request_walk")
        req_end = move_lua.find("function move.begin_walk", req_fn)
        req_body = move_lua[req_fn:req_end]
        corridor_idx = req_body.find("agent.ensure_corridor_generated")
        path_idx = req_body.find("surface.request_path")
        self.assertGreater(corridor_idx, 0)
        self.assertGreater(path_idx, corridor_idx)
        # Soft-fail: still attempt request_path even if ensure returns false.
        self.assertNotIn("if not agent.ensure_corridor_generated", req_body)
        self.assertIn("move.request_walk(", tick_lua)
        self.assertIn(
            "move.CORRIDOR_LATERAL_CHUNK_RADIUS",
            req_body,
        )
        # No travel teleport added by this slice (only #626 unstick remains).
        self.assertEqual(move_lua.count("character.teleport("), 1)
        self.assertNotIn("character.teleport(goal)", move_lua)

        # Docs / skill / MCP / staging for PM backport.
        self.assertIn("ensure_corridor_generated", docs_api)
        self.assertIn("CORRIDOR_LATERAL_CHUNK_RADIUS", docs_api)
        self.assertIn("#627", docs_api)
        self.assertIn("staging-move-long-fog-corridor.md", memory)
        self.assertIn("decisions/move-long-fog-corridor.md", memory)
        self.assertIn("chunk corridor", skill)
        self.assertIn("generate", skill.lower())
        self.assertIn("Bresenham", staging)
        self.assertIn("#627", staging)
        move_tool = next(t for t in mod.TOOLS if t["name"] == "move")
        self.assertIn("corridor", move_tool["description"])
        self.assertIn("no corridor chart", move_tool["description"])

    def test_cliff_pocket_escape_contract(self) -> None:
        """Static guard (#630 escape): unreachable (cliffs) + one walk escape; no teleport."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        move_lua = (mod_dir / "move.lua").read_text(encoding="utf-8")
        tick_lua = (mod_dir / "tick.lua").read_text(encoding="utf-8")
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(encoding="utf-8")
        memory = (ROOT / "docs" / "memory.md").read_text(encoding="utf-8")
        skill = (
            ROOT / "skill-library" / "coordinates-and-terrain" / "SKILL.md"
        ).read_text(encoding="utf-8")
        nauvis = (
            ROOT / "skill-library" / "nauvis-unique-properties" / "SKILL.md"
        ).read_text(encoding="utf-8")
        staging = (
            ROOT / "docs" / "staging-cliff-pocket-escape.md"
        ).read_text(encoding="utf-8")
        mod = load_server()

        self.assertIn('move.UNREACHABLE_CLIFFS = "unreachable (cliffs)"', move_lua)
        self.assertIn("move.CLIFF_NEAR_RADIUS = 16", move_lua)
        self.assertIn("move.CLIFF_ESCAPE_RADIUS = 24", move_lua)
        self.assertIn("move.CLIFF_ESCAPE_CANDIDATE_CAP = 16", move_lua)
        self.assertIn("function move.find_cliffs_near", move_lua)
        self.assertIn("function move.has_nearby_cliffs", move_lua)
        self.assertIn("function move.find_cliff_escape_stand", move_lua)
        self.assertIn('type = "cliff"', move_lua)
        # Escape helper: bounded samples; soft ensure; validate_goal; no teleport.
        esc_fn = move_lua.find("function move.find_cliff_escape_stand")
        esc_end = move_lua.find("function move.ensure_pathable_start", esc_fn)
        self.assertGreater(esc_end, esc_fn)
        esc_body = move_lua[esc_fn:esc_end]
        self.assertIn("CLIFF_ESCAPE_CANDIDATE_CAP", esc_body)
        self.assertIn("CLIFF_ESCAPE_RADIUS", esc_body)
        self.assertIn("move.validate_goal", esc_body)
        self.assertIn("ensure_chunks_generated", esc_body)
        self.assertNotIn("character.teleport", esc_body)
        # #626 unstick radius unchanged; still sole travel-forbidden teleport.
        self.assertIn("move.PATH_START_UNSTICK_RADIUS = 2.0", move_lua)
        self.assertEqual(move_lua.count("character.teleport("), 1)
        self.assertNotIn("character.teleport(goal)", move_lua)
        # cancel_jobs clears escape flag.
        self.assertIn("storage.agent_cliff_escape_attempted = nil", move_lua)
        # tick: one escape repath then named/bare unreachable.
        self.assertIn("move.find_cliff_escape_stand", tick_lua)
        self.assertIn("move.UNREACHABLE_CLIFFS", tick_lua)
        self.assertIn("agent_cliff_escape_attempted", tick_lua)
        self.assertIn('storage.agent_last_error = "unreachable"', tick_lua)
        # Docs / skills / MCP / memory index (#680).
        self.assertIn("unreachable (cliffs)", docs_api)
        self.assertIn("CLIFF_ESCAPE_RADIUS", docs_api)
        self.assertIn("unreachable (cliffs)", readme)
        self.assertIn("staging-cliff-pocket-escape.md", memory)
        self.assertIn("decisions/cliff-pocket-escape.md", memory)
        self.assertIn("staging-cliff-visibility.md", memory)
        self.assertIn("decisions/cliff-visibility.md", memory)
        self.assertIn("unreachable (cliffs)", skill)
        self.assertIn("walk escape", skill.lower())
        self.assertIn("unreachable (cliffs)", nauvis)
        self.assertIn("unreachable (cliffs)", staging)
        self.assertIn("bounded walk escape", staging)
        move_tool = next(t for t in mod.TOOLS if t["name"] == "move")
        self.assertIn("unreachable (cliffs)", move_tool["description"])
        self.assertIn("walk escape", move_tool["description"])

    def test_move_wedged_unreachable_unstick_contract(self) -> None:
        """Static guard (#949): wedged unreachable unstick uses single ≤2-tile gate + one repath."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        move_lua = (mod_dir / "move.lua").read_text(encoding="utf-8")
        tick_lua = (mod_dir / "tick.lua").read_text(encoding="utf-8")

        self.assertIn("function move.find_nearby_blocker", move_lua)
        self.assertIn("function move.wedged_unreachable_error", move_lua)
        self.assertIn("function move.find_wedged_unstick_stand", move_lua)
        self.assertIn("function move.ensure_pathable_start(character, surface, force_unstick)", move_lua)
        self.assertIn("storage.agent_wedged_unstick_attempted = nil", move_lua)
        # Still a single bounded character.teleport(stand) inside ensure_pathable_start.
        self.assertEqual(move_lua.count("character.teleport("), 1)
        # tick: one bounded wedged unstick + repath, then named wedged or bare unreachable.
        self.assertIn("move.ensure_pathable_start(character, surface, true)", tick_lua)
        self.assertIn("storage.agent_wedged_unstick_attempted = true", tick_lua)
        self.assertIn("move.wedged_unreachable_error(character, surface)", tick_lua)
        self.assertIn('storage.agent_last_error = "unreachable"', tick_lua)

    def test_move_stuck_stop_reasons_contract(self) -> None:
        """Static guard (#642): named stuck last_error; type priority; escape distinct."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        move_lua = (mod_dir / "move.lua").read_text(encoding="utf-8")
        tick_lua = (mod_dir / "tick.lua").read_text(encoding="utf-8")
        util_lua = (mod_dir / "util.lua").read_text(encoding="utf-8")
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(encoding="utf-8")
        memory = (ROOT / "docs" / "memory.md").read_text(encoding="utf-8")
        skill = (
            ROOT / "skill-library" / "coordinates-and-terrain" / "SKILL.md"
        ).read_text(encoding="utf-8")
        chop = (ROOT / "skill-library" / "chop-tree" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        staging = (
            ROOT / "docs" / "staging-move-stop-reasons.md"
        ).read_text(encoding="utf-8")
        mod = load_server()

        self.assertIn("move.STUCK_NEAR_RADIUS = 2", move_lua)
        self.assertIn("move.STUCK_NEAR_ENTITY_CAP = 16", move_lua)
        self.assertIn("move.STUCK_ERROR_MAX = 120", move_lua)
        self.assertIn("function move.stuck_last_error", move_lua)
        self.assertIn("function move.format_stuck_error", move_lua)
        self.assertIn("function move.stuck_entity_class", move_lua)
        self.assertIn("function move.is_rock_like_name", move_lua)
        self.assertIn('return "stuck (cliffs)"', move_lua)
        self.assertIn('"stuck ("', move_lua)
        self.assertIn('return "stuck"', move_lua)
        # Class tokens used when formatting tree/rock / bare fallback.
        self.assertIn('class_key == "tree"', move_lua)
        self.assertIn('class_key == "rock"', move_lua)
        self.assertIn('class_key == "cliff"', move_lua)
        # Rock matcher: hyphen-bounded only — not bare "rock" substring (rocket-*).
        rock_fn = move_lua.find("function move.is_rock_like_name")
        rock_end = move_lua.find("function move.stuck_skip_entity", rock_fn)
        self.assertGreater(rock_end, rock_fn)
        rock_body = move_lua[rock_fn:rock_end]
        self.assertNotIn('string.find(name, "rock", 1, true)', rock_body)
        self.assertIn('string.sub(name, 1, 5) == "rock-"', rock_body)
        self.assertIn('string.sub(name, -5) == "-rock"', rock_body)
        self.assertIn('%-rock%-', rock_body)
        self.assertIn("rocket", rock_body.lower())

        def _is_rock_like_name(name: str) -> bool:
            """Mirror move.is_rock_like_name (hyphen-bounded; rejects rocket-*)."""
            if name in ("huge-rock", "big-rock", "rock"):
                return True
            if name.startswith("rock-") or name.endswith("-rock"):
                return True
            return "-rock-" in name

        self.assertTrue(_is_rock_like_name("huge-rock"))
        self.assertTrue(_is_rock_like_name("big-rock"))
        self.assertTrue(_is_rock_like_name("rock-huge"))
        self.assertTrue(_is_rock_like_name("sand-rock-big"))
        self.assertFalse(_is_rock_like_name("rocket-silo"))
        self.assertFalse(_is_rock_like_name("rocket-turret"))
        self.assertFalse(_is_rock_like_name("iron-chest"))
        # Rock class only via simple-entity(+owner/force); no unrestricted name branch.
        class_fn = move_lua.find("function move.stuck_entity_class")
        class_end = move_lua.find("local STUCK_CLASS_PRIORITY", class_fn)
        self.assertGreater(class_end, class_fn)
        class_body = move_lua[class_fn:class_end]
        self.assertEqual(class_body.count("move.is_rock_like_name"), 1)
        self.assertIn('t == "simple-entity"', class_body)
        self.assertIn("simple-entity-with-owner", class_body)
        self.assertIn("simple-entity-with-force", class_body)
        # Type priority tree > rock > cliff > other (not nearest-wins alone).
        self.assertIn("STUCK_CLASS_PRIORITY", move_lua)
        self.assertIn("tree = 1", move_lua)
        self.assertIn("rock = 2", move_lua)
        self.assertIn("cliff = 3", move_lua)
        self.assertIn("other = 4", move_lua)
        # Stuck cliff detection may reuse find_cliffs_near at stuck radius only.
        stuck_fn = move_lua.find("function move.stuck_last_error")
        stuck_end = move_lua.find(
            "function move.find_cliff_escape_stand", stuck_fn
        )
        self.assertGreater(stuck_end, stuck_fn)
        stuck_body = move_lua[stuck_fn:stuck_end]
        self.assertIn("STUCK_NEAR_RADIUS", stuck_body)
        self.assertIn("STUCK_NEAR_ENTITY_CAP", stuck_body)
        self.assertIn("move.find_cliffs_near", stuck_body)
        self.assertNotIn("find_cliff_escape_stand", stuck_body)
        self.assertNotIn("CLIFF_NEAR_RADIUS", stuck_body)
        # #626 unstick + #682 escape / unreachable (cliffs) unchanged.
        self.assertIn("move.PATH_START_UNSTICK_RADIUS = 2.0", move_lua)
        self.assertEqual(move_lua.count("character.teleport("), 1)
        self.assertIn('move.UNREACHABLE_CLIFFS = "unreachable (cliffs)"', move_lua)
        self.assertIn("function move.find_cliff_escape_stand", move_lua)
        self.assertIn("util.WALK_STUCK_TICKS = 300", util_lua)
        # tick wires named helper; no bare literal assignment.
        self.assertIn("move.stuck_last_error(character, surface)", tick_lua)
        self.assertNotIn('storage.agent_last_error = "stuck"', tick_lua)
        # Docs / skills / MCP / memory index (#684).
        self.assertIn("stuck (tree)", docs_api)
        self.assertIn("stuck (rock)", docs_api)
        self.assertIn("stuck (cliffs)", docs_api)
        self.assertIn("STUCK_NEAR_RADIUS", docs_api)
        self.assertIn("unreachable (cliffs)", docs_api)
        self.assertIn("stuck (tree", readme)
        self.assertIn("staging-move-stop-reasons.md", memory)
        self.assertIn("decisions/move-stop-reasons.md", memory)
        self.assertIn("stuck (tree)", skill)
        self.assertIn("stuck (rock)", skill)
        self.assertIn("stuck (cliffs)", skill)
        self.assertIn("≈9 tiles/s", skill)
        # Honesty: do not teach 15–30× slow as normal walk rate.
        self.assertIn("Do **not** treat fog crawl as a 15–30×", skill)
        self.assertIn("stuck (tree)", chop)
        self.assertIn("stuck (tree)", staging)
        self.assertIn("#642", staging)
        move_tool = next(t for t in mod.TOOLS if t["name"] == "move")
        self.assertIn("stuck (tree", move_tool["description"])
        self.assertIn("unreachable (cliffs)", move_tool["description"])
        self.assertIn("running_speed", move_tool["description"])

    def test_tree_mine_duration_contract(self) -> None:
        """Static guard (#390 / #474): default 10s, tree floor, quiet deplete, name error."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        util_lua = (mod_dir / "util.lua").read_text(encoding="utf-8")
        mine_lua = (mod_dir / "mine.lua").read_text(encoding="utf-8")
        tick_lua = (mod_dir / "tick.lua").read_text(encoding="utf-8")
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(encoding="utf-8")
        memory = (ROOT / "docs" / "memory.md").read_text(encoding="utf-8")
        mod = load_server()

        self.assertIn("util.MINE_DURATION_DEFAULT = 10", util_lua)
        self.assertNotRegex(util_lua, r"util\.MINE_DURATION_DEFAULT\s*=\s*1\s*\n")
        self.assertIn("prototypes.entity[name_filter]", mine_lua)
        self.assertIn('target.type == "tree"', mine_lua)
        self.assertIn("duration < util.MINE_DURATION_DEFAULT", mine_lua)
        self.assertIn("mine target depleted", tick_lua)
        self.assertNotIn('storage.agent_last_error = "no resource"', tick_lua)
        err = "unknown entity (use prototype e.g. tree-07; see observe)"
        self.assertIn(f'util.err_result("{err}")', mine_lua)
        self.assertLessEqual(len(err), 120)

        mine_tool = next(t for t in mod.TOOLS if t["name"] == "mine")
        self.assertIn("default 10", mine_tool["description"])
        self.assertIn("floor", mine_tool["description"].lower())
        self.assertIn("stump", mine_tool["description"].lower())
        dur_prop = mine_tool["inputSchema"]["properties"]["duration"]
        self.assertEqual(dur_prop.get("default"), 10)
        self.assertIn(
            "default 10",
            dur_prop["description"],
        )
        self.assertIn("prototype", mine_tool["inputSchema"]["properties"]["name"]["description"])

        self.assertIn("#390", docs_api)
        self.assertIn("#474", docs_api)
        self.assertIn("default **10**", docs_api)
        self.assertIn(err, docs_api)
        self.assertIn("*-stump", docs_api)
        self.assertIn("quietly", docs_api.lower())
        self.assertIn("default **10**", readme)
        self.assertIn("staging-tree-mine-duration.md", memory)
        self.assertIn("decisions/tree-mine-duration.md", memory)

    def test_observe_lua_contract(self) -> None:
        """Static guard: no top-25 / frequency sort; observe_counts registered."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        observe_lua = (mod_dir / "observe.lua").read_text(encoding="utf-8")
        counts_lua = (mod_dir / "observe_counts.lua").read_text(encoding="utf-8")
        common_lua = (mod_dir / "observe_common.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        self.assertIn("observe_counts", control_lua)
        self.assertIn('require("observe_counts")', control_lua)
        self.assertIn('require("observe_common")', observe_lua)
        self.assertIn("page_rows", common_lua)
        self.assertIn("has_more", observe_lua)
        self.assertIn("ghost_name", common_lua)
        self.assertNotIn("math.min(#rows, 25)", observe_lua)
        self.assertNotIn("math.min(#resource_rows, 25)", observe_lua)
        # Detail path must not attach aggregate maps.
        self.assertNotIn("status_counts", observe_lua)
        self.assertNotIn("entity_count", observe_lua)
        self.assertIn("status_counts", counts_lua)
        self.assertIn("ghost_counts", counts_lua)
        # Aggregates only — no row-array fields on the result payload.
        self.assertNotIn("result.entities", counts_lua)
        self.assertNotIn("result.resources", counts_lua)
        self.assertNotIn("entities =", counts_lua)

    def test_observe_recipe_unit_number_contract(self) -> None:
        """Static guard (#505): recipe + unit_number rows, FoW tier gating."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        runtime_lua = (mod_dir / "entity_runtime.lua").read_text(encoding="utf-8")
        common_lua = (mod_dir / "observe_common.lua").read_text(encoding="utf-8")
        counts_lua = (mod_dir / "observe_counts.lua").read_text(encoding="utf-8")
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(encoding="utf-8")
        skill_craft = (
            ROOT / "skill-library" / "craft-place-crafting-machine" / "SKILL.md"
        ).read_text(encoding="utf-8")
        mod = load_server()

        # Shared helper: pcall'd get_recipe dot-call + recipe.name read.
        self.assertIn("function entity_runtime.recipe_name", runtime_lua)
        self.assertIn("ent.get_recipe()", runtime_lua)
        self.assertIn("recipe.name", runtime_lua)
        self.assertIn("pcall", runtime_lua)
        # observe_common wiring + tier-gated recipe + identity unit_number.
        self.assertIn('require("entity_runtime")', common_lua)
        self.assertIn("entity_runtime.recipe_name", common_lua)
        self.assertIn('type(ent.unit_number) == "number"', common_lua)
        self.assertIn("row.unit_number", common_lua)
        self.assertIn("row.recipe", common_lua)
        # Charted-fog honesty: recipe only on player-force crafters/ghosts.
        self.assertIn('eforce.name == "player"', common_lua)
        # observe_counts stays free of row fields (unchanged by #505).
        self.assertNotIn("recipe", counts_lua)
        self.assertNotIn("unit_number", counts_lua)

        self.assertIn("recipe", docs_api)
        self.assertIn("unit_number", docs_api)
        self.assertIn("#505", docs_api)
        self.assertIn("recipe", readme)
        self.assertIn("unit_number", readme)

        observe_tool = next(t for t in mod.TOOLS if t["name"] == "observe")
        self.assertIn("recipe", observe_tool["description"])
        self.assertIn("unit_number", observe_tool["description"])

        self.assertIn("recipe", skill_craft)
        self.assertIn("#505", skill_craft)

    def test_observe_ports_footprint_contract(self) -> None:
        """Static guard (#363/#354): orientation, ports, fluids, footprint on detail rows."""
        import re

        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        common_lua = (mod_dir / "observe_common.lua").read_text(encoding="utf-8")
        detail_lua = (mod_dir / "observe_entity_detail.lua").read_text(encoding="utf-8")
        item_lua = (mod_dir / "item.lua").read_text(encoding="utf-8")
        util_lua = (mod_dir / "util.lua").read_text(encoding="utf-8")
        counts_lua = (mod_dir / "observe_counts.lua").read_text(encoding="utf-8")
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(encoding="utf-8")
        skill_craft = (
            ROOT / "skill-library" / "craft-place-crafting-machine" / "SKILL.md"
        ).read_text(encoding="utf-8")
        skill_inserter = (
            ROOT / "skill-library" / "inserter-mechanics" / "SKILL.md"
        ).read_text(encoding="utf-8")
        skill_drill = (
            ROOT / "skill-library" / "setup-mining-drill" / "SKILL.md"
        ).read_text(encoding="utf-8")
        mod = load_server()
        pins = version_pins()

        self.assertEqual(pins["mod"], load_mod_info()["version"])
        self.assertIn("function util.direction_name", util_lua)
        self.assertIn("function util.prototype_tile_size", util_lua)
        self.assertIn('require("observe_entity_detail")', common_lua)
        self.assertIn("observe_entity_detail.enrich", common_lua)
        # Detail enrichment lives in observe_entity_detail.lua.
        self.assertIn("row.direction", detail_lua)
        self.assertIn("row.mirroring", detail_lua)
        self.assertIn("supports_direction", detail_lua)
        self.assertIn("pickup_position", detail_lua)
        self.assertIn("drop_position", detail_lua)
        self.assertIn('require("placeable_orientation")', detail_lua)
        self.assertIn("placeable_orientation.build", detail_lua)
        self.assertIn("placeable_orientation.entity_boxes", detail_lua)
        self.assertIn("row.orientation", detail_lua)
        self.assertIn("row.collision_box", detail_lua)
        self.assertIn("row.selection_box", detail_lua)
        self.assertIn('require("move_speed_modifiers")', detail_lua)
        self.assertIn("move_speed_modifiers.from_observe", detail_lua)
        self.assertIn("row.move_speed", detail_lua)
        self.assertIn("cardinal live direction", detail_lua)
        self.assertIn("mirroring not applied", detail_lua)
        # Docs: observe boxes are cardinal-only + mirroring caveat.
        self.assertIn("cardinal", docs_api)
        self.assertIn("mirroring not applied", docs_api.lower())
        self.assertIn("fluidboxes", detail_lua)
        self.assertIn("get_fluid_box_pipe_connections", detail_lua)
        self.assertIn("target_position", detail_lua)
        self.assertIn("flow_direction", detail_lua)
        self.assertIn("filter_of", detail_lua)
        self.assertIn("box.connections", detail_lua)
        self.assertIn("tile_width", detail_lua)
        self.assertIn("tile_height", detail_lua)
        self.assertIn('etype == "inserter"', detail_lua)
        self.assertIn('etype == "mining-drill"', detail_lua)
        # get_item placeable footprint.
        self.assertIn("tile_width", item_lua)
        self.assertIn("util.prototype_tile_size", item_lua)
        # Must not grow observe_counts aggregates with ports/footprint.
        self.assertNotIn("drop_position", counts_lua)
        self.assertNotIn("tile_width", counts_lua)
        self.assertNotIn("fluidboxes", counts_lua)
        # Docs + MCP tool prose.
        self.assertIn("tile_width", docs_api)
        self.assertIn("mirroring", docs_api)
        self.assertIn("pickup_position", docs_api)
        self.assertIn("fluidboxes", docs_api)
        self.assertIn("target_position", docs_api)
        self.assertIn("flow_direction", docs_api)
        self.assertIn("filter", docs_api)
        observe_tool = next(t for t in mod.TOOLS if t["name"] == "observe")
        self.assertIn("drop_position", observe_tool["description"])
        self.assertIn("tile_width", observe_tool["description"])
        self.assertIn("target_position", observe_tool["description"])
        self.assertIn("filter", observe_tool["description"])
        self.assertIn("flow_direction", observe_tool["description"])
        get_item_tool = next(t for t in mod.TOOLS if t["name"] == "get_item")
        self.assertIn("tile_width", get_item_tool["description"])
        # Skills: read live dims/ports — no “typically 3×3” assumption.
        self.assertIn("tile_width", skill_craft)
        self.assertNotIn("typically **3×3**", skill_craft)
        self.assertIn("pickup_position", skill_inserter)
        self.assertIn("drop_position", skill_drill)
        self.assertIn("tile_width", skill_drill)
        # #491 / #493 / #500: nested boxes; abut target_position; filter + flow_direction.
        skill_steam = (
            ROOT / "skill-library" / "power-poles-and-steam" / "SKILL.md"
        ).read_text(encoding="utf-8")
        skill_pipes = (
            ROOT / "skill-library" / "fluid-pipe-networks" / "SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertIn("target_position", skill_steam)
        self.assertIn("target_position", skill_pipes)
        self.assertIn("filter", skill_steam)
        self.assertIn("flow_direction", skill_steam)
        self.assertIn("connections", skill_steam)
        self.assertIn("filter", skill_pipes)
        self.assertIn("flow_direction", skill_pipes)
        self.assertIn("connections", skill_pipes)
        # No invented from/to aliases in the mod contract.
        self.assertIsNone(re.search(r'row\.from\s*=', detail_lua))
        self.assertIsNone(re.search(r'row\.to\s*=', detail_lua))

    def test_observe_live_port_targets_contract(self) -> None:
        """Static guard (#732): live links + place/rotate/flip metadata."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        detail_lua = (mod_dir / "observe_entity_detail.lua").read_text(
            encoding="utf-8"
        )
        place_lua = (mod_dir / "place.lua").read_text(encoding="utf-8")
        rotate_lua = (mod_dir / "rotate_flip.lua").read_text(encoding="utf-8")
        counts_lua = (mod_dir / "observe_counts.lua").read_text(
            encoding="utf-8"
        )
        docs_api = (ROOT / "docs" / "factorio-api.md").read_text(
            encoding="utf-8"
        )
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(
            encoding="utf-8"
        )
        staging = (ROOT / "docs" / "staging-live-port-targets.md").read_text(
            encoding="utf-8"
        )
        ws_models = (ROOT / "world-state" / "models.py").read_text(
            encoding="utf-8"
        )
        ws_parse = (ROOT / "world-state" / "parse.py").read_text(
            encoding="utf-8"
        )
        skill_drill = (
            ROOT / "skill-library" / "setup-mining-drill" / "SKILL.md"
        ).read_text(encoding="utf-8")
        skill_inserter = (
            ROOT / "skill-library" / "inserter-mechanics" / "SKILL.md"
        ).read_text(encoding="utf-8")
        skill_belts = (
            ROOT / "skill-library" / "belt-lanes-and-splitters" / "SKILL.md"
        ).read_text(encoding="utf-8")
        skill_pipes = (
            ROOT / "skill-library" / "fluid-pipe-networks" / "SKILL.md"
        ).read_text(encoding="utf-8")
        mod = load_server()

        # Mod: link helpers + shared attach_live_ports for place/rotate/flip.
        self.assertIn("entity_link_ref", detail_lua)
        self.assertIn("belt_neighbours_summary", detail_lua)
        self.assertIn("row.drop_target", detail_lua)
        self.assertIn("row.drop_target_kind", detail_lua)
        self.assertIn("row.pickup_target", detail_lua)
        self.assertIn("row.belt_neighbours", detail_lua)
        self.assertIn("conn_entry.target", detail_lua)
        self.assertIn("attach_live_ports", detail_lua)
        self.assertIn("bounding_box", detail_lua)
        # Ghosts + charted omit live links: gating present in enrich.
        self.assertIn("if not ghost then", detail_lua)
        # place / rotate_flip reuse the shared helper (no duplication).
        self.assertIn('require("observe_entity_detail")', place_lua)
        self.assertIn("attach_live_ports", place_lua)
        # update_connections must NOT be called on place: the live #732 run
        # (Factorio 2.1.25) showed it never wires links for script-placed
        # covers (drop_target stayed nil 10+ min after) and corrupted the
        # server (all LuaEntity write methods then failed "bad self").
        # Guard matches the call expression, not the word (the explanatory
        # comment above it legitimately mentions it).
        self.assertNotIn(".update_connections(", place_lua)
        self.assertIn("unit_number", place_lua)
        self.assertIn('require("observe_entity_detail")', rotate_lua)
        self.assertIn("attach_live_ports", rotate_lua)
        # observe_counts must stay free of live link fields.
        self.assertNotIn("drop_target", counts_lua)
        self.assertNotIn("belt_neighbours", counts_lua)

        # Docs + README + staging note.
        self.assertIn("drop_target", docs_api)
        self.assertIn("drop_target_kind", docs_api)
        self.assertIn("belt_neighbours", docs_api)
        self.assertIn("EntityLinkRef", docs_api)
        self.assertIn("#732", docs_api)
        self.assertIn("drop_target", readme)
        self.assertIn("belt_neighbours", readme)
        self.assertIn("bounding_box", readme)
        self.assertIn("decisions/observe-live-port-targets.md", staging)

        # world-state parses the new fields.
        self.assertIn("EntityLinkRef", ws_models)
        self.assertIn("BeltNeighboursRef", ws_models)
        self.assertIn("drop_target_kind", ws_models)
        self.assertIn("_parse_entity_link", ws_parse)
        self.assertIn("belt_neighbours", ws_parse)

        # MCP tool prose.
        observe_tool = next(t for t in mod.TOOLS if t["name"] == "observe")
        self.assertIn("drop_target", observe_tool["description"])
        self.assertIn("drop_target_kind", observe_tool["description"])
        self.assertIn("belt_neighbours", observe_tool["description"])
        place_tool = next(t for t in mod.TOOLS if t["name"] == "place")
        self.assertIn("bounding_box", place_tool["description"])
        self.assertIn("drop_target", place_tool["description"])
        self.assertIn("belt_neighbours", place_tool["description"])
        rotate_tool = next(t for t in mod.TOOLS if t["name"] == "rotate")
        self.assertIn("drop_target", rotate_tool["description"])
        self.assertIn("belt_neighbours", rotate_tool["description"])
        flip_tool = next(t for t in mod.TOOLS if t["name"] == "flip")
        self.assertIn("drop_target", flip_tool["description"])

        # Skills teach the engine-confirmed links (how-only).
        self.assertIn("drop_target_kind", skill_drill)
        self.assertIn("drop_target", skill_drill)
        self.assertIn("pickup_target", skill_inserter)
        self.assertIn("drop_target", skill_inserter)
        self.assertIn("belt_neighbours", skill_belts)
        self.assertIn("connections[].target", skill_pipes)

    def test_observe_empty_list_normalization(self) -> None:
        """decode_action_result: Lua {} entities/resources → []."""
        mod = load_server()
        raw = json.dumps(
            {
                "ok": True,
                "center": {"x": 0, "y": 0},
                "radius": 16,
                "matched": 0,
                "offset": 0,
                "returned": 0,
                "has_more": False,
                "entities": {},
                "resource_matched": 0,
                "resource_offset": 0,
                "resource_returned": 0,
                "resource_has_more": False,
                "resources": {},
            }
        )
        result = mod._decode_action_result(raw)
        self.assertFalse(result.get("isError", False))
        parsed = json.loads(result["content"][0]["text"])
        self.assertEqual(parsed["entities"], [])
        self.assertEqual(parsed["resources"], [])

    def test_belt_contents_empty_list_normalization(self) -> None:
        """#592: Lua {} belt lists decode to [] on observe/get_entity."""
        mod = load_server()
        empty_lanes = {
            "lanes": [
                {"index": 1, "side": "left", "items": {}},
                {"index": 2, "side": "right", "items": {}},
            ],
            "total": {},
        }
        observe_raw = json.dumps(
            {
                "ok": True,
                "entities": [
                    {
                        "name": "transport-belt",
                        "type": "transport-belt",
                        "position": {"x": 5.5, "y": 0.5},
                        "ghost": False,
                        "belt_contents": empty_lanes,
                    },
                    {
                        "name": "stone-furnace",
                        "type": "furnace",
                        "position": {"x": 1.5, "y": 1.5},
                        "ghost": False,
                    },
                ],
                "resources": [],
            }
        )
        observe = mod._decode_action_result(observe_raw, fn="observe")
        self.assertFalse(observe.get("isError", False), observe)
        parsed = json.loads(observe["content"][0]["text"])
        bc = parsed["entities"][0]["belt_contents"]
        self.assertEqual(bc["lanes"][0]["items"], [])
        self.assertEqual(bc["lanes"][1]["items"], [])
        self.assertEqual(bc["total"], [])
        self.assertNotIn("belt_contents", parsed["entities"][1])

        occupied_raw = json.dumps(
            {
                "ok": True,
                "entities": [
                    {
                        "name": "transport-belt",
                        "type": "transport-belt",
                        "position": {"x": 5.5, "y": 0.5},
                        "ghost": False,
                        "belt_contents": {
                            "lanes": [
                                {
                                    "index": 1,
                                    "side": "left",
                                    "items": [
                                        {"name": "iron-ore", "count": 2}
                                    ],
                                },
                                {"index": 2, "side": "right", "items": {}},
                            ],
                            "total": [
                                {"name": "iron-ore", "count": 2}
                            ],
                        },
                    }
                ],
                "resources": [],
            }
        )
        occupied = mod._decode_action_result(
            occupied_raw, fn="observe"
        )
        self.assertFalse(occupied.get("isError", False), occupied)
        occ_bc = json.loads(occupied["content"][0]["text"])[
            "entities"
        ][0]["belt_contents"]
        self.assertEqual(
            occ_bc["lanes"][0]["items"],
            [{"name": "iron-ore", "count": 2}],
        )
        self.assertEqual(occ_bc["lanes"][1]["items"], [])
        self.assertEqual(
            occ_bc["total"], [{"name": "iron-ore", "count": 2}]
        )

        ge_raw = json.dumps(
            {
                "ok": True,
                "name": "transport-belt",
                "position": {"x": 5.5, "y": 0.5},
                "unit_number": 9,
                "tick": 100,
                "belt_contents": empty_lanes,
            }
        )
        ge = mod._decode_action_result(ge_raw, fn="get_entity")
        self.assertFalse(ge.get("isError", False), ge)
        ge_bc = json.loads(ge["content"][0]["text"])["belt_contents"]
        self.assertEqual(ge_bc["lanes"][0]["items"], [])
        self.assertEqual(ge_bc["lanes"][1]["items"], [])
        self.assertEqual(ge_bc["total"], [])

    def test_get_research_empty_list_normalization(self) -> None:
        """decode_action_result: Lua {} research lists → []."""
        mod = load_server()
        raw = json.dumps(
            {
                "ok": True,
                "current_research": None,
                "research_progress": 0,
                "research_enabled": True,
                "queue": {},
                "filter": {},
                "matched": 1,
                "technologies": [
                    {
                        "name": "automation",
                        "prerequisites": {},
                        "science_cost": {"count": 10, "energy": 1, "ingredients": {}},
                        "researched": False,
                        "enabled": True,
                        "current": False,
                        "queued": False,
                        "available": True,
                        "locked": False,
                    }
                ],
            }
        )
        result = mod._decode_action_result(raw)
        self.assertFalse(result.get("isError", False))
        parsed = json.loads(result["content"][0]["text"])
        self.assertEqual(parsed["queue"], [])
        self.assertEqual(parsed["filter"], [])
        self.assertEqual(parsed["technologies"][0]["prerequisites"], [])
        self.assertEqual(parsed["technologies"][0]["science_cost"]["ingredients"], [])

    def test_get_research_trigger_known_tech_shape(self) -> None:
        """#520: decode preserves research_trigger; empty entities {} → []."""
        mod = load_server()
        raw = json.dumps(
            {
                "ok": True,
                "current_research": None,
                "research_progress": 0,
                "research_enabled": True,
                "queue": [],
                "filter": ["available"],
                "matched": 2,
                "technologies": [
                    {
                        "name": "automation-science-pack",
                        "prerequisites": ["electronics", "steam-power"],
                        "science_cost": {"count": 0, "energy": 0, "ingredients": []},
                        "researched": False,
                        "enabled": True,
                        "current": False,
                        "queued": False,
                        "available": True,
                        "locked": False,
                        "research_trigger": {
                            "type": "craft-item",
                            "item": "lab",
                            "count": 1,
                        },
                    },
                    {
                        "name": "oil-processing",
                        "prerequisites": [],
                        "science_cost": {"count": 0, "energy": 0, "ingredients": []},
                        "researched": False,
                        "enabled": True,
                        "current": False,
                        "queued": False,
                        "available": True,
                        "locked": False,
                        "research_trigger": {
                            "type": "mine-entity",
                            "entities": {},
                        },
                    },
                ],
            }
        )
        result = mod._decode_action_result(raw)
        self.assertFalse(result.get("isError", False))
        parsed = json.loads(result["content"][0]["text"])
        pack = parsed["technologies"][0]
        self.assertEqual(pack["name"], "automation-science-pack")
        pack_trig = pack.get("research_trigger") or {}
        self.assertEqual(pack_trig.get("type"), "craft-item")
        self.assertEqual(pack_trig.get("item"), "lab")
        self.assertEqual(pack_trig.get("count"), 1)
        oil_trig = parsed["technologies"][1].get("research_trigger") or {}
        self.assertEqual(oil_trig.get("type"), "mine-entity")
        self.assertEqual(oil_trig.get("entities"), [])

    def test_get_research_path_to_normalization(self) -> None:
        """#781: decode normalizes empty Lua {} lists on path_to payloads."""
        mod = load_server()
        raw = json.dumps(
            {
                "ok": True,
                "path_to": "logistic-science-pack",
                "already_researched": False,
                "missing_count": 1,
                "missing_prerequisites": [
                    {
                        "name": "logistic-science-pack",
                        "available": True,
                        "science_cost": {
                            "count": 10,
                            "energy": 2,
                            "ingredients": {},
                        },
                    }
                ],
                "total_science_cost": {"logistic-science-pack": 100},
                "blocking_triggers": {},
                "current_research": None,
                "queue": [],
            }
        )
        result = mod._decode_action_result(raw)
        self.assertFalse(result.get("isError", False))
        parsed = json.loads(result["content"][0]["text"])
        self.assertEqual(parsed["path_to"], "logistic-science-pack")
        self.assertEqual(parsed["missing_count"], 1)
        self.assertEqual(
            parsed["missing_prerequisites"][0]["science_cost"]["ingredients"],
            [],
        )
        self.assertEqual(parsed["blocking_triggers"], [])
        # total_science_cost is a map: empty stays {} (not []).
        self.assertEqual(
            parsed["total_science_cost"], {"logistic-science-pack": 100}
        )
        raw_empty = json.dumps(
            {
                "ok": True,
                "path_to": "logistic-science-pack",
                "already_researched": True,
                "missing_count": 0,
                "missing_prerequisites": {},
                "total_science_cost": {},
                "blocking_triggers": {},
                "current_research": None,
                "queue": {},
            }
        )
        parsed_empty = json.loads(
            mod._decode_action_result(raw_empty)["content"][0]["text"]
        )
        self.assertTrue(parsed_empty["already_researched"])
        self.assertEqual(parsed_empty["missing_prerequisites"], [])
        self.assertEqual(parsed_empty["blocking_triggers"], [])
        self.assertEqual(parsed_empty["queue"], [])

    def test_get_item_empty_list_normalization(self) -> None:
        """decode_action_result: Lua {} get_item lists → []."""
        mod = load_server()
        raw = json.dumps(
            {
                "ok": True,
                "filter": {},
                "query": None,
                "matched": 1,
                "offset": 0,
                "returned": 1,
                "has_more": False,
                "next_offset": None,
                "items": [
                    {
                        "name": "iron-gear-wheel",
                        "stack_size": 100,
                        "place_result": None,
                        "place_cost": None,
                        "unlocked": True,
                        "locked": False,
                        "hand_craftable": True,
                        "recipes": [
                            {
                                "name": "iron-gear-wheel",
                                "enabled": True,
                                "category": "crafting",
                                "ingredients": {},
                                "products": {},
                                "unlock_path": {},
                            }
                        ],
                    }
                ],
            }
        )
        result = mod._decode_action_result(raw)
        self.assertFalse(result.get("isError", False))
        parsed = json.loads(result["content"][0]["text"])
        self.assertEqual(parsed["filter"], [])
        recipe = parsed["items"][0]["recipes"][0]
        self.assertEqual(recipe["ingredients"], [])
        self.assertEqual(recipe["products"], [])
        self.assertEqual(recipe["unlock_path"], [])

    def test_get_item_compact_row_missing_normalization(self) -> None:
        """decode_action_result: compact rows + missing serialization (#731).

        _normalize_item_lists must no-op on compact rows (no recipes key)
        and leave the new scalar echo fields (query/detail) + missing array
        untouched.
        """
        mod = load_server()
        raw = json.dumps(
            {
                "ok": True,
                "filter": {},
                "query": "drill",
                "detail": False,
                "matched": 1,
                "offset": 0,
                "returned": 1,
                "has_more": False,
                "next_offset": None,
                "missing": ["nonexistent-xyz"],
                "items": [
                    {
                        "name": "burner-mining-drill",
                        "type": "item",
                        "stack_size": 50,
                        "place_result": "burner-mining-drill",
                        "place_result_type": "mining-drill",
                        "unlocked": True,
                        "locked": False,
                        "hand_craftable": False,
                        "recipe_count": 1,
                    }
                ],
            }
        )
        result = mod._decode_action_result(raw)
        self.assertFalse(result.get("isError", False))
        parsed = json.loads(result["content"][0]["text"])
        self.assertEqual(parsed["filter"], [])
        self.assertEqual(parsed["query"], "drill")
        self.assertFalse(parsed["detail"])
        self.assertEqual(parsed["missing"], ["nonexistent-xyz"])
        row = parsed["items"][0]
        self.assertEqual(row["recipe_count"], 1)
        self.assertNotIn("recipes", row)
        self.assertNotIn("collision_box", row)
        self.assertNotIn("orientation", row)
        self.assertNotIn("place_cost", row)

    def test_get_item_fixture_shapes(self) -> None:
        """Offline fixture shapes for placeable + hand-craft item rows (#258)."""
        mod = load_server()
        gear = {
            "ok": True,
            "filter": ["hand-craftable"],
            "query": None,
            "matched": 1,
            "returned": 1,
            "has_more": False,
            "next_offset": None,
            "items": [
                {
                    "name": "iron-gear-wheel",
                    "stack_size": 100,
                    "place_result": None,
                    "place_cost": None,
                    "unlocked": True,
                    "locked": False,
                    "hand_craftable": True,
                    "recipes": [
                        {
                            "name": "iron-gear-wheel",
                            "enabled": True,
                            "category": "crafting",
                            "ingredients": [{"name": "iron-plate", "amount": 2}],
                            "products": [{"name": "iron-gear-wheel", "amount": 1}],
                            "unlock_path": [],
                        }
                    ],
                }
            ],
        }
        coal = {
            "ok": True,
            "filter": ["fuel"],
            "matched": 1,
            "returned": 1,
            "has_more": False,
            "next_offset": None,
            "items": [
                {
                    "name": "coal",
                    "stack_size": 50,
                    "place_result": None,
                    "place_cost": None,
                    "unlocked": False,
                    "locked": False,
                    "hand_craftable": False,
                    "fuel": {
                        "value_j": 4000000,
                        "value_mj": 4,
                        "categories": ["chemical"],
                    },
                    "recipes": [],
                }
            ],
        }
        furnace = {
            "ok": True,
            "filter": ["placeable"],
            "matched": 1,
            "returned": 1,
            "has_more": False,
            "items": [
                {
                    "name": "stone-furnace",
                    "stack_size": 50,
                    "place_result": "stone-furnace",
                    "place_cost": {"name": "stone-furnace", "amount": 1},
                    "unlocked": True,
                    "locked": False,
                    "hand_craftable": True,
                    "recipes": [
                        {
                            "name": "stone-furnace",
                            "enabled": True,
                            "category": "crafting",
                            "ingredients": [{"name": "stone", "amount": 5}],
                            "products": [{"name": "stone-furnace", "amount": 1}],
                            "unlock_path": [],
                        }
                    ],
                }
            ],
        }
        for payload in (gear, furnace, coal):
            result = mod._decode_action_result(json.dumps(payload))
            self.assertFalse(result.get("isError", False))
            parsed = json.loads(result["content"][0]["text"])
            self.assertEqual(parsed["matched"], 1)
            row = parsed["items"][0]
            self.assertIn("recipes", row)
            if row["name"] != "coal":
                self.assertIsInstance(row["recipes"][0]["ingredients"], list)
                self.assertIn("unlock_path", row["recipes"][0])
        coal_row = json.loads(
            mod._decode_action_result(json.dumps(coal))["content"][0]["text"]
        )["items"][0]
        self.assertEqual(coal_row["fuel"]["value_mj"], 4)
        self.assertEqual(coal_row["fuel"]["value_j"], 4000000)
        self.assertEqual(coal_row["fuel"]["categories"], ["chemical"])
        unknown = mod._decode_action_result(
            json.dumps({"ok": False, "error": "unknown item"})
        )
        self.assertTrue(unknown.get("isError", False))
        self.assertEqual(unknown["content"][0]["text"], "unknown item")
        bad = mod._decode_action_result(
            json.dumps({"ok": False, "error": "bad arguments"})
        )
        self.assertTrue(bad.get("isError", False))
        self.assertEqual(bad["content"][0]["text"], "bad arguments")

    def test_announce_lua_contract(self) -> None:
        """Static guard: announce.lua + control remote; game.print only; not in TOOLS."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        announce_lua = (mod_dir / "announce.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        self.assertIn("function announce.run", announce_lua)
        self.assertIn("game.print", announce_lua)
        self.assertIn("MESSAGE_MAX", announce_lua)
        self.assertIn('util.err_result("bad arguments")', announce_lua)
        self.assertIn('require("announce")', control_lua)
        self.assertIn("announce = function", control_lua)
        mod = load_server()
        tool_names = [t["name"] for t in mod.TOOLS]
        self.assertNotIn("announce", tool_names)
        self.assertNotIn("announce", mod.ACTION_TOOLS)

    def test_opencode_mcp_enables_announce(self) -> None:
        """OpenCode Factorio MCP children set FACTOGENT_ANNOUNCE=1 (#356)."""
        configs = (
            ROOT / "opencode.jsonc",
            ROOT / "player" / "opencode.jsonc",
            ROOT / "qa" / "opencode.jsonc",
        )
        for path in configs:
            text = path.read_text(encoding="utf-8")
            self.assertIn('"FACTOGENT_ANNOUNCE"', text, msg=str(path))
            self.assertIn('"1"', text, msg=str(path))
            # Keep Python default-off semantics; only OpenCode wires the env.
            self.assertIn("environment", text, msg=str(path))

    def test_announce_format_filter_toggle(self) -> None:
        """Unit: message format/truncation/redaction; filter; env default off."""
        import os
        import unittest.mock as mock

        import mcp_announce

        self.assertEqual(
            mcp_announce.ANNOUNCE_TOOLS,
            frozenset(
                {
                    "move",
                    "mine",
                    "pickup_items",
                    "place",
                    "place_line",
                    "place_tiles",
                    "place_blueprint",
                    "build_ghosts",
                    "craft",
                    "insert",
                    "take",
                    "set_research",
                    "set_recipe",
                    "rotate",
                    "flip",
                }
            ),
        )
        for silent in (
            "ping",
            "get_state",
            "observe",
            "observe_counts",
            "inspect_terrain",
            "find_nearest",
            "find_patches",
            "place_preview",
            "get_inventory",
            "get_craft_queue",
            "get_entity_inventory",
            "get_research",
            "get_item",
            "capture_blueprint",
        ):
            self.assertNotIn(silent, mcp_announce.ANNOUNCE_TOOLS)

        msg = mcp_announce.format_announce_message(
            "mine", {"x": 12.5, "y": -3, "name": "iron-ore"}
        )
        self.assertTrue(msg.startswith("[factogent] mine "))
        self.assertIn('"name":"iron-ore"', msg)
        self.assertLessEqual(len(msg), mcp_announce.MESSAGE_MAX)

        long_args = {"recipe": "x" * 200}
        truncated = mcp_announce.format_announce_message("craft", long_args)
        self.assertEqual(len(truncated), mcp_announce.MESSAGE_MAX)
        self.assertTrue(truncated.endswith("…"))

        redacted = mcp_announce.format_announce_message(
            "place",
            {
                "name": "stone-furnace",
                "password": "super-secret",
                "token": "abc",
                "path": "/home/operator/secret",
            },
        )
        self.assertNotIn("super-secret", redacted)
        self.assertNotIn("abc", redacted)
        self.assertNotIn("/home/operator/secret", redacted)
        self.assertIn("<redacted>", redacted)

        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FACTOGENT_ANNOUNCE", None)
            self.assertFalse(mcp_announce.announce_enabled())
            self.assertFalse(mcp_announce.should_announce("mine"))

        with mock.patch.dict(os.environ, {"FACTOGENT_ANNOUNCE": "0"}, clear=False):
            self.assertFalse(mcp_announce.should_announce("mine"))

        with mock.patch.dict(os.environ, {"FACTOGENT_ANNOUNCE": "1"}, clear=False):
            self.assertTrue(mcp_announce.should_announce("mine"))
            self.assertFalse(mcp_announce.should_announce("observe"))
            self.assertFalse(mcp_announce.should_announce("ping"))

    def test_announce_nonfatal_and_skipped_when_off(self) -> None:
        """Announce off → no RCON; announce failure must not flip primary isError."""
        import os
        import unittest.mock as mock

        import mcp_actions
        import mcp_announce

        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FACTOGENT_ANNOUNCE", None)
            with mock.patch.object(mcp_announce, "remote_call_with_args") as announce_rcon:
                with mock.patch.object(
                    mcp_actions, "remote_call_with_args", return_value='{"ok":true}'
                ) as action_rcon:
                    result = mcp_actions.call_action_tool(
                        "mine", {"x": 1, "y": 2, "name": "iron-ore"}
                    )
            announce_rcon.assert_not_called()
            action_rcon.assert_called_once()
            self.assertFalse(result.get("isError", False))

        with mock.patch.dict(os.environ, {"FACTOGENT_ANNOUNCE": "1"}, clear=False):
            with mock.patch.object(
                mcp_announce,
                "remote_call_with_args",
                side_effect=OSError("announce down"),
            ) as announce_rcon:
                with mock.patch.object(
                    mcp_actions, "remote_call_with_args", return_value='{"ok":true}'
                ) as action_rcon:
                    result = mcp_actions.call_action_tool(
                        "mine", {"x": 1, "y": 2, "name": "iron-ore"}
                    )
            announce_rcon.assert_called_once()
            self.assertEqual(announce_rcon.call_args.args[0], "announce")
            action_rcon.assert_called_once()
            self.assertFalse(result.get("isError", False))

            with mock.patch.object(mcp_announce, "remote_call_with_args") as announce_rcon:
                with mock.patch.object(
                    mcp_actions, "remote_call_with_args", return_value='{"ok":true}'
                ):
                    mcp_actions.call_action_tool("observe", {"x": 0, "y": 0})
            announce_rcon.assert_not_called()

    def test_chat_tool_schema_and_format(self) -> None:
        """chat is listed; announce is not; prefix/truncate/redact contract (#293)."""
        import os
        import unittest.mock as mock

        import mcp_announce
        import mcp_chat

        mod = load_server()
        tool_names = [t["name"] for t in mod.TOOLS]
        self.assertIn("chat", tool_names)
        self.assertNotIn("announce", tool_names)
        self.assertNotIn("chat", mod.ACTION_TOOLS)
        self.assertNotIn("chat", mcp_announce.ANNOUNCE_TOOLS)

        chat_tool = next(t for t in mod.TOOLS if t["name"] == "chat")
        self.assertEqual(chat_tool["inputSchema"]["required"], ["message"])

        msg = mcp_chat.format_chat_message("smelting iron next")
        self.assertEqual(msg, "[Clanker] smelting iron next")
        self.assertLessEqual(len(msg), mcp_chat.MESSAGE_MAX)

        already = mcp_chat.format_chat_message("[Clanker] already prefixed")
        self.assertEqual(already, "[Clanker] already prefixed")
        self.assertNotIn("[Clanker] [Clanker]", already)

        long_msg = mcp_chat.format_chat_message("x" * 200)
        self.assertLessEqual(len(long_msg.encode("utf-8")), mcp_chat.MESSAGE_MAX)
        self.assertTrue(long_msg.startswith("[Clanker] "))
        self.assertTrue(long_msg.endswith("…"))
        # Ellipsis is 3 UTF-8 bytes — must not be sliced mid-glyph by a char-based cap.
        self.assertTrue(long_msg.encode("utf-8").endswith("…".encode("utf-8")))

        with mock.patch.dict(
            os.environ, {"FACTOGENT_RCON_PASSWORD": "super-secret"}, clear=False
        ):
            redacted = mcp_chat.format_chat_message("pw=super-secret ok")
        self.assertNotIn("super-secret", redacted)
        self.assertIn("<redacted>", redacted)

        path_msg = mcp_chat.format_chat_message("see /home/operator/secret")
        self.assertNotIn("/home/operator/secret", path_msg)
        self.assertIn("<redacted>", path_msg)

    def test_chat_tool_calls_announce_independent_of_env(self) -> None:
        """chat always hits announce remote; never maybe_announce double line."""
        import json
        import os
        import unittest.mock as mock

        import mcp_actions
        import mcp_announce

        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FACTOGENT_ANNOUNCE", None)
            with mock.patch.object(
                mcp_actions,
                "remote_call_with_args",
                return_value='{"ok":true}',
            ) as rcon:
                with mock.patch.object(
                    mcp_announce, "remote_call_with_args"
                ) as announce_side:
                    result = mcp_actions.call_chat_tool({"message": "hello humans"})
            announce_side.assert_not_called()
            rcon.assert_called_once()
            self.assertEqual(rcon.call_args.args[0], "announce")
            payload = json.loads(rcon.call_args.args[1])
            self.assertEqual(payload["message"], "[Clanker] hello humans")
            self.assertFalse(result.get("isError", False))
            body = json.loads(result["content"][0]["text"])
            self.assertTrue(body.get("ok"))

        with mock.patch.dict(os.environ, {"FACTOGENT_ANNOUNCE": "1"}, clear=False):
            with mock.patch.object(
                mcp_actions,
                "remote_call_with_args",
                return_value='{"ok":true}',
            ) as rcon:
                with mock.patch.object(
                    mcp_announce, "maybe_announce"
                ) as maybe:
                    mcp_actions.call_chat_tool({"message": "still one line"})
            maybe.assert_not_called()
            self.assertEqual(rcon.call_args.args[0], "announce")

        empty = mcp_actions.call_chat_tool({"message": ""})
        self.assertTrue(empty.get("isError", False))
        self.assertEqual(empty["content"][0]["text"], "invalid arguments")

        unknown = mcp_actions.call_chat_tool({"message": "x", "extra": 1})
        self.assertTrue(unknown.get("isError", False))

        # Apostrophes fail closed via validate_args_json (#200) — no RCON attempt.
        with mock.patch.object(mcp_actions, "remote_call_with_args") as rcon:
            apostrophe = mcp_actions.call_chat_tool({"message": "don't"})
        rcon.assert_not_called()
        self.assertTrue(apostrophe.get("isError", False))
        self.assertEqual(apostrophe["content"][0]["text"], "invalid arguments")

        with mock.patch.object(
            mcp_actions, "remote_call_with_args", side_effect=OSError("down")
        ):
            failed = mcp_actions.call_chat_tool({"message": "hi"})
        self.assertTrue(failed.get("isError", False))
        self.assertEqual(failed["content"][0]["text"], "rcon unreachable")

    def test_rcon_args_lua_escape_unicode_json(self) -> None:
        """JSON \\u escapes are Lua-doubled before single-quote embed (#601 / #200 item 1)."""
        import json
        import unittest.mock as mock

        import mcp_chat
        import mcp_rcon
        from mcp_rcon import _lua_escape_json_for_single_quotes, _remote_call_cmd

        # Truncate path: formatter still emits Unicode ellipsis (U+2026).
        long_msg = mcp_chat.format_chat_message("x" * 200)
        self.assertTrue(long_msg.endswith("…"))
        dumped = json.dumps({"message": long_msg}, separators=(",", ":"))
        self.assertIn("\\u2026", dumped)
        self.assertNotIn("\\\\u2026", dumped)

        escaped = _lua_escape_json_for_single_quotes(dumped)
        self.assertIn("\\\\u2026", escaped)
        # Raw single-backslash \\u must not remain as a Lua-visible escape.
        self.assertNotRegex(escaped, r"(?<!\\)\\u2026")

        args_expr = f"helpers.json_to_table('{escaped}')"
        cmd = _remote_call_cmd("announce", args_expr)
        self.assertIn("\\\\u2026", cmd)
        self.assertIn("/silent-command", cmd)

        # Explicit Unicode (em dash) also becomes \\u via ensure_ascii=True.
        unicode_dump = json.dumps({"message": "status — ok"}, separators=(",", ":"))
        self.assertIn("\\u2014", unicode_dump)
        unicode_escaped = _lua_escape_json_for_single_quotes(unicode_dump)
        self.assertIn("\\\\u2014", unicode_escaped)

        # remote_call_with_args must emit the doubled form on the wire.
        captured: list[str] = []

        class _FakeClient:
            def __init__(self, *args, **kwargs) -> None:  # noqa: ANN002,ANN003
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args) -> None:  # noqa: ANN002
                return None

            def command(self, cmd: str) -> str:
                captured.append(cmd)
                return '{"ok":true}'

        with mock.patch.object(mcp_rcon, "load_password", return_value="pw"):
            with mock.patch.object(mcp_rcon, "RconClient", _FakeClient):
                out = mcp_rcon.remote_call_with_args("announce", dumped)
        self.assertEqual(out, '{"ok":true}')
        self.assertEqual(len(captured), 1)
        self.assertIn("\\\\u2026", captured[0])
        self.assertIn("helpers.json_to_table(", captured[0])

    def test_chat_unicode_and_truncate_decode_ok(self) -> None:
        """chat long/Unicode paths still call announce and decode {ok:true} (#601)."""
        import json
        import unittest.mock as mock

        import mcp_actions
        import mcp_chat

        long_msg = mcp_chat.format_chat_message("a" * 200)
        self.assertTrue(long_msg.endswith("…"))

        with mock.patch.object(
            mcp_actions,
            "remote_call_with_args",
            return_value='{"ok":true}',
        ) as rcon:
            result = mcp_actions.call_chat_tool({"message": "a" * 200})
        rcon.assert_called_once()
        self.assertEqual(rcon.call_args.args[0], "announce")
        payload = json.loads(rcon.call_args.args[1])
        self.assertEqual(payload["message"], long_msg)
        self.assertTrue(payload["message"].endswith("…"))
        self.assertFalse(result.get("isError", False))
        self.assertTrue(json.loads(result["content"][0]["text"]).get("ok"))

        with mock.patch.object(
            mcp_actions,
            "remote_call_with_args",
            return_value='{"ok":true}',
        ) as rcon:
            result = mcp_actions.call_chat_tool({"message": "gate cleared — continue"})
        payload = json.loads(rcon.call_args.args[1])
        self.assertIn("—", payload["message"])
        self.assertFalse(result.get("isError", False))

    def test_observe_fow_3tier_guards(self) -> None:
        """Static guards for #66 3-tier FoW visibility across mod/MCP/docs."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        agent_lua = (mod_dir / "agent.lua").read_text(encoding="utf-8")
        common_lua = (mod_dir / "observe_common.lua").read_text(
            encoding="utf-8"
        )
        obs_lua = (mod_dir / "observe.lua").read_text(encoding="utf-8")
        detail_lua = (mod_dir / "observe_entity_detail.lua").read_text(
            encoding="utf-8"
        )
        counts_lua = (mod_dir / "observe_counts.lua").read_text(
            encoding="utf-8"
        )
        # agent.lua: find-only 3-tier helpers, never ensure_agent_character.
        live_idx = agent_lua.find("function agent.is_chunk_live_visible")
        vis_idx = agent_lua.find("function agent.chunk_visibility")
        next_idx = agent_lua.find("function agent.chart_starting_area")
        self.assertGreater(live_idx, 0)
        self.assertGreater(vis_idx, live_idx)
        self.assertGreater(next_idx, vis_idx)
        vis_block = agent_lua[live_idx:next_idx]
        self.assertIn("is_chunk_visible", vis_block)
        self.assertIn("find_agent_character", vis_block)
        self.assertIn("is_chunk_explored", vis_block)
        self.assertIn('"visible"', vis_block)
        self.assertIn('"charted"', vis_block)
        self.assertIn('"uncharted"', vis_block)
        self.assertNotIn("ensure_agent_character", vis_block)
        # observe_common.lua: player chart_force, find-only, memoized cache.
        self.assertIn('require("agent")', common_lua)
        self.assertIn('game.forces["player"]', common_lua)
        self.assertIn("agent.chunk_visibility", common_lua)
        self.assertIn("agent.find_agent_character", common_lua)
        self.assertNotIn("ensure_agent_character", common_lua)
        self.assertIn('"item-entity"', common_lua)
        self.assertIn('"spider-unit"', common_lua)
        self.assertIn('"segmented-unit"', common_lua)
        self.assertIn('row.visibility = "charted"', common_lua)
        self.assertIn("observe_entity_detail.enrich(row, ent, ghost, vis)", common_lua)
        # observe.lua passes visibility into entity_row.
        self.assertIn("common.entity_visibility(ent, filters)", obs_lua)
        self.assertIn("common.entity_row(ent, vis)", obs_lua)
        # observe_entity_detail.lua omits live fields when visibility=="charted".
        self.assertIn("enrich(row, ent, ghost, visibility)", detail_lua)
        self.assertIn('visibility == "charted"', detail_lua)
        self.assertIn(
            "fluidbox_summary(ent, not is_charted, ghost)", detail_lua
        )
        # observe_counts.lua tallies status_counts only on visible chunks.
        self.assertIn(
            'common.entity_visibility(ent, filters) == "visible"',
            counts_lua,
        )
        # MCP tool descriptions & instructions cover 3-tier visibility.
        mcp_mod = load_server()
        obs_tool = next(t for t in mcp_mod.TOOLS if t["name"] == "observe")
        cnt_tool = next(
            t for t in mcp_mod.TOOLS if t["name"] == "observe_counts"
        )
        self.assertIn("visibility='charted'", obs_tool["description"])
        self.assertIn("3-tier FoW", obs_tool["description"])
        self.assertIn("3-tier FoW", cnt_tool["description"])
        self.assertIn("not visible", mcp_mod.SERVER_INSTRUCTIONS)
        self.assertIn("3-tier FoW", mcp_mod.SERVER_INSTRUCTIONS)
        # Docs & staging exist and are synced.
        arch_md = (ROOT / "docs" / "architecture.md").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("Observe entity FoW filter remains #66", arch_md)
        self.assertIn("agent.chunk_visibility", arch_md)
        staging_md = (
            ROOT / "docs" / "staging-observe-fow-filter.md"
        ).read_text(encoding="utf-8")
        self.assertIn("agent.chunk_visibility", staging_md)
        self.assertIn('"not visible"', staging_md)
        player_md = (ROOT / "player" / "instructions.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("3-tier FoW", player_md)
        self.assertIn("not visible", player_md)

    def test_observe_map_contract(self) -> None:
        """Offline guards for observe_map (#734): schema, Lua, docs, skills."""
        mcp_mod = load_server()
        self.assertIn("observe_map", mcp_mod.ACTION_TOOLS)
        tool = next(t for t in mcp_mod.TOOLS if t["name"] == "observe_map")
        self.assertTrue(tool["annotations"]["readOnlyHint"])
        schema = tool["inputSchema"]
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(
            set(schema["properties"].keys()),
            {"x", "y", "radius", "surface"},
        )
        self.assertNotIn("required", schema)
        self.assertIn("observe_map", mcp_mod.SERVER_INSTRUCTIONS)

        # Empty Lua {} legend/grid decode to [].
        raw = json.dumps(
            {
                "ok": True,
                "center": {"x": 0, "y": 0},
                "radius": 2,
                "bounds": {"x_min": -2, "x_max": 2, "y_min": -2, "y_max": 2},
                "charted_tiles": 25,
                "uncharted_tiles": 0,
                "grid": {},
                "legend": {},
                "legend_truncated": False,
                "symbol_key": "..=walk",
            }
        )
        decoded = mcp_mod._decode_action_result(raw, fn="observe_map")
        self.assertFalse(decoded.get("isError", False), decoded)
        payload = json.loads(decoded["content"][0]["text"])
        self.assertEqual(payload["legend"], [])
        self.assertEqual(payload["grid"], [])

        # Lua module & control.lua wiring.
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        map_lua = (mod_dir / "observe_map.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        self.assertIn('require("observe_map")', control_lua)
        self.assertIn("observe_map = function(args)", control_lua)
        for token in (
            "agent.chunk_visibility",
            "agent.find_agent_character",
            "LEGEND_CAP = 60",
            '"??"',
            '"@@"',
            '"oo"',
            'row.visibility = "charted"',
            'row.drop_target = "ground"',
            "build_x_headers",
        ):
            self.assertIn(token, map_lua)

        # Docstring, README, docs, staging, instructions, and skills synced.
        for rel in (
            "factorio-mcp/server.py",
            "factorio-mcp/README.md",
            "docs/architecture.md",
            "docs/factorio-api.md",
            "docs/staging-observe-map.md",
            "player/instructions.md",
            "qa/instructions.md",
            "skill-library/coordinates-and-terrain/SKILL.md",
            "skill-library/setup-mining-drill/SKILL.md",
        ):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("observe_map", text, rel)

    def test_observe_map_tile_counts_and_deprecation_contract(self) -> None:
        """Offline guards for #772: tile_counts, scale grouping, deprecation."""
        mcp_mod = load_server()

        # inspect_terrain remains registered & functional, marked deprecated.
        self.assertIn("inspect_terrain", mcp_mod.ACTION_TOOLS)
        it_tool = next(
            t for t in mcp_mod.TOOLS if t["name"] == "inspect_terrain"
        )
        self.assertTrue(
            it_tool["description"].startswith(
                "(Deprecated — prefer observe_map"
            ),
            it_tool["description"],
        )

        # observe_map documents tile_counts.
        om_tool = next(t for t in mcp_mod.TOOLS if t["name"] == "observe_map")
        self.assertIn("tile_counts", om_tool["description"])

        # SERVER_INSTRUCTIONS groups spatial read tools by scale.
        instr = mcp_mod.SERVER_INSTRUCTIONS
        for token in (
            "Macro",
            "Local 2D",
            "Local structured",
            "Single entity",
            "Pre-build",
            "tile_counts",
            "deprecated inspect_terrain",
        ):
            self.assertIn(token, instr)

        # observe_map.lua tallies charted tiles only, capped at 24.
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        map_lua = (mod_dir / "observe_map.lua").read_text(encoding="utf-8")
        for token in (
            "TILE_COUNTS_CAP = 24",
            "cap_tile_counts",
            "tile_counts = cap_tile_counts(name_counts)",
            'vis_at(tx, ty) ~= "uncharted"',
        ):
            self.assertIn(token, map_lua)
        # Ensure tally occurs after the charted visibility check.
        vis_idx = map_lua.index('vis_at(tx, ty) ~= "uncharted"')
        tally_idx = map_lua.index("name_counts[tname]")
        self.assertGreater(tally_idx, vis_idx)

        # Docs, instructions, and layout skills synced.
        for rel in (
            "docs/staging-observe-map-tile-counts.md",
            "docs/memory.md",
            "docs/factorio-api.md",
            "factorio-mcp/README.md",
            "player/instructions.md",
            "qa/instructions.md",
            "skill-library/coordinates-and-terrain/SKILL.md",
        ):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("tile_counts", text, rel)
            self.assertIn("observe_map", text, rel)

        for rel in (
            "skill-library/belt-lanes-and-splitters/SKILL.md",
            "skill-library/machine-to-machine-feed/SKILL.md",
            "skill-library/fluid-pipe-networks/SKILL.md",
            "skill-library/craft-place-crafting-machine/SKILL.md",
            "skill-library/power-poles-and-steam/SKILL.md",
        ):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("observe_map", text, rel)


class TestMilestoneQuestDag(unittest.TestCase):
    """#813: square-1 quest DAG + #818 AND-semantics pinning + tool routing."""

    def setUp(self) -> None:
        load_server()  # puts factorio-mcp on sys.path (mcp_actions, mcp_milestones)
        import mcp_milestones

        self.ms = mcp_milestones

    def _snap(self, **overrides):
        snap = {
            "ok": True,
            "tick": 42,
            "agent_alive": True,
            "surfaces": ["nauvis"],
            "production": {"nauvis": {}, "all": {}},
            "placed": {"nauvis": {}},
            "victory": False,
        }
        snap.update(overrides)
        return snap

    def test_dag_invariants(self) -> None:
        ms = self.ms
        ms.validate_dag()  # unique ids, valid prereqs, Kahn acyclic
        order = ms._topo_order()
        self.assertEqual(len(order), len(ms.MILESTONES))
        # #813 complaint fixes: steam-power before red-science-start;
        # scale-up gates before the scaled science quests.
        self.assertLess(order.index("steam-power"), order.index("red-science-start"))
        self.assertIn("steam-power", ms.MILESTONE_BY_ID["red-science-start"].prerequisites)
        for gate in ("scale-mining", "scale-iron"):
            self.assertIn(gate, ms.MILESTONE_BY_ID["blue-science-scaled"].prerequisites)
        for gate in ("scale-steel", "scale-iron-2"):
            self.assertIn(gate, ms.MILESTONE_BY_ID["purple-science-scaled"].prerequisites)
        # Parallel branches: four mining quests are spawn-only siblings;
        # the three inner planets branch under space-science independently.
        for qid in ("mine-iron", "mine-copper", "mine-coal", "mine-stone"):
            self.assertEqual(ms.MILESTONE_BY_ID[qid].prerequisites, ("spawn",))
        for qid in ("vulcanus-foundry", "fulgora-em-plant", "gleba-biochamber"):
            self.assertEqual(ms.MILESTONE_BY_ID[qid].prerequisites, ("space-science",))
        # Bite-sized: conjunct groups per quest stay within the plan's shape.
        for m in ms.MILESTONES:
            c = m.check
            groups = sum(bool(g) for g in (
                c.agent_alive, c.produced_all, c.produced_any, c.consumed_all,
                c.fluid_produced_all, c.fluid_produced_any,
                c.placed_all, c.placed_any, c.victory))
            self.assertLessEqual(groups, 3, f"{m.id}: {groups} conjunct groups")

    def test_818_science_produced_and_consumed_pinning(self) -> None:
        """#818 fold-in pin: consumed-without-produced AND vice versa never
        complete any science quest; both together do (docs/milestones.md:57).
        """
        ms = self.ms
        packs = (
            "automation-science-pack", "logistic-science-pack",
            "chemical-science-pack", "production-science-pack",
            "utility-science-pack", "space-science-pack",
            "metallurgic-science-pack", "electromagnetic-science-pack",
            "agricultural-science-pack", "cryogenic-science-pack",
        )

        def rows(pt, ct, pp, cp):
            return {item: {"produced_total": pt, "consumed_total": ct,
                           "produced_per_sec": pp, "consumed_per_sec": cp}
                    for item in packs}

        # Exactly the 11 science quests carry the produced+consumed AND.
        both = {m.id for m in ms.MILESTONES
                if m.check.produced_all and m.check.consumed_all}
        self.assertEqual(both, set(ms.SCIENCE_QUEST_IDS))
        self.assertEqual(len(ms.SCIENCE_QUEST_IDS), 11)

        # Hand-feed fixture (dispatch spec): packs consumed (0.5/s, total
        # 200) with ZERO production must NOT complete any science quest.
        hand_fed = self._snap(
            production={"nauvis": rows(0, 200, 0, 0.5), "all": {}}
        )
        completed, missing, _progress = ms.evaluate_snapshot(hand_fed)
        leaked = ms.SCIENCE_QUEST_IDS & completed
        self.assertEqual(leaked, frozenset(), f"hand-fed completed {leaked}")
        # …and the missing[] diagnostics name the produced gap (#818).
        self.assertTrue(
            any("produced:automation-science-pack" in line
                for line in missing["red-science-start"]),
            missing["red-science-start"],
        )
        # Vice versa: produced (0.5/s, total 200) with ZERO consumption must
        # NOT complete any science quest either.
        produced_only = self._snap(
            production={"nauvis": rows(200, 0, 0.5, 0), "all": {}}
        )
        completed, _missing, _progress = ms.evaluate_snapshot(produced_only)
        self.assertEqual(ms.SCIENCE_QUEST_IDS & completed, frozenset())
        # Positive control: produced AND consumed past the threshold does
        # complete the matching science quest.
        both_ok = self._snap(
            production={"nauvis": rows(10, 10, 0, 0), "all": {}})
        completed, _missing, _progress = ms.evaluate_snapshot(both_ok)
        self.assertIn("red-science-start", completed)
        # Rate-path control: 0.4/s produced AND consumed completes scaled
        # (with the 2-lab placement conjunct satisfied; #873 raised the
        # red-science-scaled rate leg 0.25 → 0.4, rate-only).
        rate_ok = self._snap(
            placed={"nauvis": {"lab": 2}},
            production={"nauvis": rows(0, 0, 0.4, 0.4), "all": {}})
        completed, _missing, _progress = ms.evaluate_snapshot(rate_ok)
        self.assertIn("red-science-scaled", completed)
        # red-science-start summary must state the minimal production-line
        # requirement explicitly (SIGNOFF must-know #3).
        summary = ms.MILESTONE_BY_ID["red-science-start"].summary
        self.assertIn("production line", summary)
        self.assertIn("#818", summary)

    def test_873_rate_only_and_peak_latching(self) -> None:
        """#873: rate-only switches + peak_1m latch semantics (plan PR #874).

        Derived from mcp_milestones exports (zero hardcoded counts — #885
        lesson): every flow requirement is rate-only or total-only (no
        OR-total fallback); circuit-mall stays total-only; the scaled
        science quests keep the #818 produced+consumed AND per direction
        (effective = max(live, peak)); a latched peak passes a backed-up
        belt; lifetime totals alone never sneak through; the total-only
        bootstrap quests are unchanged.
        """
        ms = self.ms

        def flow_reqs(m):
            return (
                *m.check.produced_all,
                *m.check.produced_any,
                *m.check.consumed_all,
            )

        # Contract shape: every flow requirement is rate-only (min_per_sec
        # > 0, min_total == 0) or total-only — never a mixed OR fallback.
        rate_only_ids = set()
        for m in ms.MILESTONES:
            for req in flow_reqs(m):
                if req.min_per_sec > 0:
                    self.assertEqual(
                        req.min_total, 0, f"{m.id}: OR-total fallback left"
                    )
                    rate_only_ids.add(m.id)
                else:
                    self.assertGreater(req.min_total, 0, m.id)
        # Switched quests advertise rate-only in their summary text.
        for qid in rate_only_ids:
            self.assertNotIn("total", ms.MILESTONE_BY_ID[qid].summary, qid)
        # circuit-mall (#875 belt-mall-style bootstrap island) stays
        # total-only: no rate leg; no rate-only assertion for it.
        self.assertNotIn("circuit-mall", rate_only_ids)
        cm = ms.MILESTONE_BY_ID["circuit-mall"].check.produced_all[0]
        self.assertEqual(cm.min_per_sec, 0.0)
        self.assertGreater(cm.min_total, 0)
        # #818 AND legs survive the per-direction max(per, peak): every
        # scaled-science quest (all but the total-only red-science-start)
        # keeps produced AND consumed rate legs.
        for qid in ms.SCIENCE_QUEST_IDS:
            m = ms.MILESTONE_BY_ID[qid]
            if qid == "red-science-start":
                self.assertNotIn(qid, rate_only_ids)
                continue
            self.assertIn(qid, rate_only_ids, qid)
            self.assertTrue(m.check.produced_all and m.check.consumed_all)
            for req in (*m.check.produced_all, *m.check.consumed_all):
                self.assertGreater(req.min_per_sec, 0.0, qid)

        # --- behavior: lifetime totals never sneak past a switched quest ---
        big = {
            item: {
                "produced_total": 5000, "consumed_total": 5000,
                "produced_per_sec": 0, "consumed_per_sec": 0,
            }
            for item in (
                "iron-plate", "copper-plate", "steel-plate",
                "electronic-circuit", "advanced-circuit",
                "processing-unit", "automation-science-pack",
                "logistic-science-pack", "chemical-science-pack",
                "production-science-pack", "utility-science-pack",
                "space-science-pack",
            )
        }
        # iron-smelt-line with furnaces placed still fails on the rate leg.
        totals_only = self._snap(
            placed={"nauvis": {"stone-furnace": 4}},
            production={"nauvis": big, "all": {}},
        )
        completed, _missing, _progress = ms.evaluate_snapshot(totals_only)
        for qid in ("iron-smelt-line", "scale-iron", "green-circuits",
                    "steel-smelting", "red-science-scaled",
                    "green-science-scaled"):
            self.assertNotIn(qid, completed, f"{qid} completed on totals")

        # --- behavior: a latched peak passes a backed-up (zero live) belt ---
        latched = self._snap(
            placed={"nauvis": {"stone-furnace": 4}},
            production={"nauvis": {"iron-plate": {
                "produced_total": 10, "consumed_total": 0,
                "produced_per_sec": 0, "consumed_per_sec": 0,
                "peak_produced_per_sec": 1.0, "peak_consumed_per_sec": 0,
            }}, "all": {}},
        )
        completed, _missing, progress = ms.evaluate_snapshot(latched)
        self.assertIn("iron-smelt-line", completed)
        self.assertEqual(progress["iron-smelt-line"], 1.0)

        # --- behavior: #818 AND per direction with peaks ---
        def pack_rows(p_peak, c_peak, p_live=0.0, c_live=0.0):
            row = {
                "produced_total": 0, "consumed_total": 0,
                "produced_per_sec": p_live, "consumed_per_sec": c_live,
                "peak_produced_per_sec": p_peak,
                "peak_consumed_per_sec": c_peak,
            }
            return {"automation-science-pack": dict(row)}

        both_latched = self._snap(
            placed={"nauvis": {"lab": 2}},
            production={"nauvis": pack_rows(0.4, 0.4), "all": {}},
        )
        completed, _missing, _progress = ms.evaluate_snapshot(both_latched)
        self.assertIn("red-science-scaled", completed)
        # Produced latched only → consumed leg fails (AND preserved).
        prod_peak_only = self._snap(
            placed={"nauvis": {"lab": 2}},
            production={"nauvis": pack_rows(0.4, 0.0), "all": {}},
        )
        completed, _missing, _progress = ms.evaluate_snapshot(prod_peak_only)
        self.assertNotIn("red-science-scaled", completed)
        # Mixed live+peak per direction also completes (max is per-direction).
        mixed = self._snap(
            placed={"nauvis": {"lab": 2}},
            production={"nauvis": pack_rows(0.0, 0.4, p_live=0.4), "all": {}},
        )
        completed, _missing, _progress = ms.evaluate_snapshot(mixed)
        self.assertIn("red-science-scaled", completed)

        # --- missing[] peak suffix is display-only ---
        gapped = self._snap(
            placed={"nauvis": {"stone-furnace": 4}},
            production={"nauvis": {"iron-plate": {
                "produced_total": 0, "consumed_total": 0,
                "produced_per_sec": 0.5, "consumed_per_sec": 0,
                "peak_produced_per_sec": 0.8, "peak_consumed_per_sec": 0,
            }}, "all": {}},
        )
        _completed, missing, _progress = ms.evaluate_snapshot(gapped)
        lines = [
            line for line in missing["iron-smelt-line"]
            if line.startswith("produced:iron-plate")
        ]
        self.assertTrue(lines, missing["iron-smelt-line"])
        self.assertIn("(peak", lines[0])
        # peak <= live → concise format, no suffix.
        flat = self._snap(
            placed={"nauvis": {"stone-furnace": 4}},
            production={"nauvis": {"iron-plate": {
                "produced_total": 0, "consumed_total": 0,
                "produced_per_sec": 0.5, "consumed_per_sec": 0,
                "peak_produced_per_sec": 0.5, "peak_consumed_per_sec": 0,
            }}, "all": {}},
        )
        _completed, missing, _progress = ms.evaluate_snapshot(flat)
        lines = [
            line for line in missing["iron-smelt-line"]
            if line.startswith("produced:iron-plate")
        ]
        self.assertTrue(lines, missing["iron-smelt-line"])
        self.assertNotIn("(peak", lines[0])

        # --- total-only bootstrap quests unchanged (pass on totals) ---
        bootstrap = self._snap(
            placed={"nauvis": {
                "burner-mining-drill": 4, "stone-furnace": 4,
                "assembling-machine-1": 2, "iron-chest": 2, "inserter": 3,
            }},
            production={"nauvis": {
                "iron-plate": {
                    "produced_total": 50, "consumed_total": 0,
                    "produced_per_sec": 0, "consumed_per_sec": 0,
                },
                "transport-belt": {
                    "produced_total": 50, "consumed_total": 0,
                    "produced_per_sec": 0, "consumed_per_sec": 0,
                },
                "automation-science-pack": {
                    "produced_total": 10, "consumed_total": 10,
                    "produced_per_sec": 0, "consumed_per_sec": 0,
                },
            }, "all": {}},
            placed_connected={"nauvis": {"assembling-machine-1": 2}},
        )
        completed, _missing, _progress = ms.evaluate_snapshot(bootstrap)
        for qid in ("smelt-iron", "belt-mall", "red-science-start"):
            self.assertIn(qid, completed, qid)
        # circuit-mall: island short + zero circuit flow → NOT done.
        self.assertNotIn("circuit-mall", completed)

    def test_mall_milestones_require_wired_assemblers(self) -> None:
        """Unpowered dry-grid rows must not complete belt-mall or circuit-mall."""
        ms = self.ms
        dry_grid = self._snap(
            placed={"nauvis": {
                "assembling-machine-1": 4, "wooden-chest": 4,
                "burner-inserter": 6,
            }},
            placed_connected={"nauvis": {}},
            production={"nauvis": {
                "transport-belt": {"produced_total": 50},
                "electronic-circuit": {"produced_total": 50},
            }, "all": {}},
        )
        done_dry, missing_dry, _ = ms.evaluate_snapshot(dry_grid)
        self.assertNotIn("belt-mall", done_dry)
        self.assertNotIn("circuit-mall", done_dry)
        self.assertTrue(
            any("wired assemblers" in m for m in missing_dry["belt-mall"]),
            missing_dry["belt-mall"],
        )
        self.assertTrue(
            any("wired assemblers" in m for m in missing_dry["circuit-mall"]),
            missing_dry["circuit-mall"],
        )
        wired = dict(dry_grid)
        wired["placed_connected"] = {"nauvis": {"assembling-machine-1": 4}}
        done_wired, _, _ = ms.evaluate_snapshot(wired)
        self.assertIn("belt-mall", done_wired)
        self.assertIn("circuit-mall", done_wired)

    def test_882_working_setup_tightening(self) -> None:
        """#882: 9 tightened gates need a working setup, not bare placement.

        Bare placement (entities placed, no wired/armed/fluid proof) fails
        with non-empty missing[]; a working snapshot completes; the
        nuclear-power leaf carries its metadata; electric-mining and
        scale-mining need powered belt-fed drills (#866; #889 closed);
        power-expansion steam needs belt-inserter-fed boilers (#870).
        """
        ms = self.ms

        def fluid_row(produced_total: int = 0) -> dict:
            return {
                "produced_total": produced_total, "consumed_total": 0,
                "produced_per_sec": 0, "consumed_per_sec": 0,
            }

        def snap(**overrides) -> dict:
            base = {
                "ok": True, "tick": 1, "agent_alive": True,
                "surfaces": ["nauvis", "vulcanus", "fulgora", "gleba",
                             "aquilo"],
                "production": {}, "placed": {},
                "fluid_production": {}, "placed_connected": {},
                "placed_armed": {}, "victory": False,
            }
            base.update(overrides)
            return base

        # --- the 9 tightened quests each carry a working-setup conjunct ---
        tightened = (
            "steam-power", "defense", "power-expansion", "oil-processing",
            "vulcanus-foundry", "fulgora-em-plant", "gleba-biochamber",
            "aquilo-cryo-plant", "fusion-power",
        )
        for qid in tightened:
            c = ms.MILESTONE_BY_ID[qid].check
            reqs = [*c.placed_all]
            for alt in c.placed_any:
                reqs.extend(alt)
            self.assertTrue(
                c.fluid_produced_all or c.fluid_produced_any
                or c.produced_all
                or any(r.connected or r.armed for r in reqs),
                f"{qid}: no working-setup conjunct",
            )

        # --- bare placement fails with named missing[] lines ---
        bare_steam = snap(
            placed={"nauvis": {"offshore-pump": 1, "boiler": 1,
                               "steam-engine": 1, "small-electric-pole": 1}},
        )
        completed, missing, _p = ms.evaluate_snapshot(bare_steam)
        self.assertNotIn("steam-power", completed)
        self.assertTrue(
            any("fluid_produced:steam" in line for line in missing["steam-power"]),
            missing["steam-power"],
        )
        self.assertTrue(
            any("placed:wired steam-engine" in line
                for line in missing["steam-power"]),
            missing["steam-power"],
        )
        bare_defense = snap(placed={
            "nauvis": {"stone-wall": 10, "gun-turret": 4},
        })
        completed, missing, _p = ms.evaluate_snapshot(bare_defense)
        self.assertNotIn("defense", completed)
        self.assertTrue(
            any("placed:armed/powered turrets" in line
                for line in missing["defense"]),
            missing["defense"],
        )
        bare_oil = snap(placed={"nauvis": {
            "pumpjack": 1, "oil-refinery": 1, "chemical-plant": 2,
        }})
        completed, missing, _p = ms.evaluate_snapshot(bare_oil)
        self.assertNotIn("oil-processing", completed)
        self.assertTrue(
            any("fluid_produced:petroleum-gas" in line
                for line in missing["oil-processing"]),
            missing["oil-processing"],
        )
        bare_nuclear = snap(placed={"nauvis": {
            "nuclear-reactor": 1, "heat-exchanger": 1, "steam-turbine": 1,
        }})
        completed, missing, _p = ms.evaluate_snapshot(bare_nuclear)
        self.assertNotIn("nuclear-power", completed)
        self.assertTrue(
            any("produced:uranium-fuel-cell" in line
                for line in missing["nuclear-power"]),
            missing["nuclear-power"],
        )
        # T5: bare (even wired) foundry without molten output fails.
        bare_vulcanus = snap(placed_connected={"vulcanus": {"foundry": 1}})
        completed, missing, _p = ms.evaluate_snapshot(bare_vulcanus)
        self.assertNotIn("vulcanus-foundry", completed)
        self.assertTrue(missing["vulcanus-foundry"])
        # Older mod builds (no new sections at all) read as zero, never raise.
        legacy = {"ok": True, "tick": 1, "agent_alive": True,
                  "surfaces": ["nauvis"], "production": {}, "placed": {},
                  "victory": False}
        completed, _missing, _p = ms.evaluate_snapshot(legacy)
        for qid in tightened + ("nuclear-power",):
            self.assertNotIn(qid, completed, qid)

        # --- working snapshots complete ---
        steam_ok = snap(
            placed={"nauvis": {"offshore-pump": 1, "boiler": 1,
                               "small-electric-pole": 1}},
            placed_connected={"nauvis": {"steam-engine": 1}},
            fluid_production={"nauvis": {"steam": fluid_row(10)}, "all": {}},
        )
        completed, _missing, _p = ms.evaluate_snapshot(steam_ok)
        self.assertIn("steam-power", completed)
        defense_ok = snap(
            placed={"nauvis": {"stone-wall": 10}},
            placed_armed={"nauvis": {"gun-turret": 2, "laser-turret": 1,
                                     "flamethrower-turret": 1}},
        )
        completed, _missing, _p = ms.evaluate_snapshot(defense_ok)
        self.assertIn("defense", completed)
        # Armed counts OR across turret names (4 = 2+1+1 or any combo).
        defense_ok2 = snap(
            placed={"nauvis": {"stone-wall": 10}},
            placed_armed={"nauvis": {"gun-turret": 4}},
        )
        completed, _missing, _p = ms.evaluate_snapshot(defense_ok2)
        self.assertIn("defense", completed)
        oil_ok = snap(
            placed={"nauvis": {"pumpjack": 1, "oil-refinery": 1,
                               "chemical-plant": 2}},
            fluid_production={"nauvis": {"petroleum-gas": fluid_row(100)},
                              "all": {}},
        )
        completed, _missing, _p = ms.evaluate_snapshot(oil_ok)
        self.assertIn("oil-processing", completed)
        # 99 petroleum gas is NOT enough (total leg is a real threshold).
        oil_short = snap(
            placed={"nauvis": {"pumpjack": 1, "oil-refinery": 1,
                               "chemical-plant": 2}},
            fluid_production={"nauvis": {"petroleum-gas": fluid_row(99)},
                              "all": {}},
        )
        completed, _missing, _p = ms.evaluate_snapshot(oil_short)
        self.assertNotIn("oil-processing", completed)
        # power-expansion leg 1 (#870): 4 bare boilers fail; 4 belt-fed
        # boilers + 8 wired steam-engines pass.
        power_bare = snap(
            placed={"nauvis": {"boiler": 4}},
            placed_from_belt_inserter={"nauvis": {"boiler": 0}},
            placed_connected={"nauvis": {"steam-engine": 8}},
        )
        completed, missing, _p = ms.evaluate_snapshot(power_bare)
        self.assertNotIn("power-expansion", completed)
        self.assertTrue(
            any(
                "placed_from_belt_inserter:belt-fed boilers 0/4" in m
                for m in missing["power-expansion"]
            ),
            missing["power-expansion"],
        )
        power_ok = snap(
            placed_from_belt_inserter={"nauvis": {"boiler": 4}},
            placed_connected={"nauvis": {"steam-engine": 8}},
        )
        completed, _missing, _p = ms.evaluate_snapshot(power_ok)
        self.assertIn("power-expansion", completed)
        # Solar & nuclear alternatives still pass independently.
        solar_ok = snap(placed_connected={"nauvis": {"solar-panel": 20}})
        completed, _missing, _p = ms.evaluate_snapshot(solar_ok)
        self.assertIn("power-expansion", completed)
        nuc_alt_ok = snap(
            placed={"nauvis": {"nuclear-reactor": 1}},
            placed_connected={"nauvis": {"steam-turbine": 1}},
        )
        completed, _missing, _p = ms.evaluate_snapshot(nuc_alt_ok)
        self.assertIn("power-expansion", completed)
        # nuclear-power: reactor + heat exchanger + wired turbine + fuel
        # cell produced + steam produced.
        nuclear_ok = snap(
            placed={"nauvis": {"nuclear-reactor": 1, "heat-exchanger": 1}},
            placed_connected={"nauvis": {"steam-turbine": 1}},
            production={"nauvis": {"uranium-fuel-cell": {
                "produced_total": 1, "consumed_total": 0,
                "produced_per_sec": 0, "consumed_per_sec": 0}}, "all": {}},
            fluid_production={"nauvis": {"steam": fluid_row(100)}, "all": {}},
        )
        completed, missing, _p = ms.evaluate_snapshot(nuclear_ok)
        self.assertIn("nuclear-power", completed, missing.get("nuclear-power"))
        # vulcanus-foundry: wired foundry + molten-iron OR molten-copper.
        vulcanus_ok = snap(
            placed_connected={"vulcanus": {"foundry": 1}},
            fluid_production={"vulcanus": {"molten-copper": fluid_row(10)},
                              "all": {}},
        )
        completed, missing, _p = ms.evaluate_snapshot(vulcanus_ok)
        self.assertIn("vulcanus-foundry", completed,
                      missing.get("vulcanus-foundry"))
        # aquilo-cryo-plant: wired cryo plant + 10 heat pipes + hot output.
        aquilo_ok = snap(
            placed={"aquilo": {"heat-pipe": 10}},
            placed_connected={"aquilo": {"cryogenic-plant": 1}},
            fluid_production={"aquilo": {"fluoroketone-hot": fluid_row(10)},
                              "all": {}},
        )
        completed, missing, _p = ms.evaluate_snapshot(aquilo_ok)
        self.assertIn("aquilo-cryo-plant", completed,
                      missing.get("aquilo-cryo-plant"))
        # fusion-power: reactor placed + generator wired + plasma produced.
        fusion_ok = snap(
            placed={"nauvis": {"fusion-reactor": 1}},
            placed_connected={"nauvis": {"fusion-generator": 1}},
            fluid_production={"nauvis": {"fusion-plasma": fluid_row(10)},
                              "all": {}},
        )
        completed, missing, _p = ms.evaluate_snapshot(fusion_ok)
        self.assertIn("fusion-power", completed, missing.get("fusion-power"))

        # --- nuclear-power leaf metadata (wiki-verified route in hint) ---
        nuclear = ms.MILESTONE_BY_ID["nuclear-power"]
        self.assertEqual(nuclear.tier, 4)
        self.assertTrue(nuclear.optional)
        self.assertEqual(nuclear.prerequisites, ("blue-science-scaled",))
        self.assertTrue(nuclear.hint.strip())
        hint = nuclear.hint.lower()
        # Audit blocker: the hint must carry the verified chain — sulfuric
        # acid fed to the electric drill, centrifuge U-235/U-238, assembled
        # fuel cells (NOT mined uranium, NOT a uranium-fuel hand-craft).
        self.assertIn("sulfuric acid", hint)
        self.assertIn("centrifuge", hint)
        self.assertIn("uranium fuel cell", hint)

        # --- scale-mining: powered belt-fed drills (#866; #889 closed) ---
        sm = ms.MILESTONE_BY_ID["scale-mining"].check
        self.assertTrue(sm.placed_all)
        self.assertFalse(sm.produced_all or sm.produced_any)
        self.assertFalse(sm.fluid_produced_all or sm.fluid_produced_any)
        for r in sm.placed_all:
            self.assertTrue(r.belt_fed)
            self.assertEqual(r.min_count, 10)
            self.assertFalse(
                r.connected or r.armed or r.belt_inserter_fed
            )

    def test_evaluator_primitives(self) -> None:
        ms = self.ms
        # placed_all: fail below threshold; partial progress + missing shape.
        snap = self._snap(placed={"nauvis": {"stone-furnace": 4}})
        completed, missing, progress = ms.evaluate_snapshot(snap)
        # steam-power needs offshore-pump+boiler+steam-engine+pole; the
        # fixture only has furnaces → NOT completed.
        self.assertNotIn("steam-power", completed)
        self.assertTrue(any("placed:boiler 0/1" in m for m in missing["steam-power"]))
        # placed_any alternatives: the wired-solar path completes
        # power-expansion (#882: solar panels count via placed_connected).
        snap = self._snap(
            placed_connected={"nauvis": {"solar-panel": 20}}
        )
        completed, _missing, _progress = ms.evaluate_snapshot(snap)
        self.assertIn("power-expansion", completed)
        # Bare solar placement no longer completes (#882 tightening).
        snap = self._snap(placed={"nauvis": {"solar-panel": 20}})
        completed, _missing, _progress = ms.evaluate_snapshot(snap)
        self.assertNotIn("power-expansion", completed)
        # #873 rate-only switches: rate-only pass with zero total (1.0/s
        # iron-plate — the new iron-smelt-line leg); total-only can NEVER
        # complete a switched quest. Both still need furnaces placed —
        # flow alone never completes iron-smelt-line.
        rate_pass = self._snap(
            production={"nauvis": {"iron-plate": {
                "produced_total": 0, "consumed_total": 0,
                "produced_per_sec": 1.0, "consumed_per_sec": 0}}, "all": {}}
        )
        completed, _missing, _progress = ms.evaluate_snapshot(rate_pass)
        self.assertNotIn("iron-smelt-line", completed)
        total_pass = self._snap(
            production={"nauvis": {"iron-plate": {
                "produced_total": 100, "consumed_total": 0,
                "produced_per_sec": 0, "consumed_per_sec": 0}}, "all": {}}
        )
        completed, _missing, _progress = ms.evaluate_snapshot(total_pass)
        self.assertNotIn("iron-smelt-line", completed)  # rate-only + no furnaces
        # Placed+flow combined: furnaces placed AND iron rate 1.0/s → done.
        combined = self._snap(
            placed={"nauvis": {"stone-furnace": 4}},
            production={"nauvis": {"iron-plate": {
                "produced_total": 100, "consumed_total": 0,
                "produced_per_sec": 1.0, "consumed_per_sec": 0}}, "all": {}},
        )
        completed, _missing, progress = ms.evaluate_snapshot(combined)
        self.assertIn("iron-smelt-line", completed)
        self.assertEqual(progress["iron-smelt-line"], 1.0)
        # Progress fraction + missing[] shape for a partial quest (#866).
        bare = self._snap(
            placed={"nauvis": {"electric-mining-drill": 4}},
            placed_to_belt={"nauvis": {"electric-mining-drill": 0}},
        )
        completed, missing, progress = ms.evaluate_snapshot(bare)
        self.assertNotIn("electric-mining", completed)
        self.assertEqual(progress["electric-mining"], 0.0)
        self.assertTrue(
            any(
                "placed_to_belt:powered electric drills dropping onto a belt 0/4"
                in m
                for m in missing["electric-mining"]
            )
        )
        partial = self._snap(
            placed_to_belt={"nauvis": {"electric-mining-drill": 3}}
        )
        _completed, missing, progress = ms.evaluate_snapshot(partial)
        self.assertTrue(
            any(
                "placed_to_belt:powered electric drills dropping onto a belt 3/4"
                in m
                for m in missing["electric-mining"]
            )
        )
        self.assertAlmostEqual(progress["electric-mining"], 0.75)
        belt_done = self._snap(
            placed_to_belt={"nauvis": {"electric-mining-drill": 4}}
        )
        completed, _missing, _progress = ms.evaluate_snapshot(belt_done)
        self.assertIn("electric-mining", completed)
        self.assertNotIn("scale-mining", completed)
        scale_done = self._snap(
            placed_to_belt={"nauvis": {"electric-mining-drill": 10}}
        )
        completed, _missing, _progress = ms.evaluate_snapshot(scale_done)
        self.assertIn("scale-mining", completed)
        # Missing surface (planet not discovered) reads as zero, never raises.
        _completed, missing, _progress = ms.evaluate_snapshot(
            self._snap(placed={}, production={})
        )
        self.assertTrue(missing["vulcanus-foundry"])

    def test_recommended_sticky_and_graph_helpers(self) -> None:
        ms = self.ms
        avail = {"mine-iron", "mine-copper", "mine-coal", "mine-stone"}
        # Sticky: the partially started quest wins over fresh siblings.
        progress = {"mine-iron": 0.75, "mine-copper": 0.0, "mine-coal": 0.0,
                    "mine-stone": 0.0}
        self.assertEqual(ms.recommended_milestone(avail, progress), "mine-iron")
        # Tier order beats progress across tiers.
        progress2 = {"mine-iron": 0.1, "steam-power": 0.9}
        self.assertEqual(
            ms.recommended_milestone({"mine-iron", "steam-power"}, progress2),
            "mine-iron",
        )
        # Optional fallback: only optional available → it is recommended.
        self.assertEqual(
            ms.recommended_milestone({"defense"}, {"defense": 0.0}), "defense"
        )
        self.assertIsNone(ms.recommended_milestone(set(), {}))
        # available_milestones excludes completed; status_of covers all three.
        completed = frozenset({"spawn"})
        self.assertNotIn("spawn", ms.available_milestones(completed))
        self.assertIn("mine-iron", ms.available_milestones(completed))
        self.assertEqual(ms.status_of("spawn", completed), "done")
        self.assertEqual(ms.status_of("mine-iron", completed), "available")
        self.assertEqual(ms.status_of("steam-power", completed), "locked")
        # path_to: ordered remaining chain ends at the target; completed
        # targets → empty; unknown raises KeyError.
        chain = ms.path_to("blue-science-scaled", completed)
        self.assertEqual(chain[-1], "blue-science-scaled")
        self.assertIn("iron-smelt-line", chain)
        self.assertIn("scale-iron", chain)
        self.assertNotIn("spawn", chain)
        self.assertEqual(
            ms.path_to("spawn", frozenset({"spawn"})), []
        )
        with self.assertRaises(KeyError):
            ms.path_to("no-such-quest", completed)
        # unlocks_of: forward edges of spawn include the four mining quests.
        self.assertEqual(
            set(ms.unlocks_of("spawn")),
            {"mine-iron", "mine-copper", "mine-coal", "mine-stone"},
        )
        smelt_iron = ms.MILESTONE_BY_ID["smelt-iron"]
        self.assertEqual(
            smelt_iron.check.produced_all[0].min_total,
            50,
        )
        self.assertEqual(
            [(r.entities, r.min_count) for r in smelt_iron.check.placed_all],
            [(ms.ALL_DRILL_NAMES, 4), (ms.FURNACE_NAMES, 4)],
        )
        # 50 plates alone (without 4+ drills and 4+ furnaces) must NOT pass smelt-iron.
        only_plates_done, _, _ = ms.evaluate_snapshot({
            "agent_alive": True,
            "production": {"nauvis": {
                "iron-ore": {"produced_total": 60},
                "iron-plate": {"produced_total": 50},
            }},
            "placed": {"nauvis": {"burner-mining-drill": 1, "stone-furnace": 1}},
        })
        self.assertNotIn("smelt-iron", only_plates_done)
        scaled_burner_done, _, _ = ms.evaluate_snapshot({
            "agent_alive": True,
            "production": {"nauvis": {
                "iron-ore": {"produced_total": 60},
                "iron-plate": {"produced_total": 50},
            }},
            "placed": {"nauvis": {"burner-mining-drill": 4, "stone-furnace": 4}},
        })
        self.assertIn("smelt-iron", scaled_burner_done)
        # Partial shortfall (4 drills, only 3 furnaces) must NOT pass.
        partial_done, _, _ = ms.evaluate_snapshot({
            "agent_alive": True,
            "production": {"nauvis": {
                "iron-ore": {"produced_total": 60},
                "iron-plate": {"produced_total": 50},
            }},
            "placed": {"nauvis": {"burner-mining-drill": 4, "stone-furnace": 3}},
        })
        self.assertNotIn("smelt-iron", partial_done)
        # Upgraded tiers (electric drills + steel furnaces) keep smelt-iron satisfied.
        upgraded_done, _, _ = ms.evaluate_snapshot({
            "agent_alive": True,
            "production": {"nauvis": {
                "iron-ore": {"produced_total": 60},
                "iron-plate": {"produced_total": 50},
            }},
            "placed": {"nauvis": {"electric-mining-drill": 4, "steel-furnace": 4}},
        })
        self.assertIn("smelt-iron", upgraded_done)
        self.assertNotIn("first-assemblers", ms.MILESTONE_BY_ID)
        self.assertIn("belt-mall", ms.MILESTONE_BY_ID)
        self.assertIn("circuit-mall", ms.MILESTONE_BY_ID)
        self.assertIn("belt-mall", ms.path_to("circuit-mall", set()))
        self.assertIn("circuit-mall", ms.path_to("iron-smelt-line", set()))
        self.assertIn("circuit-mall", ms.path_to("copper-smelt-line", set()))
        for quest in ms.MILESTONES:
            self.assertTrue(
                isinstance(quest.hint, str) and quest.hint.strip(),
                f"{quest.id} missing non-empty hint",
            )
        # snapshot_request_args covers every DAG item/entity/fluid/surface
        # (#882/#866: flagged placed reqs route to belt_fed_entities /
        # connected_entities / armed_turrets; fluid reqs route to fluids).
        req = ms.snapshot_request_args()
        items = {r.item for m in ms.MILESTONES
                 for r in (*m.check.produced_all, *m.check.produced_any,
                           *m.check.consumed_all)}
        fluids = {r.item for m in ms.MILESTONES
                  for r in (*m.check.fluid_produced_all,
                            *m.check.fluid_produced_any)}
        entities: set[str] = set()
        connected: set[str] = set()
        armed: set[str] = set()
        belt_fed: set[str] = set()
        belt_ins_fed: set[str] = set()
        for m in ms.MILESTONES:
            reqs = [*m.check.placed_all]
            for alt in m.check.placed_any:
                reqs.extend(alt)
            for r in reqs:
                if r.belt_fed:
                    belt_fed.update(r.entities)
                elif r.belt_inserter_fed:
                    belt_ins_fed.update(r.entities)
                elif r.armed:
                    armed.update(r.entities)
                elif r.connected:
                    connected.update(r.entities)
                else:
                    entities.update(r.entities)
        surfaces = {m.surface for m in ms.MILESTONES}
        self.assertEqual(set(req["items"]), items)
        self.assertEqual(set(req["entities"]), entities)
        self.assertEqual(set(req["fluids"]), fluids)
        self.assertEqual(set(req["connected_entities"]), connected)
        self.assertEqual(set(req["armed_turrets"]), armed)
        self.assertEqual(set(req["belt_fed_entities"]), belt_fed)
        self.assertEqual(
            req["belt_fed_entities"],
            ["big-mining-drill", "electric-mining-drill"],
        )
        self.assertEqual(set(req["belt_inserter_fed_entities"]), belt_ins_fed)
        self.assertEqual(req["belt_inserter_fed_entities"], ["boiler"])
        self.assertEqual(set(req["surfaces"]), surfaces)
        # Every listed name is a sorted unique list (mod normalize mirror).
        for key in ("items", "entities", "fluids", "connected_entities",
                    "armed_turrets", "belt_fed_entities",
                    "belt_inserter_fed_entities", "surfaces"):
            self.assertEqual(req[key], sorted(set(req[key])), key)

    def test_get_milestones_tool_schema(self) -> None:
        mod = load_server()
        tools = {t["name"]: t for t in mod.TOOLS}
        self.assertIn("get_milestones", tools)
        schema = tools["get_milestones"]["inputSchema"]
        self.assertFalse(schema.get("additionalProperties", True))
        props = schema["properties"]
        self.assertEqual(
            set(props), {"id", "filter", "path_to", "include_optional"}
        )
        self.assertEqual(props["filter"]["enum"],
                         ["available", "done", "locked", "all"])
        self.assertNotIn("required", schema)  # all optional; default browse
        self.assertTrue(tools["get_milestones"]["annotations"]["readOnlyHint"])
        self.assertTrue(tools["get_milestones"]["annotations"]["idempotentHint"])
        # Discoverable in the instructions + tool order SoT.
        self.assertIn("get_milestones", mod.SERVER_INSTRUCTIONS)

    def test_get_milestones_tool_routing(self) -> None:
        mod = load_server()
        import mcp_actions

        snap = {
            "ok": True,
            "tick": 99,
            "agent_alive": True,
            "surfaces": ["nauvis"],
            "production": {
                "nauvis": {
                    "iron-ore": {
                        "produced_total": 10, "consumed_total": 0,
                        "produced_per_sec": 0, "consumed_per_sec": 0,
                    }
                },
                "all": {},
            },
            "placed": {"nauvis": {}},
            "victory": False,
        }
        captured: list[tuple[str, str]] = []

        def fake_remote(fn, args_json):
            captured.append((fn, args_json))
            return json.dumps(snap, separators=(",", ":"))

        with mock.patch.object(mcp_actions, "remote_call_with_args", fake_remote):
            # Browse default: available quests; spawn+mine-iron done.
            res = mod._call_milestones_tool({})
            self.assertFalse(res.get("isError", False), res)
            body = json.loads(res["content"][0]["text"])
            self.assertTrue(body["ok"])
            self.assertEqual(body["tick"], 99)
            self.assertEqual(body["summary"]["done"], 2)
            ids = {row["id"] for row in body["milestones"]}
            self.assertEqual(
                ids, {"mine-copper", "mine-coal", "mine-stone", "smelt-iron"}
            )
            self.assertTrue(body["recommended"])
            for row in body["milestones"]:
                self.assertEqual(row["status"], "available")
                self.assertTrue(isinstance(row.get("hint"), str) and row["hint"].strip())
                self.assertIn("progress", row)
                self.assertIn("missing", row)
            # The mod remote receives the DAG-derived request, not quest names.
            self.assertEqual(len(captured), 1)
            fn, args_json = captured[0]
            self.assertEqual(fn, "milestone_snapshot")
            import mcp_milestones as ms_mod

            self.assertEqual(
                json.loads(args_json), ms_mod.snapshot_request_args()
            )
            # done rows omit progress/missing.
            res = mod._call_milestones_tool({"filter": "done"})
            body = json.loads(res["content"][0]["text"])
            self.assertEqual({r["id"] for r in body["milestones"]},
                             {"spawn", "mine-iron"})
            for row in body["milestones"]:
                self.assertNotIn("progress", row)
                self.assertNotIn("missing", row)
            # include_optional=false drops optional side-quests in browse.
            res = mod._call_milestones_tool(
                {"filter": "all", "include_optional": False}
            )
            body = json.loads(res["content"][0]["text"])
            self.assertNotIn("defense", {r["id"] for r in body["milestones"]})
            # id mode: detail row; unknown → isError.
            res = mod._call_milestones_tool({"id": "steam-power"})
            body = json.loads(res["content"][0]["text"])
            row = body["milestones"][0]
            self.assertEqual(row["id"], "steam-power")
            self.assertEqual(row["status"], "locked")
            self.assertIn("progress", row)
            self.assertIn("missing", row)
            res = mod._call_milestones_tool({"id": "no-such-quest"})
            self.assertTrue(res.get("isError", False))
            self.assertEqual(res["content"][0]["text"], "unknown milestone")
            # path_to mode: ordered chain ending at the target.
            res = mod._call_milestones_tool({"path_to": "blue-science-scaled"})
            body = json.loads(res["content"][0]["text"])
            self.assertEqual(body["path_to"], "blue-science-scaled")
            self.assertFalse(body["already_done"])
            chain_ids = [r["id"] for r in body["milestones"]]
            self.assertEqual(chain_ids[-1], "blue-science-scaled")
            self.assertIn("iron-smelt-line", chain_ids)
            self.assertIn("scale-iron", chain_ids)
            # Mutual exclusion + bad filter + unknown key.
            for args, want in (
                ({"id": "spawn", "filter": "all"}, "bad arguments"),
                ({"path_to": "spawn", "filter": "all"}, "bad arguments"),
                ({"filter": "bogus"}, "bad arguments"),
                ({"bogus": 1}, mod.ERR_ARGS),
            ):
                res = mod._call_milestones_tool(args)
                self.assertTrue(res.get("isError", False), (args, res))
                self.assertEqual(res["content"][0]["text"], want, args)

    def test_milestone_snapshot_lua_contract(self) -> None:
        """Static guards: read-only snapshot; no spawn; force player; pcall."""
        import re

        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        lua = (mod_dir / "milestone_snapshot.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")

        # Never spawns: only the storage+find read; no create_entity.
        self.assertIn("find_agent_character", lua)
        self.assertNotIn("create_entity", lua)
        # force player for placed counts (util.resolve_force is the shared
        # pattern); ghosts excluded by concrete name (ghosts carry name
        # "entity-ghost" — live-verified in #813).
        self.assertIn('util.resolve_force("player")', lua)
        self.assertIn("count_entities_filtered", lua)
        # Consultant review #853 (finding 2): the placed loop must guard
        # unknown prototype names — base-only saves lack Space Age
        # prototypes and count_entities_filtered RAISES on unknown names,
        # which would fail the whole snapshot via control.lua's pcall.
        guard = re.search(
            r"if prototypes\.entity\[entity_name\] then(.+?)else\s+"
            r"counts\[entity_name\] = 0\s+end",
            lua,
            re.DOTALL,
        )
        self.assertIsNotNone(
            guard, "placed loop needs a prototypes.entity guard + zero fallback"
        )
        self.assertIn("count_entities_filtered", guard.group(1))
        # game.finished under pcall (never achievements).
        self.assertIn("pcall", lua)
        self.assertIn("game.finished", lua)
        self.assertNotIn("game.achievements", lua)
        # Flow stats: dot-calls only, input=produced / output=consumed,
        # per-minute → /60, quality-aware with base-only fallback (the
        # production_stats.lua #717/#721/#722 pattern).
        self.assertIn("get_item_production_statistics", lua)
        self.assertIn("stats.get_flow_count", lua)
        self.assertIn("stats.get_input_count", lua)
        self.assertIn("stats.get_output_count", lua)
        self.assertIsNone(
            re.search(
                r"stats:(get_flow_count|get_input_count|get_output_count)",
                lua,
            ),
            "LuaFlowStatistics methods must be dot-called",
        )
        self.assertIn('category = "input"', lua)
        self.assertIn('category = "output"', lua)
        self.assertIn("/ 60", lua)
        self.assertIn("input_quality_counts", lua)
        self.assertIn("output_quality_counts", lua)
        self.assertIn("defines.flow_precision_index.one_minute", lua)
        # #873 peak_1m latching: storage + watch + sampler present in the
        # snapshot module; tick.lua registers the 10s on_nth_tick(600)
        # sampler (pcall-guarded, storage-only — never spawns).
        self.assertIn("milestone_peak_1m", lua)
        self.assertIn("milestone_watch", lua)
        self.assertIn("sample_peaks", lua)
        tick_lua = (mod_dir / "tick.lua").read_text(encoding="utf-8")
        self.assertIn("on_nth_tick(600", tick_lua)
        self.assertIn("milestone_snapshot.sample_peaks", tick_lua)
        # #882 working-setup primitives: new request keys + snapshot
        # sections, fluid stats via the same dot-call family, prototypes.
        # fluid guard, connected/armed counters under pcall.
        for key in ("fluids", "connected_entities", "armed_turrets",
                    "belt_fed_entities", "belt_inserter_fed_entities"):
            self.assertIn(f"{key} = true", lua, key)
        for section in ("fluid_production", "placed_connected",
                        "placed_armed", "placed_to_belt",
                        "placed_from_belt_inserter"):
            self.assertIn(f"{section} = {section}", lua, section)
        self.assertIn("get_fluid_production_statistics", lua)
        self.assertIn("prototypes.fluid[fluid_name]", lua)
        self.assertIn("is_connected_to_electric_network", lua)
        self.assertIn("ent.energy", lua)
        self.assertIn("ent.drop_position", lua)
        self.assertIn("ent.bounding_box", lua)
        self.assertIn("ins.drop_position", lua)
        self.assertIn("ins.pickup_position", lua)
        # #866/#870: never use drop_target / pickup_target (#732 idle nil trap).
        code_only = "\n".join(
            line for line in lua.splitlines()
            if not line.lstrip().startswith("--")
        )
        self.assertNotIn("drop_target", code_only)
        self.assertNotIn("pickup_target", code_only)
        # Fluid turrets (#882 audit blocker 1): read the REAL 2.1 shape —
        # get_fluid_contents() (amount map) with get_fluid_count() > 0 as
        # fallback. The 2.0 LuaEntity.fluidbox / LuaFluidBox was REMOVED:
        # even a pcall around it would silently report every flamethrower
        # turret unarmed (defense-gate false-negative), so ban the 2.0 shape
        # in code (comments explaining the ban are fine — strip them).
        self.assertIn("get_fluid_contents", lua)
        self.assertIn("get_fluid_count", lua)
        code_only = re.sub(r"--.*", "", lua)
        self.assertNotIn("fluidbox", code_only)
        self.assertNotIn("LuaFluidBox", code_only)
        # Fluids have no quality and no peak latch: aggregate_fluid must
        # not touch quality tables, and update_peaks stays item-only
        # (comment-stripped: the header comments explain the no-quality rule).
        fluid_fn = code_only[code_only.index("local function aggregate_fluid"):]
        fluid_fn = fluid_fn[:fluid_fn.index("local function count_connected")]
        self.assertNotIn("quality", fluid_fn)
        self.assertNotIn("peak", fluid_fn)
        peaks_fn = code_only[code_only.index("local function update_peaks"):]
        peaks_fn = peaks_fn[
            :peaks_fn.index("function milestone_snapshot.sample_peaks")
        ]
        self.assertNotIn("fluid", peaks_fn)
        # No hardcoded quest names — the MCP side derives the request.
        for quest_id in (
            "red-science-start",
            "steam-power",
            "mine-iron",
            "blue-science-scaled",
            "red-science-scaled",
            "iron-smelt-line",
            "circuit-mall",
        ):
            self.assertNotIn(quest_id, lua)
        # Wrapped in util.ok_result (tick stamp) + registered in control.lua.
        self.assertIn("util.ok_result", lua)
        self.assertIn("require(\"milestone_snapshot\")", control_lua)
        self.assertIn("milestone_snapshot = function", control_lua)


class TestBlueprintTools(unittest.TestCase):
    """#96: blueprint capture / ghost-only stamp / pre-bot revival guards."""

    def test_blueprint_schema_contract(self) -> None:
        """Schemas: capture read-only; place/build write; closed shapes."""
        import mcp_constants as consts

        tool_map = {t["name"]: t for t in consts.TOOLS}
        self.assertEqual(consts.TOOLS[-3]["name"], "capture_blueprint")
        self.assertEqual(consts.TOOLS[-2]["name"], "place_blueprint")
        self.assertEqual(consts.TOOLS[-1]["name"], "build_ghosts")

        cap = tool_map["capture_blueprint"]
        self.assertTrue(cap["annotations"]["readOnlyHint"])
        cap_schema = cap["inputSchema"]
        self.assertEqual(cap_schema["required"], ["x1", "y1", "x2", "y2"])
        self.assertFalse(cap_schema.get("additionalProperties", True))
        self.assertEqual(
            set(cap_schema["properties"].keys()),
            {
                "x1", "y1", "x2", "y2", "surface", "force",
                "include_tiles", "include_modules",
                "include_station_names", "label",
            },
        )

        place = tool_map["place_blueprint"]
        self.assertNotIn("annotations", place)
        place_schema = place["inputSchema"]
        self.assertEqual(place_schema["required"], ["blueprint_string", "x", "y"])
        self.assertFalse(place_schema.get("additionalProperties", True))
        self.assertEqual(
            set(place_schema["properties"].keys()),
            {"blueprint_string", "x", "y", "direction", "surface", "force"},
        )
        # Cardinal-only direction (#96 lock): 16-way values rejected.
        self.assertEqual(
            place_schema["properties"]["direction"]["enum"],
            ["north", "east", "south", "west"],
        )
        self.assertEqual(
            place_schema["properties"]["blueprint_string"]["maxLength"],
            consts.BLUEPRINT_STRING_MAX_BYTES,
        )
        self.assertEqual(consts.BLUEPRINT_STRING_MAX_BYTES, 15872)
        self.assertEqual(consts.BLUEPRINT_ARG_MAX_BYTES, 16384)
        self.assertEqual(consts.ARG_MAX_BYTES, 4096)

        build = tool_map["build_ghosts"]
        self.assertNotIn("annotations", build)
        build_schema = build["inputSchema"]
        self.assertFalse(build_schema.get("additionalProperties", True))
        self.assertNotIn("required", build_schema)
        self.assertEqual(
            set(build_schema["properties"].keys()),
            {"x", "y", "radius", "name", "surface", "force"},
        )

        for name in ("capture_blueprint", "place_blueprint", "build_ghosts"):
            self.assertIn(name, consts.ACTION_TOOLS, name)
            self.assertIn(name, consts.SERVER_INSTRUCTIONS, name)

    def test_blueprint_transport_contract(self) -> None:
        """Pre-RCON guards: base64 pattern, length cap, max_bytes lift."""
        mod = load_server()
        import mcp_actions
        import mcp_rcon

        # The 4 KiB default cap is unchanged for every other tool.
        self.assertEqual(mod._ARG_MAX_BYTES, 4096)
        self.assertEqual(mcp_rcon.validate_args_json('{"name":"ok"}'), None)
        self.assertEqual(
            mcp_rcon.validate_args_json('{"name":"it\'s bad"}'), mod.ERR_ARGS
        )
        big_default = "x" * (mod._ARG_MAX_BYTES + 1)
        self.assertEqual(mcp_rcon.validate_args_json(big_default), mod.ERR_ARGS)
        # max_bytes lifts ONLY for the caller that passes it (#96).
        import mcp_constants as consts

        big_lifted = "x" * consts.BLUEPRINT_ARG_MAX_BYTES
        self.assertEqual(
            mcp_rcon.validate_args_json(
                big_lifted, max_bytes=consts.BLUEPRINT_ARG_MAX_BYTES
            ),
            None,
        )
        self.assertEqual(mcp_rcon.validate_args_json(big_lifted), mod.ERR_ARGS)

        valid = "0" + "A" * 100
        self.assertIsNone(
            mcp_actions._validate_blueprint_args("place_blueprint", {"blueprint_string": valid})
        )
        # Other tools are no-ops (no blueprint arg).
        self.assertIsNone(
            mcp_actions._validate_blueprint_args("capture_blueprint", {})
        )
        self.assertIsNone(mcp_actions._validate_blueprint_args("build_ghosts", {}))
        # Malformed payloads rejected before RCON (#96): non-0 prefix,
        # apostrophes, non-base64 chars, oversize, empty, non-str.
        for bad in (
            "not-a-bp",
            "1" + "A" * 10,
            "0'abc",
            "0 abc",
            "0\nabc",
            "0" + "A" * (consts.BLUEPRINT_STRING_MAX_BYTES + 1),
            "",
            None,
            42,
        ):
            self.assertEqual(
                mcp_actions._validate_blueprint_args(
                    "place_blueprint", {"blueprint_string": bad}
                ),
                mod.ERR_ARGS,
                bad,
            )
        self.assertEqual(
            mcp_actions._validate_blueprint_args(
                "place_blueprint",
                {
                    "blueprint_string": "0"
                    + "A" * (consts.BLUEPRINT_STRING_MAX_BYTES - 1)
                },
            ),
            None,
        )

    def test_blueprint_lua_contract(self) -> None:
        """Static guard: blueprint.lua domain invariants (#96)."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        lua = (mod_dir / "blueprint.lua").read_text(encoding="utf-8")
        control_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")

        # Temp script inventory: create + guaranteed destroy, backpack
        # never touched (plan #96 helper contract).
        self.assertIn("game.create_inventory(1)", lua)
        self.assertIn("inv.destroy()", lua)
        self.assertIn('stack.set_stack("blueprint")', lua)
        # Import validation ladder: int32 codes + blueprint-only + setup.
        self.assertIn("stack.import_stack(bp_string)", lua)
        self.assertIn("code == 1", lua)
        self.assertIn("stack.valid_for_read", lua)
        self.assertIn("stack.is_blueprint", lua)
        self.assertIn("stack.is_blueprint_setup()", lua)
        self.assertIn('util.err_result("invalid blueprint string")', lua)
        self.assertIn('util.err_result("not a blueprint")', lua)
        self.assertIn('util.err_result("empty blueprint")', lua)
        self.assertIn('util.err_result("blueprint too large")', lua)
        self.assertIn("import_warning", lua)
        # Ghost-only stamp: build_mode.normal only; never forced.
        self.assertIn("defines.build_mode.normal", lua)
        self.assertNotIn("build_mode.forced", lua)
        self.assertNotIn("build_mode.superforced", lua)
        # Headless FoW gate (#468): explored predicate BEFORE stamping,
        # skip_fog_of_war=false so zero-player saves keep ghosts.
        self.assertIn("agent.is_chunk_explored(force", lua)
        self.assertIn('util.err_result("uncharted")', lua)
        self.assertIn("skip_fog_of_war = false", lua)
        self.assertIn("rotate_offset", lua)
        # Cardinal-only direction (plan #96 lock); no invented flip
        # fields (2.1 build_blueprint exposes none — #806).
        self.assertIn("CARDINALS", lua)
        self.assertNotIn("flip_horizontal", lua)
        self.assertNotIn("flip_vertical", lua)
        # Honest revival: build_distance reach gate, item spend via
        # inv.remove, LuaEntity::revive with overflow, refund on failure,
        # vanilla vacuum; NEVER update_connections (#732).
        self.assertIn("build_distance", lua)
        self.assertIn("inv.remove(", lua)
        self.assertIn(".revive(", lua)
        self.assertIn("raise_revive = false", lua)
        self.assertIn("overflow = inv", lua)
        self.assertIn("ground_items.collect_in_area(", lua)
        # #732 corruption guard: the literal may appear in a header
        # comment ("never call …"), so strip full-line comments first.
        code_only = "\n".join(
            line for line in lua.splitlines()
            if not line.lstrip().startswith("--")
        )
        self.assertNotIn("update_connections", code_only)
        self.assertIn("MAX_BUILD_GHOSTS = 100", lua)
        self.assertIn("agent.ensure_agent_character(", lua)
        self.assertIn('util.err_result("character on different surface")', lua)
        # control.lua wiring: require + three pcall-wrapped remotes.
        self.assertIn('require("blueprint")', control_lua)
        for remote in ("capture_blueprint", "place_blueprint", "build_ghosts"):
            self.assertIn(f"{remote} = function(args)", control_lua, remote)

    def test_blueprint_announce_contract(self) -> None:
        """Announce: writes speak, capture stays silent, bp strings shrink."""
        import mcp_announce

        self.assertIn("place_blueprint", mcp_announce.ANNOUNCE_TOOLS)
        self.assertIn("build_ghosts", mcp_announce.ANNOUNCE_TOOLS)
        self.assertNotIn("capture_blueprint", mcp_announce.ANNOUNCE_TOOLS)
        msg = mcp_announce.format_announce_message(
            "place_blueprint",
            {
                "blueprint_string": "0" + "A" * 500,
                "x": 10,
                "y": 20,
                "direction": "east",
            },
        )
        self.assertLessEqual(len(msg), mcp_announce.MESSAGE_MAX)
        self.assertIn("<bp:501 chars>", msg)
        # The abbreviated form keeps the placement coords visible.
        self.assertIn('"direction":"east"', msg)
        self.assertIn('"x":10', msg)
        self.assertIn('"y":20', msg)

    def test_blueprint_docs_synced(self) -> None:
        """#96: docs/instructions/skills/staging updated in-PR."""
        for rel in (
            "docs/factorio-api.md",
            "factorio-mcp/README.md",
            "docs/staging-96-blueprints.md",
            "docs/memory.md",
            "player/instructions.md",
            "qa/instructions.md",
            "skill-library/ghost-placement/SKILL.md",
            "skill-library/README.md",
        ):
            text = (ROOT / rel).read_text(encoding="utf-8")
            for name in ("capture_blueprint", "place_blueprint", "build_ghosts"):
                self.assertIn(name, text, f"{rel}:{name}")
        readme = (ROOT / "factorio-mcp" / "README.md").read_text(encoding="utf-8")
        self.assertIn("Forty tools", readme)

    def test_blueprint_footprint_review_guards(self) -> None:
        """#96 review: pin the three fix shapes so they cannot re-enter.

        Finding 1 — center-based extents: the shifted ``floor(position)..
        +size-1`` footprint formula is BANNED (un-pinnable); the center
        extents + ``bounding_box`` reads are present. Finding 2 — resource/
        corpse are non-colliding; ``already_present`` is gated on per-site
        center matching (no bare own_seen). Finding 3 — the build_ghosts
        name filter applies before the sort + 100-cap, and remaining_ghosts
        honors it.
        """
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        lua = (mod_dir / "blueprint.lua").read_text(encoding="utf-8")
        code_only = "\n".join(
            line for line in lua.splitlines()
            if not line.lstrip().startswith("--")
        )

        # Finding 1: the shifted formula is banned; center extents present.
        self.assertNotIn("+ tw - 1", code_only)
        self.assertNotIn("+ th - 1", code_only)
        self.assertIn("row.position.x - tw / 2", code_only)
        self.assertIn("math.ceil(row.position.x + tw / 2) - 1", code_only)
        self.assertIn("row.position.y - th / 2", code_only)
        self.assertIn("math.ceil(row.position.y + th / 2) - 1", code_only)
        # place_blueprint rotates CONTINUOUS corners (floats), not tile idx.
        self.assertIn(
            "row.position.x - tw / 2, row.position.x + tw / 2", code_only
        )
        # #ghosts>0 bbox reads bounding_box directly (true world extent).
        self.assertIn("g.bounding_box", code_only)
        self.assertIn("bb.left_top", code_only)
        self.assertIn("bb.right_bottom", code_only)

        # Finding 2: resource + corpse are non-colliding (never blockers).
        self.assertIn('["resource"] = true', code_only)
        self.assertIn('["corpse"] = true', code_only)
        # already_present is gated on per-site center matching, not own_seen.
        self.assertIn("all_present", code_only)
        self.assertNotIn("own_seen", code_only)

        # Finding 3: name filter applies while building candidates, BEFORE
        # the sort + MAX_BUILD_GHOSTS cap; remaining_ghosts honors it too.
        cand_idx = code_only.index("local candidates = {}")
        filter_idx = code_only.index(
            "name_filter == nil or gname == name_filter"
        )
        cap_idx = code_only.index("> MAX_BUILD_GHOSTS")
        self.assertLess(cand_idx, filter_idx, "filter must be in cand loop")
        self.assertLess(filter_idx, cap_idx, "filter must precede the cap")
        rem_idx = code_only.index("local remaining = 0")
        self.assertGreater(rem_idx, cap_idx)
        self.assertIn(
            "name_filter == nil or gname == name_filter",
            code_only[rem_idx:],
        )

    def test_fast_replace_and_upgrades_contract(self) -> None:
        """#988: place fast_replace + build_ghosts queued upgrades."""
        mod_dir = ROOT / "factorio-api" / "mod" / "factogent-api"
        place_lua = (mod_dir / "place.lua").read_text(encoding="utf-8")
        upgrade_lua = (mod_dir / "upgrade_apply.lua").read_text(
            encoding="utf-8"
        )
        blueprint_lua = (mod_dir / "blueprint.lua").read_text(
            encoding="utf-8"
        )
        self.assertIn("args.fast_replace", place_lua)
        self.assertIn('type(args.fast_replace) ~= "boolean"', place_lua)
        self.assertIn("surface.can_fast_replace", place_lua)
        self.assertIn("fast_replace = true", place_lua)
        self.assertIn("spill = true", place_lua)
        self.assertIn("inv.insert({ name = item_name, count = item_count })",
                      place_lua)
        self.assertIn("fast_replaced", place_lua)
        self.assertIn("replaced_name", place_lua)
        self.assertIn("box_contains", place_lua)
        self.assertNotIn("radius = 1", place_lua)
        pass_lua = blueprint_lua + "\n" + upgrade_lua
        self.assertIn("to_be_upgraded()", pass_lua)
        self.assertIn("get_upgrade_target()", pass_lua)
        self.assertIn("underground_belt_neighbour", pass_lua)
        self.assertIn("apply_upgrade(nil, inv)", pass_lua)
        code_only = "\n".join(
            line for line in pass_lua.splitlines()
            if not line.lstrip().startswith("--")
        )
        self.assertNotIn("ent.neighbours", code_only)
        self.assertIn('require("upgrade_apply")', blueprint_lua)
        self.assertIn("upgraded_count", blueprint_lua)
        self.assertIn("remaining_upgrades", blueprint_lua)

        consts = load_server()
        tool_map = {t["name"]: t for t in consts.TOOLS}
        place_props = tool_map["place"]["inputSchema"]["properties"]
        self.assertIn("fast_replace", place_props)
        self.assertEqual(place_props["fast_replace"]["type"], "boolean")
        player_cfg = (ROOT / "player" / "opencode.jsonc").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            '{ "action": "skill", "resource": "fast-replace",'
            ' "effect": "allow" }',
            player_cfg,
        )
        player_wrapper = (
            ROOT / ".opencode" / "agents" / "player.md"
        ).read_text(encoding="utf-8")
        self.assertIn('resource: "fast-replace"', player_wrapper)
        skill = (
            ROOT / "skill-library" / "fast-replace" / "SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertIn("fast_replace: true", skill)
        self.assertIn("build_ghosts", skill)
        self.assertNotIn("Status: deferred", skill)


class TestStaticPromptBudgets(unittest.TestCase):
    """#1000: cap static pre-Turn-1 prompt and schema surfaces."""

    def test_static_prompt_byte_ceilings(self) -> None:
        import mcp_constants as consts

        self.assertLessEqual(len(json.dumps(consts.TOOLS)), 44_000)
        self.assertLessEqual(len(consts.SERVER_INSTRUCTIONS), 4_000)
        self.assertLessEqual(
            (ROOT / "player" / "instructions.md").stat().st_size, 12_000
        )
        self.assertLessEqual(
            (
                ROOT
                / "skill-library"
                / "coordinates-and-terrain"
                / "SKILL.md"
            ).stat().st_size,
            14_000,
        )

    def test_miner_drop_cases_skill_contract(self) -> None:
        """#998 / #1005: three miner drop cases stay in the slim skill."""
        skill = (
            ROOT / "skill-library" / "coordinates-and-terrain" / "SKILL.md"
        ).read_text(encoding="utf-8")
        for token in (
            "waiting_for_space_in_destination",
            "resource tile with no receiver",
            'would_drop_on: "ground"',
            "drop_tile_resource",
            "belt",
            "free slot",
            "full slot",
        ):
            self.assertIn(token, skill)
        self.assertNotIn("reject drill", skill.lower())

    def test_player_post_red_science_contract(self) -> None:
        """#1000: slim player prompt keeps the post-red-science retain items."""
        player = (ROOT / "player" / "instructions.md").read_text(
            encoding="utf-8"
        )
        self.assertTrue(
            "initial red-science phase" in player
            or "red-science phase" in player
        )
        for token in (
            "by hand",
            "super unoptimal",
            "electric miners",
            "belts",
            "inserters",
            "manual fueling",
        ):
            self.assertIn(token, player)

    def test_player_steady_state_reading_contract(self) -> None:
        """#1010: slim player prompt keeps the consultant reading rule."""
        player = (ROOT / "player" / "instructions.md").read_text(
            encoding="utf-8"
        )
        for token in (
            "full output",
            "full belt",
            "empty input",
            "Overproducing",
            "Underproducing",
        ):
            self.assertIn(token, player)
        self.assertTrue(
            "hand loop" in player or "hand loops" in player
        )
        self.assertNotIn(
            "full_output is an alarm",
            player,
        )


class TestLiveSplitDiscovery(unittest.TestCase):
    """#832: the split live suite must discover exactly once.

    After the ``test_live.py`` → ``live_tests/`` split, ``unittest discover``
    sees BOTH the ``test_live.py`` ``load_tests`` shim AND the
    ``live_tests/test_live_*.py`` domain modules. The shim stays silent when
    the discover pattern also matches the domain modules, so no test loads
    twice (#832 audit finding 3).
    """

    # update on add/drop (#731, #807, #822, #823, #829, #842, #844, #880, #910, #914, #96, #736,
    # #770, #971)
    LIVE_TEST_COUNT = 91

    def test_discover_counts_each_live_test_exactly_once(self):
        loader = unittest.TestLoader()
        suite = loader.discover(
            str(ROOT / "factorio-mcp"), pattern="test_live*.py"
        )
        self.assertEqual(suite.countTestCases(), self.LIVE_TEST_COUNT)

    def test_shim_silent_under_broad_discover_pattern(self):
        import test_live

        suite = test_live.load_tests(
            unittest.TestLoader(), unittest.TestSuite(), "test*.py"
        )
        self.assertEqual(suite.countTestCases(), 0)

    def test_shim_loads_full_suite_for_narrow_pattern(self):
        import test_live

        suite = test_live.load_tests(
            unittest.TestLoader(), unittest.TestSuite(), "test_live.py"
        )
        self.assertEqual(suite.countTestCases(), self.LIVE_TEST_COUNT)

    def test_first_discovered_live_test_is_core(self):
        """#838 review: plan order — TestCore runs first under broad discover."""
        loader = unittest.TestLoader()
        suite = loader.discover(
            str(ROOT / "factorio-mcp"), pattern="test_live*.py"
        )

        def flatten(s):
            for t in s:
                if isinstance(t, unittest.TestSuite):
                    yield from flatten(t)
                else:
                    yield t

        first = next(flatten(suite))
        self.assertTrue(
            first.id().startswith("live_tests.test_live_core."),
            f"expected core-first plan order, got {first.id()}",
        )

    def test_vision_narrow_pattern_discovers_exactly_seventeen(self):
        loader = unittest.TestLoader()
        suite = loader.discover(
            str(ROOT / "factorio-mcp"), pattern="test_live_vision.py"
        )
        self.assertEqual(suite.countTestCases(), 17)


if __name__ == "__main__":
    unittest.main()
