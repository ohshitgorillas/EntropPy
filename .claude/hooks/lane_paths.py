#!/usr/bin/env python3
"""Path and command-shape helpers shared by the lane hooks.

A lane hook answers "is this write inside the one directory this caller owns?",
and every one of them needs the same four things first: which checkout a path
belongs to, the path relative to that checkout, a command split into pipeline
segments, and a command with its heredoc bodies removed. `reviews-lane.py` uses
them today.

In HQPTuner these live in `tests-lane.py`, which `reviews-lane.py` imports. That
hook enforces the tests-first chain — only the blind `test-writer` writes under
`tests/` — and it is not ported here, because with no `test-writer` agent in the
repo it would deny every hand a test file has. Splitting the helpers out is what
lets `reviews-lane.py` stand alone in the meantime; when the chain lands,
`tests-lane.py` imports from here rather than owning them, and nothing else
moves.

The definitions are HQPTuner's, verbatim.
"""

from __future__ import annotations

import os
import re

#: a pipeline separator, for splitting a command into stages
_SEGMENT = re.compile(r"\s*(?:&&|\|\||;|\|)\s*")
#: the opening of a heredoc, capturing its terminator
_HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1")
#: git subcommands that never write the working tree
GIT_NO_WORKTREE = {"commit", "add", "log", "show", "diff", "status", "blame"}


def _root_by_name(path: str) -> str | None:
    """A checkout root read off the path alone, for trees that need not exist.

    `.claude/worktrees/<slug>-spec` and `-impl` are roots by construction; the
    directory holding `.claude/worktrees` is the main checkout.
    """
    parts = path.split(os.sep)
    for i in range(len(parts) - 1, 1, -1):
        if parts[i - 2] == ".claude" and parts[i - 1] == "worktrees":
            return os.sep.join(parts[: i + 1])
    return None


def _checkout_root(path: str) -> str | None:
    """The checkout (main or worktree) containing `path`, by walking up to a `.git`."""
    while True:
        if os.path.exists(os.path.join(path, ".git")):
            return path
        parent = os.path.dirname(path)
        if parent == path:
            return None
        path = parent


def _split_root(target: str, cwd: str) -> tuple[str | None, str | None]:
    """(checkout root, path relative to it) for a write target, or (None, None)."""
    resolved = os.path.abspath(os.path.join(cwd, target))
    root = _root_by_name(resolved) or _checkout_root(os.path.dirname(resolved))
    if root is None:
        return None, None
    return root, os.path.relpath(resolved, root)


def _strip_heredocs(command: str) -> str:
    """Drop heredoc bodies: a commit message that mentions state/ is prose, not a path."""
    lines = command.split("\n")
    out: list[str] = []
    terminator: str | None = None
    for line in lines:
        if terminator is not None:
            if line.strip() == terminator:
                terminator = None
            continue
        out.append(line)
        m = _HEREDOC.search(line)
        if m:
            terminator = m.group(2)
    return "\n".join(out)
