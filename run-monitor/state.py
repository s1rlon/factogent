"""Thread-safe in-memory run tracker, milestone timings, and health classifier."""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Any

from collector import PollResult, milestones_for_target
from history import RunHistoryStore, format_timing_tsv, resolve_run_type
from trace_tail import TraceSnapshot
import viewport  # noqa: E402

import mcp_milestones  # noqa: E402  (path set by collector import)

STATUS_DISCONNECTED = "DISCONNECTED"
STATUS_REACHED = "REACHED"
STATUS_THRASHING = "THRASHING"
STATUS_STALLED = "STALLED"
STATUS_THINKING = "THINKING"
STATUS_ACTIVE = "ACTIVE"

_AMBIENT_EXACT = frozenset(
    {
        "character",
        "cliff",
        "entity-ghost",
        "fish",
        "item-on-ground",
        "item-request-proxy",
        "tile-ghost",
    }
)
_AMBIENT_PREFIXES = (
    "tree-",
    "dead-",
    "dry-",
    "big-rock",
    "huge-rock",
    "big-sand-rock",
    "crater-cliff",
)
_AMBIENT_SUFFIXES = ("-stump", "-corpse", "-remnants")

MAX_TOP_INVENTORY = 12
MAX_FACTORY_ENTITIES = 16
MAX_RESEARCHED_LIST = 50
MAX_CRAFTING_ITEMS = 10
# #876: cap on the compact production summary surfaced in the snapshot.
MAX_PRODUCTION_ROWS = 20

# #876: item names the quest DAG tracks (plates/circuits/science packs and
# other production conjuncts) — derived from mcp_milestones, never hardcoded.
_TRACKED_PRODUCTION_ITEMS = frozenset(
    req.item
    for ms in mcp_milestones.MILESTONES
    for req in (
        *ms.check.produced_all,
        *ms.check.produced_any,
        *ms.check.consumed_all,
    )
)

# Ordered Space Age science pack progression for consumed SPM tracking.
_SCIENCE_PACKS: tuple[tuple[str, str], ...] = (
    ("automation-science-pack", "red"),
    ("logistic-science-pack", "green"),
    ("military-science-pack", "military"),
    ("chemical-science-pack", "blue"),
    ("production-science-pack", "purple"),
    ("utility-science-pack", "yellow"),
    ("space-science-pack", "space"),
    ("metallurgic-science-pack", "metallurgic"),
    ("electromagnetic-science-pack", "electromagnetic"),
    ("agricultural-science-pack", "agricultural"),
    ("cryogenic-science-pack", "cryogenic"),
    ("promethium-science-pack", "promethium"),
)


def _iso_utc(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _safe_float(value: Any, default: float = 0.0) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return default


def _safe_int(value: Any, default: int = 0) -> int:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value)
    return default


