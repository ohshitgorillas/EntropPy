#!/usr/bin/env python3
"""Self-test for change-budget.py — `python3 .claude/hooks/budget_selftest.py`,
or `change-budget.py --self-test`, which delegates here.

The budget's own file
has to stay under the repo's 500-line gate, and the fixtures are the part with
no policy in them.
"""
import os
import sys
import importlib.util


def _load(name):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


budget = _load("change-budget")
evaluate = budget.evaluate
is_free_bash = budget.is_free_bash
reason_metered = budget.reason_metered
CHANGE_LIMIT = budget.CHANGE_LIMIT


def _call(uuid, tool_id, name, tool_input):
    content = [{"type": "tool_use", "id": tool_id, "name": name, "input": tool_input}]
    return {"uuid": uuid, "message": {"role": "assistant", "content": content}}


def _done(tool_id):
    block = {"type": "tool_result", "tool_use_id": tool_id, "content": "ok"}
    return {"message": {"role": "user", "content": [block]}}


def _said(text):
    return {"message": {"role": "user", "content": text}}


def _tripped(text):
    block = {"type": "tool_result", "is_error": True, "tool_use_id": "t", "content": text}
    return {"toolDenialKind": "permission-rule",
            "message": {"role": "user", "content": [block]}}


def _ran(count, command="sudo ls", start=0):
    """`count` completed metered calls, each with its result already recorded."""
    rows = []
    for i in range(start, start + count):
        rows.append(_call(f"a{i}", f"t{i}", "Bash", {"command": f"{command} {i}"}))
        rows.append(_done(f"t{i}"))
    return rows


def _verdict(rows, command="sudo pending"):
    data = {"cwd": os.path.dirname(os.path.abspath(__file__)),
            "tool_name": "Bash", "tool_input": {"command": command}}
    return evaluate(data, rows)


def _check(label, condition):
    print(f"  {'PASS' if condition else 'FAIL'}  {label}")
    return condition


def _budget_checks():
    limit = CHANGE_LIMIT
    ok = [_check(f"action {limit} allowed with {limit - 1} complete",
                 _verdict([_said("do it"), *_ran(limit - 1)]) is None)]
    reason = _verdict([_said("do it"), *_ran(limit)])
    ok.append(_check(f"action {limit + 1} denied with {limit} complete", bool(reason)))
    ok.append(_check("denied count is the pending call's ordinal",
                     reason.startswith(f"{limit + 1} metered actions")))
    ok.append(_check("the denial names the metered calls, pending one last",
                     reason.rstrip().endswith("Bash(sudo pending)")))
    ok.append(_check("the denial names one call per metered action",
                     reason.rsplit("Metered: ", 1)[1].count(";") == limit))
    flushed = _verdict([_said("do it"), *_ran(limit), _call("z", "tz", "Bash", {"command": "sudo pending"})])
    ok.append(_check("same verdict when the pending row is already flushed",
                     flushed == reason))
    ok.append(_check("a free call is never denied",
                     _verdict([_said("hi"), *_ran(limit + 5)], "ls -la") is None))

    spawn = {"cwd": os.path.dirname(os.path.abspath(__file__)), "tool_name": "Agent",
             "tool_input": {"subagent_type": "test-writer", "prompt": "spec"}}
    ok.append(_check("a /tests agent spawn is free past the limit",
                     evaluate(spawn, [_said("hi"), *_ran(limit + 5)]) is None))
    review = dict(spawn, tool_input={"subagent_type": "plan-reviewer", "prompt": "plan"})
    ok.append(_check("a plan-reviewer spawn is free past the limit",
                     evaluate(review, [_said("hi"), *_ran(limit + 5)]) is None))

    rounds = [_said("do it")]
    for i in range(limit):
        rounds += [_call(f"s{i}", f"ts{i}", "SendMessage", {"to": "r", "message": "again"}),
                   _done(f"ts{i}")]
    ok.append(_check("messages to a running agent do not count toward the limit",
                     _verdict(rounds) is None))

    note = ("<task-notification>\n<task-id>a1</task-id>\n<status>completed</status>\n"
            "<result>READY</result>\n</task-notification>")
    noted = [_said("do it"), *_ran(3), _said(note), *_ran(limit - 2, start=3)]
    ok.append(_check("a task notification mid-burst does not reset the count", bool(_verdict(noted))))

    mid = [_said("do it"), *_ran(3), _said("<command-name>/clear</command-name>"),
           *_ran(limit - 2, start=3)]
    ok.append(_check("a command row mid-burst does not reset the count", bool(_verdict(mid))))
    ok.append(_check("prose mid-burst does reset the count",
                     _verdict([_said("do it"), *_ran(limit + 1), _said("now do this other thing")]) is None))

    after = [_said("do it"), *_ran(limit + 1),
             _tripped(f"{limit + 1} metered actions since the user last spoke (change budget {limit})."),
             _said("<command-name>/clear</command-name>")]
    ok.append(_check("a command row right after a trip does reset", _verdict(after) is None))

    ask = {"cwd": os.path.dirname(os.path.abspath(__file__)),
           "tool_name": "AskUserQuestion", "tool_input": {"questions": []}}
    ok.append(_check("surfacing to the user is free past the limit",
                     evaluate(ask, [_said("hi"), *_ran(limit + 5)]) is None))

    edits = [_said("edit them")]
    for i in range(500):
        edits += [_call(f"e{i}", f"u{i}", "Edit", {"file_path": __file__}), _done(f"u{i}")]
    data = {"cwd": os.path.dirname(os.path.abspath(__file__)),
            "tool_name": "Edit", "tool_input": {"file_path": __file__}}
    ok.append(_check("in-tree edits are never denied, however many",
                     evaluate(data, edits) is None))
    outside = {"cwd": os.path.dirname(os.path.abspath(__file__)),
               "tool_name": "Write", "tool_input": {"file_path": "/etc/x"}}
    ok.append(_check("a write outside the tree still meters past the limit",
                     bool(evaluate(outside, [_said("hi"), *_ran(limit)]))))
    return ok


