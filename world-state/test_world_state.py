"""Offline unittest for world-state (no Factorio)."""

from __future__ import annotations

import unittest
from dataclasses import FrozenInstanceError
from typing import Any

from collect import collect_observe
from find import nearest_resource, richest_resource, resources_by_name
from models import (
    BeltContentsRef,
    BeltLaneItemRef,
    BeltLaneRef,
    BeltNeighboursRef,
    EntityLinkRef,
    EntityRef,
    ItemStackRef,
    FluidBoxConnectionRef,
    FluidBoxRef,
    Observation,
    ObservationCounts,
    Position,
    ResourcePatch,
)
from parse import (
    WorldStateError,
    observation_counts_from_result,
    observation_from_result,
    observation_from_text,
)


def _canned_observe(*, with_resources: bool = True) -> dict:
    payload: dict[str, Any] = {
        "ok": True,
        "center": {"x": 0, "y": 0},
        "radius": 16,
        "matched": 3,
        "offset": 0,
        "returned": 3,
        "has_more": False,
        "entities": [
            {
                "name": "iron-ore",
                "type": "resource",
                "position": {"x": 2.5, "y": 1.0},
                "ghost": False,
            },
            {
                "name": "iron-ore",
                "type": "resource",
                "position": {"x": 4.0, "y": 1.0},
                "ghost": False,
            },
            {
                "name": "stone-furnace",
                "type": "furnace",
                "position": {"x": 0.0, "y": 0.0},
                "ghost": False,
                "force": "player",
                "health_ratio": 1.0,
                "status": "no_fuel",
            },
        ],
    }
    if with_resources:
        payload.update(
            {
                "resource_matched": 3,
                "resource_offset": 0,
                "resource_returned": 3,
                "resource_has_more": False,
                "resources": [
                    {"name": "iron-ore", "position": {"x": 10.0, "y": 0.0}, "amount": 100},
                    {"name": "iron-ore", "position": {"x": 3.0, "y": 4.0}, "amount": 500},
                    {"name": "copper-ore", "position": {"x": 1.0, "y": 1.0}, "amount": 50},
                ],
            }
        )
    return payload


def _canned_counts() -> dict:
    return {
        "ok": True,
        "center": {"x": 0, "y": 0},
        "radius": 16,
        "matched": 5,
        "counts": {"stone-furnace": 1, "tree-01": 4},
        "status_counts": {"no_fuel": 1},
        "ghost_counts": {"burner-mining-drill": 2},
        "resource_matched": 2,
        "resource_counts": {"iron-ore": 2},
        "resource_amounts": {"iron-ore": 900},
    }


