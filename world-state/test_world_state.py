"""Offline unittest for world-state (no Factorio)."""

from __future__ import annotations

import unittest
from dataclasses import FrozenInstanceError

from find import nearest_resource, richest_resource, resources_by_name
from models import EntityRef, Observation, Position, ResourcePatch
from parse import WorldStateError, observation_from_result, observation_from_text


def _canned_observe(*, with_resources: bool = True) -> dict:
    payload = {
        "ok": True,
        "center": {"x": 0, "y": 0},
        "radius": 16,
        "entity_count": 3,
        "counts": {"iron-ore": 2, "stone-furnace": 1},
        "entities": [
            {"name": "iron-ore", "position": {"x": 2.5, "y": 1.0}},
            {"name": "iron-ore", "position": {"x": 4.0, "y": 1.0}},
            {"name": "stone-furnace", "position": {"x": 0.0, "y": 0.0}},
        ],
    }
    if with_resources:
        payload["resources"] = [
            {"name": "iron-ore", "position": {"x": 10.0, "y": 0.0}, "amount": 100},
            {"name": "iron-ore", "position": {"x": 3.0, "y": 4.0}, "amount": 500},
            {"name": "copper-ore", "position": {"x": 1.0, "y": 1.0}, "amount": 50},
        ]
    return payload


class ParseTests(unittest.TestCase):
    def test_parse_with_resources(self) -> None:
        obs = observation_from_result(_canned_observe(with_resources=True))
        self.assertEqual(obs.center, Position(0.0, 0.0))
        self.assertEqual(obs.radius, 16.0)
        self.assertEqual(obs.entity_count, 3)
        self.assertEqual(obs.counts["iron-ore"], 2)
        self.assertEqual(len(obs.entities), 3)
        self.assertEqual(len(obs.resources), 3)
        self.assertEqual(obs.resources[1].amount, 500)
        self.assertIsInstance(obs.resources[0], ResourcePatch)

    def test_parse_without_resources(self) -> None:
        obs = observation_from_result(_canned_observe(with_resources=False))
        self.assertEqual(obs.resources, ())

    def test_parse_empty_resources_list(self) -> None:
        payload = _canned_observe(with_resources=False)
        payload["resources"] = []
        obs = observation_from_result(payload)
        self.assertEqual(obs.resources, ())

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
        del payload["entity_count"]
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
