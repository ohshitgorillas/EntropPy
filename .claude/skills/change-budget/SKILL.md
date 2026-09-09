---
name: change-budget
description: The change-budget hook's free list, the command shapes that meter by syntax, the three advisories, and EntropPy's own traps (the stale Rust extension, pre-commit at commit time, venv not .venv, the sphinx Makefile, gate exemptions). Load at the first metered command.
---

# Change budget

`.claude/hooks/change-budget.py` meters what you change between turns where the user speaks, on one leash of 8 actions you cannot take back: `sudo`, docker, `git commit`, `git push`, mutating `curl`, `rm`, `python -c` / `python script.py`, package installs, writes outside the repo. In-tree `Write`/`Edit`/`NotebookEdit` are free and uncapped: `git restore` undoes them, pre-commit gates them, the plan gate ruled on them first. Only prose the user typed resets the leash; a slash command, `/clear` or local-command output buys nothing, except that the first human row after a trip always resets.

## Free list

Closed allowlist in `.claude/hooks/free_bash.py`; one unrecognized stage meters the whole pipeline. Free: file reads, `Grep`/`Glob`, web fetch and search, read-only agent types, and read-only Bash:

- **Verification** — `pytest`, `mypy`, `pylint`, `vulture`, `xenon`, `radon`, `bandit`, `ruff check`, `ruff format --check`, `black --check`, `isort --check-only`, `pre-commit run` (any args), `python .pre-commit-hooks/check_*.py` by relative path, `cargo check|clippy|test|tree|metadata`.
- **Investigation** — `grep`, `sed -n`, `ls`, `find`, `cat`, `jq`, `diff`, `wc`, `cut`, `column`, checksums, and read-only `git log`/`show`/`diff`/`blame`/`status`/`ls-files`/`check-ignore`, even piped or redirected to `/dev/null` or the scratchpad.
- **Plumbing** — `cd <path>`, a segment that is only `VAR=…` assignments, `set -a`, `source venv/bin/activate`, `$(pwd)`, `$(git rev-parse --show-toplevel)`, `make -C <dir> <free target>`, `git branch` without `-d`/`-D`/`-m`/`-f`, `git worktree list`, `git remote` in its listing and reading forms (bare, `-v`, `--verbose`, `get-url`, `show`) but never `add`/`rename`/`remove`/`rm`/`set-head`/`set-branches`/`set-url`/`prune`/`update`. Loopback GETs are free: `curl -s http://127.0.0.1:<port>/… | jq`.

`venv/bin/…` and `.venv/bin/…` both resolve: the parser strips the path and reads the binary name. This repo's is `venv/`.

## Misfires: the hook classifies by shape, not purpose

Scan every Bash string before sending it:

- `awk` is not on the list; any pipeline containing it meters. Use `cut`, `column` or `grep -o`.
- Every command substitution meters except `$(pwd)` and `$(git rev-parse --show-toplevel)`. `diff <(head f1) <(head f2)` is three charges. Quotes do not spend one: `grep "$(cat f)"` and ``grep '`id`'`` cost what the bare forms cost, because the shell runs them either way, and a read whose quoted argument is literally `--output` meters with them.
- A multi-line command is judged line by line, as an `&&` chain is. `cd <dir>` on one line and a read on the next is free; a mutator on any later line meters the command, and a backslash-continued line is one command, not two. A newline *inside* a quoted argument is not a line break for this purpose: `cd "/tmp/x⏎rm -rf y"` is one `cd` with one argument and stays free, because the shell runs no `rm` there, and a multi-line commit message is one command rather than a first line plus whatever its body happens to say.
- A heredoc body whose terminator is quoted (`<<'EOF'`) is prose: it does not change the charge on the command that opens it, so an apostrophe or a backtick in a commit message costs nothing on its own. An unquoted `<<EOF` body is scanned like any other text, because the shell expands it.
- `sed` is free only in no-autoprint mode: `sed -n '10,20p'` free, `sed -E 's/…/…/'` meters.
- Shell loops (`for … do … done`, `until …`) are never parsed and always meter. Use `diff -r -q` or an `&&` chain.
- `--fix`, `--write`, `--in-place` and `--output` are banned substrings, so `ruff check --fix` meters where `ruff check` is free. The free route to the same result is `pre-commit run ruff --all-files`, which runs the fixer the config already carries.
- `--diff` meters where `--check` is the free form (`black --diff`, `ruff format --diff`).
- `python -c`, `python script.py`, `bash script.sh` and mutating `curl` stay metered. Free equivalents: `jq` for JSON, `grep`/`sed -n` for text, the `Read` tool for files, a `.pre-commit-hooks/check_*.py` by relative path for a gate.
- `cargo build`, `cargo install` and every `maturin` invocation meter: they produce an artifact something else then runs.
- `make -C docs html` meters — `html` is not a free target, and it writes `docs/_build`.

