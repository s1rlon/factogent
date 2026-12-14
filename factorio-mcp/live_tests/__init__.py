"""Live RCON test suite: shared support + domain modules (#832)."""

from __future__ import annotations

import fnmatch
import unittest

#: Canonical domain order: ``core`` runs first so fresh-world bootstrap
#: assertions execute before later domains recreate/consume starter state.
DOMAIN_MODULES = (
    "test_live_core",
    "test_live_movement",
    "test_live_vision",
    "test_live_building",
    "test_live_production",
)


def load_tests(loader, tests, pattern):
    """Discover matching domain modules in plan order (core first)."""
    suite = unittest.TestSuite()
    for name in DOMAIN_MODULES:
        if pattern is None or fnmatch.fnmatchcase(f"{name}.py", pattern):
            suite.addTests(loader.loadTestsFromName(f"live_tests.{name}"))
    return suite