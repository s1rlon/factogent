"""Offline unittest for critic predicates (fixture snapshots, no Factorio)."""

from __future__ import annotations

import unittest
from typing import Any

from predicates import (
    check_agent_alive,
    check_assembling_machine_held,
    check_assembling_machine_placed,
    check_automation_researched,
    check_automation_science_held,
    check_burner_machines_placed,
    check_copper_ore_in_hand_or_sight,
    check_copper_plates_held,
    check_iron_ore_in_hand_or_sight,
    check_iron_plates_held,
    check_lab_placed,
    check_lab_research_running,
    evaluate_milestone,
)


def _inv(**counts: int) -> dict[str, Any]:
    items = [{"name": n, "count": c} for n, c in counts.items() if c]
    empty = {"items": [], "distinct": 0, "count": 0}
    return {
        "ok": True,
        "inventories": {
            "main": {"items": items, "distinct": len(items), "count": sum(counts.values())},
            "guns": empty,
            "ammo": empty,
            "armor": empty,
            "trash": empty,
        },
    }


def _obs(*, entities: list | None = None, resources: list | None = None) -> dict[str, Any]:
    ents, res = entities or [], resources or []
    return {
        "ok": True,
        "entities": ents,
        "resources": res,
        "matched": len(ents),
        "resource_matched": len(res),
        "has_more": False,
        "resource_has_more": False,
    }


def _research(*, researched: bool = False, current: str | None = None, progress: float = 0.0) -> dict:
    return {
        "ok": True,
        "current_research": current,
        "research_progress": progress,
        "technologies": [
            {
                "name": "automation",
                "researched": researched,
                "current": current == "automation",
            }
        ],
    }


class TestCriticPredicates(unittest.TestCase):
    def test_predicates(self) -> None:
        self.assertTrue(check_agent_alive({"agent": {"position": {"x": 0, "y": 0}}}).ok)
        self.assertFalse(check_agent_alive({"tick": 1}).ok)

        self.assertTrue(check_iron_ore_in_hand_or_sight(inventory=_inv(**{"iron-ore": 3})).ok)
        self.assertTrue(
            check_iron_ore_in_hand_or_sight(
                observe=_obs(resources=[{"name": "iron-ore", "amount": 50}])
            ).ok
        )
        self.assertTrue(
            check_iron_ore_in_hand_or_sight(
                observe_counts={"resource_counts": {"iron-ore": 2}}
            ).ok
        )
        self.assertFalse(check_iron_ore_in_hand_or_sight(inventory=_inv(), observe=_obs()).ok)

        machines = [
            {"name": "burner-mining-drill", "force": "player", "ghost": False},
            {"name": "stone-furnace", "force": "player", "ghost": False},
        ]
        self.assertTrue(check_burner_machines_placed(observe=_obs(entities=machines)).ok)
        self.assertTrue(
            check_burner_machines_placed(
                observe_counts={"counts": {"burner-mining-drill": 1, "stone-furnace": 1}}
            ).ok
        )
        self.assertFalse(
            check_burner_machines_placed(
                observe=_obs(entities=[{"name": "burner-mining-drill", "force": "enemy"}])
            ).ok
        )

        self.assertTrue(check_iron_plates_held(inventory=_inv(**{"iron-plate": 1})).ok)
        self.assertFalse(check_iron_plates_held(inventory=_inv()).ok)
        self.assertTrue(
            check_iron_plates_held(
                state={"agent": {"inventory": [{"name": "iron-plate", "count": 2}]}}
            ).ok
        )

        self.assertTrue(check_copper_ore_in_hand_or_sight(inventory=_inv(**{"copper-ore": 1})).ok)
        self.assertTrue(
            check_copper_ore_in_hand_or_sight(
                observe=_obs(resources=[{"name": "copper-ore", "amount": 10}])
            ).ok
        )
        self.assertFalse(check_copper_ore_in_hand_or_sight(inventory=_inv(), observe=_obs()).ok)

        self.assertTrue(check_copper_plates_held(inventory=_inv(**{"copper-plate": 1})).ok)
        self.assertFalse(check_copper_plates_held(inventory=_inv()).ok)

        self.assertTrue(
            check_automation_science_held(inventory=_inv(**{"automation-science-pack": 1})).ok
        )
        self.assertFalse(check_automation_science_held(inventory=_inv()).ok)

        self.assertTrue(
            check_lab_placed(observe=_obs(entities=[{"name": "lab", "force": "player"}])).ok
        )
        self.assertTrue(check_lab_placed(observe_counts={"counts": {"lab": 1}}).ok)
        self.assertFalse(
            check_lab_placed(observe=_obs(entities=[{"name": "lab", "force": "enemy"}])).ok
        )
        self.assertFalse(check_lab_placed(observe=_obs(entities=[{"name": "lab", "ghost": True}])).ok)

        self.assertTrue(check_automation_researched(research=_research(researched=True)).ok)
        self.assertFalse(check_automation_researched(research=_research(researched=False)).ok)
        self.assertFalse(check_automation_researched(research=None).ok)

        self.assertTrue(
            check_assembling_machine_held(inventory=_inv(**{"assembling-machine-1": 1})).ok
        )
        self.assertFalse(check_assembling_machine_held(inventory=_inv()).ok)
        self.assertTrue(
            check_assembling_machine_placed(
                observe=_obs(
                    entities=[{"name": "assembling-machine-1", "force": "player", "ghost": False}]
                )
            ).ok
        )
        self.assertTrue(
            check_assembling_machine_placed(
                observe_counts={"counts": {"assembling-machine-1": 1}}
            ).ok
        )
        self.assertFalse(
            check_assembling_machine_placed(
                observe=_obs(entities=[{"name": "assembling-machine-1", "force": "enemy"}])
            ).ok
        )
        self.assertFalse(
            check_assembling_machine_placed(
                observe=_obs(entities=[{"name": "assembling-machine-1", "ghost": True}])
            ).ok
        )

        self.assertTrue(
            check_lab_research_running(
                research=_research(current="automation", progress=0.1)
            ).ok
        )
        self.assertTrue(
            check_lab_research_running(
                research=_research(current="automation", progress=0.0),
                entity_inventories={
                    "lab": {
                        "inventories": {
                            "input": {
                                "items": [{"name": "automation-science-pack", "count": 2}]
                            }
                        }
                    }
                },
            ).ok
        )
        self.assertFalse(
            check_lab_research_running(research=_research(current=None, progress=0.0)).ok
        )

        self.assertTrue(evaluate_milestone("agent-alive", state={"agent": {"x": 0}}).ok)
        self.assertTrue(
            evaluate_milestone(
                "automation-science-held",
                inventory=_inv(**{"automation-science-pack": 2}),
            ).ok
        )
        self.assertTrue(
            evaluate_milestone(
                "lab-placed",
                observe=_obs(entities=[{"name": "lab", "force": "player"}]),
            ).ok
        )
        self.assertTrue(
            evaluate_milestone(
                "automation-researched",
                research=_research(researched=True),
            ).ok
        )
        self.assertTrue(
            evaluate_milestone(
                "assembling-machine-held",
                inventory=_inv(**{"assembling-machine-1": 1}),
            ).ok
        )
        self.assertTrue(
            evaluate_milestone(
                "assembling-machine-placed",
                observe=_obs(
                    entities=[{"name": "assembling-machine-1", "force": "player"}]
                ),
            ).ok
        )
        unknown = evaluate_milestone("lab-fed")
        self.assertFalse(unknown.ok)
        self.assertEqual(unknown.detail.get("error"), "unknown milestone")


if __name__ == "__main__":
    unittest.main()
