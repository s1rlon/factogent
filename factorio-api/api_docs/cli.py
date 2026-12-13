"""CLI surface of the offline Factorio API docs helper (#745).

Entry point: `factorio-api/api_docs.py` (thin script; logic in this package).
Stdlib only; no docs-fetching network code — see the package docstring.
"""

from __future__ import annotations

import argparse
import os
import sys

import rcon_client

from api_docs.cache import CACHE_SUBDIR, DocsError, default_cache_dir
from api_docs.dump import cmd_dump
from api_docs.lookups import cmd_defines, cmd_lookup, cmd_search


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="api_docs.py",
        description="offline Factorio API docs helper (QA, verify-only)")
    parser.add_argument(
        "-v", "--verbose", action="count", default=0,
        help="log to stderr (-v INFO, -vv DEBUG)")
    sub = parser.add_subparsers(dest="command", required=True)

    def with_common(p: argparse.ArgumentParser) -> argparse.ArgumentParser:
        p.add_argument("--cache-dir", default=str(default_cache_dir()),
                       help=f"docs cache dir (default: {CACHE_SUBDIR})")
        return p

    p_dump = with_common(sub.add_parser(
        "dump", help="raw entity + prototype dump over verify-only RCON"))
    p_dump.add_argument("--name", required=True, help="entity prototype name")
    p_dump.add_argument("--position", required=True, help="'x,y' center")
    p_dump.add_argument("--surface", default=None,
                        help="surface name (default: game.surfaces[1])")
    p_dump.add_argument("--unit-number", type=int, default=None,
                        help="pick this unit_number among matches near "
                             "--position")
    p_dump.add_argument("--host",
                        default=os.environ.get("FACTOGENT_RCON_HOST",
                                               "127.0.0.1"))
    p_dump.add_argument("--port", type=int, default=int(
        os.environ.get("FACTOGENT_RCON_PORT", "27015")))
    p_dump.add_argument("--password-file", default=None)
    p_dump.set_defaults(func=cmd_dump)

    p_lookup = with_common(sub.add_parser(
        "lookup", help="class / concept / define / prototype-type detail"))
    p_lookup.add_argument("name")
    p_lookup.set_defaults(func=cmd_lookup)

    p_search = with_common(sub.add_parser(
        "search", help="substring search over local cache"))
    p_search.add_argument("query")
    p_search.set_defaults(func=cmd_search)

    p_defines = with_common(sub.add_parser(
        "defines", help="enum values for a defines.* group"))
    p_defines.add_argument("group")
    p_defines.set_defaults(func=cmd_defines)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    rcon_client.configure_logging(args.verbose)
    try:
        return args.func(args)
    except DocsError as exc:
        print(f"api_docs: {exc}", file=sys.stderr)
        return exc.code
