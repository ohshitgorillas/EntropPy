#!/usr/bin/env python3
"""The read-only Bash allowlist — verification and investigation.

change-budget.py owns the accounting; this owns the one question "is this shell
command purely read-only?", kept apart so the budget's file stays under the gate.

A command qualifies only when EVERY segment — split on `&&`, `;` and a newline
the shell has not escaped — and EVERY pipe-stage is a recognized read-only
command, output goes only to /dev/null / an fd-dup / the session scratchpad,
and there is no subshell, backtick, chained mutator, or file-writing flag. A
heredoc body is not a segment: it is stdin data for the command that opened it.
Operator detection is quote-aware: a `>` or `|` inside a quoted argument (e.g.
`grep -o '<m [^>]*'`) is data, not a redirect. The substitution ban is not
quote-aware, and must not be: the shell runs `"$(id)"` as readily as `$(id)`.

Any doubt -> it meters. A false-meter costs one report; a false-free would let a
mutation slip past the budget, so the bias is always toward metering.
"""
import importlib.util
import os
import re
import shlex

# verifiers — meaningful only as a pipeline head.
# EntropPy has no Makefile at the root; `docs/Makefile` is sphinx and writes
# `docs/_build`, so no target of it is free. The list is kept for the day a
# root Makefile appears, and for `make -C` at a directory that has one.
FREE_MAKE_TARGETS = {"check", "test", "lint", "typecheck",
                     "fmt-check", "format-check"}
# The gate suite: pytest, the type and lint checkers, the dead-code and
# complexity gates pre-commit runs. Each reads the tree and reports.
FREE_PY_CMDS = {"pytest", "py.test", "unittest", "mypy", "xenon", "flake8",
                "pyright", "pylint", "vulture", "radon", "bandit"}
# `cargo` subcommands that read the crate and report. Everything they write
# lands in the gitignored `rust/target`. `build`, `install`, `publish` and
# `run` are absent: they produce artifacts someone then depends on.
CARGO_READ_SUBCMDS = {"check", "clippy", "test", "tree", "metadata", "verify-project"}
# readers — read-only text tools, valid as a pipe head OR a downstream stage.
# sed / find / sort are read-only only with restrictions, handled specially.
READERS = {"grep", "egrep", "fgrep", "rg", "ls", "cat", "head", "tail", "wc",
           "stat", "file", "diff", "comm", "cut", "uniq", "nl", "column",
           "tr", "fold", "rev", "tac", "less", "more", "jq", "which", "whereis",
           "echo", "printf",
           # checksums: read a file, print a digest, and have no output flag to
           # guard. Verifying a file is unchanged should not cost a report.
           "sha256sum", "md5sum", "b2sum", "cksum"}
# rpm/dpkg mutating flags — presence disqualifies the query
RPM_BAD = {"-i", "-U", "-F", "-e", "--install", "--upgrade", "--freshen",
           "--erase", "--import", "--rebuilddb", "--setperms", "--setugids"}
# `find` actions that execute or mutate
FIND_BAD = {"-exec", "-execdir", "-delete", "-ok", "-okdir",
            "-fprint", "-fprint0", "-fprintf", "-fls"}
# git subcommands that only read history/state. Deliberately absent: branch,
# tag, stash, reflog, notes, config — each has a mutating flag form, and
# telling those apart is not worth the parser.
GIT_READ_SUBCMDS = {"log", "show", "diff", "status", "blame", "shortlog",
                    "rev-parse", "rev-list", "ls-files", "ls-tree", "cat-file",
                    "describe", "name-rev", "whatchanged", "check-ignore"}
# git global options that cannot change WHICH code runs. `-c k=v` is absent on
# purpose: it can define an alias or a textconv filter that executes.
GIT_GLOBAL_FLAGS = {"--no-pager", "-P", "--literal-pathspecs",
                    "--no-replace-objects", "--bare"}
