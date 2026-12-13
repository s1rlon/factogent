#!/usr/bin/env python3
"""PR contract checks for factogent (contract: pm/AGENTS.md section 4).

Run by .github/workflows/pr-contract.yml on every pull_request.

Checks:

  size   PR churn = additions + deletions from
         `git diff --numstat <base>...HEAD`. Exit 1 at/over 2000
         lines: split the PR (consultant may override via admin merge
         with justification). All paths count -- no exclusion list;
         PM/consultant justify exceptions out-of-band. Binary numstat
         rows ("-") count as 0 churn.

  lines  ADDED lines over 80 chars in source files (.py / .lua / .js).
         Non-blocking: emits GitHub Actions ::warning:: annotations
         plus a job-summary count and ALWAYS exits 0, so reviewers do
         not re-check line lengths manually. Markdown prose and
         generated/vendor trees are exempt (see EXCLUDED_PARTS).

Stdlib only, offline (git only). No Factorio / RCON / network.

Usage:
    python3 scripts/check_pr_contract.py <size|lines> <base-ref>
"""

from __future__ import annotations

import os
import re
import subprocess
import sys

SIZE_TARGET = 2000  # fail at/over this many churn lines (pm/AGENTS.md s4; consultant ruling 2026-12-13)
LINE_LIMIT = 80  # soft limit for new/changed code lines; warnings only
MAX_ANNOTATIONS = 100  # cap ::warning:: noise; the summary keeps the count
CODE_SUFFIXES = (".py", ".lua", ".js")
EXCLUDED_PARTS = {".cache", "node_modules", "vendor", "dist", "build"}
EXCLUDED_SUFFIXES = (".min.js", ".min.css")

HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def run_git(*args: str) -> str:
    proc = subprocess.run(
        ["git", *args], capture_output=True, text=True, check=False
    )
    if proc.returncode != 0:
        sys.exit(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


def is_excluded(path: str) -> bool:
    parts = path.split("/")
    if any(part in EXCLUDED_PARTS for part in parts[:-1]):
        return True
    return path.endswith(EXCLUDED_SUFFIXES)


def is_code(path: str) -> bool:
    return path.endswith(CODE_SUFFIXES)


def cmd_size(base: str) -> int:
    ref = f"{base}...HEAD"
    total = 0
    files = 0
    for row in run_git("diff", "--numstat", ref).splitlines():
        cols = row.split("\t")
        if len(cols) < 3:
            continue
        add, dele = cols[0], cols[1]
        if add == "-" or dele == "-":  # binary file: no line count
            continue
        total += int(add) + int(dele)
        files += 1
    if total >= SIZE_TARGET:
        print(
            f"PR size check FAILED: {total} churn lines ({files} files) "
            f"in {ref} is at/over the {SIZE_TARGET}-line target.\n"
            "Split the PR (pm/AGENTS.md section 4: aim under 2000, "
            "~5000+ is a megadump). The consultant "
            "may override via admin merge with justification.",
            file=sys.stderr,
        )
        return 1
    print(f"PR size OK: {total} churn lines ({files} files) < {SIZE_TARGET}.")
    return 0


def iter_added_lines(base: str):
    """Yield (path, new_lineno, text) for every ADDED line in the diff."""
    ref = f"{base}...HEAD"
    path = None
    lineno = 0
    for row in run_git("diff", "-U0", ref).splitlines():
        if row.startswith("+++ "):
            target = row[4:].strip()
            if target == "/dev/null":
                path = None  # deleted file: no added lines
            elif target.startswith("b/"):
                path = target[2:]
            continue
        if row.startswith("--- "):
            continue
        match = HUNK_RE.match(row)
        if match:
            lineno = int(match.group(1))
            continue
        if path is None:
            continue
        if row.startswith("+"):
            yield path, lineno, row[1:]
            lineno += 1
        elif not row.startswith("-"):
            lineno += 1  # context line (not expected with -U0)


def warning(path: str, lineno: int, length: int) -> str:
    msg = (
        f"line is {length} chars (> {LINE_LIMIT} soft limit; "
        "non-blocking style note, see pm/AGENTS.md section 4)"
    )
    # Escape workflow-command metacharacters in the message.
    msg = msg.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return f"::warning file={path},line={lineno}::{msg}"


def cmd_lines(base: str) -> int:
    hits = []
    for path, lineno, text in iter_added_lines(base):
        if not is_code(path) or is_excluded(path):
            continue
        if len(text) > LINE_LIMIT:
            hits.append((path, lineno, len(text)))
    for path, lineno, length in hits[:MAX_ANNOTATIONS]:
        print(warning(path, lineno, length))
    extra = ""
    if len(hits) > MAX_ANNOTATIONS:
        extra = f" First {MAX_ANNOTATIONS} shown; rest omitted."
    summary = (
        f"**Line-length warnings:** {len(hits)} added code lines over "
        f"{LINE_LIMIT} chars (non-blocking; pm/AGENTS.md section 4)."
        f"{extra}"
    )
    step_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if step_summary:
        with open(step_summary, "a", encoding="utf-8") as handle:
            handle.write(summary + "\n")
    else:
        print(summary)
    return 0  # non-blocking: never fail the job


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] not in ("size", "lines"):
        sys.exit("usage: check_pr_contract.py <size|lines> <base-ref>")
    check, base = argv[1], argv[2]
    if check == "size":
        return cmd_size(base)
    return cmd_lines(base)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))