#!/usr/bin/env python3
"""PreToolUse hook: markdown is written with Write/Edit, never from the shell.

The soft-wrap and changelog-style gates hang off the Write/Edit tools:
md-softwrap.py and changelog-style.py read a PostToolUse payload naming the
file. A `sed -i`, a `>` redirect, a heredoc or a script that lands prose in a
`.md` file fires neither, and the doc meets its first gate at commit, or never
if it stays untracked. (The trivia judge is the exception: it runs at Stop over
the whole working tree and sees shell writes too.) Wired session-wide, so it
binds every agent and subagent without anyone being reminded.

The question is "does this command write a markdown file?", asked one segment
at a time. It is deliberately not "does this command meter under free_bash?":
`is_free_bash` is the change budget's predicate, and borrowing it turns every
structural quirk of the budget parser into a markdown denial — a `cd` that
swallowed the next line once denied `wc -l CLAUDE.md`, which writes nothing.

Over the whole command, in order: heredoc bodies are dropped, so a commit
message naming a `.md` is prose and not a path; backslash line-continuations
are joined; `$(pwd)` is neutralized; quoted spans are masked; and the rest is
split into segments on a newline, `&&`, `||` or `;`. Literal `NAME=value`
bindings are collected as that walk passes them and substituted into the
segments that follow, last binding before the use winning, as the shell does.
A command naming no markdown path anywhere passes here and is walked no
further.

"Naming a `.md`" is read off the segment as the shell would expand it: a
single-quoted span is blanked, because nothing inside one is expanded and a
copy written there never runs, while a double-quoted span is kept, because the
shell runs `"$(cp a docs/x.md)"` as readily as the bare form. The masked view
blanks both kinds and so cannot tell them apart; it is still what redirects,
heads and segments are read from.

Then per segment: an output redirect onto a `.md`, or onto a target still
holding a `$`, is refused. A segment naming no `.md` passes. `git`, `rm`,
`make` and `pre-commit` pass by head command, as do the gates themselves —
`.pre-commit-hooks/`, `scripts/gates/` and `md-softwrap.py` — which is checked
before the substitution ban below, since `--fix` is theirs. A copy whose
markdown is all remote (`host:path`) and whose destination lies outside every
checkout passes: no markdown gate has jurisdiction there. A live command
substitution in a segment naming a `.md` is refused, because free_bash's ban
on those runs in `is_free_bash` and never inside `_seg_ok`. What free_bash
then certifies read-only passes, and anything else is refused.

Everything that cannot be parsed is refused rather than allowed: an unbalanced
quote, an unresolved `$` in a redirect target, an exception anywhere in the
walk. The bias costs a workaround; the other bias costs a skipped gate.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shlex
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

#: a markdown path token
MD_PATH = re.compile(r"(?<![\w.])[\w./~-]*\.md\b")
#: head commands that touch markdown files without adding prose
EXEMPT_HEADS = {"git", "rm", "make", "pre-commit"}
#: script paths that are markdown gates or fixers in their own right
EXEMPT_SCRIPTS = (".pre-commit-hooks/", "scripts/gates/", "md-softwrap.py")
#: heads whose last argument is the destination, by that family's contract
COPY_HEADS = {"cp", "mv", "scp", "rsync", "install"}
#: a pipeline or list separator. `||` precedes the alternation of one `|`,
#: which is absent on purpose: a pipe stays inside its segment for _seg_ok.
SEGMENT = r"\n|&&|\|\||;"
#: a leading `NAME=` on a shell word
ASSIGN = re.compile(r"^[A-Za-z_]\w*=")
#: a `host:path` token, which names no local file
REMOTE = re.compile(r"^[A-Za-z0-9_.-]+:")

_WHY = (
    "Markdown is written with the Write or Edit tool, never from the shell. The soft-wrap "
    "and changelog-style gates run from those tools' PostToolUse payload; a shell write to "
    "a .md file skips both. Make the edit with Write or Edit."
)


def _load(name: str):
    path = os.path.join(HERE, name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_free = _load("free_bash")
_lane = _load("lane_paths")


def _join_continuations(command: str) -> str:
    """A `\\` + newline becomes two spaces: one command, and the length is kept."""
    return command.replace("\\\n", "  ")


def _literal_assignments(segment: str) -> dict[str, str] | None:
    """The bindings a segment makes, or None when it is not literal assignments.

    A value holding `$` or a backtick is not literal, so the segment is walked
    like any other and its names stay unresolved — which denies at the redirect
    step rather than passing.
    """
    if "$" in segment or "`" in segment:
        return None
    try:
        words = shlex.split(segment, posix=True)
    except ValueError:
        return None
    if not words or not all(ASSIGN.match(w) for w in words):
        return None
    return dict(w.split("=", 1) for w in words)


def _substitute(text: str, bindings: dict[str, str]) -> str:
    """Replace `$NAME` and `${NAME}`. Longest name first, so `$F` misses `$FOO`."""
    for name in sorted(bindings, key=len, reverse=True):
        text = text.replace("${" + name + "}", bindings[name])
        text = text.replace("$" + name, bindings[name])
    return text


def _resolve(masked: str, body: str) -> list[tuple[str, str]]:
    """The segments to walk, each `$NAME` resolved from the bindings before it.

    Assignment-only segments bind and are dropped; they run nothing and write
    nothing, and dropping them keeps a bound `.md` value from putting the
    command in scope on its own.
    """
    out: list[tuple[str, str]] = []
    bindings: dict[str, str] = {}
    for masked_seg, segment in _free._split(masked, body, SEGMENT):
        if not segment.strip():
            continue
        made = _literal_assignments(segment)
        if made is not None:
            bindings.update(made)
            continue
        resolved = _substitute(segment, bindings)
        out.append((_free._mask(resolved) or resolved, resolved))
    return out


def _redirect_targets(masked_seg: str, segment: str) -> list[str]:
    """Every output redirect's target, unquoted.

    Read from the original at the masked operator's offset, so a quoted target
    — invisible to a token scan — is still seen.
    """
    out = []
    for found in _free._REDIR_OP.finditer(masked_seg):
        target, _ = _free._read_word(segment, found.end())
        if target:
            out.append(target)
    return out


def _head(masked_seg: str, segment: str) -> str:
    """The command name the segment's first stage runs, or '' if unreadable."""
    stage = _free._split(masked_seg, segment, r"\|")[0][1]
    try:
        words = shlex.split(stage, posix=True)
    except ValueError:
        return ""
    words = _free._strip_prefix(words)
    return _free._cmd_name(words[0]) if words else ""