def _parse_tick(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _is_ambient_entity(name: str) -> bool:
    if name in _AMBIENT_EXACT:
        return True
    if name.startswith(_AMBIENT_PREFIXES) or name.endswith(_AMBIENT_SUFFIXES):
        return True
    return False


def _production_entry(item: str, row: dict[str, Any]) -> dict[str, Any] | None:
    """One compact production row, or None when the item has no flow/total."""
    entry = {
        "item": item,
        "produced_per_sec": round(_safe_float(row.get("produced_per_sec")), 3),
        "consumed_per_sec": round(_safe_float(row.get("consumed_per_sec")), 3),
        "produced_total": _safe_int(row.get("produced_total")),
        "consumed_total": _safe_int(row.get("consumed_total")),
    }
    if (
        entry["produced_per_sec"] <= 0.0
        and entry["consumed_per_sec"] <= 0.0
        and entry["produced_total"] <= 0
        and entry["consumed_total"] <= 0
    ):
        return None
    # #873 peak latch fields are optional (absent on older mod builds).
    for key in ("peak_produced_per_sec", "peak_consumed_per_sec"):
        value = row.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            entry[key] = round(float(value), 3)
    return entry


def _production_summary(production: Any) -> list[dict[str, Any]]:
    """Compact sorted top flow rows from one milestone_snapshot payload (#876).

    Reads the summed ``production.all`` section: rows with non-zero live
    flow or lifetime total only, DAG-tracked items first (plates, circuits,
    science packs), deterministic sort, capped at ``MAX_PRODUCTION_ROWS``.
    """
    if not isinstance(production, dict):
        return []
    rows = production.get("all")
    if not isinstance(rows, dict):
        return []
    entries: list[dict[str, Any]] = []
    for item, row in rows.items():
        if not isinstance(item, str) or not isinstance(row, dict):
            continue
        entry = _production_entry(item, row)
        if entry is not None:
            entries.append(entry)
    entries.sort(
        key=lambda e: (
            0 if e["item"] in _TRACKED_PRODUCTION_ITEMS else 1,
            -(e["produced_per_sec"] + e["consumed_per_sec"]),
            -(e["produced_total"] + e["consumed_total"]),
            e["item"],
        )
    )
    return entries[:MAX_PRODUCTION_ROWS]


def _science_metrics(
    production: Any,
    *,
    active_polls: int,
    total_polls: int,
) -> dict[str, Any]:
    """Consumed science-per-minute (SPM) by pack tier + research uptime."""
    rows = production.get("all") if isinstance(production, dict) else None
    packs: list[dict[str, Any]] = []
    total_spm = 0.0
    highest_live: str | None = None
    highest_live_spm = 0.0
    highest_seen: str | None = None

    if isinstance(rows, dict):
        for item, label in _SCIENCE_PACKS:
            row = rows.get(item)
            if not isinstance(row, dict):
                continue
            consumed_ps = _safe_float(row.get("consumed_per_sec"))
            consumed_total = _safe_int(row.get("consumed_total"))
            peak_raw = row.get("peak_consumed_per_sec")
            has_peak = isinstance(peak_raw, (int, float)) and not isinstance(
                peak_raw, bool
            )
            peak_spm = round(float(peak_raw) * 60.0, 1) if has_peak else 0.0
            if consumed_ps <= 0.0 and consumed_total <= 0 and peak_spm <= 0.0:
                continue
            spm = round(consumed_ps * 60.0, 1)
            entry: dict[str, Any] = {
                "item": item,
                "label": label,
                "consumed_spm": spm,
                "consumed_total": consumed_total,
            }
            if has_peak:
                entry["peak_consumed_spm"] = peak_spm
            packs.append(entry)
            total_spm += spm
            if consumed_ps > 0.0:
                highest_live = label
                highest_live_spm = spm
            if consumed_total > 0:
                highest_seen = label

    uptime = (
        round((active_polls / total_polls) * 100.0, 1)
        if total_polls > 0
        else None
    )
    return {
        "total_consumed_spm": round(total_spm, 1),
        "highest_tier": highest_live or highest_seen,
        "highest_tier_spm": highest_live_spm if highest_live else 0.0,
        "research_uptime_pct": uptime,
        "research_active_polls": active_polls,
        "research_total_polls": total_polls,
        "packs": packs,
    }


def _extract_inventory(inventory: dict[str, Any] | None, state: dict[str, Any] | None) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    if isinstance(inventory, dict):
        main = ((inventory.get("inventories") or {}).get("main")) or {}
        if isinstance(main, dict) and isinstance(main.get("items"), list):
            rows = main["items"]
    if not rows and isinstance(state, dict):
        agent = state.get("agent")
        if isinstance(agent, dict) and isinstance(agent.get("inventory"), list):
            rows = agent["inventory"]

    totals: dict[str, int] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        name = row.get("name")
        count = _safe_int(row.get("count"), 0)
        if isinstance(name, str) and name and count > 0:
            totals[name] = totals.get(name, 0) + count

    sorted_items = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))
    return {
        "total_items": sum(totals.values()),
        "distinct_items": len(totals),
        "top_items": [
            {"name": name, "count": count} for name, count in sorted_items[:MAX_TOP_INVENTORY]
        ],
        "_all_sorted": tuple(sorted(totals.items())),
    }


def _extract_research(research: dict[str, Any] | None, state: dict[str, Any] | None) -> dict[str, Any]:
    current: str | None = None
    progress = 0.0
    researched: list[str] = []

    if isinstance(research, dict):
        cur = research.get("current_research")
        if isinstance(cur, str) and cur:
            current = cur
        progress = _safe_float(research.get("research_progress"), 0.0)
        techs = research.get("technologies")
        if isinstance(techs, list):
            for row in techs:
                if (
                    isinstance(row, dict)
                    and row.get("researched") is True
                    and isinstance(row.get("name"), str)
                ):
                    researched.append(row["name"])

    if isinstance(state, dict):
        forces = state.get("forces")
        if isinstance(forces, list):
            for force in forces:
                if isinstance(force, dict) and force.get("name") in (None, "player"):
                    if current is None:
                        cur = force.get("current_research")
                        if isinstance(cur, str) and cur:
                            current = cur
                    if progress == 0.0:
                        progress = _safe_float(force.get("research_progress"), 0.0)
                    break

    researched_sorted = sorted(set(researched))
    return {
        "current": current,
        "progress": round(max(0.0, min(1.0, progress)), 4),
        "researched_count": len(researched_sorted),
        "researched": researched_sorted[:MAX_RESEARCHED_LIST],
        "_researched_tuple": tuple(researched_sorted),
    }


