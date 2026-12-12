"""Offline unittest for goal-stack ordering (no Factorio)."""

from __future__ import annotations

import unittest

from api import current, get_milestone, list_milestones, next_after
from milestones import MILESTONE_IDS, MILESTONES


class TestGoalStack(unittest.TestCase):
    def test_ordered_through_space_science_online(self) -> None:
        ids = [m.id for m in list_milestones()]
        self.assertEqual(
            ids,
            [
                "agent-alive",
                "iron-ore-in-hand-or-sight",
                "burner-machines-placed",
                "iron-plates-held",
                "copper-ore-in-hand-or-sight",
                "copper-plates-held",
                "automation-science-held",
                "lab-placed",
                "automation-researched",
                "assembling-machine-held",
                "assembling-machine-placed",
                "steam-power-online",
                "assembler-producing",
                "red-science-automated",
                "logistic-science-automated",
                "steel-smelting-online",
                "chemical-science-automated",
                "defense-automated",
                "robotics-online",
                "rocket-silo-active",
                "space-science-online",
            ],
        )
        self.assertEqual(ids, list(MILESTONE_IDS))
        self.assertEqual(len(MILESTONES), 21)

    def test_current_and_next(self) -> None:
        self.assertEqual(current(None).id, "agent-alive")
        self.assertEqual(current(set()).id, "agent-alive")
        self.assertEqual(current({"agent-alive"}).id, "iron-ore-in-hand-or-sight")
        done = set(MILESTONE_IDS)
        self.assertIsNone(current(done))
        self.assertEqual(next_after("agent-alive").id, "iron-ore-in-hand-or-sight")
        self.assertEqual(next_after("iron-plates-held").id, "copper-ore-in-hand-or-sight")
        self.assertEqual(next_after("automation-science-held").id, "lab-placed")
        self.assertEqual(next_after("lab-placed").id, "automation-researched")
        self.assertEqual(next_after("automation-researched").id, "assembling-machine-held")
        self.assertEqual(next_after("assembling-machine-held").id, "assembling-machine-placed")
        self.assertEqual(next_after("assembling-machine-placed").id, "steam-power-online")
        self.assertEqual(next_after("steam-power-online").id, "assembler-producing")
        self.assertEqual(next_after("assembler-producing").id, "red-science-automated")
        self.assertEqual(next_after("red-science-automated").id, "logistic-science-automated")
        self.assertEqual(next_after("logistic-science-automated").id, "steel-smelting-online")
        self.assertEqual(next_after("steel-smelting-online").id, "chemical-science-automated")
        self.assertEqual(next_after("chemical-science-automated").id, "defense-automated")
        self.assertEqual(next_after("defense-automated").id, "robotics-online")
        self.assertEqual(next_after("robotics-online").id, "rocket-silo-active")
        self.assertEqual(next_after("rocket-silo-active").id, "space-science-online")
        self.assertEqual(next_after("space-science-online"), None)
        self.assertEqual(next_after("nope"), None)

    def test_get_milestone(self) -> None:
        m = get_milestone("automation-science-held")
        self.assertIsNotNone(m)
        self.assertIn("get_inventory", m.mcp_reads)
        self.assertIn("make-red-science", m.burner_skills)
        lab = get_milestone("lab-placed")
        self.assertIsNotNone(lab)
        self.assertIn("lab-research-automation", lab.burner_skills)
        researched = get_milestone("automation-researched")
        self.assertIsNotNone(researched)
        self.assertIn("get_research", researched.mcp_reads)
        held = get_milestone("assembling-machine-held")
        self.assertIsNotNone(held)
        self.assertIn("craft-place-crafting-machine", held.burner_skills)
        placed = get_milestone("assembling-machine-placed")
        self.assertIsNotNone(placed)
        self.assertIn("observe", placed.mcp_reads)
        steam = get_milestone("steam-power-online")
        self.assertIsNotNone(steam)
        self.assertIn("power-poles-and-steam", steam.burner_skills)
        producing = get_milestone("assembler-producing")
        self.assertIsNotNone(producing)
        self.assertIn("inserter-mechanics", producing.burner_skills)
        red_auto = get_milestone("red-science-automated")
        self.assertIsNotNone(red_auto)
        self.assertIn("get_research", red_auto.mcp_reads)
        self.assertIn("science-pack-crafting", red_auto.burner_skills)
        green_auto = get_milestone("logistic-science-automated")
        self.assertIsNotNone(green_auto)
        self.assertIn("get_research", green_auto.mcp_reads)
        self.assertIn("science-pack-crafting", green_auto.burner_skills)
        steel = get_milestone("steel-smelting-online")
        self.assertIsNotNone(steel)
        self.assertIn("smelting-and-furnaces", steel.burner_skills)
        chem = get_milestone("chemical-science-automated")
        self.assertIsNotNone(chem)
        self.assertIn("oil-processing-basics", chem.burner_skills)
        defense = get_milestone("defense-automated")
        self.assertIsNotNone(defense)
        self.assertIn("turrets-and-walls", defense.burner_skills)
        robotics = get_milestone("robotics-online")
        self.assertIsNotNone(robotics)
        self.assertIn("logistic-chest-roles", robotics.burner_skills)
        silo = get_milestone("rocket-silo-active")
        self.assertIsNotNone(silo)
        self.assertIn("rocket-silo-and-launch", silo.burner_skills)
        space = get_milestone("space-science-online")
        self.assertIsNotNone(space)
        self.assertIn("space-platform-basics", space.burner_skills)
        self.assertIn("get_research", space.mcp_reads)
        self.assertIsNone(get_milestone("lab-fed"))


if __name__ == "__main__":
    unittest.main()
