"""Offline Factorio API docs helper package (#745).

QA gets Factorio 2.1 API knowledge from the setup-time version-pinned cache
`.cache/factorio-docs/` (fetched by `factorio-api/scripts/start-server.sh` /
`.cursor/install.sh`). **No docs-fetching network code lives here** — the
no-web QA constraint is structural: `lookup`/`search`/`defines` read the
local JSON only; `dump` is the single live path and probes one entity over
the verify-only RCON console channel (peer of `rcon_client.py`).

Executable entry: `factorio-api/api_docs.py` (allowlisted for `qa`).
"""

from api_docs.cache import (  # noqa: F401
    CACHE_SUBDIR,
    PROTO_FILE,
    RUNTIME_FILE,
    SIDECAR_FILE,
    SETUP_HINT,
    DocsError,
    cache_version,
    default_cache_dir,
    load_cache,
    repo_root,
)
from api_docs.whitelist import (  # noqa: F401
    build_dump_plan,
    class_chain,
    readable_attributes,
    runtime_class_index,
    safe_getters,
)
from api_docs.probe import (  # noqa: F401
    build_probe_script,
    lua_list,
    lua_num,
    lua_raw_text,
    lua_str,
)
from api_docs.lookups import (  # noqa: F401
    _lookup_target,
    cmd_defines,
    cmd_lookup,
    cmd_search,
)
from api_docs.dump import cmd_dump, parse_position  # noqa: F401
from api_docs.cli import build_parser, main  # noqa: F401