def _extract_agent(state: dict[str, Any] | None) -> dict[str, Any]:
    agent = state.get("agent") if isinstance(state, dict) else None
    if not isinstance(agent, dict) or not agent:
        return {
            "present": False,
            "position": None,
            "moving": None,
            "mining": None,
            "crafting": {"size": 0, "progress": 0.0, "items": []},
            "last_error": None,
        }

    pos_raw = agent.get("position")
    position = None
    if isinstance(pos_raw, dict) and "x" in pos_raw and "y" in pos_raw:
        position = {
            "x": round(_safe_float(pos_raw.get("x")), 2),
            "y": round(_safe_float(pos_raw.get("y")), 2),
        }

    moving_raw = agent.get("moving")
    moving = None
    if isinstance(moving_raw, dict) and moving_raw.get("moving"):
        goal = moving_raw.get("goal")
        moving = {
            "active": True,
            "pathing": bool(moving_raw.get("pathing", False)),
            "goal": (
                {
                    "x": round(_safe_float(goal.get("x")), 1),
                    "y": round(_safe_float(goal.get("y")), 1),
                }
                if isinstance(goal, dict) and "x" in goal and "y" in goal
                else None
            ),
        }

    mining_raw = agent.get("mining")
    mining = None
    if isinstance(mining_raw, dict) and mining_raw.get("mining"):
        mining = {
            "active": True,
            "name": mining_raw.get("name") if isinstance(mining_raw.get("name"), str) else None,
            "remaining_ticks": _safe_int(mining_raw.get("remaining_ticks"), 0),
        }

    cq_raw = agent.get("crafting_queue")
    cq_items: list[dict[str, Any]] = []
    cq_size = 0
    cq_progress = 0.0
    if isinstance(cq_raw, dict):
        cq_size = _safe_int(cq_raw.get("size"), 0)
        cq_progress = round(max(0.0, min(1.0, _safe_float(cq_raw.get("progress"), 0.0))), 3)
        raw_items = cq_raw.get("items")
        if isinstance(raw_items, list):
            for entry in raw_items[:MAX_CRAFTING_ITEMS]:
                if isinstance(entry, dict) and isinstance(entry.get("recipe"), str):
                    cq_items.append(
                        {
                            "recipe": entry["recipe"],
                            "count": _safe_int(entry.get("count"), 1),
                        }
                    )

    last_err_raw = agent.get("last_error")
    last_error = str(last_err_raw)[:200] if isinstance(last_err_raw, str) and last_err_raw.strip() else None

    return {
        "present": True,
        "position": position,
        "moving": moving,
        "mining": mining,
        "crafting": {"size": cq_size, "progress": cq_progress, "items": cq_items},
        "last_error": last_error,
    }


def _extract_factory(
    observe_counts: dict[str, Any] | None,
    observe: dict[str, Any] | None,
) -> dict[str, Any]:
    raw_counts: dict[str, int] = {}
    status_counts: dict[str, int] = {}

    if isinstance(observe_counts, dict):
        counts_map = observe_counts.get("counts")
        if isinstance(counts_map, dict):
            for name, count in counts_map.items():
                if isinstance(name, str) and name:
                    val = _safe_int(count, 0)
                    if val > 0:
                        raw_counts[name] = val
        statuses = observe_counts.get("status_counts")
        if isinstance(statuses, dict):
            for st_name, count in statuses.items():
                if isinstance(st_name, str) and st_name:
                    val = _safe_int(count, 0)
                    if val > 0:
                        status_counts[st_name] = val
    elif isinstance(observe, dict) and isinstance(observe.get("entities"), list):
        for ent in observe["entities"]:
            if isinstance(ent, dict) and isinstance(ent.get("name"), str) and not ent.get("ghost"):
                raw_counts[ent["name"]] = raw_counts.get(ent["name"], 0) + 1

    factory_items = [
        (name, count) for name, count in raw_counts.items() if not _is_ambient_entity(name)
    ]
    factory_items.sort(key=lambda kv: (-kv[1], kv[0]))

    return {
        "entity_counts": [
            {"name": name, "count": count} for name, count in factory_items[:MAX_FACTORY_ENTITIES]
        ],
        "status_counts": dict(sorted(status_counts.items())),
        "total_entities": sum(count for _, count in factory_items),
        "_all_counts_tuple": tuple(sorted(raw_counts.items())),
    }


def _detect_thrash(
    trace: TraceSnapshot,
    *,
    streak_n: int,
    now: float,
    thinking_seconds: float,
    stall_seconds: float,
) -> dict[str, Any] | None:
    if not trace.available or streak_n < 1 or len(trace.events) < streak_n:
        return None
    if trace.last_event_epoch is None:
        return None
    age_s = max(0.0, now - trace.last_event_epoch)
    recent_window = min(float(stall_seconds), max(float(thinking_seconds) * 2.0, 60.0))
    if age_s > recent_window:
        return None

    tail = trace.events[-streak_n:]
    tool = tail[-1].get("tool")
    if not isinstance(tool, str) or not tool:
        return None
    for ev in tail:
        failed = (not bool(ev.get("ok", True))) or bool(ev.get("is_error", False))
        if not failed or ev.get("tool") != tool:
            return None

    full_streak = 0
    for ev in reversed(trace.events):
        failed = (not bool(ev.get("ok", True))) or bool(ev.get("is_error", False))
        if failed and ev.get("tool") == tool:
            full_streak += 1
        else:
            break

    return {
        "tool": tool,
        "streak": full_streak,
        "last_error_hint": tail[-1].get("error_hint"),
    }


