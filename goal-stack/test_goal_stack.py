"""Offline unittest for goal-stack ordering (no Factorio)."""

from __future__ import annotations

import unittest

from api import current, get_milestone, list_milestones, next_after
from milestones import MILESTONE_IDS, MILESTONES


class TestGoalStack(unittest.TestCase):
    def test_ordered_through_assembler_place(self) -> None:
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
            ],
        )
        self.assertEqual(ids, list(MILESTONE_IDS))
        self.assertEqual(len(MILESTONES), 11)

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
        self.assertEqual(next_after("assembling-machine-placed"), None)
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
        self.assertIsNone(get_milestone("lab-fed"))


if __name__ == "__main__":
    unittest.main()
