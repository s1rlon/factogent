"""Docs-cache loading for the offline Factorio API helper (#745).

The cache (`.cache/factorio-docs/`) is fetched at setup time — version
pinned to the exact server version — by `factorio-api/scripts/start-server.sh`
and `.cursor/install.sh`. Nothing in this package fetches docs from the web:
the no-web QA constraint is structural (missing/stale cache -> clear error
with the setup command, no auto-fetch).
"""

from __future__ import annotations

import json
from pathlib import Path

CACHE_SUBDIR = Path(".cache") / "factorio-docs"
RUNTIME_FILE = "runtime-api.json"
PROTO_FILE = "prototype-api.json"
SIDECAR_FILE = "VERSION"
SETUP_HINT = (
    "populate it with factorio-api/scripts/start-server.sh "
    "(fetches on start) or .cursor/install.sh"
)


class DocsError(SystemExit):
    """User-facing error: message printed, exit code carried."""

    def __init__(self, message: str, code: int = 1):
        super().__init__(message)
        self.code = code


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def default_cache_dir() -> Path:
    return repo_root() / CACHE_SUBDIR


def load_cache(cache_dir: Path) -> tuple[dict, dict]:
    """Load both cached JSONs or fail with the exact setup command."""
    paths = {RUNTIME_FILE: cache_dir / RUNTIME_FILE,
             PROTO_FILE: cache_dir / PROTO_FILE}
    for name, path in paths.items():
        if not path.is_file():
            raise DocsError(f"docs cache missing: {path} — {SETUP_HINT}")
        try:
            paths[name] = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise DocsError(
                f"docs cache corrupt: {path}: {exc} — re-fetch: {SETUP_HINT}")
    return paths[RUNTIME_FILE], paths[PROTO_FILE]


def cache_version(cache_dir: Path) -> str:
    sidecar = cache_dir / SIDECAR_FILE
    if sidecar.is_file():
        ver = sidecar.read_text(encoding="utf-8").strip()
        if ver:
            return ver
    return "unknown version"
