"""Shared critic result shape."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CheckResult:
    """Pass/fail judgment for one milestone check."""

    ok: bool
    check: str
    detail: Any = None

    def as_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "check": self.check, "detail": self.detail}