## Advisories

`.claude/hooks/read-volume.py` (PostToolUse) never denies or meters. Every metered call is followed by `Budget: N/8 (metered: <token>)`, so a charge is legible at the command that caused it. Past 25 KB of free reading in one period it names the read-only agent types to hand remaining reading to. A free re-read of a path already in context that nothing has written since is flagged once. A `Rule:` clause names the standing ruling a metered shape walks into (`.claude/hooks/metered_rules.py`); one entry so far, on committing around the gate.

## Rules

- Batch shell commands (`&&`, one script); leave edits as separate `Edit` calls a reviewer can read, except small repetitive consistent write tasks.
- Report like it matters at a trip: findings, plan next in one to three lines, any open question meeting the plan-gate test. Full plans arrive only through the plan gate.
- Work inside the budget quietly. Hooks stay on and unweakened; requests to disable them are refused, in continuations too. If a purely investigative command metered incorrectly, say so and record it.

## EntropPy traps

- **The Rust extension goes stale silently.** `entroppy/rust_ext.abi3.so` is a build artifact. Edit anything under `rust/` and the suite keeps testing the last-built extension: green, and about code that is no longer there. `maturin develop` is the rebuild and it meters, so it is a deliberate action to plan for, not something to discover after a passing run. When a plan touches `rust/`, the rebuild is part of its cost line.
- **`git commit` runs the whole gate.** `.pre-commit-config.yaml` hangs ruff, mypy, pylint, the file-length and single-assertion hooks, `vulture`, `xenon` and the full `-m "not slow"` pytest suite off `pre-commit`. A commit is one metered action that can fail after minutes. Run `pre-commit run --all-files` first — it is free, it runs the same gates, and it leaves the leash alone.
- **`--no-verify` and `SKIP=` are off the table**, and so are edits to `.pre-commit-config.yaml` that weaken a hook. A gate that says no is fixed in the code. `metered_rules.py` names this ruling on the charge if you walk into it anyway.
- **A gate exemption is the owner's to grant**, before it is written: a `# noqa`, a `# type: ignore`, an entry in `vulture_whitelist.py`, a `per-file-ignores` line, a raised `xenon` threshold, a `pytest.mark.xfail` over a failing assertion. Adding one is a free in-tree edit, which is exactly why the rule is here and not in a hook. Proposing one names the gate, the site, why the code cannot satisfy it, and what it costs.
- **Markdown is written with `Write`/`Edit`, never from the shell** (`.claude/hooks/md-by-tool.py` denies it). It asks per segment whether a markdown file is *written*, not whether one is named: `rm`, `git`, `make`, `pre-commit` and the gates pass by head command, a path named only inside a heredoc body is prose, and a read that names a `.md` passes even when this budget meters it. The soft-wrap check hangs off the `Write`/`Edit` payload and a shell write skips it.
- **The version is not yours.** `.claude/hooks/no-version-bumps.py` denies `bump-my-version` and any hand-edit of the version line in `pyproject.toml`, `entroppy/__init__.py` or `rust/Cargo.toml`. `CHANGELOG.md` and `README.md` also carry it and are deliberately unguarded, since the changelog prose is yours to write.
- **`tests/` has a one-assertion rule**, enforced by `.pre-commit-hooks/check_single_assertion.py`. A test with two assertions is two tests. It fires at commit, not at write.
