#!/usr/bin/env python3
"""PreToolUse hook: `tests/` is the test-writer's lane, and only in its spec tree.

Wired session-wide from `.claude/settings.json`, so it binds the orchestrator
and every subagent, and again from the `hooks:` frontmatter of
`.claude/agents/test-writer.md`, where the same script confines that agent to
its own tree's `tests/`.

The rule it enforces is the one `/tests` runs on: tests are written blind,
from an approved spec block, by the `test-writer`, in the `*-spec` worktree
`scripts/pair.sh open` cuts. Every other hand on a test file is the one the
chain exists to keep off it: the agent that implements the change editing a
test until it passes. `pair.sh merge` already refuses a lane crossing at merge
time; this hook refuses it at the write.

Denied:

  * `Write`/`Edit`/`NotebookEdit` whose target is under `tests/` of any
    checkout, unless the caller's `agent_type` is `test-writer` AND the
    target is inside a `.claude/worktrees/*-spec` tree
  * for the `test-writer`, any `Write`/`Edit` outside its spec tree's `tests/`
  * a `Bash` command that `free_bash` meters and that names a `tests/` path,
    except a restore from a named git object (`git restore --source <rev>`
    or `git checkout <rev> --` onto the path), which copies a commit and
    types nothing

Allowed: every read-only command naming `tests/` (`pytest`, `cat`, `sed -n`,
`grep`), every write elsewhere, and — through `lane_paths.GIT_NO_WORKTREE` —
`git add`, `git commit` and the other subcommands that never write the working
tree, so committing a test file stays possible for every hand.

That last allowance is per segment, not per command. A `git commit` line does
not certify a second command written beneath it: the command is cut on every
separator the shell cuts on, a newline among them, and each piece is judged on
its own. A newline inside the commit message is not one of those separators —
it is data, the shell ends no command there — so a multi-line message stays a
single segment and stays allowed, which is what keeps the promise above from
narrowing to a message's first line.

The path and command-shape helpers live in `lane_paths.py`, which
`reviews-lane.py` also loads; this hook owns none of them. In HQPTuner they
live here and `reviews-lane.py` imports them from this file, which is the one
structural difference between the two ports.

One lane is the script's rather than the writer's. A `kind: excision` block
names tests to remove; a single test is an `Edit` and the writer's, but a whole
file cannot be, because this hook denies every hand the shell it would take. So
`scripts/pair.sh red` removes the whole-file targets itself, from the committed
block, inside the red commit. This hook does not see that removal and is not
meant to: it governs what an agent types, and the script is bounded by the
block it reads from git rather than by anything here.

`agent_type` is present in the payload only for subagent calls; an absent key
is the orchestrator. If a build omits the key for subagents too, the writer is
over-denied, which is the safe direction: nothing leaks, and the denial names
this file.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shlex
import sys

WRITER = "test-writer"
WRITE_TOOLS = ("Write", "Edit", "NotebookEdit")
#: a `tests/` path token anywhere in a shell command, relative or absolute
BASH_TESTS = re.compile(r"(?:^|[\s\"'=(:])(?:[^\s\"']*/)?tests/")

_LANE = (
    "tests/ is the test-writer's lane, written only in its spec tree from the "
    "committed spec block. A test that must change goes back through the spec: "
    "a re-approved line, a new `spec:` commit, a delta to the writer. Never by "
    "hand, never in the impl tree, never on dev. (.claude/hooks/tests-lane.py)"
)
_WRITER_LANE = (
    "Blind writer: you write under tests/ of your own spec tree and nowhere else. "
    "Not entroppy/, not docs/, not another worktree. (.claude/hooks/tests-lane.py)"
)
_BASH = (
    "A shell write naming a tests/ path is denied: " + _LANE + " Restoring a test "
    "from a git object is the one shell shape that passes: "
    "`git restore --source <rev> -- tests/<file>`."
)


def _load(name: str):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _is_spec_tree(root: str) -> bool:
    parent, name = os.path.split(root)
    return name.endswith("-spec") and os.path.basename(parent) == "worktrees"


def _under_tests(rel: str) -> bool:
    return rel == "tests" or rel.startswith("tests" + os.sep)


def _write_verdict(target: str, cwd: str, agent: str, lane) -> str | None:
    root, rel = lane._split_root(target, cwd)
    if root is None or rel is None or rel.startswith(".."):
        return _WRITER_LANE if agent == WRITER else None
    in_tests = _under_tests(rel)
    if agent == WRITER:
        return None if in_tests and _is_spec_tree(root) else _WRITER_LANE
    return _LANE if in_tests else None


def _is_object_restore(words: list[str]) -> bool:
    """`git restore --source <rev> -- <paths>` or `git checkout <rev> -- <paths>`."""
    if len(words) < 4 or words[0] != "git":
        return False
    if words[1] == "restore":
        return "--source" in words[2:] or any(w.startswith("--source=") for w in words[2:])
    if words[1] == "checkout":
        return "--" in words[2:] and not words[2].startswith("-")
    return False


def _segment_ok(segment: str, free, lane) -> bool:
    """One pipeline stage: free, a git command that never writes the tree, or an object restore."""
    if not BASH_TESTS.search(segment) or free.is_free_bash(segment):
        return True
    try:
        words = shlex.split(segment, comments=False, posix=True)
    except ValueError:
        words = segment.split()
    if len(words) > 1 and words[0] == "git" and words[1] in lane.GIT_NO_WORKTREE:
        return True
    return _is_object_restore(words)


def _bash_verdict(command: str, free, lane) -> str | None:
    if not BASH_TESTS.search(command) or free.is_free_bash(command):
        return None
    segments = free._segments(command)
    if segments is None:
        # A command naming tests/ whose quotes never close cannot be read, and
        # an unreadable command is refused rather than waved through.
        return _BASH
    return None if all(_segment_ok(o, free, lane) for _m, o in segments) else _BASH


def verdict(name: str, tool_input: dict, payload: dict, free=None, lane=None) -> str | None:
    """Why this call is refused, or None to let it through."""
    cwd = payload.get("cwd") or os.getcwd()
    agent = payload.get("agent_type") or ""
    lane = lane or _load("lane_paths")
    if name in WRITE_TOOLS:
        target = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
        return _write_verdict(target, cwd, agent, lane) if target else None
    if name == "Bash":
        return _bash_verdict(tool_input.get("command", ""), free or _load("free_bash"), lane)
    return None


def main() -> None:
    """Read the PreToolUse payload on stdin; print a deny decision or nothing."""
    try:
        data = json.loads(sys.stdin.read())
    except (ValueError, OSError):
        return  # never block on our own failure
    reason = verdict(data.get("tool_name", ""), data.get("tool_input") or {}, data)
    if reason is None:
        return
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": reason,
                }
            }
        )
    )


def self_test() -> int:
    """Pin the three lane rules: writer-only tests/, writer confined, shell writes denied."""
    lane = _load("lane_paths")
    root = lane._checkout_root(os.path.dirname(os.path.abspath(__file__))) or "/repo"
    spec = os.path.join(root, ".claude", "worktrees", "x-spec")
    impl = os.path.join(root, ".claude", "worktrees", "x-impl")
    free = _load("free_bash")

    def write(path: str, agent: str | None = None) -> str | None:
        payload = {"cwd": root}
        if agent:
            payload["agent_type"] = agent
        return verdict("Edit", {"file_path": path}, payload, free, lane)

    def bash(cmd: str) -> str | None:
        return verdict("Bash", {"command": cmd}, {"cwd": root}, free, lane)

    denied, allowed = (lambda v: isinstance(v, str)), (lambda v: v is None)
    lines = {
        "1 tests/ closed to all but the writer in a spec tree": all(
            (
                denied(write(f"{root}/tests/t.py")),
                denied(write(f"{impl}/tests/t.py")),
                denied(write(f"{spec}/tests/t.py")),
                denied(write(f"{impl}/tests/t.py", "bite-prober")),
                allowed(write(f"{spec}/tests/t.py", WRITER)),
                denied(write(f"{impl}/tests/t.py", WRITER)),
            )
        ),
        "2 writer confined to its spec tree's tests/": all(
            (
                denied(write(f"{spec}/entroppy/core/dictionary.py", WRITER)),
                denied(write(f"{spec}/docs/testing.md", WRITER)),
                allowed(write(f"{spec}/tests/conftest.py", WRITER)),
            )
        ),
        "3 shell writes naming tests/ denied, reads and object restores pass": all(
            (
                denied(bash("sed -i 's/a/b/' tests/t.py")),
                allowed(bash("venv/bin/pytest tests/t.py -q")),
                allowed(bash("cat tests/t.py")),
                allowed(bash("git restore --source abc1234 -- tests/t.py")),
                allowed(bash("git checkout abc1234 -- tests/t.py")),
                allowed(bash("git commit -m msg -- tests/t.py")),
                denied(bash("echo x > tests/t.py")),
            )
        ),
        "4 a newline joins a second command; one inside the message does not": all(
            (
                denied(bash("git commit -m \"it's here\"\nsed -i 's/a/b/' tests/t.py")),
                denied(bash("git commit -m \"it's here\"\necho x > tests/t.py")),
                allowed(bash("git commit -m \"it's here\"\ncat tests/t.py")),
                allowed(bash('git commit -m "note\nsed -i \'s/a/b/\' tests/t.py"')),
                allowed(bash('git commit -m "note\necho x > tests/t.py"')),
                allowed(bash('git commit -m "fix\n\ntests/t.py updated"')),
            )
        ),
    }
    for label, ok in lines.items():
        print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    return 0 if all(lines.values()) else 1


if __name__ == "__main__":
    sys.exit(self_test()) if "--self-test" in sys.argv else main()
