"""Persistent atomic JSON store and Timing TSV formatter for run-monitor."""

from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

_HERE = Path(__file__).resolve().parent
ROOT = _HERE.parent
DEFAULT_STORE_PATH = ROOT / ".cache" / "run-monitor-history.json"
MAX_HISTORY_RUNS = 50
SCHEMA_VERSION = 1

TIMING_TSV_HEADER = "milestone_id\treached_at_iso\tduration_s_from_prior\tnote"
RUN_TYPE_VICTORY = "victory"
RUN_TYPE_MILESTONE = "milestone"
VALID_RUN_TYPES = frozenset({RUN_TYPE_VICTORY, RUN_TYPE_MILESTONE})


def resolve_run_type(raw_type: Any, target: str | None) -> str:
    """Resolve run_type ('victory' | 'milestone'); legacy rows infer from target."""
    if isinstance(raw_type, str) and raw_type in VALID_RUN_TYPES:
        return raw_type
    return RUN_TYPE_MILESTONE if target else RUN_TYPE_VICTORY


def _warn(message: str) -> None:
    """Emit a path-free warning to stderr (never leaks host paths or secrets)."""
    print(f"run-monitor: warning: {message}", file=sys.stderr)


def _clean_float(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    fval = float(value)
    if fval != fval or fval in (float("inf"), float("-inf")):
        return None
    return fval


def _clean_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _clean_str(value: Any) -> str | None:
    if isinstance(value, str) and value:
        return value
    return None


def _parse_iso_epoch(iso: str | None) -> float | None:
    if not isinstance(iso, str) or not iso:
        return None
    try:
        normalized = iso[:-1] + "+00:00" if iso.endswith("Z") else iso
        dt = datetime.fromisoformat(normalized)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return None


def _sanitize_tsv_cell(value: str) -> str:
    return value.replace("\t", " ").replace("\r", " ").replace("\n", " ")


def _sanitize_milestone(ms_id: str, raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    clean_id = _clean_str(raw.get("id")) or _clean_str(ms_id)
    if not clean_id:
        return None
    tick = _clean_int(raw.get("tick"))
    game_time_raw = _clean_float(raw.get("game_time_s"))
    if game_time_raw is not None:
        game_time_s: float | None = round(game_time_raw, 1)
    elif tick is not None:
        game_time_s = round(tick / 60.0, 1)
    else:
        game_time_s = None

    duration_raw = _clean_float(raw.get("duration_s"))
    elapsed_raw = _clean_float(raw.get("elapsed_s"))
    return {
        "id": clean_id,
        "reached_at": _clean_str(raw.get("reached_at")),
        "duration_s": round(max(0.0, duration_raw), 1) if duration_raw is not None else None,
        "elapsed_s": round(max(0.0, elapsed_raw), 1) if elapsed_raw is not None else None,
        "tick": tick,
        "game_time_s": game_time_s,
    }


def _sanitize_run(raw: Any) -> dict[str, Any] | None:
    """Validate and copy a run record, stripping any unknown keys."""
    if not isinstance(raw, dict):
        return None
    run_id = _clean_str(raw.get("run_id"))
    started_at = _clean_str(raw.get("started_at"))
    if not run_id or not started_at:
        return None

    started_epoch = _clean_float(raw.get("started_epoch"))
    if started_epoch is None:
        started_epoch = _parse_iso_epoch(started_at)
    if started_epoch is None:
        started_epoch = 0.0

    updated_at = _clean_str(raw.get("updated_at")) or started_at
    ended_at = _clean_str(raw.get("ended_at"))
    last_reach_epoch = _clean_float(raw.get("last_reach_epoch"))
    if last_reach_epoch is None:
        last_reach_epoch = started_epoch

    raw_researched = raw.get("researched")
    researched_set: set[str] = set()
    if isinstance(raw_researched, list):
        for item in raw_researched:
            if isinstance(item, str) and item:
                researched_set.add(item)

    milestones_clean: dict[str, dict[str, Any]] = {}
    raw_milestones = raw.get("milestones")
    if isinstance(raw_milestones, dict):
        for key, entry in raw_milestones.items():
            if isinstance(key, str) and key:
                sanitized = _sanitize_milestone(key, entry)
                if sanitized is not None:
                    milestones_clean[sanitized["id"]] = sanitized

    target = _clean_str(raw.get("target"))
    return {
        "run_id": run_id,
        "started_at": started_at,
        "started_epoch": round(started_epoch, 3),
        "updated_at": updated_at,
        "ended_at": ended_at,
        "target": target,
        # Additive optional field (#938): pre-change rows infer from target.
        "run_type": resolve_run_type(raw.get("run_type"), target),
        "mcp_version": _clean_str(raw.get("mcp_version")),
        "mod_version": _clean_str(raw.get("mod_version")),
        # Additive optional field (#705): no SCHEMA_VERSION bump — pre-change rows
        # lack the key and load as seed None via _clean_int.
        "seed": _clean_int(raw.get("seed")),
        "max_tick": _clean_int(raw.get("max_tick")),
        "last_reach_epoch": round(last_reach_epoch, 3),
        "researched": sorted(researched_set),
        "milestones": milestones_clean,
    }


def allocate_run_id(base_iso: str, existing_ids: Iterable[str]) -> str:
    """Return base_iso, or a deterministic collision-free suffix (-2, -3, ...)."""
    used = {rid for rid in existing_ids if isinstance(rid, str) and rid}
    if base_iso not in used:
        return base_iso
    suffix = 2
    while f"{base_iso}-{suffix}" in used:
        suffix += 1
    return f"{base_iso}-{suffix}"


def format_timing_tsv(run_record: dict[str, Any] | None) -> str:
    """Format a run's reached milestones as chronological ascending Timing TSV.

    Columns match qa/instructions.md:
      milestone_id<TAB>reached_at_iso<TAB>duration_s_from_prior<TAB>note
    where note is ``tick=<N> game=<M>s`` when tick is present, else ``""``.
    """
    lines = [TIMING_TSV_HEADER]
    if not isinstance(run_record, dict):
        return "\n".join(lines)

    raw_ms = run_record.get("milestones")
    entries: list[tuple[int, dict[str, Any]]] = []
    if isinstance(raw_ms, dict):
        for idx, (ms_id, item) in enumerate(raw_ms.items()):
            if isinstance(item, dict) and item.get("reached") is not False:
                sanitized = _sanitize_milestone(str(ms_id), item)
                if sanitized is not None:
                    entries.append((idx, sanitized))
    elif isinstance(raw_ms, list):
        for idx, item in enumerate(raw_ms):
            if isinstance(item, dict) and item.get("reached") is not False:
                ms_id = item.get("id")
                if isinstance(ms_id, str) and ms_id:
                    sanitized = _sanitize_milestone(ms_id, item)
                    if sanitized is not None:
                        entries.append((idx, sanitized))

    def _sort_key(pair: tuple[int, dict[str, Any]]) -> tuple[int, float, float, float, int]:
        idx, ms = pair
        epoch = _parse_iso_epoch(ms.get("reached_at"))
        epoch_key = (0, epoch) if epoch is not None else (1, 0.0)
        elapsed = ms.get("elapsed_s")
        elapsed_key = float(elapsed) if isinstance(elapsed, (int, float)) else float("inf")
        tick = ms.get("tick")
        tick_key = float(tick) if isinstance(tick, int) else float("inf")
        return (epoch_key[0], epoch_key[1], elapsed_key, tick_key, idx)

    entries.sort(key=_sort_key)

    for _, ms in entries:
        ms_id = _sanitize_tsv_cell(ms["id"])
        reached_at = _sanitize_tsv_cell(ms["reached_at"] or "")
        duration_s = ms["duration_s"]
        duration_str = f"{round(float(duration_s), 1)}" if duration_s is not None else ""
        tick = ms["tick"]
        if tick is not None:
            game_time_s = ms["game_time_s"]
            if game_time_s is None:
                game_time_s = round(tick / 60.0, 1)
            note = f"tick={tick} game={game_time_s}s"
        else:
            note = ""
        lines.append(f"{ms_id}\t{reached_at}\t{duration_str}\t{note}")

    return "\n".join(lines)


class RunHistoryStore:
    """Thread-safe atomic JSON store for active and archived monitor runs."""

    def __init__(
        self,
        path: Path | str | None = DEFAULT_STORE_PATH,
        *,
        max_runs: int = MAX_HISTORY_RUNS,
    ) -> None:
        self._path: Path | None = Path(path) if path is not None else None
        self._max_runs = max(1, int(max_runs))
        self._lock = threading.RLock()
        self._active_run: dict[str, Any] | None = None
        self._runs: list[dict[str, Any]] = []
        if self._path is not None:
            self.load()

    @property
    def enabled(self) -> bool:
        """True when backed by a filesystem path (False under --no-store)."""
        return self._path is not None

    def load(self) -> dict[str, Any]:
        """Load persisted history from disk; fall back safely on missing/corrupt/unreadable files."""
        with self._lock:
            if self._path is None:
                return {
                    "schema_version": SCHEMA_VERSION,
                    "active_run": copy.deepcopy(self._active_run),
                    "runs": copy.deepcopy(self._runs),
                }

            self._active_run = None
            self._runs = []

            try:
                raw_text = self._path.read_text(encoding="utf-8")
            except FileNotFoundError:
                return {
                    "schema_version": SCHEMA_VERSION,
                    "active_run": None,
                    "runs": [],
                }
            except OSError as exc:
                _warn(f"failed to read history store ({type(exc).__name__}); using empty history")
                return {
                    "schema_version": SCHEMA_VERSION,
                    "active_run": None,
                    "runs": [],
                }

            try:
                data = json.loads(raw_text)
            except json.JSONDecodeError:
                _warn("failed to parse history store (invalid JSON); using empty history")
                return {
                    "schema_version": SCHEMA_VERSION,
                    "active_run": None,
                    "runs": [],
                }

            if not isinstance(data, dict):
                _warn("unexpected history store payload (expected JSON object); using empty history")
                return {
                    "schema_version": SCHEMA_VERSION,
                    "active_run": None,
                    "runs": [],
                }

            active_clean = _sanitize_run(data.get("active_run"))
            runs_clean: list[dict[str, Any]] = []
            raw_runs = data.get("runs")
            if isinstance(raw_runs, list):
                for entry in raw_runs:
                    sanitized = _sanitize_run(entry)
                    if sanitized is not None:
                        runs_clean.append(sanitized)
                        if len(runs_clean) >= self._max_runs:
                            break

            self._active_run = active_clean
            self._runs = runs_clean
            return {
                "schema_version": SCHEMA_VERSION,
                "active_run": copy.deepcopy(self._active_run),
                "runs": copy.deepcopy(self._runs),
            }

    def allocate_run_id(self, base_iso: str) -> str:
        """Allocate a deterministic collision-free run_id across active and archived runs."""
        with self._lock:
            existing: list[str] = [r["run_id"] for r in self._runs]
            if self._active_run is not None:
                existing.append(self._active_run["run_id"])
            return allocate_run_id(base_iso, existing)

    def get_active(self) -> dict[str, Any] | None:
        """Return a deep copy of the current active run record, if any."""
        with self._lock:
            return copy.deepcopy(self._active_run)

    def list_runs(self) -> list[dict[str, Any]]:
        """Return a newest-first deep copy of archived runs."""
        with self._lock:
            return copy.deepcopy(self._runs)

    def save_active(self, run_record: dict[str, Any]) -> bool:
        """Save the active run record (atomically to disk when enabled)."""
        sanitized = _sanitize_run(run_record)
        if sanitized is None:
            _warn("refusing to persist malformed active run record")
            return False
        with self._lock:
            self._active_run = sanitized
            if self._path is None:
                return True
            return self._write_atomic_locked()

    def archive_active(self, ended_at: str | None = None) -> dict[str, Any] | None:
        """Archive the current active run (newest-first, capped) and persist atomically."""
        with self._lock:
            if self._active_run is None:
                return None
            archived = copy.deepcopy(self._active_run)
            archived["ended_at"] = (
                _clean_str(ended_at)
                or archived.get("updated_at")
                or archived.get("started_at")
            )
            existing_archived = [r["run_id"] for r in self._runs]
            archived["run_id"] = allocate_run_id(archived["run_id"], existing_archived)
            self._runs.insert(0, archived)
            if len(self._runs) > self._max_runs:
                self._runs = self._runs[: self._max_runs]
            self._active_run = None
            if self._path is not None:
                self._write_atomic_locked()
            return copy.deepcopy(archived)

    def _write_atomic_locked(self) -> bool:
        assert self._path is not None
        payload = {
            "schema_version": SCHEMA_VERSION,
            "active_run": self._active_run,
            "runs": self._runs[: self._max_runs],
        }
        encoded = json.dumps(payload, indent=2) + "\n"
        tmp_path: Path | None = None
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                prefix=f".{self._path.name}.",
                suffix=".tmp",
                dir=str(self._path.parent),
            )
            tmp_path = Path(tmp_name)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(encoded)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, self._path)
            tmp_path = None
            return True
        except OSError as exc:
            _warn(f"failed to persist history store ({type(exc).__name__})")
            if tmp_path is not None:
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass
            return False
