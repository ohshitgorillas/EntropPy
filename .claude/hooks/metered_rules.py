#!/usr/bin/env python3
"""Why a call metered, and the standing rule it walked into.

read-volume.py prints `Budget: N/8 (metered: <token>)` after every metered
call. That line answers "what did this cost", and the token answers "what
decided it". Neither answers "what should I have done instead", which is the
only one of the three that changes the next command.

So a second clause rides the same line when the call matches a shape the
project has already ruled on. The rules here are not advice in general; each
one is a standing ruling that was written down, ignored at the keystroke, and
paid for. A shape earns an entry by having actually misfired.

The clause is appended after the charge, not before it — this module is
reached from a PostToolUse hook and cannot stop anything. It exists to kill the
second offense, which is where the observed cost was: a repeated merge, a
second worktree write. The first one is memory's job.

Lives beside read-volume.py rather than inside it because that file sits at its
length-ratchet allowance (scripts/gates/check_file_length.py) and the ratchet
does not rise. why_metered() moved here with the table for the same reason, and
because the two answers belong to one question.
"""
import importlib.util
import os
import re
import shlex

HOOK_DIR = os.path.dirname(os.path.abspath(__file__))


def _load_hook(filename, name):
    """A sibling hook module, imported by path."""
    spec = importlib.util.spec_from_file_location(name, os.path.join(HOOK_DIR, filename))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The segmenter read-volume.py uses on a command's segments, and the one
# free_bash.py charges by; a rule that read a command differently from the file
# that calls it would be a second parser to keep in step. It cuts the masked
# view, so a separator inside a quoted argument is data and a heredoc body is
# never read as a command.
_shell = _load_hook("shell_mask.py", "shell_mask")

INTERPRETERS = {"bash", "sh", "zsh"}

BYPASS_RULE = ("the pre-commit gate is not optional — `--no-verify`, `SKIP=` and "
               "edits to .pre-commit-config.yaml stay off the table; a gate that "
               "says no is fixed in the code, and an exemption is the user's to grant")

#: the two ways a commit walks around the gate
NO_VERIFY = {"--no-verify", "-n"}
SKIP_ENV = re.compile(r'^SKIP=')


def _gate_bypass(command):
    """True when some segment of `command` commits around the pre-commit gate.

    Read at the segment head or directly after an interpreter, so a `git` that
    appears mid-segment does not match. `SKIP=` counts as a leading assignment
    on the same segment, which is how the env var reaches the hook framework at
    all.
    """
    for _masked, segment in _shell._segments(command or "") or []:
        try:
            tokens = shlex.split(segment, comments=False, posix=True)
        except ValueError:
            tokens = segment.split()
        if tokens and os.path.basename(tokens[0]) in INTERPRETERS:
            tokens = tokens[1:]
        skipped = [t for t in tokens if SKIP_ENV.match(t)]
        tokens = [t for t in tokens if not re.match(r'^[A-Za-z_]\w*=', t)]
        if not tokens or os.path.basename(tokens[0]) != "git":
            continue
        rest = [t for t in tokens[1:] if not t.startswith("-")]
        if not rest or rest[0] != "commit":
            continue
        if skipped or any(t in NO_VERIFY for t in tokens[1:]):
            return True
    return False


def rule_for(name, tool_input):
    """The standing rule this metered call walked into, or None.

    One entry, deliberately. A rule earns a place here by having misfired at a
    real cost, and by being true. Rebuilding the Rust extension was the other
    candidate and is not in: `maturin develop` meters, but running it is the
    correct action, and a clause that fires on the right move teaches nothing.
    """
    tool_input = tool_input or {}
    if name == "Bash" and _gate_bypass(tool_input.get("command", "")):
        return BYPASS_RULE
    return None


def why_metered(name, tool_input, budget):
    """A few words naming what made this call cost an action.

    For Bash the allowlist parser answers; for the other tools the class itself
    is the answer, and naming the tool is what makes the charge legible — an
    agent that reads "Agent(general-purpose)" knows to reach for Explore next
    time, where a bare count teaches nothing.
    """
    if name == "Bash":
        return budget.reason_metered(tool_input.get("command", ""))
    if name == "Agent":
        return f"Agent({tool_input.get('subagent_type')}) not a read-only type"
    if name in budget.EDIT_TOOLS:
        return f"{name} outside the working tree"
    return f"{name} not on the free list"