def _exempt(masked_seg: str, segment: str) -> bool:
    """A head that adds no prose, or a gate that is the markdown check itself."""
    if any(script in segment for script in EXEMPT_SCRIPTS):
        return True
    return _head(masked_seg, segment) in EXEMPT_HEADS


def _copies_outside(masked_seg: str, segment: str, cwd: str) -> bool:
    """A copy whose markdown is all remote and lands outside every checkout.

    No markdown gate runs there, so there is none to skip. An unresolved
    destination is outside nothing and does not qualify.
    """
    if _head(masked_seg, segment) not in COPY_HEADS:
        return False
    try:
        words = shlex.split(segment, posix=True)
    except ValueError:
        return False
    named = [w for w in words if MD_PATH.search(w)]
    if not named or not all(REMOTE.match(w) for w in named):
        return False
    destination = words[-1]
    if "$" in destination:
        return False
    root, _ = _lane._split_root(destination, cwd)
    return root is None


def _live(segment: str) -> str:
    """The segment as the shell would expand it: single-quoted spans blanked.

    The masked view blanks every quoted span, so a `.md` or a `$(` inside
    double quotes disappears from it although the shell acts on both. This
    view keeps them and drops only what single quotes make literal, and it is
    what the scope test and the substitution ban below read. An unbalanced
    quote leaves the segment as it stands, which shows more and so refuses
    more.
    """
    return _free._mask_single(segment) or segment


def _names_md(masked_seg: str, segment: str) -> bool:
    """Whether a markdown path is named where the shell would act on it, or is
    a redirect target."""
    if MD_PATH.search(_live(segment)):
        return True
    return any(MD_PATH.search(t) for t in _redirect_targets(masked_seg, segment))


def _writes_md(masked_seg: str, segment: str, cwd: str) -> bool:
    """Whether this segment writes a markdown file some gate would have to see."""
    targets = _redirect_targets(masked_seg, segment)
    if any(MD_PATH.search(t) or "$" in t for t in targets):
        return True
    live = _live(segment)
    if not MD_PATH.search(live):
        return False
    if _exempt(masked_seg, segment):
        return False
    if _copies_outside(masked_seg, segment, cwd):
        return False
    if any(banned in live for banned in _free.BANNED_SUBSTR):
        return True
    return not _free._seg_ok(masked_seg, segment)


def _walk(cmd: str, cwd: str) -> str | None:
    """The verdict proper, with every parse failure biased to refusal."""
    body = _join_continuations(_free._strip_heredocs(cmd))
    body = _free.SAFE_SUBST.sub("/SAFESUBST", body)
    masked = _free._mask(body)
    if masked is None:
        return _WHY if MD_PATH.search(body) else None
    segments = _resolve(masked, body)
    if not any(_names_md(m, s) for m, s in segments):
        return None
    return _WHY if any(_writes_md(m, s, cwd) for m, s in segments) else None


