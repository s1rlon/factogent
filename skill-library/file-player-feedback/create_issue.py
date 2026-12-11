#!/usr/bin/env python3
"""Allowlisted GitHub Issue create for file-player-feedback (#184).

Hard-codes --repo s1rlon/factogent and label player-feedback so OpenCode
agents can file under deny-* without heredoc / $(cat) / backslash-continued
shell that the scanner rejects. Ambient gh auth / GH_TOKEN only — never mint
App tokens here.
"""

from __future__ import annotations

import argparse
import subprocess
import sys


def main(argv: list[str] | None = None) -> int:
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
        "s1rlon/factogent",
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


if __name__ == "__main__":
    raise SystemExit(main())
