"""Thin progression helpers over the v0 curriculum (in-process only)."""

from __future__ import annotations

from milestones import MILESTONE_IDS, MILESTONES, Milestone


def list_milestones() -> tuple[Milestone, ...]:
    return MILESTONES


def get_milestone(milestone_id: str) -> Milestone | None:
    for milestone in MILESTONES:
        if milestone.id == milestone_id:
            return milestone
    return None


def current(progress: set[str] | frozenset[str] | None = None) -> Milestone | None:
    """First milestone whose id is not in ``progress`` (in-process set only)."""
    done = progress or set()
    for milestone in MILESTONES:
        if milestone.id not in done:
            return milestone
    return None


def next_after(milestone_id: str) -> Milestone | None:
    if milestone_id not in MILESTONE_IDS:
        return None
    idx = MILESTONE_IDS.index(milestone_id)
    return MILESTONES[idx + 1] if idx + 1 < len(MILESTONES) else None
