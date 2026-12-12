#!/usr/bin/env python3
"""Milestone verifier CLI (#687): snapshot JSON in → verdict out.

Usage:
    python3 critic/verify_milestone.py <milestone-id> '<snapshot-json>'

Prints ``{"ok": …, "check": …, "detail": …}``; exit 0 on ``ok=true``,
1 otherwise. Unknown milestone id and malformed snapshot fail closed.
Snapshot keys: ``state``, ``inventory``, ``observe``, ``observe_counts``,
``entity_inventories``, ``research``, ``samples`` — each sample carries
the ``flow_output`` rate channel (target-pack flow-stat output counter).
Read-only: no Factorio / RCON / world writes.
"""

from __future__ import annotations

import json
import os
import sys

# Flat-import safe: the critic package uses sibling-module imports.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from predicates import evaluate_milestone  # noqa: E402


def _fail(milestone_id: str, error: str) -> int:
    print(
        json.dumps(
            {"ok": False, "check": milestone_id, "detail": {"error": error}},
            sort_keys=True,
        ),
        flush=True,
    )
    return 1


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2:
        return _fail(
            args[0] if args else "",
            "usage: verify_milestone.py <milestone-id> '<snapshot-json>'",
        )
    milestone_id, snapshot_json = args
    try:
        snapshot = json.loads(snapshot_json)
    except (json.JSONDecodeError, ValueError):
        return _fail(milestone_id, "snapshot JSON parse failed")
    if not isinstance(snapshot, dict):
        return _fail(milestone_id, "snapshot must be a JSON object")
    result = evaluate_milestone(
        milestone_id,
        state=snapshot.get("state"),
        inventory=snapshot.get("inventory"),
        observe=snapshot.get("observe"),
        observe_counts=snapshot.get("observe_counts"),
        entity_inventories=snapshot.get("entity_inventories"),
        research=snapshot.get("research"),
        samples=snapshot.get("samples"),
    )
    print(json.dumps(result.as_dict(), sort_keys=True), flush=True)
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())