# (command, expected free?) — and, for a metering case, a third element: a token
# the command itself contains, which the reason must echo back. The token is
# typed here in the input, so asserting on it pins which part of the command
# decided the verdict without pinning a word of the diagnostic's prose.
ALLOWLIST_CASES = [
    ("sed -n '1,5p' x", True),
    # python: a gate under .pre-commit-hooks/ by its relative path is a verifier;
    # any other script, or the same suffix somewhere else, is arbitrary code
    ("venv/bin/python .pre-commit-hooks/check_file_length.py entroppy/core/config.py", True),
    ("venv/bin/python .pre-commit-hooks/check_single_assertion.py tests/unit/test_typos.py", True),
    ("python .pre-commit-hooks/other.py", False, "python"),
    ("python /tmp/x/.pre-commit-hooks/check_x.py", False, "python"),
    ("sed -E 's/x/y/' f", False, "-n"),
    ("black --diff x", False, "--check"),
    # ruff: `check` reads, `format` rewrites unless it is only reporting
    ("ruff format --check entroppy", True),
    ("ruff format entroppy", False, "--check"),
    ("ruff check entroppy", True),
    ("ruff check --fix entroppy", False, "--fix"),
    # isort spells the reporting flag --check-only, which --check prefixes
    ("isort --check-only entroppy", True),
    ("isort entroppy", False, "--check"),
    # the gate suite: each reads the tree and reports
    ('venv/bin/pytest -m "not slow" -q', True),
    ("venv/bin/vulture entroppy vulture_whitelist.py", True),
    ("venv/bin/xenon --max-absolute=B entroppy", True),
    ("venv/bin/mypy entroppy | tail -5", True),
    ("venv/bin/pylint --rcfile=pyproject.toml entroppy", True),
    # pre-commit: `run` is the gate. Its fixers rewrite tracked files, which the
    # budget already prices at zero; install and autoupdate change the tooling
    ("pre-commit run --all-files", True),
    ("pre-commit run ruff --all-files", True),
    ("pre-commit install", False, "install"),
    ("pre-commit autoupdate", False, "autoupdate"),
    # cargo: check and clippy read the crate; build and install make artifacts
    ("cargo check --manifest-path rust/Cargo.toml", True),
    ("cargo clippy", True),
    ("cargo test", True),
    ("cargo build --release", False, "build"),
    ("cargo install x", False, "install"),
    # maturin rebuilds rust_ext into the venv — an install, and it meters
    ("maturin develop --release", False, "maturin"),
    # the bump tools meter here and are denied outright by no-version-bumps.py
    ("bump-my-version bump patch", False, "bump-my-version"),
    # cd: a free segment head, but it frees only itself
    ("cd /tmp && ls", True),
    ("cd /tmp && sudo ls", False, "sudo"),
    ("cd /tmp; rm -rf x", False, "rm"),
    # `source` is free only for the virtualenv activator, never a general file
    ("set -a && source venv/bin/activate && set +a && pytest -q", True),
    (". venv/bin/activate", True),
    ("source /tmp/evil.sh", False, "source"),
    # command substitution: two known-safe forms, nothing else
    ("PYTHONPATH=$(pwd) venv/bin/pytest -q", True),
    ("make -C $(git rev-parse --show-toplevel) check", True),
    ("ls $(cat /etc/passwd)", False, "$("),
    # quoting a substitution does not spend it: the shell still runs it
    ('ls "$(cat /etc/passwd)"', False, "$("),
    ("ls '$(cat /etc/passwd)'", False, "$("),
    ('echo hi "$(id)"', False, "$("),
    ('grep "`id`" x', False, "`"),
    ('git diff "--output=/tmp/x"', False, "--output"),
    # quoting: what the shell has already closed is closed, however written
    ("grep -n 'version' CLAUDE.md", True),
    ('grep -n "version" CLAUDE.md', True),
    ('grep -n "say \\"hi\\" now" CLAUDE.md', True),
    ("""grep -n "it's here" CLAUDE.md""", True),
    ("""grep -n 'it'\\''s here' CLAUDE.md""", True),
    ('grep "\\"\\"\\"" entroppy/core/config.py', True),
    ("grep -n 'version CLAUDE.md", False, "unbalanced"),
    # a newline joins two commands; the second is not the first's argument
    ("cd /Users/atom/entroppy\nwc -l CLAUDE.md", True),
    ("cd /Users/atom/entroppy\nsudo ls", False, "sudo"),
    # a newline inside a balanced quoted span is data, so the whole of each of
    # these is one `cd` with one argument and nothing else runs
    ('cd "/tmp/x\nsed -n \'1,5p\' x"', True),
    ('cd "/tmp/x\nwc -l CLAUDE.md"', True),
    ('cd "/tmp/x\nrm -rf /tmp/y"', True),
    # ... except a substitution, which is banned inside quotes as much as out
    ('cd "/tmp/x\necho hi $(ls)"', False, "$("),
    # and the same text outside the quotes is a second command again
    ("cd /tmp/x\nrm -rf /tmp/y", False, "rm"),
    ("grep -n x f\nrm -rf /", False, "rm"),
    ("grep -rn version \\\n  pyproject.toml", True),
    # make: -C takes a directory, which is not a target
    ("make -C /tmp/x check", True),
    ("make -C /x mutate", False, "mutate"),
    # a segment that is only variable assignments binds names and runs nothing
    ("S=/Users/atom/entroppy; grep -n version $S/pyproject.toml", True),
    ("S=x; sudo ls", False, "sudo"),
    # git: read-only history archaeology is investigation, not mutation
    ("git -C /Users/atom/entroppy log --oneline -20", True),
    ("git log --all --oneline -S 'pattern' -- entroppy/core/config.py | head", True),
    ("git show 743f0d9 --stat ; git status", True),
    ("git -c core.pager=cat log", False, "-c"),  # -c can define an alias
    ("git config --global user.name x", False, "config"),
    ("git commit -m x", False, "commit"),
    ("git branch -v", True),
    ("git branch -d dev", False, "-d"),
    ("git branch -D main", False, "-D"),
    ("git worktree list", True),
    ("git worktree remove x", False, "remove"),
    # git remote: the same shape as branch and worktree above — the listing and
    # reading forms read, and a charge names the subcommand that was typed
    ("git remote", True),
    ("git remote -v", True),
    ("git remote --verbose", True),
    ("git remote get-url origin", True),
    ("git remote show origin", True),
    ("git remote -n show origin", True),
    ("git remote add origin https://example.invalid/x.git", False, "add"),
    ("git remote rename origin up", False, "rename"),
    ("git remote remove origin", False, "remove"),
    ("git remote rm origin", False, "rm"),
    ("git remote set-head origin -a", False, "set-head"),
    ("git remote set-branches origin main", False, "set-branches"),
    ("git remote set-url origin https://example.invalid/y.git", False, "set-url"),
    ("git remote prune origin", False, "prune"),
    ("git remote update", False, "update"),
    ("git check-ignore -v docs/x.md", True),
    ("git diff --output=/tmp/x", False, "--output"),
    # unchanged: a shell loop is not parsed, so it still meters
    ("for f in a b; do diff -q $f x/$f; done", False, "for"),
]


