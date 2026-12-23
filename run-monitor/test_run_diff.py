"""Unit tests for victory vs milestone run_type, --mode, and Diff Runs (#938)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from collector import PollResult  # noqa: E402
from history import (  # noqa: E402
    RUN_TYPE_MILESTONE,
    RUN_TYPE_VICTORY,
    RunHistoryStore,
    resolve_run_type,
)
from serve import build_arg_parser  # noqa: E402
from state import RunState  # noqa: E402
from trace_tail import TraceSnapshot  # noqa: E402


def _empty_trace() -> TraceSnapshot:
    return TraceSnapshot(
        available=False,
        events=[],
        total_seen=0,
        skipped_lines=0,
        last_event_ts=None,
        last_event_epoch=None,
    )


class TestRunTypeAndDiff(unittest.TestCase):
    def test_resolve_run_type_explicit_and_legacy_fallback(self) -> None:
        self.assertEqual(resolve_run_type("victory", "smelt-iron"), RUN_TYPE_VICTORY)
        self.assertEqual(resolve_run_type("milestone", None), RUN_TYPE_MILESTONE)
        self.assertEqual(resolve_run_type(None, "smelt-iron"), RUN_TYPE_MILESTONE)
        self.assertEqual(resolve_run_type(None, None), RUN_TYPE_VICTORY)
        self.assertEqual(resolve_run_type("bogus", "belt-mall"), RUN_TYPE_MILESTONE)
        self.assertEqual(resolve_run_type("bogus", None), RUN_TYPE_VICTORY)

    def test_cli_mode_flag_defaults_and_choices(self) -> None:
        parser = build_arg_parser()
        args_default = parser.parse_args([])
        self.assertEqual(args_default.mode, "auto")
        args_v = parser.parse_args(["--mode", "victory"])
        self.assertEqual(args_v.mode, "victory")
        args_m = parser.parse_args(["--mode", "milestone", "--target", "smelt-iron"])
        self.assertEqual(args_m.mode, "milestone")

    def test_run_state_exposes_and_persists_run_type(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store_path = Path(tmp) / "history.json"
            store = RunHistoryStore(store_path)

            st_v = RunState(target=None, mode="auto", history=store)
            self.assertEqual(st_v.run_type, RUN_TYPE_VICTORY)
            snap_v = st_v.update(
                PollResult(connected=True, state={"tick": 600}),
                _empty_trace(),
                now=100.0,
            )
            self.assertEqual(snap_v["run_type"], RUN_TYPE_VICTORY)
            active = store.get_active()
            self.assertIsNotNone(active)
            assert active is not None
            self.assertEqual(active["run_type"], RUN_TYPE_VICTORY)

            st_m = RunState(target="smelt-iron", mode="auto", history=RunHistoryStore(None))
            self.assertEqual(st_m.run_type, RUN_TYPE_MILESTONE)
            self.assertEqual(st_m.snapshot()["run_type"], RUN_TYPE_MILESTONE)

            # Explicit override: full ladder tagged as milestone
            st_override = RunState(target=None, mode="milestone", history=RunHistoryStore(None))
            self.assertEqual(st_override.run_type, RUN_TYPE_MILESTONE)

    def test_history_loads_legacy_rows_without_run_type(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store_path = Path(tmp) / "history.json"
            store_path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "active_run": None,
                        "runs": [
                            {
                                "run_id": "2026-12-20T00:00:00Z",
                                "started_at": "2026-12-20T00:00:00Z",
                                "target": "red-science-scaled",
                                "milestones": {},
                            },
                            {
                                "run_id": "2026-12-21T00:00:00Z",
                                "started_at": "2026-12-21T00:00:00Z",
                                "target": None,
                                "milestones": {},
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            store = RunHistoryStore(store_path)
            runs = store.list_runs()
            by_id = {r["run_id"]: r for r in runs}
            self.assertEqual(by_id["2026-12-20T00:00:00Z"]["run_type"], RUN_TYPE_MILESTONE)
            self.assertEqual(by_id["2026-12-21T00:00:00Z"]["run_type"], RUN_TYPE_VICTORY)

    def test_index_html_has_run_type_pacing_and_diff_ui(self) -> None:
        html = (_HERE / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="run-type-pill"', html)
        self.assertIn('id="pacing-pill"', html)
        self.assertIn('id="history-type-filter"', html)
        self.assertIn('id="btn-history-diff"', html)
        self.assertIn('id="history-diff-view"', html)
        self.assertIn('id="diff-select-a"', html)
        self.assertIn('id="diff-select-b"', html)
        self.assertIn("function renderHistoryDiff", html)


if __name__ == "__main__":
    unittest.main()