# `git branch` flags that write a ref instead of listing them
GIT_BRANCH_BAD = {"-d", "-D", "-m", "-M", "-c", "-C", "-f", "--delete", "--move",
                  "--copy", "--force", "--set-upstream-to", "-u",
                  "--unset-upstream", "--edit-description"}
# `set` flags that only change shell options
SET_FLAGS = re.compile(r'^[-+][aeux]$')
# The one file a `source` may name: the virtualenv activator. Sourcing it binds
# PATH and VIRTUAL_ENV and runs nothing else.
SOURCEABLE = {"activate", "activate.csh", "activate.fish"}
# Command substitutions that cannot run anything but themselves. Rewritten to a
# plain word before the `$(` ban is applied, so every other substitution meters.
SAFE_SUBST = re.compile(r'\$\((?:pwd|git rev-parse --show-toplevel)\)')
# the scripts a bare `python` head may run free: the repo's own gates, the ones
# pre-commit runs, by relative path. Any other script is an unbounded program.
GATE_SCRIPT = re.compile(r'^(?:\.pre-commit-hooks|scripts/gates)/check_[a-z0-9_]+\.py$')

# substrings that can never appear benignly in a read-only command, inside
# quotes as much as outside: quoting a substitution does not spend it. The one
# place they are not scanned is the body of a heredoc whose terminator is
# quoted — the one body the shell does not expand — which _mask_all blanks out
# of the copy this list is tested against.
BANNED_SUBSTR = ("`", "$(", "<(", ">(", "||", "--fix", "--write", "--in-place",
                 "--output")

_REDIR_OP = re.compile(r'(\d*)(&>>|&>|>>|>&|>)')      # optional fd + output op
_BG_AMP = re.compile(r'(?<![>&])&(?![&>])')            # a lone background &


def _cmd_name(tok):
    return tok.rsplit("/", 1)[-1]  # strip path: .venv/bin/pytest -> pytest


def _no(note, reason):
    """Record why this command meters, then reject it. Every reason echoes a
    token from the command itself, so read-volume.py's counter can name it."""
    if note is not None and not note:
        note.append(reason)
    return False


def _is_scratch(p):
    """A path under a session scratchpad dir (/tmp/claude-*/…/scratchpad/…)."""
    return ".." not in p and bool(
        re.match(r'/tmp/claude[^/]*/.+/scratchpad(?:/|$)', p)
    )


def _redir_target_ok(t):
    return t == "/dev/null" or _is_scratch(t)


