"""Offline unittest suite for run-monitor persistence, rollover, and /api/history (#515)."""

from __future__ import annotations

import contextlib
import http.client
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any

from collector import PollResult
from history import (
    MAX_HISTORY_RUNS,
    SCHEMA_VERSION,
    RunHistoryStore,
    _sanitize_run,
    allocate_run_id,
    format_timing_tsv,
)
from serve import build_arg_parser, create_server
from state import RunState, _extract_agent
from trace_tail import TraceSnapshot


def _empty_trace() -> TraceSnapshot:
    return TraceSnapshot(False, [], 0, 0, None, None)


def _poll(
    *,
    tick: int | None = 180,
    x: float = 0.0,
    y: float = 0.0,
    researched: list[str] | None = None,
    checks: list[dict[str, Any]] | None = None,
    crafting_items: list[dict[str, Any]] | None = None,
    crafting_size: int | None = None,
) -> PollResult:
    items = crafting_items or []
    size = len(items) if crafting_size is None else crafting_size
    tech_rows = [{"name": name, "researched": True} for name in (researched or [])]
    state_payload: dict[str, Any] = {
        "speed": 1.0,
        "player_count": 0,
        "forces": [{"name": "player", "current_research": None, "research_progress": 0.0}],
        "agent": {
            "position": {"x": x, "y": y},
            "crafting_queue": {"size": size, "progress": 0.4, "items": items},
        },
    }
    if tick is not None:
        state_payload["tick"] = tick
    return PollResult(
        connected=True,
        error=None,
        mcp_version="0.3.33",
        mod_version="0.3.39",
        state=state_payload,
        inventory={"ok": True, "inventories": {"main": {"items": [], "distinct": 0, "count": 0}}},
        research={
            "ok": True,
            "current_research": None,
            "research_progress": 0.0,
            "technologies": tech_rows,
        },
        observe={"ok": True, "entities": [], "resources": []},
        observe_counts={"ok": True, "counts": {}, "status_counts": {}},
        checks=checks or [],
    )


def _sample_run(run_id: str, *, max_tick: int = 180, started_epoch: float = 1796985720.0) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "started_at": "2026-12-11T10:42:00Z",
        "started_epoch": started_epoch,
        "updated_at": "2026-12-11T10:42:10Z",
        "ended_at": None,
        "target": None,
        "mcp_version": "0.3.33",
        "mod_version": "0.3.39",
        "max_tick": max_tick,
        "last_reach_epoch": started_epoch + 3.0,
        "researched": ["automation"],
        "milestones": {
            "agent-alive": {
                "id": "agent-alive",
                "reached_at": "2026-12-11T10:42:03Z",
                "duration_s": 3.0,
                "elapsed_s": 3.0,
                "tick": 180,
                "game_time_s": 3.0,
            }
        },
    }