class ParseTests(unittest.TestCase):
    def test_parse_with_resources(self) -> None:
        obs = observation_from_result(_canned_observe(with_resources=True))
        self.assertEqual(obs.center, Position(0.0, 0.0))
        self.assertEqual(obs.radius, 16.0)
        self.assertEqual(obs.matched, 3)
        self.assertEqual(len(obs.entities), 3)
        self.assertEqual(obs.entities[2].status, "no_fuel")
        self.assertEqual(obs.entities[2].force, "player")
        self.assertEqual(len(obs.resources), 3)
        self.assertEqual(obs.resources[1].amount, 500)
        self.assertIsInstance(obs.resources[0], ResourcePatch)

    def test_parse_without_resources(self) -> None:
        obs = observation_from_result(_canned_observe(with_resources=False))
        self.assertEqual(obs.resources, ())
        self.assertEqual(obs.resource_matched, 0)

    def test_parse_empty_resources_list(self) -> None:
        payload = _canned_observe(with_resources=False)
        payload["resources"] = []
        payload["resource_matched"] = 0
        payload["resource_offset"] = 0
        payload["resource_returned"] = 0
        payload["resource_has_more"] = False
        obs = observation_from_result(payload)
        self.assertEqual(obs.resources, ())

    def test_parse_ghost_row(self) -> None:
        payload = _canned_observe(with_resources=False)
        payload["entities"] = [
            {
                "name": "entity-ghost",
                "type": "entity-ghost",
                "position": {"x": 1.0, "y": 2.0},
                "ghost": True,
                "ghost_name": "burner-mining-drill",
                "force": "player",
            }
        ]
        payload["matched"] = 1
        payload["returned"] = 1
        obs = observation_from_result(payload)
        self.assertTrue(obs.entities[0].ghost)
        self.assertEqual(obs.entities[0].ghost_name, "burner-mining-drill")

    def test_parse_ports_and_footprint_optional(self) -> None:
        """Optional #363/#354 fields parse; old rows without them still work."""
        payload = _canned_observe(with_resources=False)
        payload["entities"] = [
            {
                "name": "burner-mining-drill",
                "type": "mining-drill",
                "position": {"x": 5.0, "y": 5.0},
                "ghost": False,
                "force": "player",
                "direction": "east",
                "mirroring": False,
                "drop_position": {"x": 7.0, "y": 5.0},
                "tile_width": 2,
                "tile_height": 2,
            },
            {
                "name": "inserter",
                "type": "inserter",
                "position": {"x": 1.0, "y": 1.0},
                "ghost": False,
                "direction": "north",
                "mirroring": False,
                "pickup_position": {"x": 1.0, "y": 0.0},
                "drop_position": {"x": 1.0, "y": 2.0},
                "tile_width": 1,
                "tile_height": 1,
            },
            {
                "name": "chemical-plant",
                "type": "assembling-machine",
                "position": {"x": 10.0, "y": 10.0},
                "ghost": False,
                "direction": "north",
                "mirroring": True,
                "tile_width": 3,
                "tile_height": 3,
                "fluidboxes": [
                    {
                        "index": 1,
                        "production_type": "input",
                        "filter": "water",
                        "name": "water",
                        "amount": 12.5,
                        "connections": [
                            {
                                "position": {"x": 9.0, "y": 10.0},
                                "target_position": {"x": 8.0, "y": 10.0},
                                "flow_direction": "input-output",
                            },
                            {
                                "position": {"x": 11.0, "y": 10.0},
                                "flow_direction": "input-output",
                            },
                        ],
                    },
                    {
                        "index": 2,
                        "production_type": "output",
                        "filter": "steam",
                        "connections": [
                            {
                                "position": {"x": 10.0, "y": 11.0},
                                "target_position": {"x": 10.0, "y": 12.0},
                                "flow_direction": "output",
                            }
                        ],
                    },
                    {
                        "index": 3,
                        "production_type": "input",
                    },
                ],
            },
        ]
        payload["matched"] = 3
        payload["returned"] = 3
        obs = observation_from_result(payload)
        drill = obs.entities[0]
        self.assertEqual(drill.direction, "east")
        self.assertIs(drill.mirroring, False)
        self.assertEqual(drill.drop_position, Position(7.0, 5.0))
        self.assertEqual(drill.tile_width, 2)
        self.assertEqual(drill.tile_height, 2)
        inserter = obs.entities[1]
        self.assertEqual(inserter.pickup_position, Position(1.0, 0.0))
        self.assertEqual(inserter.drop_position, Position(1.0, 2.0))
        plant = obs.entities[2]
        self.assertIs(plant.mirroring, True)
        self.assertIsNotNone(plant.fluidboxes)
        assert plant.fluidboxes is not None
        self.assertEqual(len(plant.fluidboxes), 3)
        box = plant.fluidboxes[0]
        self.assertIsInstance(box, FluidBoxRef)
        self.assertEqual(box.index, 1)
        self.assertEqual(box.production_type, "input")
        self.assertEqual(box.filter, "water")
        self.assertEqual(box.name, "water")
        self.assertEqual(box.amount, 12.5)
        self.assertIsNotNone(box.connections)
        assert box.connections is not None
        self.assertEqual(len(box.connections), 2)
        conn0 = box.connections[0]
        self.assertIsInstance(conn0, FluidBoxConnectionRef)
        self.assertEqual(conn0.position, Position(9.0, 10.0))
        self.assertEqual(conn0.target_position, Position(8.0, 10.0))
        self.assertEqual(conn0.flow_direction, "input-output")
        # Sparse: target_position omitted when absent (#491 under nested connections).
        self.assertIsNone(box.connections[1].target_position)
        self.assertEqual(box.connections[1].position, Position(11.0, 10.0))
        steam = plant.fluidboxes[1]
        self.assertEqual(steam.filter, "steam")
        self.assertIsNone(steam.name)
        assert steam.connections is not None
        self.assertEqual(steam.connections[0].flow_direction, "output")
        # Box with no connections / filter / live fluid still parses.
        sparse = plant.fluidboxes[2]
        self.assertIsNone(sparse.filter)
        self.assertIsNone(sparse.connections)
        # Legacy rows without new keys remain valid.
        legacy = observation_from_result(_canned_observe(with_resources=False))
        self.assertIsNone(legacy.entities[2].direction)
        self.assertIsNone(legacy.entities[2].tile_width)

    def test_parse_move_speed_optional(self) -> None:
        """Optional FAC-301 move_speed blob on tile-ghost rows."""
        payload = _canned_observe(with_resources=False)
        payload["entities"] = [
            {
                "name": "tile-ghost",
                "type": "tile-ghost",
                "position": {"x": 1.0, "y": 2.0},
                "ghost": True,
                "ghost_name": "concrete",
                "move_speed": {
                    "walking_speed_modifier": 1.4,
                    "tile": "concrete",
                },
            }
        ]
        payload["matched"] = 1
        payload["returned"] = 1
        obs = observation_from_result(payload)
        row = obs.entities[0]
        self.assertEqual(row.ghost_name, "concrete")
        self.assertEqual(
            row.move_speed,
            {"walking_speed_modifier": 1.4, "tile": "concrete"},
        )
        # Invalid type rejected.
        bad = _canned_observe(with_resources=False)
        bad["entities"] = [
            {
                "name": "tile-ghost",
                "type": "tile-ghost",
                "position": {"x": 0.0, "y": 0.0},
                "ghost": True,
                "move_speed": "nope",
            }
        ]
        bad["matched"] = 1
        bad["returned"] = 1
        with self.assertRaises(WorldStateError):
            observation_from_result(bad)

    def test_parse_item_stack_optional(self) -> None:
        """Optional #575 stack on item-on-ground observe rows."""
        payload = _canned_observe(with_resources=False)
        payload["entities"] = [
            {
                "name": "item-on-ground",
                "type": "item-entity",
                "position": {"x": -17.7, "y": -43.5},
                "ghost": False,
                "stack": {"name": "automation-science-pack", "count": 3},
            }
        ]
        payload["matched"] = 1
        payload["returned"] = 1
        obs = observation_from_result(payload)
        row = obs.entities[0]
        self.assertEqual(row.type, "item-entity")
        self.assertEqual(
            row.stack,
            ItemStackRef(name="automation-science-pack", count=3),
        )
        # Quality optional.
        payload["entities"][0]["stack"] = {
            "name": "iron-plate",
            "count": 1,
            "quality": "uncommon",
        }
        row_q = observation_from_result(payload).entities[0]
        self.assertEqual(row_q.stack.quality, "uncommon")
        # Legacy rows without stack remain valid.
        legacy = _canned_observe(with_resources=False)
        legacy["entities"] = [
            {
                "name": "item-on-ground",
                "type": "item-entity",
                "position": {"x": 0.0, "y": 0.0},
                "ghost": False,
            }
        ]
        legacy["matched"] = 1
        legacy["returned"] = 1
        self.assertIsNone(observation_from_result(legacy).entities[0].stack)
        # Invalid stack rejected.
        bad = _canned_observe(with_resources=False)
        bad["entities"] = [
            {
                "name": "item-on-ground",
                "type": "item-entity",
                "position": {"x": 0.0, "y": 0.0},
                "ghost": False,
                "stack": {"name": "iron-plate"},
            }
        ]
        bad["matched"] = 1
        bad["returned"] = 1
        with self.assertRaises(WorldStateError):
            observation_from_result(bad)

    def test_parse_belt_contents_optional(self) -> None:
        """Optional #583 belt_contents on belt-family observe rows."""
        payload = _canned_observe(with_resources=False)
        payload["entities"] = [
            {
                "name": "transport-belt",
                "type": "transport-belt",
                "position": {"x": 5.5, "y": 0.5},
                "ghost": False,
                "direction": "east",
                "belt_contents": {
                    "lanes": [
                        {
                            "index": 1,
                            "side": "left",
                            "items": [{"name": "iron-ore", "count": 3}],
                        },
                        {"index": 2, "side": "right", "items": []},
                    ],
                    "total": [{"name": "iron-ore", "count": 3}],
                },
            }
        ]
        payload["matched"] = 1
        payload["returned"] = 1
        obs = observation_from_result(payload)
        row = obs.entities[0]
        self.assertIsInstance(row.belt_contents, BeltContentsRef)
        assert row.belt_contents is not None
        self.assertEqual(len(row.belt_contents.lanes), 2)
        left = row.belt_contents.lanes[0]
        self.assertIsInstance(left, BeltLaneRef)
        self.assertEqual(left.index, 1)
        self.assertEqual(left.side, "left")
        self.assertEqual(left.items, (BeltLaneItemRef(name="iron-ore", count=3),))
        self.assertEqual(row.belt_contents.lanes[1].items, ())
        self.assertEqual(
            row.belt_contents.total,
            (BeltLaneItemRef(name="iron-ore", count=3),),
        )
        # Empty belt still has the field with empty items/total.
        payload["entities"][0]["belt_contents"] = {
            "lanes": [
                {"index": 1, "side": "left", "items": []},
                {"index": 2, "side": "right", "items": []},
            ],
            "total": [],
        }
        empty = observation_from_result(payload).entities[0].belt_contents
        assert empty is not None
        self.assertEqual(empty.total, ())
        self.assertEqual(empty.lanes[0].items, ())
        # Lua helpers.table_to_json encodes empty lists as {}.
        payload["entities"][0]["belt_contents"] = {
            "lanes": [
                {"index": 1, "side": "left", "items": {}},
                {"index": 2, "side": "right", "items": {}},
            ],
            "total": {},
        }
        lua_empty = observation_from_result(payload).entities[0].belt_contents
        assert lua_empty is not None
        self.assertEqual(lua_empty.total, ())
        self.assertEqual(lua_empty.lanes[0].items, ())
        self.assertEqual(lua_empty.lanes[1].items, ())
        # Legacy non-belt rows omit the field.
        legacy = _canned_observe(with_resources=False)
        legacy["entities"] = [
            {
                "name": "stone-furnace",
                "type": "furnace",
                "position": {"x": 0.0, "y": 0.0},
                "ghost": False,
            }
        ]
        legacy["matched"] = 1
        legacy["returned"] = 1
        self.assertIsNone(observation_from_result(legacy).entities[0].belt_contents)
        # Invalid belt_contents rejected.
        bad = _canned_observe(with_resources=False)
        bad["entities"] = [
            {
                "name": "transport-belt",
                "type": "transport-belt",
                "position": {"x": 0.0, "y": 0.0},
                "ghost": False,
                "belt_contents": {"lanes": []},
            }
        ]
        bad["matched"] = 1
        bad["returned"] = 1
        with self.assertRaises(WorldStateError):
            observation_from_result(bad)

    def test_parse_live_port_targets_optional(self) -> None:
        """Optional #732 link fields: present, ground-spill, and omitted."""
        payload = _canned_observe(with_resources=False)
        payload["entities"] = [
            {
                "name": "burner-mining-drill",
                "type": "mining-drill",
                "position": {"x": 5.0, "y": 5.0},
                "ghost": False,
                "drop_position": {"x": 7.0, "y": 5.0},
                "drop_target": {
                    "unit_number": 42,
                    "name": "stone-furnace",
                    "position": {"x": 7.0, "y": 5.0},
                },
                "drop_target_kind": "entity",
            },
            {
                "name": "inserter",
                "type": "inserter",
                "position": {"x": 1.0, "y": 1.0},
                "ghost": False,
                "drop_position": {"x": 1.0, "y": 2.0},
                "drop_target_kind": "ground",
                "pickup_target": {
                    "name": "transport-belt",
                    "position": {"x": 1.0, "y": 0.0},
                },
            },
            {
                "name": "transport-belt",
                "type": "transport-belt",
                "position": {"x": 3.0, "y": 3.0},
                "ghost": False,
                "belt_neighbours": {
                    "inputs": [
                        {
                            "unit_number": 7,
                            "name": "transport-belt",
                            "position": {"x": 3.0, "y": 2.0},
                        }
                    ],
                    "outputs": [
                        {
                            "name": "splitter",
                            "position": {"x": 3.0, "y": 4.0},
                        }
                    ],
                },
            },
            {
                "name": "boiler",
                "type": "boiler",
                "position": {"x": 9.0, "y": 9.0},
                "ghost": False,
                "fluidboxes": [
                    {
                        "index": 1,
                        "connections": [
                            {
                                "position": {"x": 8.5, "y": 9.0},
                                "target": {
                                    "unit_number": 11,
                                    "name": "pipe",
                                    "position": {"x": 8.5, "y": 9.0},
                                },
                            }
                        ],
                    }
                ],
            },
        ]
        payload["matched"] = 4
        payload["returned"] = 4
        obs = observation_from_result(payload)
        drill, ins, belt, boiler = obs.entities
        self.assertIsInstance(drill.drop_target, EntityLinkRef)
        assert drill.drop_target is not None
        self.assertEqual(drill.drop_target.name, "stone-furnace")
        self.assertEqual(drill.drop_target.unit_number, 42)
        self.assertEqual(drill.drop_target.position, Position(x=7.0, y=5.0))
        self.assertEqual(drill.drop_target_kind, "entity")
        # Ground-spill: kind present, no drop_target link.
        self.assertIsNone(ins.drop_target)
        self.assertEqual(ins.drop_target_kind, "ground")
        self.assertIsInstance(ins.pickup_target, EntityLinkRef)
        assert ins.pickup_target is not None
        self.assertIsNone(ins.pickup_target.unit_number)
        # Belt neighbours: inputs parsed, outputs parsed.
        self.assertIsInstance(belt.belt_neighbours, BeltNeighboursRef)
        assert belt.belt_neighbours is not None
        self.assertEqual(len(belt.belt_neighbours.inputs), 1)
        self.assertEqual(belt.belt_neighbours.inputs[0].unit_number, 7)
        self.assertEqual(len(belt.belt_neighbours.outputs), 1)
        self.assertEqual(belt.belt_neighbours.outputs[0].name, "splitter")
        # Fluid connection target link.
        conn = boiler.fluidboxes[0].connections[0]
        self.assertIsInstance(conn.target, EntityLinkRef)
        assert conn.target is not None
        self.assertEqual(conn.target.name, "pipe")
        self.assertEqual(conn.target.unit_number, 11)
        # Omitted everywhere on legacy rows (and ghosts).
        legacy = _canned_observe(with_resources=False)
        legacy["entities"] = [
            {
                "name": "stone-furnace",
                "type": "furnace",
                "position": {"x": 0.0, "y": 0.0},
                "ghost": False,
            }
        ]
        legacy["matched"] = 1
        legacy["returned"] = 1
        row = observation_from_result(legacy).entities[0]
        self.assertIsNone(row.drop_target)
        self.assertIsNone(row.drop_target_kind)
        self.assertIsNone(row.pickup_target)
        self.assertIsNone(row.belt_neighbours)

    def test_parse_visibility_optional(self) -> None:
        """Optional #66 visibility field ('charted' under fog; None when visible)."""
        payload = _canned_observe(with_resources=False)
        payload["entities"] = [
            {
                "name": "stone-furnace",
                "type": "furnace",
                "position": {"x": 100.5, "y": 100.5},
                "ghost": False,
                "force": "player",
                "visibility": "charted",
            }
        ]
        payload["matched"] = 1
        payload["returned"] = 1
        obs = observation_from_result(payload)
        self.assertEqual(obs.entities[0].visibility, "charted")
        self.assertIsNone(obs.entities[0].status)
        self.assertIsNone(obs.entities[0].health_ratio)
        # Omitted when live-visible (backwards-compatible).
        live = observation_from_result(_canned_observe(with_resources=False))
        self.assertIsNone(live.entities[2].visibility)
        # Non-string visibility rejected.
        bad = _canned_observe(with_resources=False)
        bad["entities"] = [
            {
                "name": "stone-furnace",
                "type": "furnace",
                "position": {"x": 0.0, "y": 0.0},
                "ghost": False,
                "visibility": 123,
            }
        ]
        bad["matched"] = 1
        bad["returned"] = 1
        with self.assertRaises(WorldStateError):
            observation_from_result(bad)

    def test_parse_recipe_unit_number_optional(self) -> None:
        """Optional #505 unit_number + recipe rows (sparse; None when absent)."""
        payload = _canned_observe(with_resources=False)
        payload["entities"] = [
            {
                "name": "assembling-machine-1",
                "type": "assembling-machine",
                "position": {"x": 100.5, "y": 100.5},
                "ghost": False,
                "force": "player",
                "unit_number": 42,
                "recipe": "iron-gear-wheel",
            },
            {
                "name": "tree-01",
                "type": "tree",
                "position": {"x": 102.5, "y": 100.5},
                "ghost": False,
                # Nil unit_number (tree) + unset recipe → both omitted.
            },
        ]
        payload["matched"] = 2
        payload["returned"] = 2
        obs = observation_from_result(payload)
        crafter = obs.entities[0]
        self.assertEqual(crafter.unit_number, 42)
        self.assertEqual(crafter.recipe, "iron-gear-wheel")
        tree = obs.entities[1]
        self.assertIsNone(tree.unit_number)
        self.assertIsNone(tree.recipe)
        # Legacy rows without the fields still parse (back-compat).
        legacy = observation_from_result(_canned_observe(with_resources=False))
        self.assertIsNone(legacy.entities[2].unit_number)
        self.assertIsNone(legacy.entities[2].recipe)
        # Non-string recipe / negative unit_number rejected.
        bad = _canned_observe(with_resources=False)
        bad["entities"] = [
            {
                "name": "stone-furnace",
                "type": "furnace",
                "position": {"x": 0.0, "y": 0.0},
                "ghost": False,
                "recipe": 123,
            }
        ]
        bad["matched"] = 1
        bad["returned"] = 1
        with self.assertRaises(WorldStateError):
            observation_from_result(bad)
        bad2 = _canned_observe(with_resources=False)
        bad2["entities"] = [
            {
                "name": "stone-furnace",
                "type": "furnace",
                "position": {"x": 0.0, "y": 0.0},
                "ghost": False,
                "unit_number": -1,
            }
        ]
        bad2["matched"] = 1
        bad2["returned"] = 1
        with self.assertRaises(WorldStateError):
            observation_from_result(bad2)

    def test_reject_counts_on_detail(self) -> None:
        payload = _canned_observe()
        payload["counts"] = {"tree-01": 1}
        with self.assertRaises(WorldStateError):
            observation_from_result(payload)

    def test_observation_from_text(self) -> None:
        import json

        text = json.dumps(_canned_observe())
        obs = observation_from_text(text)
        self.assertEqual(len(obs.resources), 3)

    def test_ok_false_raises(self) -> None:
        with self.assertRaises(WorldStateError) as ctx:
            observation_from_result({"ok": False, "error": "bad arguments"})
        self.assertEqual(str(ctx.exception), "bad arguments")

    def test_non_dict_raises(self) -> None:
        with self.assertRaises(WorldStateError):
            observation_from_result(["not", "a", "dict"])  # type: ignore[arg-type]

    def test_missing_field_raises(self) -> None:
        payload = _canned_observe()
        del payload["matched"]
        with self.assertRaises(WorldStateError):
            observation_from_result(payload)

    def test_bad_json_text_raises(self) -> None:
        with self.assertRaises(WorldStateError):
            observation_from_text("not json")

    def test_frozen(self) -> None:
        obs = observation_from_result(_canned_observe())
        with self.assertRaises(FrozenInstanceError):
            obs.radius = 99  # type: ignore[misc]
        with self.assertRaises(FrozenInstanceError):
            obs.resources[0].amount = 1  # type: ignore[misc]

    def test_counts_envelope(self) -> None:
        counts = observation_counts_from_result(_canned_counts())
        self.assertIsInstance(counts, ObservationCounts)
        self.assertEqual(counts.matched, 5)
        self.assertEqual(counts.counts["tree-01"], 4)
        self.assertEqual(counts.status_counts["no_fuel"], 1)
        assert counts.ghost_counts is not None
        self.assertEqual(counts.ghost_counts["burner-mining-drill"], 2)
        self.assertEqual(counts.resource_matched, 2)

    def test_counts_rejects_row_dump(self) -> None:
        payload = _canned_counts()
        payload["entities"] = []
        with self.assertRaises(WorldStateError):
            observation_counts_from_result(payload)


