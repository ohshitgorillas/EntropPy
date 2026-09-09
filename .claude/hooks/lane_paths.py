#!/usr/bin/env python3
"""Path and command-shape helpers shared by the lane hooks.

A lane hook answers "is this write inside the one directory this caller owns?",
and every one of them needs the same two things first: which checkout a path
belongs to, and the path relative to that checkout. `reviews-lane.py` and
`tests-lane.py` both load them.

Splitting a command into segments and dropping its heredoc bodies used to live
here too, in a copy that read raw text. Both now come from `shell_mask.py`,
through `free_bash.py`, which is the only place that reads quotes, escapes and
heredoc terminators the way the shell does.

In HQPTuner these live in `tests-lane.py`, which `reviews-lane.py` imports.
Splitting them out is what let `reviews-lane.py` land first, before the
tests-first chain existed here; both hooks now load this module and neither
owns the definitions. That is the one structural difference between the two
ports.

The definitions are HQPTuner's, verbatim.
"""

from __future__ import annotations

import os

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