def _allowlist_checks():
    ok = [_check(f"{'free' if case[1] else 'meters'}: {case[0]}",
                 is_free_bash(case[0]) is case[1])
          for case in ALLOWLIST_CASES]
    # every metering case carries a token, so the sweep below cannot be
    # satisfied by a reason that explains only the cases someone thought of
    metering = [c for c in ALLOWLIST_CASES if not c[1]]
    ok.append(_check("every metering case declares a deciding token",
                     all(len(c) == 3 for c in metering)))
    ok += [_check(f"reason names {c[2]}: {c[0]}", c[2] in reason_metered(c[0]))
           for c in metering if len(c) == 3]
    return ok


# --- swept relations -------------------------------------------------------
# The rows above enumerate their own inputs, so a table keyed on the commands
# this file names satisfies them. These four generate theirs instead: the
# escape count, every ordered pair of corpus rows, every banned substring, and
# the heredoc body's text. Each reports one line naming the first miss, because
# a sweep that prints a line per case buries the rest of the run.

SWEEP_FILE = "pyproject.toml"
#: heredoc bodies: prose carrying an apostrophe, a backtick, both, neither
HEREDOC_BODIES = ("it doesn't fail", "uses `id` here",
                  "it doesn't use `id`", "plain body")
#: the unquoted half appends a substitution, and the charge names it, so these
#: bodies carry no banned token of their own to be named ahead of it
HEREDOC_PLAIN = ("it doesn't fail", "plain body")
#: (base command, free?, token its charge must carry)
HEREDOC_BASES = (("git commit -F -", False, "git commit"),
                 ("cat", True, None),
                 ("grep -f - pyproject.toml", True, None),
                 ("sort", True, None))