class CollectTests(unittest.TestCase):
    def test_multi_page_union_complete(self) -> None:
        """matched > limit → two pages; union length == matched; no drops/dupes."""
        entities = [
            {
                "name": f"e{i:02d}",
                "type": "container",
                "position": {"x": float(i), "y": 0.0},
                "ghost": False,
            }
            for i in range(7)
        ]
        resources = [
            {"name": "iron-ore", "position": {"x": float(i), "y": 1.0}, "amount": 10 + i}
            for i in range(3)
        ]

        def fetch(args: dict[str, Any]) -> dict[str, Any]:
            offset = int(args["offset"])
            limit = int(args["limit"])
            ent_page = entities[offset : offset + limit]
            res_page = resources[offset : offset + limit]
            ent_returned = len(ent_page)
            res_returned = len(res_page)
            has_more = offset + ent_returned < len(entities)
            resource_has_more = offset + res_returned < len(resources)
            body: dict[str, Any] = {
                "ok": True,
                "center": {"x": 0, "y": 0},
                "radius": 16,
                "matched": len(entities),
                "offset": offset,
                "returned": ent_returned,
                "has_more": has_more,
                "entities": ent_page,
                "resource_matched": len(resources),
                "resource_offset": offset,
                "resource_returned": res_returned,
                "resource_has_more": resource_has_more,
                "resources": res_page,
            }
            if has_more:
                body["next_offset"] = offset + ent_returned
            if resource_has_more:
                body["resource_next_offset"] = offset + res_returned
            return body

        obs = collect_observe(fetch, x=0, y=0, limit=3)
        self.assertEqual(obs.matched, 7)
        self.assertEqual(len(obs.entities), 7)
        self.assertEqual(len(obs.resources), 3)
        names = [e.name for e in obs.entities]
        self.assertEqual(names, [f"e{i:02d}" for i in range(7)])
        self.assertEqual(len(set(names)), 7)
        self.assertFalse(obs.has_more)
        self.assertFalse(obs.resource_has_more)


