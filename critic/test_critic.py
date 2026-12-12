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
from sustained import evaluate_sustained

GREEN_PACK = "logistic-science-pack"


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


def _green_tech() -> dict:
    """Current tech whose science cost includes logistic-science-pack."""
    return {
        "ok": True,
        "current_research": "steel-processing",
        "research_progress": 0.2,
        "technologies": [
            {
                "name": "steel-processing",
                "researched": False,
                "current": True,
                "science_cost": {
                    "ingredients": [
                        {"name": "automation-science-pack", "amount": 1},
                        {"name": "logistic-science-pack", "amount": 1},
                    ]
                },
            }
        ],
    }


GREEN_FACTORY = [
    {"name": "assembling-machine-1", "force": "player", "status": "working"},
    {"name": "transport-belt", "force": "player"},
    {"name": "inserter", "force": "player"},
    {"name": "lab", "force": "player", "status": "working"},
]


def _window(
    *,
    flow=(5, 8, 11, 14),
    pack_counts=(2, 2, 2, 2),
    lab_statuses=("working", "working", "working", "working"),
    times=(1000.0, 1020.0, 1040.0, 1060.0),
    research: dict | None = None,
    no_flow: bool = False,
    unit_numbers=(7, 7, 7, 7),
    positions=((0.5, 0.5), (0.5, 0.5), (0.5, 0.5), (0.5, 0.5)),
) -> list:
    """Synthetic ≥60 s sustained window (#687 fake samples)."""
    research = _green_tech() if research is None else research
    out: list[dict] = []
    for i, t in enumerate(times):
        px, py = positions[i]
        sample = {
            "t": t,
            "observe": _obs(
                entities=[
                    {
                        "name": "lab",
                        "force": "player",
                        "status": lab_statuses[i],
                        "position": {"x": px, "y": py},
                    }
                ]
            ),
            "entity_inventories": {
                "lab": {
                    "position": {"x": px, "y": py},
                    "unit_number": unit_numbers[i],
                    "inventories": {
                        "output": {
                            "items": [
                                {
                                    "name": "logistic-science-pack",
                                    "count": pack_counts[i],
                                }
                            ]
                        }
                    },
                }
            },
            "research": research,
        }
        if not no_flow:
            sample["flow_output"] = {"logistic-science-pack": flow[i]}
        out.append(sample)
    return out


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

    def test_steam_power_online(self) -> None:
        steam_entities = [
            {"name": "offshore-pump", "force": "player", "ghost": False},
            {
                "name": "boiler",
                "force": "player",
                "ghost": False,
                "status": "working",
                "fluidboxes": [{"name": "steam", "amount": 120.0}],
            },
            {"name": "steam-engine", "force": "player", "ghost": False, "status": "working"},
            {"name": "small-electric-pole", "force": "player", "ghost": False},
        ]
        res = evaluate_milestone(
            "steam-power-online",
            observe=_obs(entities=steam_entities),
            entity_inventories={"boiler": {"inventories": {"fuel": {"items": [{"name": "coal", "count": 5}]}}}},
        )
        self.assertTrue(res.ok)
        self.assertTrue(res.detail["fuel_hint"])

        # Pass with steam fluidbox even when engine status is idle/normal.
        fluid_only = [
            {"name": "offshore-pump", "force": "player"},
            {"name": "boiler", "force": "player", "status": "normal"},
            {
                "name": "steam-engine",
                "force": "player",
                "status": "normal",
                "fluidboxes": [{"name": "steam", "amount": 50}],
            },
            {"name": "medium-electric-pole", "force": "player"},
        ]
        self.assertTrue(evaluate_milestone("steam-power-online", observe=_obs(entities=fluid_only)).ok)

        # Reject dry / unconnected machines (no working status, no steam fluid).
        dry = [
            {"name": "offshore-pump", "force": "player"},
            {"name": "boiler", "force": "player", "status": "no_fuel", "fluidboxes": [{"name": "water", "amount": 100}]},
            {"name": "steam-engine", "force": "player", "status": "no_fluid"},
            {"name": "small-electric-pole", "force": "player"},
        ]
        self.assertFalse(evaluate_milestone("steam-power-online", observe=_obs(entities=dry)).ok)

        # Reject missing pole, ghost steam engine, or enemy force.
        self.assertFalse(evaluate_milestone("steam-power-online", observe=_obs(entities=steam_entities[:-1])).ok)
        ghost_engine = [
            *steam_entities[:2],
            {"name": "steam-engine", "force": "player", "ghost": True, "status": "working"},
            steam_entities[3],
        ]
        self.assertFalse(evaluate_milestone("steam-power-online", observe=_obs(entities=ghost_engine)).ok)
        enemy_boiler = [
            steam_entities[0],
            {"name": "boiler", "force": "enemy", "status": "working"},
            *steam_entities[2:],
        ]
        self.assertFalse(evaluate_milestone("steam-power-online", observe=_obs(entities=enemy_boiler)).ok)

    def test_assembler_producing(self) -> None:
        working = [
            {"name": "assembling-machine-1", "force": "player", "ghost": False, "status": "working"},
            {"name": "inserter", "force": "player", "ghost": False},
        ]
        self.assertTrue(evaluate_milestone("assembler-producing", observe=_obs(entities=working)).ok)

        # Pass via assembler output inventory when status is idle/no_ingredients.
        with_output = [
            {"name": "assembling-machine-2", "force": "player", "status": "no_ingredients"},
            {"name": "burner-inserter", "force": "player"},
        ]
        self.assertTrue(
            evaluate_milestone(
                "assembler-producing",
                observe=_obs(entities=with_output),
                entity_inventories={
                    "assembling-machine-2": {
                        "inventories": {"output": {"items": [{"name": "iron-gear-wheel", "count": 4}]}}
                    }
                },
            ).ok
        )

        # Reject no_recipe, no_power, ghost, missing inserter, and hand-craft-only cheat.
        no_recipe = [
            {"name": "assembling-machine-1", "force": "player", "status": "no_recipe"},
            {"name": "inserter", "force": "player"},
        ]
        self.assertFalse(
            evaluate_milestone(
                "assembler-producing",
                observe=_obs(entities=no_recipe),
                inventory=_inv(**{"iron-gear-wheel": 20}),
            ).ok
        )
        no_power = [
            {"name": "assembling-machine-1", "force": "player", "status": "no_power"},
            {"name": "inserter", "force": "player"},
        ]
        self.assertFalse(evaluate_milestone("assembler-producing", observe=_obs(entities=no_power)).ok)
        self.assertFalse(evaluate_milestone("assembler-producing", observe=_obs(entities=[working[0]])).ok)
        ghost_asm = [
            {"name": "assembling-machine-1", "force": "player", "ghost": True, "status": "working"},
            {"name": "inserter", "force": "player"},
        ]
        self.assertFalse(evaluate_milestone("assembler-producing", observe=_obs(entities=ghost_asm)).ok)

    def test_red_science_automated(self) -> None:
        factory = [
            {"name": "assembling-machine-1", "force": "player", "status": "working"},
            {"name": "transport-belt", "force": "player"},
            {"name": "inserter", "force": "player"},
            {"name": "lab", "force": "player", "status": "working"},
        ]
        self.assertTrue(evaluate_milestone("red-science-automated", observe=_obs(entities=factory)).ok)

        # Pass when lab is idle in observe but packs sit in lab input or research progresses.
        idle_lab = [*factory[:-1], {"name": "lab", "force": "player", "status": "normal"}]
        self.assertTrue(
            evaluate_milestone(
                "red-science-automated",
                observe=_obs(entities=idle_lab),
                entity_inventories={
                    "lab": {
                        "inventories": {
                            "input": {"items": [{"name": "automation-science-pack", "count": 2}]}
                        }
                    }
                },
            ).ok
        )
        self.assertTrue(
            evaluate_milestone(
                "red-science-automated",
                observe=_obs(entities=idle_lab),
                research=_research(current="logistics", progress=0.25),
            ).ok
        )

        # Reject hand-craft-only packs in character inventory (no live factory flow).
        self.assertFalse(
            evaluate_milestone(
                "red-science-automated",
                observe=_obs(entities=idle_lab),
                inventory=_inv(**{"automation-science-pack": 10}),
            ).ok
        )
        # Reject unconfigured assembler, unpowered lab, or missing belt/inserter.
        no_recipe = [{"name": "assembling-machine-1", "force": "player", "status": "no_recipe"}, *factory[1:]]
        self.assertFalse(evaluate_milestone("red-science-automated", observe=_obs(entities=no_recipe)).ok)
        unpowered_lab = [*factory[:-1], {"name": "lab", "force": "player", "status": "no_power"}]
        self.assertFalse(
            evaluate_milestone(
                "red-science-automated",
                observe=_obs(entities=unpowered_lab),
                research=_research(current="logistics", progress=0.5),
            ).ok
        )
        no_belt = [factory[0], factory[2], factory[3]]
        self.assertFalse(evaluate_milestone("red-science-automated", observe=_obs(entities=no_belt)).ok)

    def test_logistic_science_automated(self) -> None:
        # Pass: structure + synthetic 4-sample sustained window (moving
        # flow-output counters, powered, target pack in lab output) +
        # active green-pack tech.
        result = evaluate_milestone(
            "logistic-science-automated",
            observe=_obs(entities=GREEN_FACTORY),
            research=_green_tech(),
            samples=_window(),
        )
        self.assertTrue(result.ok, result.detail)
        self.assertEqual(
            result.detail["sustained"]["detail"]["rate"]["channel"],
            "flow_output",
        )

        # One flat interval tolerated while window delta stays > 0.
        self.assertTrue(
            evaluate_milestone(
                "logistic-science-automated",
                observe=_obs(entities=GREEN_FACTORY),
                research=_green_tech(),
                samples=_window(flow=(5, 5, 11, 14)),
            ).ok
        )

        # Missing samples → fail closed (belt-only / hand-craft stockpiles
        # no longer satisfy the gate).
        no_samples = evaluate_milestone(
            "logistic-science-automated",
            observe=_obs(entities=GREEN_FACTORY),
            research=_green_tech(),
            inventory=_inv(**{"logistic-science-pack": 10}),
            entity_inventories={
                "assembling-machine-1": {
                    "inventories": {
                        "output": {
                            "items": [
                                {"name": "logistic-science-pack", "count": 1}
                            ]
                        }
                    }
                }
            },
        )
        self.assertFalse(no_samples.ok)
        self.assertEqual(
            no_samples.detail["sustained"]["reason"], "missing samples"
        )

        # Span < 60 s → fail.
        self.assertFalse(
            evaluate_milestone(
                "logistic-science-automated",
                observe=_obs(entities=GREEN_FACTORY),
                research=_green_tech(),
                samples=_window(times=(1000.0, 1010.0, 1020.0, 1030.0)),
            ).ok
        )
        # < 4 samples → fail.
        self.assertFalse(
            evaluate_milestone(
                "logistic-science-automated",
                observe=_obs(entities=GREEN_FACTORY),
                research=_green_tech(),
                samples=_window(times=(1000.0, 1020.0, 1040.0))[:3],
            ).ok
        )
        # Window rate delta = 0 (stalled lab) → fail.
        stalled = evaluate_milestone(
            "logistic-science-automated",
            observe=_obs(entities=GREEN_FACTORY),
            research=_green_tech(),
            samples=_window(flow=(5, 5, 5, 5)),
        )
        self.assertFalse(stalled.ok)
        self.assertIn("rate", str(stalled.detail["sustained"]["reason"]))
        # Flat intervals beyond the restock tolerance → fail.
        self.assertFalse(
            evaluate_milestone(
                "logistic-science-automated",
                observe=_obs(entities=GREEN_FACTORY),
                research=_green_tech(),
                samples=_window(flow=(5, 5, 5, 11)),
            ).ok
        )
        # One unpowered sample → fail.
        self.assertFalse(
            evaluate_milestone(
                "logistic-science-automated",
                observe=_obs(entities=GREEN_FACTORY),
                research=_green_tech(),
                samples=_window(
                    lab_statuses=("working", "no_power", "working", "working")
                ),
            ).ok
        )
        # Current = empty-ingredients trigger tech → fail (rate 0 by design).
        trigger_tech = {
            "ok": True,
            "current_research": "electronics",
            "research_progress": 0.5,
            "technologies": [
                {
                    "name": "electronics",
                    "researched": False,
                    "current": True,
                    "science_cost": {"ingredients": []},
                }
            ],
        }
        self.assertFalse(
            evaluate_milestone(
                "logistic-science-automated",
                observe=_obs(entities=GREEN_FACTORY),
                research=trigger_tech,
                samples=_window(research=trigger_tech),
            ).ok
        )
        # Current = the pack's own red-cost unlock tech → fail by construction.
        unlock_tech = {
            "ok": True,
            "current_research": "logistic-science-pack",
            "research_progress": 0.5,
            "technologies": [
                {
                    "name": "logistic-science-pack",
                    "researched": False,
                    "current": True,
                    "science_cost": {
                        "ingredients": [
                            {"name": "automation-science-pack", "amount": 1}
                        ]
                    },
                }
            ],
        }
        self.assertFalse(
            evaluate_milestone(
                "logistic-science-automated",
                observe=_obs(entities=GREEN_FACTORY),
                research=unlock_tech,
                samples=_window(research=unlock_tech),
            ).ok
        )
        # Red-only current tech + hand-craft inventory, with a synthetic
        # window on the red tech → still rejected.
        red_only_tech = {
            "ok": True,
            "current_research": "logistics",
            "research_progress": 0.5,
            "technologies": [
                {
                    "name": "logistics",
                    "researched": False,
                    "current": True,
                    "science_cost": {
                        "ingredients": [
                            {"name": "automation-science-pack", "amount": 1}
                        ]
                    },
                }
            ],
        }
        self.assertFalse(
            evaluate_milestone(
                "logistic-science-automated",
                observe=_obs(entities=GREEN_FACTORY),
                research=red_only_tech,
                inventory=_inv(**{"logistic-science-pack": 10}),
                samples=_window(research=red_only_tech),
            ).ok
        )
        # Structure rejects: no_recipe assembler / unpowered lab in the
        # top-level snapshot.
        no_recipe = [
            {
                "name": "assembling-machine-1",
                "force": "player",
                "status": "no_recipe",
            },
            *GREEN_FACTORY[1:],
        ]
        self.assertFalse(
            evaluate_milestone(
                "logistic-science-automated",
                observe=_obs(entities=no_recipe),
                research=_green_tech(),
                samples=_window(),
            ).ok
        )
        unpowered_lab = [
            *GREEN_FACTORY[:-1],
            {"name": "lab", "force": "player", "status": "no_power"},
        ]
        self.assertFalse(
            evaluate_milestone(
                "logistic-science-automated",
                observe=_obs(entities=unpowered_lab),
                research=_green_tech(),
                samples=_window(),
            ).ok
        )

    def test_logistic_science_automated_fallback_channel(self) -> None:
        # Missing flow_output channel → lab pack-count delta fallback,
        # surfaced in detail (not hidden).
        result = evaluate_milestone(
            "logistic-science-automated",
            observe=_obs(entities=GREEN_FACTORY),
            research=_green_tech(),
            samples=_window(no_flow=True, pack_counts=(2, 2, 3, 4)),
        )
        self.assertTrue(result.ok, result.detail)
        rate = result.detail["sustained"]["detail"]["rate"]
        self.assertEqual(rate["channel"], "lab_pack_count")
        self.assertGreater(rate["window_delta"], 0)

    def test_sustained_window_rules(self) -> None:
        # Direct helper checks: gap > 20 s and non-numeric t fail closed.
        bad_gap = _window(times=(1000.0, 1020.0, 1040.0, 1080.0))
        self.assertFalse(evaluate_sustained(bad_gap, pack=GREEN_PACK)["ok"])
        bad_t = _window()
        bad_t[2]["t"] = None
        self.assertFalse(evaluate_sustained(bad_t, pack=GREEN_PACK)["ok"])

    def test_steel_smelting_online(self) -> None:
        entities = [
            {"name": "boiler", "force": "player", "status": "working"},
            {"name": "inserter", "force": "player"},
            {"name": "stone-furnace", "force": "player", "status": "working"},
        ]
        furnace_inv = {
            "stone-furnace": {
                "inventories": {"output": {"items": [{"name": "steel-plate", "count": 3}]}}
            }
        }
        self.assertTrue(
            evaluate_milestone(
                "steel-smelting-online",
                observe=_obs(entities=entities),
                entity_inventories=furnace_inv,
            ).ok
        )

        # Reject character-only steel-plate or iron-plate input without steel output.
        self.assertFalse(
            evaluate_milestone(
                "steel-smelting-online",
                observe=_obs(entities=entities),
                inventory=_inv(**{"steel-plate": 10}),
                entity_inventories={
                    "stone-furnace": {
                        "inventories": {"input": {"items": [{"name": "iron-plate", "count": 5}]}}
                    }
                },
            ).ok
        )
        # Reject un-fueled boiler, missing inserter, ghost furnace, or enemy furnace.
        no_fuel_boiler = [{"name": "boiler", "force": "player", "status": "no_fuel"}, *entities[1:]]
        self.assertFalse(
            evaluate_milestone(
                "steel-smelting-online",
                observe=_obs(entities=no_fuel_boiler),
                entity_inventories=furnace_inv,
            ).ok
        )
        no_inserter = [entities[0], entities[2]]
        self.assertFalse(
            evaluate_milestone(
                "steel-smelting-online",
                observe=_obs(entities=no_inserter),
                entity_inventories=furnace_inv,
            ).ok
        )
        ghost_furnace = [*entities[:2], {"name": "stone-furnace", "force": "player", "ghost": True}]
        self.assertFalse(
            evaluate_milestone(
                "steel-smelting-online",
                observe=_obs(entities=ghost_furnace),
                entity_inventories=furnace_inv,
            ).ok
        )
        enemy_furnace = [*entities[:2], {"name": "stone-furnace", "force": "enemy", "status": "working"}]
        self.assertFalse(
            evaluate_milestone(
                "steel-smelting-online",
                observe=_obs(entities=enemy_furnace),
                entity_inventories=furnace_inv,
            ).ok
        )

    def test_chemical_science_automated(self) -> None:
        oil_factory = [
            {"name": "pumpjack", "force": "player", "status": "working"},
            {
                "name": "oil-refinery",
                "force": "player",
                "status": "working",
                "fluidboxes": [{"name": "petroleum-gas", "amount": 80}],
            },
            {"name": "chemical-plant", "force": "player", "status": "working"},
            {"name": "assembling-machine-2", "force": "player", "status": "working"},
            {"name": "lab", "force": "player", "status": "working"},
        ]
        blue_inv = {
            "lab": {
                "inventories": {"input": {"items": [{"name": "chemical-science-pack", "count": 2}]}}
            }
        }
        self.assertTrue(
            evaluate_milestone(
                "chemical-science-automated",
                observe=_obs(entities=oil_factory),
                entity_inventories=blue_inv,
            ).ok
        )
        # Pass via blue-pack tech progress/completion.
        blue_tech = {
            "ok": True,
            "current_research": "robotics",
            "research_progress": 0.15,
            "technologies": [
                {
                    "name": "robotics",
                    "researched": False,
                    "current": True,
                    "science_cost": {
                        "ingredients": [
                            {"name": "automation-science-pack", "amount": 1},
                            {"name": "logistic-science-pack", "amount": 1},
                            {"name": "chemical-science-pack", "amount": 1},
                        ]
                    },
                }
            ],
        }
        self.assertTrue(
            evaluate_milestone(
                "chemical-science-automated",
                observe=_obs(entities=oil_factory),
                research=blue_tech,
            ).ok
        )

        # Reject hand-craft-only blue packs, dry/unconnected oil machines, or missing refinery/chem-plant.
        self.assertFalse(
            evaluate_milestone(
                "chemical-science-automated",
                observe=_obs(entities=oil_factory),
                inventory=_inv(**{"chemical-science-pack": 5}),
            ).ok
        )
        dry_oil = [
            {"name": "pumpjack", "force": "player"},
            {"name": "oil-refinery", "force": "player", "status": "no_ingredients"},
            {"name": "chemical-plant", "force": "player", "status": "no_ingredients"},
            {"name": "assembling-machine-2", "force": "player", "status": "working"},
            {"name": "lab", "force": "player", "status": "working"},
        ]
        self.assertFalse(
            evaluate_milestone(
                "chemical-science-automated",
                observe=_obs(entities=dry_oil),
                entity_inventories=blue_inv,
            ).ok
        )
        ghost_pumpjack = [{"name": "pumpjack", "force": "player", "ghost": True}, *oil_factory[1:]]
        self.assertFalse(
            evaluate_milestone(
                "chemical-science-automated",
                observe=_obs(entities=ghost_pumpjack),
                entity_inventories=blue_inv,
            ).ok
        )

    def test_defense_automated(self) -> None:
        # Gun turret + inserter + wall passes; bare gun turret without inserter fails.
        gun_def = [
            {"name": "stone-wall", "force": "player"},
            {"name": "gun-turret", "force": "player"},
            {"name": "inserter", "force": "player"},
        ]
        self.assertTrue(evaluate_milestone("defense-automated", observe=_obs(entities=gun_def)).ok)
        self.assertFalse(evaluate_milestone("defense-automated", observe=_obs(entities=gun_def[:2])).ok)

        # Powered laser turret + gate passes; unpowered laser turret fails.
        laser_ok = [
            {"name": "gate", "force": "player"},
            {"name": "laser-turret", "force": "player", "status": "normal"},
        ]
        self.assertTrue(evaluate_milestone("defense-automated", observe=_obs(entities=laser_ok)).ok)
        laser_no_power = [
            {"name": "stone-wall", "force": "player"},
            {"name": "laser-turret", "force": "player", "status": "no_power"},
        ]
        self.assertFalse(evaluate_milestone("defense-automated", observe=_obs(entities=laser_no_power)).ok)

        # Fueled flamethrower passes; dry flamethrower or missing wall fails.
        flame_ok = [
            {"name": "stone-wall", "force": "player"},
            {
                "name": "flamethrower-turret",
                "force": "player",
                "fluidboxes": [{"name": "light-oil", "amount": 40}],
            },
        ]
        self.assertTrue(evaluate_milestone("defense-automated", observe=_obs(entities=flame_ok)).ok)
        self.assertFalse(evaluate_milestone("defense-automated", observe=_obs(entities=[flame_ok[1]])).ok)

    def test_robotics_online(self) -> None:
        base = [
            {"name": "roboport", "force": "player", "status": "normal"},
            {"name": "assembling-machine-2", "force": "player", "status": "working"},
            {"name": "passive-provider-chest", "force": "player"},
        ]
        # Pass via flying construction-robot or robot in passive-provider-chest output.
        self.assertTrue(
            evaluate_milestone(
                "robotics-online",
                observe=_obs(entities=[*base, {"name": "construction-robot", "force": "player"}]),
            ).ok
        )
        self.assertTrue(
            evaluate_milestone(
                "robotics-online",
                observe=_obs(entities=base),
                entity_inventories={
                    "passive-provider-chest": {
                        "inventories": {"output": {"items": [{"name": "construction-robot", "count": 5}]}}
                    }
                },
            ).ok
        )

        # Reject character-only construction-robot hand-craft cheat, unpowered roboport, or missing mall.
        self.assertFalse(
            evaluate_milestone(
                "robotics-online",
                observe=_obs(entities=base),
                inventory=_inv(**{"construction-robot": 10}),
            ).ok
        )
        no_power_port = [
            {"name": "roboport", "force": "player", "status": "no_power"},
            *base[1:],
            {"name": "construction-robot", "force": "player"},
        ]
        self.assertFalse(evaluate_milestone("robotics-online", observe=_obs(entities=no_power_port)).ok)
        no_mall = [base[0], {"name": "construction-robot", "force": "player"}]
        self.assertFalse(evaluate_milestone("robotics-online", observe=_obs(entities=no_mall)).ok)

    def test_rocket_silo_active(self) -> None:
        # Working powered silo passes; powered silo with fed rocket-part ingredients passes.
        working_silo = [{"name": "rocket-silo", "force": "player", "status": "working"}]
        self.assertTrue(evaluate_milestone("rocket-silo-active", observe=_obs(entities=working_silo)).ok)

        idle_silo = [{"name": "rocket-silo", "force": "player", "status": "no_ingredients"}]
        silo_inv = {
            "rocket-silo": {
                "inventories": {"input": {"items": [{"name": "processing-unit", "count": 10}]}}
            }
        }
        self.assertTrue(
            evaluate_milestone(
                "rocket-silo-active",
                observe=_obs(entities=idle_silo),
                entity_inventories=silo_inv,
            ).ok
        )

        # Reject empty idle silo, unpowered silo, ghost silo, enemy silo, and hand-held ingredients.
        self.assertFalse(
            evaluate_milestone(
                "rocket-silo-active",
                observe=_obs(entities=idle_silo),
                inventory=_inv(**{"processing-unit": 20, "rocket-fuel": 10}),
            ).ok
        )
        no_power = [{"name": "rocket-silo", "force": "player", "status": "no_power"}]
        self.assertFalse(
            evaluate_milestone(
                "rocket-silo-active",
                observe=_obs(entities=no_power),
                entity_inventories=silo_inv,
            ).ok
        )
        ghost = [{"name": "rocket-silo", "force": "player", "ghost": True, "status": "working"}]
        self.assertFalse(evaluate_milestone("rocket-silo-active", observe=_obs(entities=ghost)).ok)
        enemy = [{"name": "rocket-silo", "force": "enemy", "status": "working"}]
        self.assertFalse(evaluate_milestone("rocket-silo-active", observe=_obs(entities=enemy)).ok)

    def test_space_science_online(self) -> None:
        hub = [{"name": "space-platform-hub", "force": "player", "ghost": False}]
        lab_space = {
            "lab": {"inventories": {"input": {"items": [{"name": "space-science-pack", "count": 4}]}}}
        }
        # Pass via space-platform-hub + lab input or unloaded chest output or white-science tech.
        self.assertTrue(
            evaluate_milestone(
                "space-science-online",
                observe=_obs(entities=hub),
                entity_inventories=lab_space,
            ).ok
        )
        self.assertTrue(
            evaluate_milestone(
                "space-science-online",
                state={"surface_count": 2},
                entity_inventories={
                    "steel-chest": {
                        "inventories": {"output": {"items": [{"name": "space-science-pack", "count": 10}]}}
                    }
                },
            ).ok
        )
        white_tech = {
            "ok": True,
            "current_research": "planet-discovery-vulcanus",
            "research_progress": 0.1,
            "technologies": [
                {
                    "name": "planet-discovery-vulcanus",
                    "researched": False,
                    "current": True,
                    "science_cost": {
                        "ingredients": [{"name": "space-science-pack", "amount": 1}]
                    },
                }
            ],
        }
        self.assertTrue(
            evaluate_milestone(
                "space-science-online",
                observe=_obs(entities=hub),
                research=white_tech,
            ).ok
        )

        # Reject Nauvis-only save (surface_count=1, no hub), ghost hub, or character-only packs.
        self.assertFalse(
            evaluate_milestone(
                "space-science-online",
                state={"surface_count": 1},
                entity_inventories=lab_space,
            ).ok
        )
        self.assertFalse(
            evaluate_milestone(
                "space-science-online",
                observe=_obs(entities=[{"name": "space-platform-hub", "force": "player", "ghost": True}]),
                entity_inventories=lab_space,
            ).ok
        )
        self.assertFalse(
            evaluate_milestone(
                "space-science-online",
                observe=_obs(entities=hub),
                inventory=_inv(**{"space-science-pack": 50}),
            ).ok
        )


if __name__ == "__main__":
    unittest.main()
