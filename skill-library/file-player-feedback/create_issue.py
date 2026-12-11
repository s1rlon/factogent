#!/usr/bin/env python3
"""Allowlisted GitHub Issue create/comment for file-player-feedback (#184 / #605).

Hard-codes --repo s1rlon/factogent (and label player-feedback on create) so
OpenCode agents can file under deny-* without heredoc / $(cat) / backslash-
continued shell that the scanner rejects. Ambient gh auth / GH_TOKEN only —
never mint App tokens here.

Create path (default argv) is unchanged. Comment mode:
  create_issue.py comment --issue <N> --body …
"""

from __future__ import annotations

import argparse
import subprocess
import sys


REPO = "s1rlon/factogent"


def _create(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description="Create one player-feedback Issue on s1rlon/factogent"
    )
    parser.add_argument(
        "--label",
        required=True,
        choices=("bug", "enhancement"),
        help="Extra label alongside player-feedback",
    )
    parser.add_argument("--title", required=True)
    parser.add_argument("--body", required=True)
    args = parser.parse_args(argv)

    cmd = [
        "gh",
        "issue",
        "create",
        "--repo",
        REPO,
        "--label",
        "player-feedback",
        "--label",
        args.label,
        "--title",
        args.title,
        "--body",
        args.body,
    ]
    return subprocess.call(cmd)


def _comment(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description="Comment on an existing Issue on s1rlon/factogent"
    )
    parser.add_argument(
        "--issue",
        required=True,
        type=int,
        help="Issue number to comment on",
    )
    parser.add_argument("--body", required=True)
    args = parser.parse_args(argv)

    if args.issue < 1:
        print("error: --issue must be a positive integer", file=sys.stderr)
        return 2

    cmd = [
        "gh",
        "issue",
        "comment",
        str(args.issue),
        "--repo",
        REPO,
        "--body",
        args.body,
    ]
    return subprocess.call(cmd)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "comment":
        return _comment(args[1:])
    return _create(args)


if __name__ == "__main__":
    raise SystemExit(main())