class FindTests(unittest.TestCase):
    def setUp(self) -> None:
        self.obs = observation_from_result(_canned_observe())

    def test_resources_by_name(self) -> None:
        iron = resources_by_name(self.obs, "iron-ore")
        self.assertEqual(len(iron), 2)
        self.assertEqual(resources_by_name(self.obs, "uranium-ore"), ())

    def test_nearest_resource(self) -> None:
        nearest = nearest_resource(self.obs, name="iron-ore")
        assert nearest is not None
        # (3,4) is closer to origin than (10,0)
        self.assertEqual(nearest.position, Position(3.0, 4.0))
        self.assertEqual(nearest.amount, 500)

    def test_nearest_with_origin(self) -> None:
        nearest = nearest_resource(
            self.obs, name="iron-ore", origin=Position(9.0, 0.0)
        )
        assert nearest is not None
        self.assertEqual(nearest.position, Position(10.0, 0.0))

    def test_richest_resource(self) -> None:
        richest = richest_resource(self.obs, name="iron-ore")
        assert richest is not None
        self.assertEqual(richest.amount, 500)
        overall = richest_resource(self.obs)
        assert overall is not None
        self.assertEqual(overall.amount, 500)

    def test_empty_selection(self) -> None:
        empty = observation_from_result(_canned_observe(with_resources=False))
        self.assertIsNone(nearest_resource(empty))
        self.assertIsNone(richest_resource(empty, name="iron-ore"))


if __name__ == "__main__":
    unittest.main()
