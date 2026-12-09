"""Offline unittest for goal-stack ordering (no Factorio)."""

from __future__ import annotations

import unittest

from api import current, get_milestone, list_milestones, next_after
from milestones import MILESTONE_IDS, MILESTONES


class TestGoalStack(unittest.TestCase):
    def test_ordered_through_plates(self) -> None:
        ids = [m.id for m in list_milestones()]
        self.assertEqual(
            ids,
            [
                "agent-alive",
                "iron-ore-in-hand-or-sight",
                "burner-machines-placed",
                "iron-plates-held",
            ],
        )
        self.assertEqual(ids, list(MILESTONE_IDS))
        self.assertEqual(len(MILESTONES), 4)

    def test_current_and_next(self) -> None:
        self.assertEqual(current(None).id, "agent-alive")
        self.assertEqual(current(set()).id, "agent-alive")
        self.assertEqual(current({"agent-alive"}).id, "iron-ore-in-hand-or-sight")
        done = set(MILESTONE_IDS)
        self.assertIsNone(current(done))
        self.assertEqual(next_after("agent-alive").id, "iron-ore-in-hand-or-sight")
        self.assertEqual(next_after("iron-plates-held"), None)
        self.assertEqual(next_after("nope"), None)

    def test_get_milestone(self) -> None:
        m = get_milestone("iron-plates-held")
        self.assertIsNotNone(m)
        self.assertIn("get_inventory", m.mcp_reads)
        self.assertIsNone(get_milestone("red-science"))


if __name__ == "__main__":
    unittest.main()