def _escape_sweep():
    """A pattern's escaped quotes do not decide the verdict, at any count."""
    bad = []
    for n in range(1, 7):
        pattern = '\\"' * n
        if not is_free_bash(f'grep -n "{pattern}" {SWEEP_FILE}'):
            bad.append(n)
    return [_check("escaped quotes 1..6 leave a grep free"
                   + (f" (metered at {bad[0]})" if bad else ""), not bad)]


def _join_pairs():
    """Ordered pairs of corpus rows, no self-pairs, none holding a newline."""
    rows = [c for c in ALLOWLIST_CASES if "\n" not in c[0]]
    sample = [c for c in rows if c[1]][:6] + [c for c in rows if not c[1]][:6]
    return [(a, b) for a in sample for b in sample if a is not b]


def _join_sweep(free_mod):
    """A newline joins: free exactly when the corpus declares both rows free,
    and charged for the first row it declares metering."""
    pairs = _join_pairs()
    miss = [(a[0], b[0]) for a, b in pairs
            if is_free_bash(a[0] + "\n" + b[0]) is not (a[1] and b[1])]
    ok = [_check(f"{len(pairs)} newline joins match the corpus's declared verdicts"
                 + (f" (first miss: {miss[0]})" if miss else ""), not miss)]
    banned = free_mod.BANNED_SUBSTR
    tokened = [(a, b) for a, b in pairs if not (a[1] and b[1])]
    tokened = [(a, b) for a, b in tokened
               if not any(len(c) > 2 and c[2] in banned for c in (a, b))]
    bad = []
    for a, b in tokened:
        first = a if not a[1] else b
        if len(first) > 2 and first[2] not in reason_metered(a[0] + "\n" + b[0]):
            bad.append((a[0] + " | " + b[0], first[2]))
    ok.append(_check(f"{len(tokened)} metering newline joins name the first "
                     f"metering row's token"
                     + (f" (first miss: {bad[0]})" if bad else ""), not bad))
    return ok


def _quoted_ban_sweep(free_mod):
    """Every banned substring is banned inside quotes too, and names itself."""
    bad = []
    for token in free_mod.BANNED_SUBSTR:
        for quote in ('"', "'"):
            cmd = f"grep -n {quote}{token}x{quote} {SWEEP_FILE}"
            if is_free_bash(cmd) or token not in reason_metered(cmd):
                bad.append(cmd)
    return [_check(f"{len(free_mod.BANNED_SUBSTR) * 2} quoted banned tokens "
                   f"still meter and name themselves"
                   + (f" (first miss: {bad[0]})" if bad else ""), not bad)]


def _heredoc_sweep():
    """A quoted-terminator body is prose; an unquoted one the shell expands."""
    bad = []
    for base, want_free, token in HEREDOC_BASES:
        for body in HEREDOC_BODIES:
            quoted = f"{base} <<'EOF'\n{body}\nEOF"
            if is_free_bash(quoted) is not want_free:
                bad.append(quoted)
            elif token and token not in reason_metered(quoted):
                bad.append(quoted)
        for body in HEREDOC_PLAIN:
            live = f"{base} <<EOF\n{body} $(cat /etc/passwd)\nEOF"
            if is_free_bash(live) or "$(" not in reason_metered(live):
                bad.append(live)
    cases = len(HEREDOC_BASES) * (len(HEREDOC_BODIES) + len(HEREDOC_PLAIN))
    return [_check(f"{cases} heredocs leave their opening command's charge alone"
                   + (f" (first miss: {bad[0]!r})" if bad else ""), not bad)]


def _relation_checks():
    free_mod = _load("free_bash")
    return (_escape_sweep() + _join_sweep(free_mod)
            + _quoted_ban_sweep(free_mod) + _heredoc_sweep())


def self_test():
    ok = _budget_checks() + _allowlist_checks() + _relation_checks()
    print(f"\n{sum(ok)}/{len(ok)} passed")
    return 0 if all(ok) else 1


if __name__ == "__main__":
    sys.exit(self_test())
