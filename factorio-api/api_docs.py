#!/usr/bin/env python3
"""Thin entry for the offline Factorio API docs helper (#745).

Logic lives in the `api_docs/` package next to this file (domain modules:
cache / whitelist / probe / lookups / dump / cli — see docs/architecture.md
module shape). Allowlisted invocation: `python3 factorio-api/api_docs.py …`
(plus the `../` form from `qa/` cwd). Stdlib only; zero docs-fetching
network code — see `api_docs/__init__.py`.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from api_docs.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
