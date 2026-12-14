#!/usr/bin/env python3
"""Backward-compatible entry point for the live test suite (#832 split).

The 53 live tests now live in ``factorio-mcp/live_tests/test_live_<domain>.py``
(core / movement / vision / building / production) with shared fixtures in
``live_tests/support.py``. This shim keeps historical ``test_live.py`` entry
points working under ``unittest``:

- ``python3 -m unittest discover -s factorio-mcp`` (CI default pattern, and
  ``-p 'test_live*.py'``): the domain modules are discovered directly as
  ``live_tests`` package members, so ``load_tests`` stays silent — otherwise
  every test would load twice.
- Narrow patterns (``-p 'test_live.py'``) and direct module loads
  (``pattern is None``): this shim loads the 5 domain modules so the full
  53-test suite runs from this entry point.

Offline guard in ``test_offline.py`` asserts ``discover -p 'test_live*.py'``
counts each live test exactly once (#832 audit finding 3).
"""

from __future__ import annotations

import fnmatch
import unittest

#: The 5 domain modules under ``live_tests/`` (#832).
_DOMAIN_MODULES = (
    "test_live_core",
    "test_live_movement",
    "test_live_vision",
    "test_live_building",
    "test_live_production",
)


def load_tests(loader, tests, pattern):
    """Load the domain modules unless discovery already covers them."""
    if pattern is not None and any(
        fnmatch.fnmatchcase(f"{name}.py", pattern)
        for name in _DOMAIN_MODULES
    ):
        # ``unittest discover`` with a pattern that also matches the domain
        # modules: they are discovered directly (``live_tests/`` is a
        # package), so this shim must not add a second copy of every test.
        return tests
    suite = unittest.TestSuite()
    for name in _DOMAIN_MODULES:
        suite.addTests(loader.loadTestsFromName(f"live_tests.{name}"))
    return suite
