"""Hierarchical milestone curriculum (v0 through burner iron plates)."""

from api import current, get_milestone, list_milestones, next_after
from milestones import MILESTONE_IDS, MILESTONES, Milestone

__all__ = [
    "MILESTONE_IDS",
    "MILESTONES",
    "Milestone",
    "current",
    "get_milestone",
    "list_milestones",
    "next_after",
]
