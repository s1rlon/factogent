#!/usr/bin/env python3
"""Backward-compatible entry point for the live test suite (#832 split).

The 55 live tests now live in ``factorio-mcp/live_tests/test_live_<domain>.py``
(core / movement / vision / building / production) with shared fixtures in
``live_tests/support.py``. This shim keeps historical ``test_live.py`` entry
points working under ``unittest``:

- ``python3 -m unittest discover -s factorio-mcp`` (CI default pattern, and
  ``-p 'test_live*.py'``): ``live_tests/__init__.py::load_tests`` discovers
  the domain modules directly in plan order (``core`` first), so this shim
  stays silent — otherwise every test would load twice.
- Narrow patterns (``-p 'test_live.py'``) and direct module loads
  (``pattern is None``): this shim loads the 5 domain modules in plan order
  (``live_tests.DOMAIN_MODULES``) so the full 53-test suite runs from this
  entry point.

Plan order (``core`` first) matters: TestCore's fresh-world bootstrap
assertions must run before later domains recreate/consume starter state
(#838 review). Offline guard in ``test_offline.py`` asserts exactly-once
count and ``core``-first order.
"""

from __future__ import annotations

import fnmatch
import unittest

from live_tests import DOMAIN_MODULES


def load_tests(loader, tests, pattern):
    """Load the domain modules in plan order unless discovery covers them."""
    if pattern is not None and any(
        fnmatch.fnmatchcase(f"{name}.py", pattern) for name in DOMAIN_MODULES
    ):
        # ``unittest discover`` with a pattern that also matches the domain
        # modules: ``live_tests/__init__.py::load_tests`` loads them directly
        # in plan order, so this shim must not add a second copy of every test.
        return tests
    suite = unittest.TestSuite()
    for name in DOMAIN_MODULES:
        suite.addTests(loader.loadTestsFromName(f"live_tests.{name}"))
    return suite