def _load(name):
    """Load a sibling hook module by path; they are scripts, not a package."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Masking lives in shell_mask.py: two length-preserving views of the command,
# one with quoted spans and heredoc bodies blanked for operator and segment
# detection, one keeping the quotes for the banned-substring scan. It moved out
# when this file reached the 500-line gate. `_mask` is re-exported because
# md-by-tool.py reaches it through this module.
_shell = _load("shell_mask")
_mask_all = _shell._mask_all
_mask = _shell._mask


def _split(masked, orig, pattern):
    """Split orig at the positions where pattern matches in masked (same length).
    Returns a list of (masked_part, orig_part)."""
    parts, last = [], 0
    for m in re.finditer(pattern, masked):
        parts.append((masked[last:m.start()], orig[last:m.start()]))
        last = m.end()
    parts.append((masked[last:], orig[last:]))
    return parts


def _read_word(s, i):
    """Read one shell word from s starting at i (skipping leading blanks),
    respecting quotes. Returns (unquoted_value, end_index)."""
    n = len(s)
    while i < n and s[i] in " \t":
        i += 1
    val, q = [], None
    while i < n:
        c = s[i]
        if q:
            if c == q:
                q = None
            else:
                val.append(c)
        elif c in ("'", '"'):
            q = c
        elif c in " \t|;&<>":
            break
        else:
            val.append(c)
        i += 1
    return "".join(val), i


def _strip_prefix(toks):
    """Drop leading env assignments and a runner prefix (uv run / poetry run)."""
    i = 0
    while i < len(toks) and re.match(r'^[A-Za-z_]\w*=', toks[i]):
        i += 1
    if i < len(toks):
        if toks[i] in ("uv", "poetry") and i + 1 < len(toks) and toks[i + 1] == "run":
            i += 2
    # `python -m <module>` — expose the module (pytest, mypy, …) to the allowlist;
    # a non-verifier module (pip, http.server) still fails it and meters.
    if (i + 2 < len(toks) and re.match(r'^python[0-9.]*$', _cmd_name(toks[i]))
            and toks[i + 1] == "-m"):
        i += 2
    return toks[i:]


def _analyze_redirects(mstage, ostage):
    """Validate every output redirect targets only /dev/null, an fd-dup, or the
    scratchpad, and reject a background `&`. Returns ostage with the redirect
    tokens removed (ready for shlex), or None if anything is unsafe."""
    if _BG_AMP.search(mstage):
        return None
    spans = []
    for m in _REDIR_OP.finditer(mstage):
        op = m.group(2)
        tgt, wend = _read_word(ostage, m.end())
        if op == ">&" and (tgt == "-" or tgt.isdigit()):
            spans.append((m.start(), wend))          # fd dup, no file
            continue
        if not tgt or not _redir_target_ok(tgt):
            return None
        spans.append((m.start(), wend))
    clean, last = [], 0
    for a, b in sorted(spans):
        clean.append(ostage[last:a])
        last = b
    clean.append(ostage[last:])
    return "".join(clean)


def _curl_ok(rest):
    """A read-only curl: loopback URL, GET/HEAD, no data/upload/output flags.
    A side-effecting GET to a local dev service is the accepted residual."""
    for a in rest:
        short = a.startswith("-") and not a.startswith("--")
        if short and a[:2] in ("-d", "-F", "-T", "-o", "-O"):
            return False
        if a.startswith(("--data", "--form", "--upload", "--output", "--remote-name")):
            return False
    i = 0
    while i < len(rest):
        a = rest[i]
        if a in ("-X", "--request"):
            m = rest[i + 1] if i + 1 < len(rest) else ""
            if m.upper() not in ("GET", "HEAD"):
                return False
            i += 2
            continue
        if a.startswith("-X") and a[2:].upper() not in ("GET", "HEAD"):
            return False
        i += 1
    urls = [a for a in rest if a.startswith(("http://", "https://"))]
    if not urls:
        return False
    loop = re.compile(
        r'^https?://(127\.0\.0\.1|localhost|\[::1\]|0\.0\.0\.0)(:\d+)?([/?].*)?$',
        re.I,
    )
    return all(loop.match(u) for u in urls)


def _git_ok(rest, note=None):
    """A read-only git: a query subcommand, reached through only the global
    options above. History archaeology is investigation, not mutation."""
    i = 0
    while i < len(rest):
        a = rest[i]
        if a == "-C":
            i += 2                                    # -C <path>
        elif a in GIT_GLOBAL_FLAGS or a.startswith(("--git-dir=", "--work-tree=")):
            i += 1
        else:
            break
    if i >= len(rest):
        return _no(note, "`git` with no subcommand")
    sub, args = rest[i], rest[i + 1:]
    if sub == "worktree":
        if args and args[0] == "list":                # add/remove move trees
            return True
        return _no(note, f"`git worktree {args[0] if args else ''}`")
    if sub == "remote":
        # listing and reading forms read; add/rename/remove/rm/set-*/prune/
        # update rewrite a remote. The subcommand is read before the flags, so
        # the charge names it and not a flag that happened to come after it.
        first = next((a for a in args if not a.startswith("-")), None)
        if first is not None and first not in ("show", "get-url"):
            return _no(note, f"`git remote {first}`")
        bad = next((a for a in args if a.startswith("-")
                    and a not in ("-v", "--verbose", "-n")), None)
        return True if bad is None else _no(note, f"`git remote {bad}`")
    if sub == "branch":
        bad = next((a for a in args if a in GIT_BRANCH_BAD
                    or a.startswith("--set-upstream-to=")), None)
        return True if bad is None else _no(note, f"`git branch {bad}`")
    if sub in GIT_READ_SUBCMDS:
        return True
    return _no(note, f"`git {sub}`")


def _cargo_ok(rest, note=None):
    """A read-only cargo: a query or check subcommand. `build` and `install`
    produce artifacts something else then runs, so they meter."""
    sub = next((a for a in rest if not a.startswith("-")), None)
    if sub in CARGO_READ_SUBCMDS:
        return True
    return _no(note, f"`cargo {sub}`" if sub else "`cargo` with no subcommand")


def _precommit_ok(rest, note=None):
    """`pre-commit run …` — the gate itself. Its fixers rewrite tracked files
    in place, which the budget already prices at zero (`git restore` undoes
    them). `install`, `autoupdate` and `clean` change the tooling, not the
    tree, and meter."""
    sub = next((a for a in rest if not a.startswith("-")), None)
    if sub == "run":
        return True
    return _no(note, f"`pre-commit {sub}`" if sub else "`pre-commit` with no subcommand")


def _stage_ok(mstage, ostage, is_head, note=None):
    clean = _analyze_redirects(mstage, ostage)
    if clean is None:
        return _no(note, "redirect outside the scratchpad")
    try:
        raw = shlex.split(clean, comments=False, posix=True)
    except ValueError:
        return _no(note, "unparsable command")
    if not raw:
        return _no(note, "empty command")
    # a stage that is only assignments binds names and runs nothing; the names
    # reappear downstream as `$S`, which is never a recognized command head
    if all(re.match(r'^[A-Za-z_]\w*=', t) for t in raw):
        return True
    toks = _strip_prefix(raw)
    if not toks:
        return _no(note, f"`{_cmd_name(raw[0])}` with nothing to run")
    name = _cmd_name(toks[0])
    rest = toks[1:]

    # `python scripts/gates/check_<x>.py …` — the repo's own verifiers, the ones
    # pre-commit runs free. Relative path only; any other script meters.
    if is_head and re.match(r'^python[0-9.]*$', name) and rest and GATE_SCRIPT.match(rest[0]):
        return True

    # readers with read-only restrictions (valid head or downstream)
    if name == "sed":
        # read-only in no-autoprint mode (-n / -ne / -nE / --quiet / --silent),
        # never in-place (-i / -i.bak / bundle containing i / --in-place)
        short = [a for a in rest if a.startswith("-") and not a.startswith("--")]
        quiet = (any(a in ("--quiet", "--silent") for a in rest)
                 or any("n" in a for a in short))
        inplace = (any(a.startswith("--in-place") for a in rest)
                   or any("i" in a for a in short))
        if inplace:
            return _no(note, "`sed` rewriting in place")
        return quiet or _no(note, "`sed` lacking `-n`")
    if name == "find":
        bad = next((a for a in rest if a in FIND_BAD), None)
        return bad is None or _no(note, f"`find {bad}`")
    if name == "sort":
        bad = next((a for a in rest if a.startswith(("-o", "--output"))), None)
        return bad is None or _no(note, f"`sort {bad}`")
    if name == "rpm":
        # query mode only (-q / -ql / -qa / --query); never install/erase/etc.
        qmode = any(a.startswith("-q") or a == "--query" for a in rest)
        bad = next((a for a in rest if a in RPM_BAD), None)
        if qmode and bad is None:
            return True
        return _no(note, f"`rpm {bad}`" if bad else "`rpm` lacking `-q`")
    if name == "command":
        # locate only, never exec
        return "-v" in rest or "-V" in rest or _no(note, "`command` lacking `-v`")
    if name == "curl":
        return _curl_ok(rest) or _no(note, "`curl` is not a loopback GET")
    if name in ("pip", "pip3"):
        # read-only query subcommands only; install/uninstall/download/config mutate
        sub = next((a for a in rest if not a.startswith("-")), None)
        if sub in {"list", "show", "freeze", "check", "inspect"}:
            return True
        return _no(note, f"`pip {sub}`" if sub else "`pip` with no subcommand")
    if name in READERS:
        return True

    if not is_head:
        return _no(note, f"`{name}` is not a read-only pipe stage")

    # head-only sources / verifiers
    if name == "cd":
        # frees itself only; the next segment is judged alone
        return len(rest) <= 1 or _no(note, "`cd` with arguments")
    if name == "set":
        return all(SET_FLAGS.match(a) for a in rest) or _no(note, "`set` beyond shell flags")
    if name in ("source", "."):
        if len(rest) == 1 and _cmd_name(rest[0]) in SOURCEABLE:
            return True
        return _no(note, "`source` outside the virtualenv activator")
    if name == "make":
        targets, i = [], 0
        while i < len(rest):
            a = rest[i]
            if a in ("-C", "--directory"):
                i += 2                                # -C <dir>: not a target
                continue
            if not a.startswith("-"):
                targets.append(a)
            i += 1
        if not targets:
            return _no(note, "`make` with no target")
        bad = next((t for t in targets if t not in FREE_MAKE_TARGETS), None)
        return bad is None or _no(note, f"`make` target `{bad}`")
    if name in ("ruff", "black", "isort"):
        # bare `black` and bare `ruff format` rewrite; `--check` only reports.
        # isort spells it `--check-only`, which `--check` prefixes.
        ok = (any(a.startswith("--check") for a in rest)
              or (name == "ruff" and bool(rest) and rest[0] == "check"))
        return ok or _no(note, f"`{name}` lacking `--check`")
    if name in FREE_PY_CMDS:
        return True
    if name == "cargo":
        return _cargo_ok(rest, note)
    if name == "pre-commit":
        return _precommit_ok(rest, note)
    if name == "git":
        return _git_ok(rest, note)
    return _no(note, f"`{name}` not on the free list")


def _seg_ok(mseg, oseg, note=None):
    stages = _split(mseg, oseg, r'\|')     # || is banned earlier, so | is a pipe
    if any(not o.strip() for _, o in stages):
        return _no(note, "empty pipe stage")
    if not _stage_ok(stages[0][0], stages[0][1], True, note):
        return False
    return all(_stage_ok(m, o, False, note) for m, o in stages[1:])


def is_free_bash(cmd, note=None):
    """True only for a purely read-only command (verification or investigation).
    Bias: any doubt returns False (the command meters).

    `note`, when given, collects the first reason the command was rejected —
    see _no(). Passing it changes no verdict.
    """
    try:
        if not cmd or not cmd.strip():
            return _no(note, "empty command")
        cmd = SAFE_SUBST.sub("/SAFESUBST", cmd)
        masked, plain = _mask_all(cmd)
        if masked is None:
            return _no(note, "unbalanced quote")
        for b in BANNED_SUBSTR:
            if b in masked or b in plain:
                return _no(note, f"`{b}` is never read-only")
        # a segment is empty when its masked form is: only a heredoc body,
        # blanked above, differs between the two, and a body is not a command
        segs = [(m, o) for m, o in _split(masked, cmd, r'&&|;|\n') if m.strip()]
        if not segs:
            return _no(note, "empty command")
        return all(_seg_ok(m, o, note) for m, o in segs)
    except Exception:
        return False  # parse failure -> not free -> meters (safe side)


def reason_metered(cmd):
    """Why `cmd` meters, in a few words naming a token from the command itself.

    Callers use this to explain a charge; it is not consulted for the verdict.
    Never empty: a rejection at a site nobody annotated still has to say
    something, or the counter prints a blank parenthesis.
    """
    note = []
    if is_free_bash(cmd, note):
        return ""
    return note[0] if note else "not on the free list"
