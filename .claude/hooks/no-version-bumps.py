#!/usr/bin/env python3
"""PreToolUse hook: the version number is the user's, and no agent may set it.

Wired session-wide from `.claude/settings.json`, so it binds every agent —
orchestrator and subagents alike. Deliberately not a memory note or a line in
CLAUDE.md: both are advisory, and the agent that must not bump is the same agent
deciding whether this bump is the exception.

A version is a product decision; `scripts/bump.sh` only executes it. The agent
never chooses the number — not even the bump size for an obvious fix, and never
a re-release of a retracted version.

Blocked:

  * a Bash command naming `bump-my-version`, `bumpversion` or `bumpver`,
    however it is spelled or reached
  * an Edit/Write that sets `__version__` in `entroppy/__init__.py`, or
    `version` / `current_version` in `pyproject.toml` or `rust/Cargo.toml` —
    the hand-edit path around the tool

Not blocked: `git tag` and `git push --tags` (promotion is its own decision),
and edits to `pyproject.toml` that leave the version lines alone. `CHANGELOG.md`
and `README.md` also carry the version, and bumpversion rewrites both, but they
are not guarded: it edits a heading and a prose line there, and guarding those
would block the changelog prose an agent is supposed to write.

The Bash rule matches the NAME, not the invocation, so a read-only command that
merely mentions the tool — a grep whose pattern is the binary name — is refused
too. That is deliberate. A reader exemption is a hole shaped exactly like
`sed -n … | bash`, and the Read tool opens the file anyway.
"""

from __future__ import annotations

import json
import os
import re
import sys

#: the bump tools, by name, however the command reaches them
BASH_BUMP = re.compile(r"\b(?:bump-my-version|bumpversion|bumpver)\b")
#: a version assignment in any of the version files. `current_version` is the
#: key `[tool.bumpversion]` reads its own starting point from, so setting it by
#: hand is a bump with the tool left out.
VERSION_LINE = re.compile(
    r"""(?:^|\s)(?:__version__|current_version|version)\s*=\s*["']\d[^"']*["']""",
    re.MULTILINE,
)

#: every file `[tool.bumpversion]` rewrites a version *assignment* in.
#: CHANGELOG.md and README.md are deliberately absent: bumpversion edits a
#: heading and a prose line there, and blocking those would block the changelog
#: prose an agent is supposed to write.
VERSION_FILES = ("entroppy/__init__.py", "pyproject.toml", "rust/Cargo.toml")

_WHY = (
    "Version bumps are the user's call, not an agent's. Do not run bump-my-version and do "
    "not hand-edit the version files. When work is ready to ship, say so and ask which "
    "version — never infer one from how the user described the change, and never re-release "
    "a retracted version on your own."
)


def _touches_version_file(target: str, cwd: str) -> bool:
    resolved = os.path.abspath(os.path.join(cwd or ".", target or ""))
    return any(resolved.endswith(os.path.join(*name.split("/"))) for name in VERSION_FILES)


def _verdict(name: str, tool_input: dict, cwd: str) -> str | None:
    """Why this call is refused, or None to let it through."""
    if name == "Bash":
        return _WHY if BASH_BUMP.search(tool_input.get("command", "")) else None
    if name in ("Edit", "Write", "NotebookEdit"):
        if not _touches_version_file(tool_input.get("file_path", ""), cwd):
            return None
        before = _version_lines(tool_input.get("old_string", ""))
        after = _version_lines(
            "\n".join(str(tool_input.get(key, "")) for key in ("new_string", "content", "new_source"))
        )
        return _WHY if before != after else None
    return None


def _version_lines(text: str) -> list[str]:
    """Every version assignment in `text`, whitespace-normalized.

    Compared before and after an edit: an edit that leaves the line as it
    was is not a bump, whatever else its `old_string` happens to span.
    Setting, changing or deleting the line is.
    """
    return [" ".join(match.split()) for match in VERSION_LINE.findall(str(text))]


def main() -> None:
    try:
        data = json.loads(sys.stdin.read())
    except (ValueError, OSError):
        return  # never block on our own failure
    cwd = data.get("cwd") or os.getcwd()
    reason = _verdict(data.get("tool_name", ""), data.get("tool_input") or {}, cwd)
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
    """Pin the verdicts on an edit beside the version line and on a real bump."""
    cwd = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    kept = {"file_path": "pyproject.toml",
            "old_string": 'name = "entroppy"\nversion = "1.2.3"',
            "new_string": 'name = "entroppy2"\nversion = "1.2.3"'}
    bumped = {"file_path": "pyproject.toml",
              "old_string": 'version = "1.2.3"',
              "new_string": 'version = "1.2.4"'}
    pair = (_verdict("Edit", kept, cwd), _verdict("Edit", bumped, cwd))
    passed = pair[0] is None and isinstance(pair[1], str)
    print(f"  {'PASS' if passed else 'FAIL'}  version line kept allowed, bump denied: {pair}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(self_test()) if "--self-test" in sys.argv else main()
