"""Offline unittest for critic/verify_milestone.py CLI (#687; no Factorio)."""

from __future__ import annotations

import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import verify_milestone  # noqa: E402
from test_critic import (  # noqa: E402
    GREEN_FACTORY,
    _green_tech,
    _inv,
    _obs,
    _window,
)


def _run(argv: list[str]) -> tuple[int, dict[str, Any]]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = verify_milestone.main(argv)
    return code, json.loads(buf.getvalue())


def _snapshot(**extra: Any) -> str:
    snap = {
        "state": {"agent": {"position": {"x": 0, "y": 0}}},
        "inventory": _inv(),
        "observe": _obs(entities=GREEN_FACTORY),
        "research": _green_tech(),
        "samples": _window(),
    }
    snap.update(extra)
    return json.dumps(snap)


class TestVerifyMilestone(unittest.TestCase):
    def test_happy_path(self) -> None:
        code, out = _run(["logistic-science-automated", _snapshot()])
        self.assertEqual(code, 0)
        self.assertTrue(out["ok"])
        self.assertEqual(out["check"], "logistic-science-automated")
        self.assertEqual(
            out["detail"]["sustained"]["detail"]["rate"]["channel"],
            "flow_output",
        )

    def test_unknown_id_fails_closed(self) -> None:
        code, out = _run(["no-such-milestone", _snapshot()])
        self.assertEqual(code, 1)
        self.assertFalse(out["ok"])

    def test_sustained_gate_end_to_end_via_evaluate(self) -> None:
        # Snapshot without samples → sustained gate fails closed (exit 1).
        code, out = _run(
            ["logistic-science-automated", _snapshot(samples=None)]
        )
        self.assertEqual(code, 1)
        self.assertFalse(out["ok"])
        self.assertEqual(
            out["detail"]["sustained"]["reason"], "missing samples"
        )

    def test_bad_json_fails_closed(self) -> None:
        code, out = _run(["logistic-science-automated", "{not json"])
        self.assertEqual(code, 1)
        self.assertFalse(out["ok"])

    def test_missing_args(self) -> None:
        code, _ = _run([])
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()