class RunState:
    """Thread-safe run monitor state tracker producing sanitized /api/snapshot JSON."""

    def __init__(
        self,
        *,
        target: str | None = None,
        mode: str = "auto",
        stall_seconds: float = 300.0,
        thinking_seconds: float = 30.0,
        thrash_streak: int = 3,
        started_at: float | None = None,
        history: RunHistoryStore | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._milestones = milestones_for_target(target)
        self._target = target
        self._run_type = resolve_run_type(None if mode == "auto" else mode, target)
        self._stall_seconds = max(1.0, float(stall_seconds))
        self._thinking_seconds = max(1.0, float(thinking_seconds))
        self._thrash_streak = max(1, int(thrash_streak))
        self._history = history if history is not None else RunHistoryStore(None)

        start = time.time() if started_at is None else float(started_at)
        self._started_at = start
        self._last_reach_at = start
        self._last_progress_at = start
        self._last_updated_at = start
        self._poll_count = 0

        self._run_initialized = False
        self._run_id: str | None = None
        self._max_tick: int | None = None
        self._researched_all: list[str] = []

        self._connected = False
        self._connection_error: str | None = "waiting for first poll"
        self._mcp_version: str | None = None
        self._mod_version: str | None = None
        self._seed: int | None = None
        self._seed_source: str | None = None

        self._records: dict[str, dict[str, Any]] = self._make_empty_records()

        self._last_fingerprint: Any = None
        self._world: dict[str, Any] = {"tick": None, "speed": None, "player_count": None}
        self._agent: dict[str, Any] = _extract_agent(None)
        self._research: dict[str, Any] = {
            "current": None,
            "progress": 0.0,
            "researched_count": 0,
            "researched": [],
        }
        self._inventory: dict[str, Any] = {
            "total_items": 0,
            "distinct_items": 0,
            "top_items": [],
        }
        self._factory: dict[str, Any] = {
            "entity_counts": [],
            "status_counts": {},
            "total_entities": 0,
        }
        # #876: compact production summary from the latest connected poll.
        self._production_summary: list[dict[str, Any]] = []
        self._research_connected_polls = 0
        self._research_active_polls = 0
        self._last_research_key: tuple[str | None, float, int] | None = None
        self._science: dict[str, Any] = _science_metrics(
            None, active_polls=0, total_polls=0
        )
        # #934: 2D canvas viewport projection + bounded agent breadcrumb trail.
        self._trail: list[dict[str, float]] = []
        self._viewport: dict[str, Any] = viewport.empty_viewport()
        self._trace = TraceSnapshot(
            available=False,
            events=[],
            total_seen=0,
            skipped_lines=0,
            last_event_ts=None,
            last_event_epoch=None,
        )

    def _make_empty_records(self) -> dict[str, dict[str, Any]]:
        return {
            m.id: {
                "id": m.id,
                "title": m.title,
                "summary": m.summary,
                "reached": False,
                "currently_ok": False,
                "reached_at": None,
                "duration_s": None,
                "elapsed_s": None,
                "tick": None,
                "game_time_s": None,
                "detail": None,
                # #876: latest poll's DAG evaluation per milestone (internal;
                # never persisted into history records).
                "progress": 0.0,
                "missing": [],
            }
            for m in self._milestones
        }

    def _reset_run_fields_locked(self, *, ts_now: float, tick: int | None) -> None:
        self._records = self._make_empty_records()
        self._started_at = ts_now
        self._last_reach_at = ts_now
        self._last_progress_at = ts_now
        self._last_fingerprint = None
        self._max_tick = tick
        self._researched_all = []
        self._trail = []
        self._research_connected_polls = 0
        self._research_active_polls = 0
        self._last_research_key = None
        self._science = _science_metrics(None, active_polls=0, total_polls=0)
        self._run_id = self._history.allocate_run_id(_iso_utc(ts_now))

    def _should_rollover_persisted_locked(
        self,
        persisted: dict[str, Any],
        *,
        tick: int,
        checks_by_id: dict[str, dict[str, Any]],
        live_researched_set: set[str],
    ) -> bool:
        persisted_max_tick = _parse_tick(persisted.get("max_tick"))
        if persisted_max_tick is not None and tick < persisted_max_tick:
            return True

        persisted_researched = persisted.get("researched") or []
        if any(tech not in live_researched_set for tech in persisted_researched):
            return True

        persisted_ms = persisted.get("milestones") or {}
        if isinstance(persisted_ms, dict):
            evaluable_beyond_alive = [
                mid
                for mid in persisted_ms
                if mid != "spawn" and mid in self._records
            ]
            if evaluable_beyond_alive:
                any_still_ok = any(
                    bool((checks_by_id.get(mid) or {}).get("ok"))
                    for mid in evaluable_beyond_alive
                )
                if not any_still_ok and len(live_researched_set) == 0:
                    return True

        return False

    def _init_run_on_first_tick_locked(
        self,
        *,
        tick: int,
        ts_now: float,
        checks_by_id: dict[str, dict[str, Any]],
        live_researched_set: set[str],
    ) -> None:
        persisted = self._history.get_active()
        if persisted is None:
            self._run_id = self._history.allocate_run_id(_iso_utc(self._started_at))
            self._max_tick = tick
            return

        if self._should_rollover_persisted_locked(
            persisted,
            tick=tick,
            checks_by_id=checks_by_id,
            live_researched_set=live_researched_set,
        ):
            ended_at = persisted.get("updated_at") or persisted.get("started_at")
            self._history.archive_active(ended_at=ended_at)
            self._reset_run_fields_locked(ts_now=ts_now, tick=tick)
            return

        # Resume same world: hydrate prior metadata & hit timings before evaluating new hits.
        self._records = self._make_empty_records()
        self._run_id = persisted["run_id"]
        self._started_at = float(persisted["started_epoch"])
        self._last_reach_at = float(persisted.get("last_reach_epoch", self._started_at))
        persisted_max_tick = _parse_tick(persisted.get("max_tick"))
        self._max_tick = max(persisted_max_tick, tick) if persisted_max_tick is not None else tick
        self._researched_all = sorted(set(persisted.get("researched") or []))

        persisted_ms = persisted.get("milestones") or {}
        if isinstance(persisted_ms, dict):
            for mid, mdata in persisted_ms.items():
                if mid not in self._records or not isinstance(mdata, dict):
                    continue
                rec = self._records[mid]
                rec["reached"] = True
                rec["reached_at"] = mdata.get("reached_at")
                rec["duration_s"] = mdata.get("duration_s")
                rec["elapsed_s"] = mdata.get("elapsed_s")
                rec["tick"] = mdata.get("tick")
                rec["game_time_s"] = mdata.get("game_time_s")

    @property
    def run_type(self) -> str:
        """Resolved run type ('victory' | 'milestone')."""
        return self._run_type

    def _build_active_run_record_locked(self, ts_now: float) -> dict[str, Any]:
        milestones_map: dict[str, dict[str, Any]] = {}
        for milestone in self._milestones:
            rec = self._records[milestone.id]
            if rec["reached"]:
                milestones_map[milestone.id] = {
                    "id": rec["id"],
                    "reached_at": rec["reached_at"],
                    "duration_s": rec["duration_s"],
                    "elapsed_s": rec["elapsed_s"],
                    "tick": rec["tick"],
                    "game_time_s": rec["game_time_s"],
                }
        return {
            "run_id": self._run_id or _iso_utc(self._started_at),
            "started_at": _iso_utc(self._started_at),
            "started_epoch": round(self._started_at, 3),
            "updated_at": _iso_utc(ts_now),
            "ended_at": None,
            "target": self._target,
            "run_type": self._run_type,
            "mcp_version": self._mcp_version,
            "mod_version": self._mod_version,
            "seed": self._seed,
            "max_tick": self._max_tick,
            "last_reach_epoch": round(self._last_reach_at, 3),
            "researched": list(self._researched_all),
            "milestones": milestones_map,
        }

    def update(
        self,
        poll: PollResult,
        trace: TraceSnapshot,
        *,
        now: float | None = None,
    ) -> dict[str, Any]:
        """Apply one poll + trace snapshot and return the updated JSON dict."""
        ts_now = time.time() if now is None else float(now)
        with self._lock:
            prev_updated_at = self._last_updated_at
            self._poll_count += 1
            self._last_updated_at = ts_now
            self._trace = trace
            self._connected = poll.connected
            self._connection_error = poll.error
            if poll.mcp_version is not None:
                self._mcp_version = poll.mcp_version
            if poll.mod_version is not None or poll.connected:
                self._mod_version = poll.mod_version
            # mod_version convention (#705): an RCON-down poll never wipes the
            # last-known seed; a connected poll's null is an honest overwrite.
            if poll.seed is not None or poll.connected:
                self._seed = poll.seed
            if poll.seed_source is not None or poll.connected:
                self._seed_source = poll.seed_source

            if poll.connected:
                self._apply_connected_poll(poll, ts_now, prev_updated_at)

            return self._build_snapshot_locked(ts_now)

    def _apply_connected_poll(
        self,
        poll: PollResult,
        ts_now: float,
        prev_updated_at: float,
    ) -> None:
        state = poll.state if isinstance(poll.state, dict) else {}
        tick = _parse_tick(state.get("tick"))
        self._world = {
            "tick": tick,
            "speed": round(_safe_float(state.get("speed"), 1.0), 2)
            if state.get("speed") is not None
            else None,
            "player_count": _safe_int(state.get("player_count"))
            if state.get("player_count") is not None
            else None,
        }

        agent_info = _extract_agent(state)
        inv_info = _extract_inventory(poll.inventory, state)
        res_info = _extract_research(poll.research, state)
        fac_info = _extract_factory(poll.observe_counts, poll.observe)

        self._agent = agent_info
        self._inventory = {
            "total_items": inv_info["total_items"],
            "distinct_items": inv_info["distinct_items"],
            "top_items": inv_info["top_items"],
        }
        self._research = {
            "current": res_info["current"],
            "progress": res_info["progress"],
            "researched_count": res_info["researched_count"],
            "researched": res_info["researched"],
        }
        self._factory = {
            "entity_counts": fac_info["entity_counts"],
            "status_counts": fac_info["status_counts"],
            "total_entities": fac_info["total_entities"],
        }
        # #876: surface the production stats the milestone_snapshot round-trip
        # already fetched (zero extra RCON calls); RCON-down keeps last-known.
        self._production_summary = _production_summary(poll.production)

        checks_by_id = {
            str(chk.get("check")): chk for chk in poll.checks if isinstance(chk, dict)
        }
        live_researched = list(res_info["_researched_tuple"])
        live_researched_set = set(live_researched)

        needs_persist = False
        max_tick_changed = False

        if not self._run_initialized:
            if tick is not None:
                self._init_run_on_first_tick_locked(
                    tick=tick,
                    ts_now=ts_now,
                    checks_by_id=checks_by_id,
                    live_researched_set=live_researched_set,
                )
                self._run_initialized = True
                needs_persist = True
        elif tick is not None:
            if self._max_tick is not None and tick < self._max_tick:
                active_prev = self._history.get_active()
                ended_at = (
                    active_prev.get("updated_at")
                    if isinstance(active_prev, dict) and isinstance(active_prev.get("updated_at"), str)
                    else _iso_utc(prev_updated_at)
                )
                self._history.archive_active(ended_at=ended_at)
                self._reset_run_fields_locked(ts_now=ts_now, tick=tick)
                needs_persist = True
            elif self._max_tick is None or tick > self._max_tick:
                self._max_tick = tick
                max_tick_changed = True

        # #934: update breadcrumb trail & viewport projection (after any world
        # reset above so a fresh world starts with a clean trail).
        viewport.update_trail(self._trail, agent_info.get("position"))
        self._viewport = viewport.build_viewport(
            state,
            agent_info,
            poll.viewport_entities or poll.observe,
            poll.patches,
            self._trail,
        )

        # Consumed SPM & 24/7 research uptime (after any world reset above).
        preview_sci = _science_metrics(
            poll.production, active_polls=0, total_polls=0
        )
        res_key = (
            res_info["current"],
            res_info["progress"],
            res_info["researched_count"],
        )
        prev_key = self._last_research_key
        progress_advanced = prev_key is not None and (
            res_info["researched_count"] > prev_key[2]
            or (
                res_info["current"] == prev_key[0]
                and res_info["progress"] > prev_key[1]
            )
        )
        self._last_research_key = res_key
        self._research_connected_polls += 1
        if res_info["current"] and (
            preview_sci["total_consumed_spm"] > 0.0 or progress_advanced
        ):
            self._research_active_polls += 1
        self._science = _science_metrics(
            poll.production,
            active_polls=self._research_active_polls,
            total_polls=self._research_connected_polls,
        )

        newly_reached = False
        split_base = self._last_reach_at
        game_time_s = round(tick / 60.0, 1) if tick is not None else None
        for milestone in self._milestones:
            rec = self._records[milestone.id]
            chk = checks_by_id.get(milestone.id)
            ok = bool(chk.get("ok")) if chk is not None else False
            rec["currently_ok"] = ok
            rec["detail"] = chk.get("detail") if chk is not None else None
            if chk is not None:
                # #876: keep the latest DAG progress/missing for snapshot rows.
                rec["progress"] = _safe_float(chk.get("progress"), 0.0)
                missing = chk.get("missing")
                if not isinstance(missing, list):
                    detail = chk.get("detail")
                    if isinstance(detail, dict):
                        missing = detail.get("missing")
                rec["missing"] = (
                    [str(x) for x in missing]
                    if isinstance(missing, list)
                    else []
                )
            if ok and not rec["reached"]:
                rec["reached"] = True
                rec["reached_at"] = _iso_utc(ts_now)
                rec["duration_s"] = round(max(0.0, ts_now - split_base), 1)
                rec["elapsed_s"] = round(max(0.0, ts_now - self._started_at), 1)
                rec["tick"] = tick
                rec["game_time_s"] = game_time_s
                split_base = ts_now
                newly_reached = True

        if newly_reached:
            self._last_reach_at = ts_now

        researched_changed = live_researched != self._researched_all
        if researched_changed:
            self._researched_all = live_researched

        pos = agent_info["position"]
        pos_fp = (
            (round(pos["x"], 1), round(pos["y"], 1)) if isinstance(pos, dict) else None
        )
        reached_ids = tuple(m.id for m in self._milestones if self._records[m.id]["reached"])
        fingerprint = (
            pos_fp,
            inv_info["_all_sorted"],
            res_info["current"],
            round(res_info["progress"], 4),
            res_info["_researched_tuple"],
            fac_info["_all_counts_tuple"],
            reached_ids,
        )
        if self._last_fingerprint is None or fingerprint != self._last_fingerprint or newly_reached:
            self._last_fingerprint = fingerprint
            self._last_progress_at = ts_now

        if self._run_initialized and (
            needs_persist or newly_reached or researched_changed or max_tick_changed
        ):
            self._history.save_active(self._build_active_run_record_locked(ts_now))

    def _target_currently_passing_locked(self) -> bool:
        if not self._milestones:
            return False
        if self._target is not None:
            return bool(self._records[self._target]["currently_ok"])
        return all(bool(self._records[m.id]["currently_ok"]) for m in self._milestones)

    def _classify_health_locked(
        self,
        ts_now: float,
    ) -> tuple[str, str, dict[str, Any] | None, float | None]:
        trace = self._trace
        last_event_age_s: float | None = None
        if trace.available and trace.last_event_epoch is not None:
            last_event_age_s = round(max(0.0, ts_now - trace.last_event_epoch), 1)

        thrash = _detect_thrash(
            trace,
            streak_n=self._thrash_streak,
            now=ts_now,
            thinking_seconds=self._thinking_seconds,
            stall_seconds=self._stall_seconds,
        )

        # Priority 1: DISCONNECTED
        if not self._connected:
            reason = self._connection_error or "RCON unreachable"
            return STATUS_DISCONNECTED, reason, None, last_event_age_s

        # Priority 2: REACHED
        if self._target_currently_passing_locked():
            label = self._target or "all milestones"
            return STATUS_REACHED, f"Target {label} passing", None, last_event_age_s

        # Priority 3: THRASHING
        if thrash is not None:
            reason = f"{thrash['streak']} consecutive errors on {thrash['tool']}"
            return STATUS_THRASHING, reason, thrash, last_event_age_s

        # Priority 4: STALLED
        stall_elapsed_s = max(0.0, ts_now - self._last_progress_at)
        if stall_elapsed_s >= self._stall_seconds:
            return (
                STATUS_STALLED,
                f"No milestone or world change for {int(stall_elapsed_s)}s",
                None,
                last_event_age_s,
            )

        # Priority 5: THINKING
        if (
            trace.available
            and last_event_age_s is not None
            and last_event_age_s >= self._thinking_seconds
        ):
            return (
                STATUS_THINKING,
                f"{int(last_event_age_s)}s since last MCP tool call",
                None,
                last_event_age_s,
            )

        # Priority 6: ACTIVE
        return STATUS_ACTIVE, "Connected and progressing", None, last_event_age_s

    def _build_snapshot_locked(self, ts_now: float) -> dict[str, Any]:
        status, status_reason, thrash, last_event_age_s = self._classify_health_locked(ts_now)
        target_reached = self._connected and self._target_currently_passing_locked()

        # #876: DAG status/recommendation over the tracked window — a reached
        # milestone stays "done" (run-tracker latch); unreached ones reflect
        # the live prerequisite graph ("available" vs "locked").
        reached_ids = {
            m.id for m in self._milestones if self._records[m.id]["reached"]
        }
        dag_status_by_id: dict[str, str] = {}
        available_ids: list[str] = []
        for milestone in self._milestones:
            if milestone.id in reached_ids:
                dag_status_by_id[milestone.id] = "done"
            elif all(p in reached_ids for p in milestone.prerequisites):
                dag_status_by_id[milestone.id] = "available"
                available_ids.append(milestone.id)
            else:
                dag_status_by_id[milestone.id] = "locked"
        progress_map = {
            m.id: self._records[m.id]["progress"] for m in self._milestones
        }
        recommended_id = mcp_milestones.recommended_milestone(
            set(available_ids), progress_map
        )
        available_count = len(available_ids)
        locked_count = sum(
            1 for s in dag_status_by_id.values() if s == "locked"
        )

        active_id: str | None = None
        if not target_reached:
            # #876: active tracks the sticky recommendation; falls back to
            # the first unreached milestone in declaration order.
            active_id = recommended_id
            if active_id is None:
                for milestone in self._milestones:
                    if milestone.id not in reached_ids:
                        active_id = milestone.id
                        break

        milestones_out: list[dict[str, Any]] = []
        reached_count = len(reached_ids)
        for milestone in self._milestones:
            rec = self._records[milestone.id]
            dag_status = dag_status_by_id[milestone.id]
            if rec["reached"]:
                m_status = "reached"
            elif milestone.id == recommended_id:
                m_status = "active"
            elif dag_status == "available":
                m_status = "available"
            else:
                m_status = "pending"
            milestones_out.append(
                {
                    "id": rec["id"],
                    "title": rec["title"],
                    "summary": rec["summary"],
                    "status": m_status,
                    "reached": rec["reached"],
                    "currently_ok": rec["currently_ok"],
                    "reached_at": rec["reached_at"],
                    "duration_s": rec["duration_s"],
                    "elapsed_s": rec["elapsed_s"],
                    "tick": rec["tick"],
                    "game_time_s": rec["game_time_s"],
                    "detail": rec["detail"],
                    # #876 additive DAG metadata — new keys only; existing
                    # consumers and the persisted history shape are intact.
                    "tier": milestone.tier,
                    "optional": milestone.optional,
                    "surface": milestone.surface,
                    "hint": milestone.hint,
                    "prerequisites": list(milestone.prerequisites),
                    "unlocks": mcp_milestones.unlocks_of(milestone.id),
                    "dag_status": dag_status,
                    "recommended": milestone.id == recommended_id,
                    "progress": (
                        1.0
                        if rec["reached"]
                        else round(_safe_float(rec["progress"]), 3)
                    ),
                    "missing": [] if rec["reached"] else list(rec["missing"]),
                }
            )

        total = len(self._milestones)
        percent = round((reached_count / total) * 100.0, 1) if total > 0 else 0.0
        elapsed_s = round(max(0.0, ts_now - self._started_at), 1)
        stall_elapsed_s = round(max(0.0, ts_now - self._last_progress_at), 1)

        return {
            "version": "0.1.0",
            "status": status,
            "status_reason": status_reason,
            "target": self._target,
            "run_type": self._run_type,
            "run_id": self._run_id,
            "max_tick": self._max_tick,
            "history_count": len(self._history.list_runs()),
            "store_enabled": self._history.enabled,
            "started_at": _iso_utc(self._started_at),
            "updated_at": _iso_utc(self._last_updated_at),
            "elapsed_s": elapsed_s,
            "stall_elapsed_s": stall_elapsed_s,
            "poll_count": self._poll_count,
            "connection": {
                "connected": self._connected,
                "error": self._connection_error,
                "mcp_version": self._mcp_version,
                "mod_version": self._mod_version,
                "seed": self._seed,
                "seed_source": self._seed_source,
            },
            "progress": {
                "reached": reached_count,
                "total": total,
                "percent": percent,
                "active_milestone_id": active_id,
                # #876: DAG-aware focus summary (additive keys).
                "recommended_id": recommended_id,
                "available_count": available_count,
                "locked_count": locked_count,
                "target_reached": target_reached,
            },
            "milestones": milestones_out,
            "production": list(self._production_summary),
            "science": dict(self._science),
            "world": dict(self._world),
            "agent": dict(self._agent),
            "research": dict(self._research),
            "inventory": dict(self._inventory),
            "factory": dict(self._factory),
            "viewport": dict(self._viewport),
            "thrash": thrash,
            "trace": {
                "available": self._trace.available,
                "event_count": len(self._trace.events),
                "total_seen": self._trace.total_seen,
                "skipped_lines": self._trace.skipped_lines,
                "last_event_ts": self._trace.last_event_ts,
                "last_event_age_s": last_event_age_s,
                "events": list(self._trace.events),
            },
            "thresholds": {
                "stall_seconds": self._stall_seconds,
                "thinking_seconds": self._thinking_seconds,
                "thrash_streak": self._thrash_streak,
            },
        }

    def snapshot(self, *, now: float | None = None) -> dict[str, Any]:
        """Return a sanitized, JSON-serializable snapshot dict."""
        ts_now = time.time() if now is None else float(now)
        with self._lock:
            return self._build_snapshot_locked(ts_now)

    def history_snapshot(self) -> dict[str, Any]:
        """Return a sanitized, JSON-serializable /api/history payload."""
        with self._lock:
            active = self._history.get_active()
            if active is not None:
                active["timing_tsv"] = format_timing_tsv(active)
            runs = self._history.list_runs()
            for run in runs:
                run["timing_tsv"] = format_timing_tsv(run)
            return {
                "active_run": active,
                "runs": runs,
                "store_enabled": self._history.enabled,
            }