def verdict(cmd: str, cwd: str) -> str | None:
    """Why this command is refused, or None to let it through."""
    try:
        return _walk(cmd, cwd)
    except Exception:
        return _WHY if MD_PATH.search(cmd) else None


def main() -> None:
    try:
        data = json.loads(sys.stdin.read())
    except (ValueError, OSError):
        return
    if data.get("tool_name") != "Bash":
        return
    cwd = data.get("cwd") or os.getcwd()
    reason = verdict((data.get("tool_input") or {}).get("command", ""), cwd)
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
    """Pin the verdicts: shell writes to markdown deny, reads and git pass."""
    deny = [
        "sed -i 's/a/b/' docs/architecture.md",
        "printf 'x\\n' > docs/new.md",
        "cat >> notes.md <<'EOF'\nhello\nEOF",
        "python3 tools/gen.py docs/out.md",
        "cp scratch.md docs/plan.md",
        # spec md-by-tool-write-target, the refusing half of each behavior
        "cat <<'MSG' > /dev/null\nMSG\ncp a.txt docs/x.md",
        "F=/dev/null; F=docs/b.md; printf y > $F",
        "mkdir -p /tmp/probe-dir\nprintf y > CLAUDE.md",
        "scp -q opal:/srv/hqptuner/docs/testing.md docs/",
        # a live substitution: free_bash bans these in is_free_bash, not _seg_ok
        "echo hi $(cp scratch.md docs/plan.md)",
        # a quoted terminator must not swallow the write that follows it
        "cat <<'EOF' > /dev/null\nhello\nEOF\nprintf 'x' > docs/new.md",
        # a quoted redirect target, which no token scan sees
        'printf y > "docs/x.md"',
        # a later line writes, where nothing used to split on a newline
        "grep -n foo README.md\ncp scratch.md docs/plan.md",
        # a redirect outruns an exempt head
        "git show HEAD:x > docs/y.md",
        # residual: a read, refused by free_bash's redirect rule, not by ours
        "wc -l CLAUDE.md > /tmp/out.txt",
        # spec lane-misfires, the refusing half of each behavior
        # a substitution the shell runs: double quotes do not spend it
        'echo hi "$(cp scratch.md docs/plan.md)"',
        'echo hi "$(printf y > docs/new.md)"',
        # a backslash-escaped quote closes nothing, so this `<<EOF` opens no
        # heredoc and the line beneath it is still a command
        'echo "a \\" <<EOF b"\ncp scratch.md docs/plan.md',
        'echo "a \\" <<EOF b"\nprintf y > docs/new.md',
    ]
    allow = [
        "sed -n '10,20p' docs/architecture.md",
        "grep -n foo README.md | head",
        "git add docs/x.md && git commit -m 'docs: touch x.md'",
        "rm docs/old.md",
        "python3 .claude/hooks/md-softwrap.py --fix docs/x.md",
        "venv/bin/python .pre-commit-hooks/check_file_length.py docs/x.md",
        "pre-commit run --all-files",
        "echo hi > out.txt",
        # spec md-by-tool-write-target, the allowing half of each behavior
        "cat <<'MSG' > /dev/null\ncp a.txt docs/x.md\nMSG",
        "F=docs/b.md; F=/dev/null; printf y > $F",
        "mkdir -p /tmp/probe-dir\nwc -l CLAUDE.md",
        "scp -q opal:/srv/hqptuner/docs/testing.md /tmp/hqp-ref/",
        # the two commands this hook refused in the session that found the bug
        "git commit -q -F - <<'MSG'\nInfra: CLAUDE.md's docs/testing.md line\nMSG",
        "cd /repo\necho \"=== CLAUDE.md ===\"; wc -l CLAUDE.md\n"
        "sed -n '14,16p' .gitignore | cat -A | sed 's/x//'",
        # spec lane-misfires, the allowing half of each behavior
        # single quotes: the shell expands nothing inside them, so this copy
        # never runs and there is no gate for it to skip
        "echo hi '$(cp scratch.md docs/plan.md)'",
        # a substitution naming no markdown file
        'echo hi "$(ls /tmp)"',
        # a real heredoc body is prose, whatever its terminator's quoting: the
        # shell expands an unquoted body but runs no command in it
        "cat <<EOF\ncp scratch.md docs/plan.md\nEOF",
        # the escaped-quote first line again, over a second line that reads
        'echo "a \\" <<EOF b"\nwc -l CLAUDE.md',
    ]
    bad = [c for c in deny if verdict(c, ROOT) is None]
    bad += [c for c in allow if verdict(c, ROOT) is not None]
    for command in bad:
        print(f"wrong verdict: {command!r}")
    print("md-by-tool self-test:", "FAIL" if bad else "ok")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(self_test() if "--self-test" in sys.argv else main())
