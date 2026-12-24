"""Offline unittest suite for run-monitor (no live Factorio/RCON required)."""

from __future__ import annotations

import contextlib
import http.client
import io
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any

from collector import PollResult, collect_snapshot, milestones_for_target, validate_target
from history import RunHistoryStore
from serve import MonitorPoller, create_server, main as serve_main
from state import (
    STATUS_ACTIVE,
    STATUS_DISCONNECTED,
    STATUS_REACHED,
    STATUS_STALLED,
    STATUS_THINKING,
    STATUS_THRASHING,
    RunState,
)
from trace_tail import TraceSnapshot, TraceTailer


def _tool_ok(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, separators=(",", ":"))}],
        "isError": False,
    }


def _tool_err(msg: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": msg}], "isError": True}


def _flow_row(produced_total: int = 0, consumed_total: int = 0) -> dict[str, Any]:
    return {
        "produced_total": produced_total,
        "consumed_total": consumed_total,
        "produced_per_sec": 0.0,
        "consumed_per_sec": 0.0,
    }


# Tier-0 quest outputs (#814 square-1 DAG): enough to pass spawn + mine-* +
# smelt-iron without touching rate checks.
_DEFAULT_MILESTONE_PRODUCTION = {
    "iron-ore": 100,
    "copper-ore": 100,
    "coal": 100,
    "stone": 100,
    "iron-plate": 100,
}
_DEFAULT_MILESTONE_PLACED = {
    "burner-mining-drill": 4,
    "stone-furnace": 4,
}


def _milestone_snapshot_payload(
    *,
    agent_alive: bool = True,
    produced: dict[str, int] | None = None,
    placed: dict[str, int] | None = None,
) -> dict[str, Any]:
    """One milestone_snapshot-shaped payload (#813) for FakeActions."""
    prod = _DEFAULT_MILESTONE_PRODUCTION if produced is None else produced
    plc = _DEFAULT_MILESTONE_PLACED if placed is None else placed
    rows = {item: _flow_row(total) for item, total in prod.items()}
    return {
        "ok": True,
        "tick": 600,
        "agent_alive": agent_alive,
        "victory": False,
        "surfaces": ["nauvis"],
        "production": {"nauvis": rows, "all": dict(rows)},
        "placed": {"nauvis": plc},
    }


class FakeActions:
    """In-process fake matching factorio-mcp/mcp_actions.py surface."""

    def __init__(
        self,
        *,
        ping: dict[str, Any] | None = None,
        state: dict[str, Any] | None = None,
        inventory: dict[str, Any] | None = None,
        research: dict[str, Any] | None = None,
        observe: dict[str, Any] | None = None,
        observe_counts: dict[str, Any] | None = None,
        milestone_snapshot: dict[str, Any] | None = None,
    ) -> None:
        self.calls: list[tuple[str, Any]] = []
        self._ping = ping if ping is not None else _tool_ok(
            {
                "ok": "pong",
                "mcp_version": "0.3.32",
                "mod_version": "0.3.37",
                "seed": 1234567,
                "seed_source": "launcher-recorded",
            }
        )
        self._state = state if state is not None else _tool_ok(
            {
                "tick": 600,
                "speed": 1.0,
                "player_count": 0,
                "forces": [{"name": "player", "current_research": "automation", "research_progress": 0.25}],
                "agent": {
                    "unit_number": 1,
                    "position": {"x": 10.5, "y": -4.0},
                    "inventory": [{"name": "iron-plate", "count": 5}],
                    "crafting_queue": {"size": 1, "progress": 0.5, "items": [{"recipe": "iron-gear-wheel", "count": 2}]},
                    "moving": {"moving": True, "goal": {"x": 20.0, "y": 0.0}},
                    "mining": None,
                },
            }
        )
        self._inventory = inventory if inventory is not None else _tool_ok(
            {
                "ok": True,
                "inventories": {
                    "main": {
                        "items": [
                            {"name": "iron-plate", "count": 12},
                            {"name": "iron-ore", "count": 6},
                        ],
                        "distinct": 2,
                        "count": 18,
                    },
                    "guns": {"items": [], "distinct": 0, "count": 0},
                    "ammo": {"items": [], "distinct": 0, "count": 0},
                    "armor": {"items": [], "distinct": 0, "count": 0},
                    "trash": {"items": [], "distinct": 0, "count": 0},
                },
            }
        )
        self._research = research if research is not None else _tool_ok(
            {
                "ok": True,
                "current_research": "automation",
                "research_progress": 0.25,
                "technologies": [
                    {"name": "automation", "researched": False, "current": True}
                ],
            }
        )
        self._observe = observe if observe is not None else _tool_ok(
            {
                "ok": True,
                "entities": [
                    {"name": "burner-mining-drill", "force": "player", "ghost": False},
                    {"name": "stone-furnace", "force": "player", "ghost": False},
                ],
                "resources": [{"name": "iron-ore", "amount": 500}],
                "matched": 2,
                "resource_matched": 1,
                "has_more": False,
                "resource_has_more": False,
            }
        )
        self._observe_counts = observe_counts if observe_counts is not None else _tool_ok(
            {
                "ok": True,
                "matched": 7,
                "counts": {
                    "burner-mining-drill": 1,
                    "stone-furnace": 2,
                    "tree-04": 4,
                },
                "status_counts": {"working": 2, "no_fuel": 1},
                "resource_counts": {"iron-ore": 12},
            }
        )
        self._milestone_snapshot = (
            milestone_snapshot
            if milestone_snapshot is not None
            else _tool_ok(_milestone_snapshot_payload())
        )

    def call_tool(self, fn: str) -> dict[str, Any]:
        self.calls.append((fn, None))
        if fn == "ping":
            return self._ping
        if fn == "get_state":
            return self._state
        return _tool_err(f"unexpected tool {fn}")

    def call_inventory_tool(self) -> dict[str, Any]:
        self.calls.append(("get_inventory", None))
        return self._inventory

    def call_action_tool(self, fn: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((fn, dict(arguments)))
        if fn == "get_research":
            return self._research
        if fn == "observe":
            return self._observe
        if fn == "observe_counts":
            return self._observe_counts
        if fn == "milestone_snapshot":
            return self._milestone_snapshot
        return _tool_err(f"unexpected action {fn}")


def _connected_poll(
    *,
    tick: int = 100,
    x: float = 0.0,
    y: float = 0.0,
    iron_plates: int = 0,
    checks: list[dict[str, Any]] | None = None,
    last_error: str | None = None,
    counts: dict[str, int] | None = None,
    seed: int | None = None,
    seed_source: str | None = None,
    recommended: str | None = None,
    production: dict[str, Any] | None = None,
) -> PollResult:
    agent: dict[str, Any] = {
        "position": {"x": x, "y": y},
        "crafting_queue": {"size": 0, "progress": 0.0, "items": []},
    }
    if last_error is not None:
        agent["last_error"] = last_error
    items = [{"name": "iron-plate", "count": iron_plates}] if iron_plates > 0 else []
    return PollResult(
        connected=True,
        error=None,
        mcp_version="0.3.32",
        mod_version="0.3.37",
        seed=seed,
        seed_source=seed_source,
        state={
            "tick": tick,
            "speed": 1.0,
            "player_count": 0,
            "forces": [{"name": "player", "current_research": None, "research_progress": 0.0}],
            "agent": agent,
        },
        inventory={
            "ok": True,
            "inventories": {
                "main": {"items": items, "distinct": len(items), "count": iron_plates}
            },
        },
        research={"ok": True, "current_research": None, "research_progress": 0.0, "technologies": []},
        observe={"ok": True, "entities": [], "resources": []},
        observe_counts={"ok": True, "counts": counts or {}, "status_counts": {}},
        checks=checks or [],
        recommended=recommended,
        production=production,
    )


class TestCollector(unittest.TestCase):
    def test_validate_target_and_catalog(self) -> None:
        self.assertIsNone(validate_target(None))
        self.assertEqual(validate_target("red-science-start"), "red-science-start")
        self.assertEqual(validate_target("robotics"), "robotics")
        self.assertEqual(validate_target("victory"), "victory")
        # Derive the catalog size from the DAG (no hardcoded count — #885).
        import mcp_milestones

        self.assertEqual(
            len(milestones_for_target(None)), len(mcp_milestones.MILESTONES)
        )
        self.assertEqual(
            [m.id for m in milestones_for_target("mine-iron")],
            ["spawn", "mine-iron"],
        )
        with self.assertRaises(ValueError) as ctx:
            validate_target("does-not-exist")
        self.assertIn("red-science-start", str(ctx.exception))

    def test_milestones_for_target_dag_closure(self) -> None:
        # #876: the target window is the exact transitive prerequisite
        # closure (path_to), never a linear array prefix — regression guard
        # for the retired ladder's parallel/optional drags.
        red = [m.id for m in milestones_for_target("red-science-scaled")]
        self.assertEqual(red[0], "spawn")
        self.assertEqual(red[-1], "red-science-scaled")
        self.assertNotIn("defense", red)  # optional child quest, not a prereq
        self.assertNotIn("green-science-scaled", red)  # parallel branch
        self.assertIn("steam-power", red)  # genuine prereq chain
        self.assertIn("belt-mall", red)  # via circuit-mall
        self.assertIn("iron-smelt-line", red)
        # Topological order: prerequisites precede dependents.
        self.assertLess(
            red.index("red-science-start"), red.index("electric-mining")
        )
        self.assertLess(
            red.index("electric-mining"), red.index("red-science-scaled")
        )
        self.assertLess(red.index("belt-mall"), red.index("red-science-scaled"))

        met = [m.id for m in milestones_for_target("metallurgic-science")]
        self.assertEqual(met[-1], "metallurgic-science")
        self.assertNotIn("fulgora-em-plant", met)  # parallel Space Age branch
        self.assertNotIn("gleba-biochamber", met)
        self.assertNotIn("agricultural-science", met)
        self.assertIn("vulcanus-tungsten", met)  # the only direct prereq
        self.assertIn("vulcanus-foundry", met)
        self.assertIn("space-science", met)  # via the rocket-silo chain

    def test_evaluate_milestones_rich_rows(self) -> None:
        # #876: rich rows carry dag_status/progress/missing next to the
        # legacy detail shape; recommended is the sticky full-DAG pin.
        from collector import evaluate_milestones

        dead = _milestone_snapshot_payload(agent_alive=False, produced={})
        rows, recommended = evaluate_milestones(dead, target="spawn")
        self.assertEqual(recommended, "spawn")
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["check"], "spawn")
        self.assertFalse(row["ok"])
        self.assertEqual(row["dag_status"], "available")
        self.assertEqual(row["progress"], 0.0)
        self.assertEqual(row["missing"], ["agent: no agent character alive"])
        # Legacy detail shape kept for backward compatibility.
        self.assertEqual(
            row["detail"], {"missing": row["missing"], "progress": 0.0}
        )

        # Locked row: mine-iron is prereq-blocked while spawn is incomplete.
        full_rows, _ = evaluate_milestones(dead)
        by_id = {r["check"]: r for r in full_rows}
        self.assertEqual(by_id["mine-iron"]["dag_status"], "locked")
        self.assertEqual(by_id["spawn"]["dag_status"], "available")

        # collect_snapshot threads recommended + production onto the result.
        result = collect_snapshot(
            target="spawn",
            actions=FakeActions(milestone_snapshot=_tool_ok(dead)),
        )
        self.assertTrue(result.connected)
        self.assertEqual(result.recommended, "spawn")
        self.assertEqual(result.production, dead["production"])

    def test_ping_rcon_not_connected_marks_disconnected(self) -> None:
        # Signoff #490: call_tool("ping") returns isError=False with rcon="not connected" (#335).
        actions = FakeActions(
            ping=_tool_ok(
                {
                    "ok": "pong",
                    "mcp_version": "0.3.32",
                    "mod_version": None,
                    "rcon": "not connected",
                }
            )
        )
        result = collect_snapshot(target="smelt-iron", actions=actions)
        self.assertFalse(result.connected)
        self.assertEqual(result.error, "rcon not connected")
        self.assertEqual(result.mcp_version, "0.3.32")
        # #705: payload lacks the seed keys → honest None on the error path.
        self.assertIsNone(result.seed)
        self.assertEqual([name for name, _ in actions.calls], ["ping"])

    def test_get_state_error_marks_disconnected(self) -> None:
        actions = FakeActions(state=_tool_err("rcon unreachable"))
        result = collect_snapshot(target="smelt-iron", actions=actions)
        self.assertFalse(result.connected)
        self.assertEqual(result.error, "rcon unreachable")

    def test_no_agent_character_stays_connected(self) -> None:
        result = collect_snapshot(
            target="spawn",
            actions=FakeActions(
                state=_tool_ok({"tick": 10, "speed": 1.0, "player_count": 0, "forces": []}),
                inventory=_tool_err("no agent character"),
                milestone_snapshot=_tool_ok(
                    _milestone_snapshot_payload(agent_alive=False)
                ),
            ),
        )
        self.assertTrue(result.connected)
        self.assertIsNone(result.inventory)
        self.assertEqual(len(result.checks), 1)
        self.assertFalse(result.checks[0]["ok"])
        self.assertEqual(result.checks[0]["check"], "spawn")

    def test_collect_connected_evaluates_milestones_and_read_args(self) -> None:
        import mcp_milestones

        actions = FakeActions()
        result = collect_snapshot(target="smelt-iron", actions=actions)
        self.assertTrue(result.connected)
        self.assertEqual(result.mod_version, "0.3.37")
        # #876: window = the DAG prerequisite closure of smelt-iron
        # (spawn -> mine-iron -> smelt-iron), not the linear prefix; the
        # default fixture production passes all three.
        self.assertEqual(
            [chk["check"] for chk in result.checks],
            ["spawn", "mine-iron", "smelt-iron"],
        )
        self.assertTrue(all(chk["ok"] for chk in result.checks))
        self.assertTrue(
            all(chk["dag_status"] == "done" for chk in result.checks)
        )
        # #876: sticky recommendation is evaluated over the FULL DAG (not the
        # window): with the defaults, completed = spawn + all Tier-0 mines +
        # smelt-iron, so the lowest-tier available quest is smelt-copper.
        self.assertEqual(result.recommended, "smelt-copper")
        # #876: the production section the snapshot already fetched flows
        # through untouched (zero extra RCON calls).
        self.assertIsInstance(result.production, dict)
        self.assertIn("all", result.production)

        call_map = {name: args for name, args in actions.calls}
        self.assertEqual(call_map["get_research"], {"filter": ["researched", "current"]})
        # #814: exactly one milestone_snapshot round-trip, DAG-derived args.
        self.assertEqual(
            call_map["milestone_snapshot"], mcp_milestones.snapshot_request_args()
        )
        # #706: force passthrough on both observe reads (shared obs_args).
        self.assertEqual(
            call_map["observe"],
            {"x": 10.5, "y": -4.0, "radius": 64, "force": "player", "offset": 0, "limit": 100},
        )
        self.assertEqual(
            call_map["observe_counts"],
            {"x": 10.5, "y": -4.0, "radius": 64, "force": "player"},
        )

    def test_seed_present_flows_to_poll_result(self) -> None:
        # #705: default FakeActions ping carries seed/seed_source (#703/#707 shape).
        result = collect_snapshot(target="smelt-iron", actions=FakeActions())
        self.assertTrue(result.connected)
        self.assertEqual(result.seed, 1234567)
        self.assertEqual(result.seed_source, "launcher-recorded")

    def test_legacy_ping_payload_without_seed_keys_yields_none(self) -> None:
        # Backward compat: a pre-#703 ping payload without the keys → None/None, no crash.
        actions = FakeActions(
            ping=_tool_ok({"ok": "pong", "mcp_version": "0.3.32", "mod_version": "0.3.37"})
        )
        result = collect_snapshot(target="smelt-iron", actions=actions)
        self.assertTrue(result.connected)
        self.assertIsNone(result.seed)
        self.assertIsNone(result.seed_source)

    def test_seed_null_and_bool_payloads_yield_none(self) -> None:
        # Null seed (no sidecar / type-B) stays null; the bool guard rejects True
        # (isinstance(True, int) is True in Python, so it must be excluded).
        for bad in (None, True):
            with self.subTest(seed=bad):
                actions = FakeActions(
                    ping=_tool_ok(
                        {
                            "ok": "pong",
                            "mcp_version": "0.3.32",
                            "mod_version": "0.3.37",
                            "seed": bad,
                            "seed_source": None,
                        }
                    )
                )
                result = collect_snapshot(target="smelt-iron", actions=actions)
                self.assertTrue(result.connected)
                self.assertIsNone(result.seed)
                self.assertIsNone(result.seed_source)

    def test_seed_survives_rcon_down_error_path(self) -> None:
        # Extraction runs before _check_ping (the mcp_version pattern): a seed in
        # the RCON-down payload (#335, sidecar is file-read) is carried on the error return.
        actions = FakeActions(
            ping=_tool_ok(
                {
                    "ok": "pong",
                    "mcp_version": "0.3.32",
                    "mod_version": None,
                    "rcon": "not connected",
                    "seed": 1234567,
                    "seed_source": "launcher-recorded",
                }
            )
        )
        result = collect_snapshot(target="smelt-iron", actions=actions)
        self.assertFalse(result.connected)
        self.assertEqual(result.error, "rcon not connected")
        self.assertEqual(result.seed, 1234567)
        self.assertEqual(result.seed_source, "launcher-recorded")


class TestTraceTailer(unittest.TestCase):
    def test_missing_append_malformed_partial_ring_truncate_rotate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            trace_path = Path(tmp) / "mcp-events.jsonl"
            tailer = TraceTailer(trace_path, max_events=3)

            # Missing file degrades gracefully
            snap0 = tailer.poll(now=1000.0)
            self.assertFalse(snap0.available)
            self.assertEqual(snap0.events, [])

            # Empty file is available
            trace_path.write_text("", encoding="utf-8")
            snap1 = tailer.poll(now=1001.0)
            self.assertTrue(snap1.available)
            self.assertEqual(snap1.events, [])

            # Append valid + malformed + partial trailing fragment
            with trace_path.open("a", encoding="utf-8") as fh:
                fh.write(
                    json.dumps(
                        {
                            "ts": "2026-12-11T09:00:01Z",
                            "tool": "get_state",
                            "args": {},
                            "ok": True,
                            "is_error": False,
                            "duration_ms": 12,
                        }
                    )
                    + "\n"
                )
                fh.write("{not valid json\n")
                fh.write(json.dumps(["not", "an", "object"]) + "\n")
                fh.write('{"ts":"2026-12-11T09:00:02Z","tool":"move","args":{"x":1')

            snap2 = tailer.poll(now=1002.0)
            self.assertTrue(snap2.available)
            self.assertEqual(len(snap2.events), 1)
            self.assertEqual(snap2.events[0]["tool"], "get_state")
            self.assertEqual(snap2.skipped_lines, 2)

            # Finish partial line and add 3 more to exercise ring buffer (max_events=3)
            with trace_path.open("a", encoding="utf-8") as fh:
                fh.write(',"y":2},"ok":true,"is_error":false,"duration_ms":18}\n')
                for idx in range(3):
                    fh.write(
                        json.dumps(
                            {
                                "ts": f"2026-12-11T09:00:0{idx + 3}Z",
                                "tool": "place",
                                "args": {"name": "stone-furnace", "x": idx, "y": 0},
                                "ok": False,
                                "is_error": True,
                                "duration_ms": 9,
                                "error_hint": "out of range",
                            }
                        )
                        + "\n"
                    )

            snap3 = tailer.poll(now=1006.0)
            self.assertEqual(snap3.total_seen, 5)
            self.assertEqual(len(snap3.events), 3)
            self.assertEqual([e["tool"] for e in snap3.events], ["place", "place", "place"])
            self.assertEqual(snap3.events[-1]["error_hint"], "out of range")

            # Truncation resets cleanly
            trace_path.write_text(
                json.dumps(
                    {
                        "ts": "2026-12-11T09:01:00Z",
                        "tool": "ping",
                        "args": {},
                        "ok": True,
                        "is_error": False,
                        "duration_ms": 4,
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            snap4 = tailer.poll(now=1060.0)
            self.assertEqual(snap4.total_seen, 1)
            self.assertEqual([e["tool"] for e in snap4.events], ["ping"])

            # Inode rotation via atomic replace resets cleanly
            rotated = Path(tmp) / "mcp-events.new.jsonl"
            rotated.write_text(
                json.dumps(
                    {
                        "ts": "2026-12-11T09:02:00Z",
                        "tool": "craft",
                        "args": {"recipe": "iron-gear-wheel"},
                        "ok": True,
                        "is_error": False,
                        "duration_ms": 7,
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            os.replace(rotated, trace_path)
            snap5 = tailer.poll(now=1120.0)
            self.assertEqual(snap5.total_seen, 1)
            self.assertEqual([e["tool"] for e in snap5.events], ["craft"])


class TestRunState(unittest.TestCase):
    def test_milestone_timings_splits_and_latch(self) -> None:
        # #876: target="mine-coal" tracks the DAG closure {spawn, mine-coal}
        # — the retired linear prefix's parallel mine-iron/mine-copper quests
        # are no longer dragged into the window.
        st = RunState(target="mine-coal", started_at=1000.0)
        empty_trace = TraceSnapshot(False, [], 0, 0, None, None)

        # Poll 1 at t=1010: spawn reached; mine-coal not yet.
        s1 = st.update(
            _connected_poll(
                tick=600,
                checks=[
                    {
                        "ok": True,
                        "check": "spawn",
                        "detail": {"missing": [], "progress": 1.0},
                    },
                    {
                        "ok": False,
                        "check": "mine-coal",
                        "detail": {
                            "missing": ["produced:coal total 0/10"],
                            "progress": 0.0,
                        },
                    },
                ],
            ),
            empty_trace,
            now=1010.0,
        )
        self.assertEqual(s1["status"], STATUS_ACTIVE)
        self.assertEqual(s1["progress"]["reached"], 1)
        self.assertEqual(s1["progress"]["total"], 2)
        self.assertEqual(s1["progress"]["active_milestone_id"], "mine-coal")
        self.assertEqual(s1["progress"]["recommended_id"], "mine-coal")
        ms = {m["id"]: m for m in s1["milestones"]}
        self.assertEqual(ms["spawn"]["duration_s"], 10.0)
        self.assertEqual(ms["spawn"]["dag_status"], "done")
        self.assertEqual(ms["mine-coal"]["status"], "active")
        self.assertEqual(ms["mine-coal"]["dag_status"], "available")
        self.assertTrue(ms["mine-coal"]["recommended"])

        # Poll 2 at t=1045: mine-coal reached (split from the spawn hit);
        # spawn regressed (agent gone) but stays latched reached + done.
        s2 = st.update(
            _connected_poll(
                tick=2700,
                checks=[
                    {
                        "ok": False,
                        "check": "spawn",
                        "detail": {
                            "missing": ["agent: no agent character alive"],
                            "progress": 0.0,
                        },
                    },
                    {
                        "ok": True,
                        "check": "mine-coal",
                        "detail": {"missing": [], "progress": 1.0},
                    },
                ],
            ),
            empty_trace,
            now=1045.0,
        )
        ms2 = {m["id"]: m for m in s2["milestones"]}
        self.assertTrue(ms2["spawn"]["reached"])
        self.assertFalse(ms2["spawn"]["currently_ok"])
        self.assertEqual(ms2["spawn"]["dag_status"], "done")
        self.assertEqual(ms2["mine-coal"]["duration_s"], 35.0)
        self.assertEqual(ms2["mine-coal"]["elapsed_s"], 45.0)
        self.assertEqual(ms2["mine-coal"]["status"], "reached")
        self.assertEqual(s2["status"], STATUS_REACHED)
        self.assertIsNone(s2["progress"]["active_milestone_id"])

    def test_snapshot_dag_metadata_rows(self) -> None:
        # #876: every row carries the additive DAG metadata; with no checks
        # only spawn is available (and therefore recommended); the rest lock.
        import mcp_milestones

        st = RunState(target=None, started_at=1000.0)
        no_trace = TraceSnapshot(False, [], 0, 0, None, None)
        snap = st.update(_connected_poll(tick=10), no_trace, now=1001.0)
        rows = {m["id"]: m for m in snap["milestones"]}
        self.assertEqual(len(rows), len(mcp_milestones.MILESTONES))

        spawn = rows["spawn"]
        self.assertEqual(spawn["tier"], 0)
        self.assertFalse(spawn["optional"])
        self.assertEqual(spawn["surface"], "nauvis")
        self.assertTrue(spawn["hint"])
        self.assertEqual(spawn["prerequisites"], [])
        self.assertEqual(spawn["unlocks"], mcp_milestones.unlocks_of("spawn"))
        self.assertEqual(spawn["dag_status"], "available")
        self.assertTrue(spawn["recommended"])
        self.assertEqual(spawn["status"], "active")
        self.assertEqual(spawn["progress"], 0.0)
        self.assertEqual(spawn["missing"], [])

        defense = rows["defense"]
        self.assertTrue(defense["optional"])
        self.assertEqual(defense["prerequisites"], ["red-science-scaled"])
        self.assertEqual(defense["dag_status"], "locked")
        self.assertEqual(defense["status"], "pending")
        self.assertFalse(defense["recommended"])

        self.assertEqual(rows["aquilo-cryo-plant"]["surface"], "aquilo")
        self.assertEqual(rows["vulcanus-foundry"]["tier"], 5)

        prog = snap["progress"]
        self.assertEqual(prog["recommended_id"], "spawn")
        self.assertEqual(prog["active_milestone_id"], "spawn")
        self.assertEqual(prog["available_count"], 1)
        self.assertEqual(
            prog["locked_count"], len(mcp_milestones.MILESTONES) - 1
        )
        self.assertFalse(prog["target_reached"])
        self.assertEqual(snap["production"], [])

    def test_production_summary_rows_with_and_without_peaks(self) -> None:
        # #876: production.all rows surface compactly and deterministically;
        # peak_* keys are optional (#873 latch) and only echoed when present.
        st = RunState(target=None, started_at=1000.0)
        no_trace = TraceSnapshot(False, [], 0, 0, None, None)
        production = {
            "all": {
                "iron-plate": {
                    "produced_per_sec": 2.5,
                    "consumed_per_sec": 0.0,
                    "produced_total": 150,
                    "consumed_total": 0,
                },
                "automation-science-pack": {
                    "produced_per_sec": 0.4,
                    "consumed_per_sec": 0.35,
                    "produced_total": 24,
                    "consumed_total": 21,
                    "peak_produced_per_sec": 0.6,
                    "peak_consumed_per_sec": 0.5,
                },
                "not-a-dag-item": {
                    "produced_per_sec": 0.0,
                    "consumed_per_sec": 0.0,
                    "produced_total": 0,
                    "consumed_total": 0,
                },
            }
        }
        snap = st.update(
            _connected_poll(tick=10, production=production),
            no_trace,
            now=1001.0,
        )
        prod_rows = snap["production"]
        # Zero-flow rows are dropped; both survivors are DAG-tracked items,
        # ordered by live flow (iron-plate 2.5/s before science 0.75/s).
        self.assertEqual(
            [r["item"] for r in prod_rows],
            ["iron-plate", "automation-science-pack"],
        )
        self.assertNotIn("peak_produced_per_sec", prod_rows[0])
        self.assertEqual(prod_rows[1]["peak_produced_per_sec"], 0.6)
        self.assertEqual(prod_rows[1]["peak_consumed_per_sec"], 0.5)
        self.assertEqual(prod_rows[1]["produced_total"], 24)
        self.assertEqual(prod_rows[1]["consumed_total"], 21)

        # RCON-down poll keeps the last-known summary (honest staleness).
        snap2 = st.update(
            PollResult(connected=False, error="rcon down"), no_trace, now=1002.0
        )
        self.assertEqual(snap2["production"], prod_rows)

    def test_all_six_health_states_and_priority(self) -> None:
        st = RunState(
            target="mine-coal",
            stall_seconds=60.0,
            thinking_seconds=15.0,
            thrash_streak=3,
            started_at=1000.0,
        )
        no_trace = TraceSnapshot(False, [], 0, 0, None, None)

        # 1. DISCONNECTED
        snap_disc = st.update(PollResult(connected=False, error="rcon not connected"), no_trace, now=1001.0)
        self.assertEqual(snap_disc["status"], STATUS_DISCONNECTED)

        # 6. ACTIVE (connected, recent trace ok)
        ok_trace = TraceSnapshot(
            True,
            [{"ts": "2026-12-11T00:00:00Z", "tool": "move", "args": {}, "ok": True, "is_error": False, "duration_ms": 5}],
            1,
            0,
            "2026-12-11T00:00:00Z",
            1005.0,
        )
        base_checks = [
            {"ok": True, "check": "spawn", "detail": {"missing": [], "progress": 1.0}},
            {"ok": False, "check": "mine-iron", "detail": {"missing": ["produced:iron-ore total 0/10"], "progress": 0.0}},
            {"ok": False, "check": "mine-copper", "detail": {"missing": ["produced:copper-ore total 0/10"], "progress": 0.0}},
            {"ok": False, "check": "mine-coal", "detail": {"missing": ["produced:coal total 0/10"], "progress": 0.0}},
        ]
        snap_act = st.update(_connected_poll(tick=10, x=1.0, checks=base_checks), ok_trace, now=1006.0)
        self.assertEqual(snap_act["status"], STATUS_ACTIVE)

        # 5. THINKING (20s since last MCP event >= 15s, not yet stalled at 60s)
        snap_think = st.update(_connected_poll(tick=20, x=1.0, checks=base_checks), ok_trace, now=1025.0)
        self.assertEqual(snap_think["status"], STATUS_THINKING)

        # 4. STALLED (no world/milestone change for >= 60s since t=1006)
        snap_stall = st.update(_connected_poll(tick=30, x=1.0, checks=base_checks), ok_trace, now=1070.0)
        self.assertEqual(snap_stall["status"], STATUS_STALLED)

        # Moving position resets stall timer -> back to ACTIVE with recent trace
        fresh_trace = TraceSnapshot(True, ok_trace.events, 2, 0, "2026-12-11T00:00:00Z", 1071.0)
        snap_moved = st.update(_connected_poll(tick=40, x=8.0, checks=base_checks), fresh_trace, now=1072.0)
        self.assertEqual(snap_moved["status"], STATUS_ACTIVE)

        # 3. THRASHING (3 consecutive errors on same tool, recent)
        err_events = [
            {"ts": "2026-12-11T00:00:01Z", "tool": "place", "args": {}, "ok": False, "is_error": True, "duration_ms": 6, "error_hint": "out of range"},
            {"ts": "2026-12-11T00:00:02Z", "tool": "place", "args": {}, "ok": False, "is_error": True, "duration_ms": 6, "error_hint": "out of range"},
            {"ts": "2026-12-11T00:00:03Z", "tool": "place", "args": {}, "ok": False, "is_error": True, "duration_ms": 6, "error_hint": "out of range"},
        ]
        thrash_trace = TraceSnapshot(True, err_events, 5, 0, "2026-12-11T00:00:03Z", 1074.0)
        snap_thrash = st.update(_connected_poll(tick=50, x=8.0, checks=base_checks), thrash_trace, now=1075.0)
        self.assertEqual(snap_thrash["status"], STATUS_THRASHING)
        self.assertEqual(snap_thrash["thrash"]["tool"], "place")
        self.assertEqual(snap_thrash["thrash"]["streak"], 3)

        # 2. REACHED overrides THRASHING
        reached_checks = [dict(c, ok=True) for c in base_checks]
        snap_reached = st.update(
            _connected_poll(tick=60, x=8.0, iron_plates=2, checks=reached_checks),
            thrash_trace,
            now=1076.0,
        )
        self.assertEqual(snap_reached["status"], STATUS_REACHED)

        # 1. DISCONNECTED overrides REACHED
        snap_disc2 = st.update(PollResult(connected=False, error="rcon unreachable"), thrash_trace, now=1077.0)
        self.assertEqual(snap_disc2["status"], STATUS_DISCONNECTED)

    def test_thrash_requires_same_tool_and_recent_events(self) -> None:
        st = RunState(
            target="mine-coal",
            stall_seconds=300.0,
            thinking_seconds=30.0,
            thrash_streak=3,
            started_at=1000.0,
        )
        base_checks = [
            {"ok": True, "check": "spawn", "detail": {"missing": [], "progress": 1.0}},
            {"ok": False, "check": "mine-iron", "detail": {"missing": ["produced:iron-ore total 0/10"], "progress": 0.0}},
            {"ok": False, "check": "mine-copper", "detail": {"missing": ["produced:copper-ore total 0/10"], "progress": 0.0}},
            {"ok": False, "check": "mine-coal", "detail": {"missing": ["produced:coal total 0/10"], "progress": 0.0}},
        ]
        # Mixed tools failing -> not THRASHING
        mixed = TraceSnapshot(
            True,
            [
                {"ts": "2026-12-11T00:00:01Z", "tool": "place", "args": {}, "ok": False, "is_error": True, "duration_ms": 5},
                {"ts": "2026-12-11T00:00:02Z", "tool": "insert", "args": {}, "ok": False, "is_error": True, "duration_ms": 5},
                {"ts": "2026-12-11T00:00:03Z", "tool": "place", "args": {}, "ok": False, "is_error": True, "duration_ms": 5},
            ],
            3,
            0,
            "2026-12-11T00:00:03Z",
            1009.0,
        )
        snap_mixed = st.update(_connected_poll(tick=10, checks=base_checks), mixed, now=1010.0)
        self.assertEqual(snap_mixed["status"], STATUS_ACTIVE)

        # Same tool failing but stale (90s ago > 60s recent window) -> THINKING, not THRASHING
        stale_same = TraceSnapshot(
            True,
            [
                {"ts": "2026-12-11T00:00:01Z", "tool": "place", "args": {}, "ok": False, "is_error": True, "duration_ms": 5},
                {"ts": "2026-12-11T00:00:02Z", "tool": "place", "args": {}, "ok": False, "is_error": True, "duration_ms": 5},
                {"ts": "2026-12-11T00:00:03Z", "tool": "place", "args": {}, "ok": False, "is_error": True, "duration_ms": 5},
            ],
            6,
            0,
            "2026-12-11T00:00:03Z",
            1010.0,
        )
        snap_stale = st.update(_connected_poll(tick=20, x=2.0, checks=base_checks), stale_same, now=1100.0)
        self.assertEqual(snap_stale["status"], STATUS_THINKING)

    def test_factory_filters_ambient_and_snapshot_has_no_secrets_or_host_paths(self) -> None:
        st = RunState(target="smelt-iron", started_at=1000.0)
        poll = collect_snapshot(target="smelt-iron", actions=FakeActions())
        with tempfile.TemporaryDirectory() as tmp:
            secret_looking_path = Path(tmp) / "super-secret-host-dir" / "mcp-events.jsonl"
            tailer = TraceTailer(secret_looking_path)
            snap = st.update(poll, tailer.poll(now=1005.0), now=1005.0)

        entity_names = [row["name"] for row in snap["factory"]["entity_counts"]]
        self.assertIn("stone-furnace", entity_names)
        self.assertIn("burner-mining-drill", entity_names)
        self.assertNotIn("tree-04", entity_names)

        raw = json.dumps(snap)
        self.assertNotIn("super-secret-host-dir", raw)
        self.assertNotIn("rcon.password", raw)
        self.assertNotIn("password", raw.lower())
        self.assertNotIn("rcon_host", raw.lower())
        self.assertNotIn("rcon_port", raw.lower())

    def test_factory_force_filter_payload_is_machines_only(self) -> None:
        # #706: under force=player the server returns machines only — ores, trees,
        # and rocks never appear; resource_counts never feeds entity_counts.
        st = RunState(target="smelt-iron", started_at=1000.0)
        actions = FakeActions(
            observe=_tool_ok(
                {
                    "ok": True,
                    "entities": [
                        {"name": "burner-mining-drill", "force": "player", "ghost": False},
                        {"name": "stone-furnace", "force": "player", "ghost": False},
                    ],
                    "resources": [{"name": "iron-ore", "amount": 500}],
                    "matched": 2,
                    "resource_matched": 1,
                    "has_more": False,
                    "resource_has_more": False,
                }
            ),
            observe_counts=_tool_ok(
                {
                    "ok": True,
                    "matched": 3,
                    "counts": {"burner-mining-drill": 1, "stone-furnace": 2},
                    "status_counts": {"working": 2, "no_fuel": 1},
                    "resource_counts": {"iron-ore": 12},
                }
            ),
        )
        poll = collect_snapshot(target="smelt-iron", actions=actions)
        with tempfile.TemporaryDirectory() as tmp:
            tailer = TraceTailer(Path(tmp) / "mcp-events.jsonl")
            snap = st.update(poll, tailer.poll(now=1005.0), now=1005.0)

        factory = snap["factory"]
        entity_names = [row["name"] for row in factory["entity_counts"]]
        # Sorted by (-count, name): stone-furnace ×2 before burner-mining-drill ×1.
        self.assertEqual(entity_names, ["stone-furnace", "burner-mining-drill"])
        self.assertNotIn("tree-04", entity_names)
        self.assertNotIn("big-rock", entity_names)
        self.assertNotIn("iron-ore", entity_names)
        self.assertEqual(factory["total_entities"], 3)

    def test_factory_empty_counts_yield_no_machine_chips(self) -> None:
        # #706 empty-case consistency: drives the existing
        # "No player machines detected nearby" branch (string unchanged).
        st = RunState(target="smelt-iron", started_at=1000.0)
        with tempfile.TemporaryDirectory() as tmp:
            trace = TraceTailer(Path(tmp) / "mcp-events.jsonl").poll(now=1005.0)

            snap = st.update(
                collect_snapshot(
                    target="smelt-iron",
                    actions=FakeActions(
                        observe_counts=_tool_ok(
                            {"ok": True, "matched": 0, "counts": {}, "status_counts": {}, "resource_counts": {}}
                        )
                    ),
                ),
                trace,
                now=1005.0,
            )
            self.assertEqual(snap["factory"]["entity_counts"], [])
            self.assertEqual(snap["factory"]["total_entities"], 0)

            # Fresh world under force=player: only the agent character row,
            # excluded from chips by the ambient filter (defense-in-depth).
            snap2 = st.update(
                collect_snapshot(
                    target="smelt-iron",
                    actions=FakeActions(
                        observe_counts=_tool_ok(
                            {"ok": True, "matched": 1, "counts": {"character": 1}, "status_counts": {}, "resource_counts": {}}
                        )
                    ),
                ),
                trace,
                now=1006.0,
            )
            self.assertEqual(snap2["factory"]["entity_counts"], [])
            self.assertEqual(snap2["factory"]["total_entities"], 0)


class TestSeedDisplayAndPersistence(unittest.TestCase):
    def test_seed_held_in_connection_across_rcon_down_and_null_overwrite(self) -> None:
        st = RunState(target="smelt-iron", started_at=1000.0)
        no_trace = TraceSnapshot(False, [], 0, 0, None, None)

        snap1 = st.update(
            _connected_poll(tick=10, seed=1234567, seed_source="launcher-recorded"),
            no_trace,
            now=1001.0,
        )
        self.assertEqual(snap1["connection"]["seed"], 1234567)
        self.assertEqual(snap1["connection"]["seed_source"], "launcher-recorded")

        # RCON-down poll (no seed) must NOT wipe the last-known seed (mod_version convention).
        snap2 = st.update(PollResult(connected=False, error="rcon down"), no_trace, now=1002.0)
        self.assertEqual(snap2["connection"]["seed"], 1234567)
        self.assertEqual(snap2["connection"]["seed_source"], "launcher-recorded")

        # A connected poll's honest null seed overwrites (null authoritative while connected).
        snap3 = st.update(_connected_poll(tick=20), no_trace, now=1003.0)
        self.assertIsNone(snap3["connection"]["seed"])
        self.assertIsNone(snap3["connection"]["seed_source"])

    def test_seed_reaches_run_record_and_history_row(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store_path = Path(tmp) / "history.json"
            store = RunHistoryStore(store_path)
            st = RunState(target="smelt-iron", started_at=1000.0, history=store)
            no_trace = TraceSnapshot(False, [], 0, 0, None, None)
            st.update(
                _connected_poll(
                    tick=600,
                    checks=[{"ok": True, "check": "spawn", "detail": {"missing": [], "progress": 1.0}}],
                    seed=1234567,
                    seed_source="launcher-recorded",
                ),
                no_trace,
                now=1010.0,
            )
            active = store.get_active()
            self.assertIsNotNone(active)
            assert active is not None
            self.assertEqual(active["seed"], 1234567)

            archived = store.archive_active()
            self.assertIsNotNone(archived)
            assert archived is not None
            self.assertEqual(archived["seed"], 1234567)
            # Reloaded from disk: the seed survives the round trip.
            reloaded = RunHistoryStore(store_path)
            self.assertEqual(reloaded.list_runs()[0]["seed"], 1234567)

    def test_seed_null_is_honest_in_connection_and_history(self) -> None:
        # Type-B / no sidecar: connected with null seed → connection null + history row null.
        with tempfile.TemporaryDirectory() as tmp:
            store = RunHistoryStore(Path(tmp) / "history.json")
            st = RunState(target="smelt-iron", started_at=1000.0, history=store)
            no_trace = TraceSnapshot(False, [], 0, 0, None, None)
            snap = st.update(
                _connected_poll(
                    tick=600,
                    checks=[{"ok": True, "check": "spawn", "detail": {"missing": [], "progress": 1.0}}],
                ),
                no_trace,
                now=1010.0,
            )
            self.assertIsNone(snap["connection"]["seed"])
            self.assertIsNone(snap["connection"]["seed_source"])
            archived = store.archive_active()
            self.assertIsNotNone(archived)
            assert archived is not None
            self.assertIsNone(archived["seed"])

    def test_collector_seed_file_remote_and_no_path_leak(self) -> None:
        """Collector honors seed file, remote suppression, no path leaks."""
        import os
        from unittest import mock
        import mcp_actions
        import mcp_rcon

        with tempfile.TemporaryDirectory() as tmp:
            seed_path = Path(tmp) / "run-data-map-seed"
            cache_dir = Path(tmp) / "local-cache"
            cache_dir.mkdir()
            (cache_dir / "map-seed").write_text("999999\n", encoding="utf-8")
            missing_pw = Path(tmp) / "secret-dir" / "rcon.password"

            class PingUsesRealSeed(FakeActions):
                def call_tool(self, name: str, args=None):
                    if name == "ping":
                        return mcp_actions.decode_ping_result(
                            json.dumps({"ok": "pong", "mod_version": "0.3.70"})
                        )
                    return super().call_tool(name, args)

            no_trace = TraceSnapshot(False, [], 0, 0, None, None)

            # 1. Present FACTOGENT_SEED_FILE wins even with remote host.
            seed_path.write_text("777777\n", encoding="utf-8")
            env_present = {
                "FACTOGENT_SEED_FILE": str(seed_path),
                "FACTOGENT_RCON_HOST": "factorio",
                "FACTOGENT_CACHE": str(cache_dir),
                "FACTOGENT_RCON_PASSWORD_FILE": str(missing_pw),
            }
            with mock.patch.dict(os.environ, env_present, clear=False):
                poll = collect_snapshot(
                    target="smelt-iron", actions=PingUsesRealSeed()
                )
            st = RunState(target="smelt-iron", started_at=1000.0)
            snap = st.update(poll, no_trace, now=1001.0)
            self.assertEqual(snap["connection"]["seed"], 777777)
            self.assertEqual(
                snap["connection"]["seed_source"], "launcher-recorded"
            )
            encoded = json.dumps(snap)
            self.assertNotIn(str(seed_path), encoded)
            self.assertNotIn(str(missing_pw), encoded)
            self.assertNotIn(tmp, encoded)

            # 2. Malformed FACTOGENT_SEED_FILE -> null/null (never leaks path).
            seed_path.write_text("bad-seed\n", encoding="utf-8")
            with mock.patch.dict(os.environ, env_present, clear=False):
                poll_bad = collect_snapshot(
                    target="smelt-iron", actions=PingUsesRealSeed()
                )
            self.assertIsNone(poll_bad.seed)
            self.assertIsNone(poll_bad.seed_source)

            # 3. Absent FACTOGENT_SEED_FILE -> null/null.
            seed_path.unlink()
            with mock.patch.dict(os.environ, env_present, clear=False):
                poll_abs = collect_snapshot(
                    target="smelt-iron", actions=PingUsesRealSeed()
                )
            self.assertIsNone(poll_abs.seed)
            self.assertIsNone(poll_abs.seed_source)

            # 4. Non-loopback host without FACTOGENT_SEED_FILE suppresses cache.
            env_remote = {
                "FACTOGENT_SEED_FILE": "",
                "FACTOGENT_RCON_HOST": "demo.lan",
                "FACTOGENT_CACHE": str(cache_dir),
                "FACTOGENT_DISABLE_LOCAL_SEED": "",
            }
            with mock.patch.dict(os.environ, env_remote, clear=False):
                poll_remote = collect_snapshot(
                    target="smelt-iron", actions=PingUsesRealSeed()
                )
            self.assertIsNone(poll_remote.seed)
            self.assertIsNone(poll_remote.seed_source)

            # 5. Missing password file -> DISCONNECTED, no path leak.
            class MissingPwActions(FakeActions):
                def call_tool(self, name: str, args=None):
                    if name == "ping":
                        try:
                            mcp_rcon.load_password(None)
                        except BaseException as exc:
                            return mcp_actions.tool_result(
                                mcp_rcon.map_exception(exc), is_error=True
                            )
                    return super().call_tool(name, args)

            env_pw = {
                "FACTOGENT_RCON_PASSWORD": "",
                "FACTOGENT_RCON_PASSWORD_FILE": str(missing_pw),
            }
            with mock.patch.dict(os.environ, env_pw, clear=False):
                poll_pw = collect_snapshot(
                    target="smelt-iron", actions=MissingPwActions()
                )
            st_err = RunState(target="smelt-iron", started_at=1000.0)
            snap_err = st_err.update(poll_pw, no_trace, now=1001.0)
            self.assertFalse(snap_err["connection"]["connected"])
            err_json = json.dumps(snap_err)
            self.assertNotIn(str(missing_pw), err_json)
            self.assertNotIn(tmp, err_json)


class TestHttpServer(unittest.TestCase):
    def test_http_endpoints_and_methods(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            trace_path = Path(tmp) / "events.jsonl"
            trace_path.write_text(
                json.dumps(
                    {
                        "ts": "2026-12-11T09:00:00Z",
                        "tool": "get_state",
                        "args": {},
                        "ok": True,
                        "is_error": False,
                        "duration_ms": 11,
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            state = RunState(target="smelt-iron")
            tailer = TraceTailer(trace_path)
            poller = MonitorPoller(
                state=state,
                tailer=tailer,
                poll_fn=lambda: collect_snapshot(target="smelt-iron", actions=FakeActions()),
                interval=60.0,
            )
            poller.poll_once()

            server = create_server("127.0.0.1", 0, state)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    # GET /
                    conn.request("GET", "/")
                    res = conn.getresponse()
                    body = res.read().decode("utf-8")
                    self.assertEqual(res.status, 200)
                    self.assertIn("text/html", res.getheader("Content-Type", ""))
                    self.assertIn("factogent", body)
                    self.assertNotIn("innerHTML", body)

                    # HEAD /
                    conn.request("HEAD", "/")
                    res = conn.getresponse()
                    self.assertEqual(res.status, 200)
                    self.assertEqual(res.read(), b"")

                    # GET /api/snapshot
                    conn.request("GET", "/api/snapshot")
                    res = conn.getresponse()
                    payload = json.loads(res.read().decode("utf-8"))
                    self.assertEqual(res.status, 200)
                    self.assertIn("application/json", res.getheader("Content-Type", ""))
                    self.assertEqual(payload["status"], STATUS_REACHED)
                    self.assertTrue(payload["trace"]["available"])
                    self.assertEqual(payload["trace"]["total_seen"], 1)
                    self.assertNotIn(tmp, json.dumps(payload))

                    # 404 unknown path
                    conn.request("GET", "/nope")
                    res = conn.getresponse()
                    res.read()
                    self.assertEqual(res.status, 404)

                    # 405 mutating methods
                    for method in ("POST", "PUT", "DELETE", "PATCH"):
                        conn.request(method, "/api/snapshot", body=b"{}")
                        res = conn.getresponse()
                        err_body = json.loads(res.read().decode("utf-8"))
                        self.assertEqual(res.status, 405, f"expected 405 for {method}")
                        self.assertEqual(res.getheader("Allow"), "GET, HEAD")
                        self.assertEqual(err_body.get("error"), "method not allowed")
                finally:
                    conn.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

    def test_cli_rejects_unknown_target(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            code = serve_main(["--target", "invalid-milestone-id"])
        self.assertEqual(code, 2)
        self.assertIn("Valid targets:", buf.getvalue())
        self.assertIn("red-science-start", buf.getvalue())

    def test_science_consumed_spm_and_research_uptime(self) -> None:
        state = RunState(mode="victory")
        empty_trace = TraceSnapshot(
            available=False,
            events=[],
            total_seen=0,
            skipped_lines=0,
            last_event_ts=None,
            last_event_epoch=None,
        )

        # Poll 1: active research consuming red + green science packs.
        p1 = PollResult(
            connected=True,
            state={"tick": 6000, "speed": 1.0, "player_count": 0},
            research={
                "current_research": "logistic-science-pack",
                "research_progress": 0.25,
                "technologies": [],
            },
            production={
                "all": {
                    "automation-science-pack": {
                        "consumed_per_sec": 0.5,
                        "consumed_total": 30,
                        "peak_consumed_per_sec": 0.75,
                    },
                    "logistic-science-pack": {
                        "consumed_per_sec": 0.25,
                        "consumed_total": 10,
                    },
                }
            },
        )
        s1 = state.update(p1, empty_trace, now=100.0)
        sci1 = s1["science"]
        self.assertEqual(sci1["total_consumed_spm"], 45.0)
        self.assertEqual(sci1["highest_tier"], "green")
        self.assertEqual(sci1["highest_tier_spm"], 15.0)
        self.assertEqual(sci1["research_uptime_pct"], 100.0)
        self.assertEqual(len(sci1["packs"]), 2)
        self.assertEqual(sci1["packs"][0]["peak_consumed_spm"], 45.0)

        # Poll 2: research queued, but 0 SPM and no progress -> stalled poll.
        p2 = PollResult(
            connected=True,
            state={"tick": 6600, "speed": 1.0, "player_count": 0},
            research={
                "current_research": "logistic-science-pack",
                "research_progress": 0.25,
                "technologies": [],
            },
            production={
                "all": {
                    "automation-science-pack": {
                        "consumed_per_sec": 0.0,
                        "consumed_total": 30,
                    }
                }
            },
        )
        s2 = state.update(p2, empty_trace, now=110.0)
        self.assertEqual(s2["science"]["total_consumed_spm"], 0.0)
        self.assertEqual(s2["science"]["research_uptime_pct"], 50.0)
        self.assertEqual(s2["science"]["highest_tier"], "red")

        # Poll 3: world tick rolls back (fresh world) -> counters reset cleanly.
        p3 = PollResult(
            connected=True,
            state={"tick": 120, "speed": 1.0, "player_count": 0},
            research={"current_research": None, "research_progress": 0.0},
            production={"all": {}},
        )
        s3 = state.update(p3, empty_trace, now=120.0)
        self.assertEqual(s3["science"]["research_total_polls"], 1)
        self.assertEqual(s3["science"]["research_active_polls"], 0)
        self.assertEqual(s3["science"]["research_uptime_pct"], 0.0)


if __name__ == "__main__":
    unittest.main()