class TestRunHistoryStore(unittest.TestCase):
    def test_atomic_save_load_round_trip_and_parent_creation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store_path = Path(tmp) / "nested" / "dir" / "history.json"
            store = RunHistoryStore(store_path)
            self.assertTrue(store.enabled)
            self.assertIsNone(store.get_active())
            self.assertEqual(store.list_runs(), [])

            run = _sample_run("2026-12-11T10:42:00Z")
            self.assertTrue(store.save_active(run))
            self.assertTrue(store_path.exists())
            # No stray temp files left behind after atomic replace.
            self.assertEqual([p.name for p in store_path.parent.iterdir()], ["history.json"])

            raw = json.loads(store_path.read_text(encoding="utf-8"))
            self.assertEqual(raw["schema_version"], SCHEMA_VERSION)
            self.assertEqual(raw["active_run"]["run_id"], "2026-12-11T10:42:00Z")
            self.assertEqual(raw["active_run"]["milestones"]["agent-alive"]["tick"], 180)

            reloaded = RunHistoryStore(store_path)
            active = reloaded.get_active()
            self.assertIsNotNone(active)
            assert active is not None
            self.assertEqual(active["run_id"], "2026-12-11T10:42:00Z")
            self.assertEqual(active["researched"], ["automation"])
            self.assertEqual(active["milestones"]["agent-alive"]["game_time_s"], 3.0)

    def test_retention_cap_max_history_runs_newest_first(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store_path = Path(tmp) / "history.json"
            store = RunHistoryStore(store_path)
            total = MAX_HISTORY_RUNS + 7
            for idx in range(total):
                rid = f"2026-12-11T10:{idx // 60:02d}:{idx % 60:02d}Z"
                store.save_active(_sample_run(rid, max_tick=100 + idx))
                store.archive_active(ended_at=rid)

            runs = store.list_runs()
            self.assertEqual(len(runs), MAX_HISTORY_RUNS)
            # Newest archived run is at index 0; oldest beyond cap dropped.
            self.assertEqual(runs[0]["max_tick"], 100 + total - 1)
            self.assertEqual(runs[-1]["max_tick"], 100 + 7)

            reloaded = RunHistoryStore(store_path)
            self.assertEqual(len(reloaded.list_runs()), MAX_HISTORY_RUNS)
            self.assertEqual(reloaded.list_runs()[0]["max_tick"], 100 + total - 1)

    def test_same_second_run_id_collision_suffixing(self) -> None:
        base = "2026-12-11T10:42:00Z"
        self.assertEqual(allocate_run_id(base, []), base)
        self.assertEqual(allocate_run_id(base, [base]), f"{base}-2")
        self.assertEqual(allocate_run_id(base, [base, f"{base}-2"]), f"{base}-3")

        with tempfile.TemporaryDirectory() as tmp:
            store = RunHistoryStore(Path(tmp) / "history.json")
            r1 = store.allocate_run_id(base)
            self.assertEqual(r1, base)
            store.save_active(_sample_run(r1))
            store.archive_active()

            r2 = store.allocate_run_id(base)
            self.assertEqual(r2, f"{base}-2")
            store.save_active(_sample_run(r2))
            store.archive_active()

            r3 = store.allocate_run_id(base)
            self.assertEqual(r3, f"{base}-3")

    def test_corrupt_and_unwritable_store_resilience_without_path_leaks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            secret_dir = Path(tmp) / "private-host-secret-dir"
            secret_dir.mkdir(parents=True)
            corrupt = secret_dir / "history.json"
            corrupt.write_text("{broken json!!!", encoding="utf-8")

            err_buf = io.StringIO()
            with contextlib.redirect_stderr(err_buf):
                store = RunHistoryStore(corrupt)
            self.assertIsNone(store.get_active())
            self.assertEqual(store.list_runs(), [])
            warning = err_buf.getvalue()
            self.assertIn("warning", warning.lower())
            self.assertNotIn("private-host-secret-dir", warning)

            # Unwritable path: point store path at an existing directory so write/replace fails.
            unwritable = secret_dir / "blocked-dir"
            unwritable.mkdir()
            err_buf2 = io.StringIO()
            with contextlib.redirect_stderr(err_buf2):
                store2 = RunHistoryStore(unwritable)
                ok = store2.save_active(_sample_run("2026-12-11T10:42:00Z"))
            self.assertFalse(ok)
            warn2 = err_buf2.getvalue()
            self.assertIn("warning", warn2.lower())
            self.assertNotIn("private-host-secret-dir", warn2)
            self.assertNotIn("blocked-dir", warn2)

    def test_disabled_store_no_disk_io(self) -> None:
        store = RunHistoryStore(None)
        self.assertFalse(store.enabled)
        self.assertTrue(store.save_active(_sample_run("2026-12-11T10:42:00Z")))
        self.assertIsNotNone(store.get_active())
        archived = store.archive_active()
        self.assertIsNotNone(archived)
        self.assertEqual(len(store.list_runs()), 1)


class TestTimingTsv(unittest.TestCase):
    def test_format_timing_tsv_chronological_and_note_column(self) -> None:
        # Deliberately pass milestones out of chronological order + one without tick.
        run_record = {
            "run_id": "2026-12-11T10:42:00Z",
            "milestones": {
                "burner-machines-placed": {
                    "id": "burner-machines-placed",
                    "reached_at": "2026-12-11T10:43:00Z",
                    "duration_s": 40.0,
                    "elapsed_s": 60.0,
                    "tick": None,
                    "game_time_s": None,
                },
                "agent-alive": {
                    "id": "agent-alive",
                    "reached_at": "2026-12-11T10:42:03Z",
                    "duration_s": 3.0,
                    "elapsed_s": 3.0,
                    "tick": 180,
                    "game_time_s": 3.0,
                },
                "iron-ore-in-hand-or-sight": {
                    "id": "iron-ore-in-hand-or-sight",
                    "reached_at": "2026-12-11T10:42:20Z",
                    "duration_s": 17.0,
                    "elapsed_s": 20.0,
                    "tick": 1200,
                    "game_time_s": 20.0,
                },
            },
        }
        tsv = format_timing_tsv(run_record)
        lines = tsv.split("\n")
        self.assertEqual(lines[0], "milestone_id\treached_at_iso\tduration_s_from_prior\tnote")
        self.assertEqual(lines[1], "agent-alive\t2026-12-11T10:42:03Z\t3.0\ttick=180 game=3.0s")
        self.assertEqual(
            lines[2], "iron-ore-in-hand-or-sight\t2026-12-11T10:42:20Z\t17.0\ttick=1200 game=20.0s"
        )
        self.assertEqual(lines[3], "burner-machines-placed\t2026-12-11T10:43:00Z\t40.0\t")


class TestRunStatePersistenceAndRollover(unittest.TestCase):
    def test_deferred_startup_does_not_clobber_persisted_active_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store_path = Path(tmp) / "history.json"
            s1 = RunHistoryStore(store_path)
            s1.save_active(_sample_run("2026-12-11T10:42:00Z", max_tick=1800))

            # Restart with disconnected polls and a tick=None poll -> must not touch disk active_run.
            s2 = RunHistoryStore(store_path)
            st = RunState(history=s2, started_at=2000.0)
            snap_disc = st.update(PollResult(connected=False, error="rcon down"), _empty_trace(), now=2001.0)
            self.assertIsNone(snap_disc["run_id"])
            self.assertEqual(s2.get_active()["run_id"], "2026-12-11T10:42:00Z")

            snap_null_tick = st.update(
                _poll(tick=None, checks=[{"ok": True, "check": "agent-alive", "detail": {}}]),
                _empty_trace(),
                now=2002.0,
            )
            self.assertIsNone(snap_null_tick["run_id"])
            # Disk still holds original persisted active run untouched.
            reloaded = RunHistoryStore(store_path)
            self.assertEqual(reloaded.get_active()["run_id"], "2026-12-11T10:42:00Z")
            self.assertEqual(reloaded.list_runs(), [])

    def test_restart_resume_preserves_timestamps_even_when_held_item_consumed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store_path = Path(tmp) / "history.json"

            # Session 1 reaches agent-alive, burner-machines-placed, and iron-plates-held.
            st1 = RunState(target="iron-plates-held", started_at=1000.0, history=RunHistoryStore(store_path))
            st1.update(
                _poll(
                    tick=180,
                    checks=[
                        {"ok": True, "check": "agent-alive", "detail": {}},
                        {"ok": True, "check": "burner-machines-placed", "detail": {}},
                    ],
                ),
                _empty_trace(),
                now=1005.0,
            )
            st1.update(
                _poll(
                    tick=900,
                    checks=[
                        {"ok": True, "check": "agent-alive", "detail": {}},
                        {"ok": True, "check": "burner-machines-placed", "detail": {}},
                        {"ok": True, "check": "iron-plates-held", "detail": {"held": 5}},
                    ],
                ),
                _empty_trace(),
                now=1025.0,
            )
            orig_snap = st1.snapshot(now=1025.0)
            orig_run_id = orig_snap["run_id"]
            orig_ms = {m["id"]: m for m in orig_snap["milestones"]}
            self.assertEqual(orig_ms["iron-plates-held"]["tick"], 900)
            self.assertEqual(orig_ms["iron-plates-held"]["game_time_s"], 15.0)

            # Session 2 restarts on the SAME world (tick=1500 >= 900); iron-plates-held was consumed
            # (currently_ok=False) while burner-machines-placed remains passing.
            st2 = RunState(target="iron-plates-held", started_at=5000.0, history=RunHistoryStore(store_path))
            resumed = st2.update(
                _poll(
                    tick=1500,
                    checks=[
                        {"ok": True, "check": "agent-alive", "detail": {}},
                        {"ok": True, "check": "iron-ore-in-hand-or-sight", "detail": {}},
                        {"ok": True, "check": "burner-machines-placed", "detail": {}},
                        {"ok": False, "check": "iron-plates-held", "detail": {"held": 0}},
                    ],
                ),
                _empty_trace(),
                now=5010.0,
            )
            self.assertEqual(resumed["run_id"], orig_run_id)
            self.assertEqual(resumed["history_count"], 0)
            ms2 = {m["id"]: m for m in resumed["milestones"]}
            # Prior hit timestamps, ticks, and splits are preserved verbatim.
            self.assertEqual(ms2["agent-alive"]["reached_at"], orig_ms["agent-alive"]["reached_at"])
            self.assertEqual(ms2["agent-alive"]["tick"], 180)
            self.assertTrue(ms2["iron-plates-held"]["reached"])
            self.assertFalse(ms2["iron-plates-held"]["currently_ok"])
            self.assertEqual(ms2["iron-plates-held"]["reached_at"], orig_ms["iron-plates-held"]["reached_at"])
            self.assertEqual(ms2["iron-plates-held"]["tick"], 900)
            self.assertEqual(ms2["iron-plates-held"]["game_time_s"], 15.0)
            # Newly reached iron-ore-in-hand-or-sight records current tick and split from last_reach_epoch (1025.0).
            self.assertEqual(ms2["iron-ore-in-hand-or-sight"]["tick"], 1500)
            self.assertEqual(ms2["iron-ore-in-hand-or-sight"]["game_time_s"], 25.0)
            self.assertEqual(ms2["iron-ore-in-hand-or-sight"]["duration_s"], 3985.0)

    def test_restart_resume_uncapped_over_50_researched_techs_and_narrowed_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store_path = Path(tmp) / "history.json"
            techs_60 = [f"tech-{i:02d}" for i in range(60)]

            st1 = RunState(target="iron-plates-held", started_at=1000.0, history=RunHistoryStore(store_path))
            st1.update(
                _poll(
                    tick=1000,
                    researched=techs_60,
                    checks=[
                        {"ok": True, "check": "agent-alive", "detail": {}},
                        {"ok": True, "check": "burner-machines-placed", "detail": {}},
                        {"ok": True, "check": "iron-plates-held", "detail": {}},
                    ],
                ),
                _empty_trace(),
                now=1010.0,
            )
            run1_id = st1.snapshot(now=1010.0)["run_id"]
            # Snapshot caps researched at 50, but persisted store holds all 60!
            self.assertEqual(len(st1.snapshot(now=1010.0)["research"]["researched"]), 50)
            self.assertEqual(len(RunHistoryStore(store_path).get_active()["researched"]), 60)

            # Restart with narrower --target (iron-plates-held absent from self._records) and all 60 techs intact.
            st2 = RunState(target="burner-machines-placed", started_at=2000.0, history=RunHistoryStore(store_path))
            snap2 = st2.update(
                _poll(
                    tick=1200,
                    researched=techs_60,
                    checks=[
                        {"ok": True, "check": "agent-alive", "detail": {}},
                        {"ok": True, "check": "burner-machines-placed", "detail": {}},
                    ],
                ),
                _empty_trace(),
                now=2005.0,
            )
            self.assertEqual(snap2["run_id"], run1_id)
            self.assertEqual(snap2["history_count"], 0)
            self.assertNotIn("iron-plates-held", [m["id"] for m in snap2["milestones"]])

            # Now restart with tech-55 missing (beyond the 50 snapshot cap!) -> MUST trigger rollover!
            techs_59 = [t for t in techs_60 if t != "tech-55"]
            st3 = RunState(target="burner-machines-placed", started_at=3000.0, history=RunHistoryStore(store_path))
            snap3 = st3.update(
                _poll(
                    tick=1500,
                    researched=techs_59,
                    checks=[
                        {"ok": True, "check": "agent-alive", "detail": {}},
                        {"ok": True, "check": "burner-machines-placed", "detail": {}},
                    ],
                ),
                _empty_trace(),
                now=3005.0,
            )
            self.assertNotEqual(snap3["run_id"], run1_id)
            self.assertEqual(snap3["history_count"], 1)

    def test_offline_world_reset_detected_even_when_tick_gte_max_tick(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # Case A: persisted researched tech missing -> rollover
            store_a = Path(tmp) / "history_a.json"
            st1 = RunState(target="iron-plates-held", started_at=1000.0, history=RunHistoryStore(store_a))
            st1.update(
                _poll(
                    tick=600,
                    researched=["automation"],
                    checks=[{"ok": True, "check": "agent-alive", "detail": {}}],
                ),
                _empty_trace(),
                now=1010.0,
            )
            orig_id = st1.snapshot(now=1010.0)["run_id"]

            st2 = RunState(target="iron-plates-held", started_at=2000.0, history=RunHistoryStore(store_a))
            snap2 = st2.update(
                _poll(
                    tick=1200,  # >= 600, but "automation" is gone
                    researched=[],
                    checks=[{"ok": True, "check": "agent-alive", "detail": {}}],
                ),
                _empty_trace(),
                now=2010.0,
            )
            self.assertNotEqual(snap2["run_id"], orig_id)
            self.assertEqual(snap2["history_count"], 1)
            archived_a = st2.history_snapshot()["runs"][0]
            self.assertEqual(archived_a["run_id"], orig_id)
            self.assertEqual(archived_a["ended_at"], archived_a["updated_at"])

            # Case B: zero persisted post-agent-alive milestones still passing + empty research -> rollover
            store_b = Path(tmp) / "history_b.json"
            stb1 = RunState(target="iron-plates-held", started_at=1000.0, history=RunHistoryStore(store_b))
            stb1.update(
                _poll(
                    tick=600,
                    researched=[],
                    checks=[
                        {"ok": True, "check": "agent-alive", "detail": {}},
                        {"ok": True, "check": "burner-machines-placed", "detail": {}},
                    ],
                ),
                _empty_trace(),
                now=1010.0,
            )
            orig_id_b = stb1.snapshot(now=1010.0)["run_id"]

            stb2 = RunState(target="iron-plates-held", started_at=2000.0, history=RunHistoryStore(store_b))
            snap_b2 = stb2.update(
                _poll(
                    tick=900,  # >= 600, but burner-machines-placed is False and research is empty
                    researched=[],
                    checks=[
                        {"ok": True, "check": "agent-alive", "detail": {}},
                        {"ok": False, "check": "burner-machines-placed", "detail": {}},
                    ],
                ),
                _empty_trace(),
                now=2015.0,
            )
            self.assertNotEqual(snap_b2["run_id"], orig_id_b)
            self.assertEqual(snap_b2["history_count"], 1)
            ms_b2 = {m["id"]: m for m in snap_b2["milestones"]}
            self.assertFalse(ms_b2["burner-machines-placed"]["reached"])
            self.assertEqual(ms_b2["agent-alive"]["tick"], 900)

    def test_live_world_reset_rollover_same_second_collision_and_null_tick_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store_path = Path(tmp) / "history.json"
            st = RunState(target="iron-plates-held", started_at=1000.0, history=RunHistoryStore(store_path))

            # Poll 1 at tick 600 hits agent-alive + burner-machines-placed
            s1 = st.update(
                _poll(
                    tick=600,
                    checks=[
                        {"ok": True, "check": "agent-alive", "detail": {}},
                        {"ok": True, "check": "burner-machines-placed", "detail": {}},
                    ],
                ),
                _empty_trace(),
                now=1000.2,
            )
            run1_id = s1["run_id"]
            self.assertEqual(s1["max_tick"], 600)

            # Transient tick=None must NEVER trigger a false rollover.
            s_null = st.update(
                _poll(
                    tick=None,
                    checks=[{"ok": True, "check": "agent-alive", "detail": {}}],
                ),
                _empty_trace(),
                now=1000.4,
            )
            self.assertEqual(s_null["run_id"], run1_id)
            self.assertEqual(s_null["history_count"], 0)
            self.assertTrue({m["id"]: m for m in s_null["milestones"]}["burner-machines-placed"]["reached"])

            # Live world reset within the EXACT same UTC second (tick 30 < max_tick 600)!
            s2 = st.update(
                _poll(
                    tick=30,
                    checks=[
                        {"ok": True, "check": "agent-alive", "detail": {}},
                        {"ok": False, "check": "burner-machines-placed", "detail": {}},
                    ],
                ),
                _empty_trace(),
                now=1000.8,
            )
            self.assertEqual(s2["run_id"], f"{run1_id}-2")
            self.assertEqual(s2["max_tick"], 30)
            self.assertEqual(s2["history_count"], 1)
            ms2 = {m["id"]: m for m in s2["milestones"]}
            self.assertTrue(ms2["agent-alive"]["reached"])
            self.assertEqual(ms2["agent-alive"]["tick"], 30)
            self.assertEqual(ms2["agent-alive"]["game_time_s"], 0.5)
            self.assertFalse(ms2["burner-machines-placed"]["reached"])

            hist = st.history_snapshot()
            self.assertEqual(len(hist["runs"]), 1)
            self.assertEqual(hist["runs"][0]["run_id"], run1_id)
            self.assertIn("burner-machines-placed", hist["runs"][0]["milestones"])
            self.assertIn("tick=600 game=10.0s", hist["runs"][0]["timing_tsv"])

    def test_extract_agent_keeps_up_to_10_crafting_queue_items(self) -> None:
        raw_items = [{"recipe": f"item-{i}", "count": i + 1} for i in range(14)]
        info = _extract_agent(
            {
                "agent": {
                    "position": {"x": 1.0, "y": 2.0},
                    "crafting_queue": {"size": 14, "progress": 0.75, "items": raw_items},
                }
            }
        )
        self.assertEqual(info["crafting"]["size"], 14)
        self.assertEqual(info["crafting"]["progress"], 0.75)
        self.assertEqual(len(info["crafting"]["items"]), 10)
        self.assertEqual(info["crafting"]["items"][0], {"recipe": "item-0", "count": 1})
        self.assertEqual(info["crafting"]["items"][9], {"recipe": "item-9", "count": 10})


class TestRunSeedPersistence(unittest.TestCase):
    def test_sanitize_run_keeps_seed_int_strips_unknown_and_null_round_trips(self) -> None:
        run = _sample_run("2026-12-11T10:42:00Z")
        run["seed"] = 1234567
        run["rcon_host"] = "must-be-stripped"
        run["seed_source"] = "not-persisted-derivable"
        cleaned = _sanitize_run(run)
        self.assertIsNotNone(cleaned)
        assert cleaned is not None
        self.assertEqual(cleaned["seed"], 1234567)
        self.assertNotIn("rcon_host", cleaned)
        self.assertNotIn("seed_source", cleaned)

        null_run = _sample_run("2026-12-11T10:42:01Z")
        null_run["seed"] = None
        cleaned_null = _sanitize_run(null_run)
        self.assertIsNotNone(cleaned_null)
        assert cleaned_null is not None
        self.assertIsNone(cleaned_null["seed"])

    def test_seed_round_trips_and_pre_change_rows_load_null(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store_path = Path(tmp) / "history.json"
            store = RunHistoryStore(store_path)
            run = _sample_run("2026-12-11T10:42:00Z")
            run["seed"] = 1234567
            self.assertTrue(store.save_active(run))

            reloaded = RunHistoryStore(store_path)
            active = reloaded.get_active()
            self.assertIsNotNone(active)
            assert active is not None
            self.assertEqual(active["seed"], 1234567)
            # #705 is an additive optional field: SCHEMA_VERSION stays 1.
            self.assertEqual(SCHEMA_VERSION, 1)

            # Pre-change row (no seed key at all) loads as seed None.
            raw = json.loads(store_path.read_text(encoding="utf-8"))
            del raw["active_run"]["seed"]
            store_path.write_text(json.dumps(raw), encoding="utf-8")
            legacy = RunHistoryStore(store_path).get_active()
            self.assertIsNotNone(legacy)
            assert legacy is not None
            self.assertIsNone(legacy["seed"])


class TestHistoryHttpAndCli(unittest.TestCase):
    def test_api_history_get_head_405_and_zero_host_path_leaks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            secret_store = Path(tmp) / "secret-store-host-dir" / "run-monitor-history.json"
            store = RunHistoryStore(secret_store)
            state = RunState(target="iron-plates-held", started_at=1000.0, history=store)
            state.update(
                _poll(
                    tick=180,
                    checks=[{"ok": True, "check": "agent-alive", "detail": {}}],
                ),
                _empty_trace(),
                now=1003.0,
            )
            # Trigger rollover so both active_run and runs are populated.
            state.update(
                _poll(
                    tick=60,
                    checks=[{"ok": True, "check": "agent-alive", "detail": {}}],
                ),
                _empty_trace(),
                now=1010.0,
            )

            server = create_server("127.0.0.1", 0, state)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    # GET /api/history
                    conn.request("GET", "/api/history")
                    res = conn.getresponse()
                    raw_hist = res.read().decode("utf-8")
                    self.assertEqual(res.status, 200)
                    self.assertIn("application/json", res.getheader("Content-Type", ""))
                    hist = json.loads(raw_hist)
                    self.assertTrue(hist["store_enabled"])
                    self.assertIsNotNone(hist["active_run"])
                    self.assertEqual(len(hist["runs"]), 1)
                    self.assertIn("milestone_id\treached_at_iso\tduration_s_from_prior\tnote", hist["runs"][0]["timing_tsv"])
                    self.assertIn("tick=180 game=3.0s", hist["runs"][0]["timing_tsv"])
                    self.assertNotIn("secret-store-host-dir", raw_hist)
                    self.assertNotIn(tmp, raw_hist)
                    self.assertNotIn("password", raw_hist.lower())

                    # HEAD /api/history
                    conn.request("HEAD", "/api/history")
                    res = conn.getresponse()
                    self.assertEqual(res.status, 200)
                    self.assertEqual(res.read(), b"")

                    # GET /api/snapshot also exposes zero host paths and new metadata
                    conn.request("GET", "/api/snapshot")
                    res = conn.getresponse()
                    raw_snap = res.read().decode("utf-8")
                    self.assertEqual(res.status, 200)
                    snap = json.loads(raw_snap)
                    self.assertTrue(snap["store_enabled"])
                    self.assertEqual(snap["history_count"], 1)
                    self.assertEqual(snap["max_tick"], 60)
                    self.assertNotIn("secret-store-host-dir", raw_snap)
                    self.assertNotIn(tmp, raw_snap)

                    # 405 on mutating methods against /api/history
                    for method in ("POST", "PUT", "DELETE", "PATCH"):
                        conn.request(method, "/api/history", body=b"{}")
                        res = conn.getresponse()
                        body = json.loads(res.read().decode("utf-8"))
                        self.assertEqual(res.status, 405, f"expected 405 for {method}")
                        self.assertEqual(res.getheader("Allow"), "GET, HEAD")
                        self.assertEqual(body.get("error"), "method not allowed")
                finally:
                    conn.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

    def test_cli_store_flags(self) -> None:
        parser = build_arg_parser()
        default_args = parser.parse_args([])
        self.assertFalse(default_args.no_store)
        self.assertTrue(default_args.store.endswith("run-monitor-history.json"))

        custom_args = parser.parse_args(["--store", "/tmp/custom.json", "--no-store"])
        self.assertEqual(custom_args.store, "/tmp/custom.json")
        self.assertTrue(custom_args.no_store)


if __name__ == "__main__":
    unittest.main()
