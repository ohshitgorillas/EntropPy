# EntropPy — agent rules

This file is the project's rule sheet; procedure lives in the skills it names, loaded on demand. `.cursor/rules/*.mdc` and `.roomodes` carry the same rules for other tools — where they and this file disagree, they are the older text and this one is the sheet to fix.

## Binding rules

- **Gate exemptions are the owner's, granted before they are written (hard rule).** A gate says no; the fix is the code. Every exemption — an inline `# noqa`, a `# type: ignore`, an entry in `vulture_whitelist.py`, a `per-file-ignores` line, a raised `xenon` threshold, a `pytest.mark.xfail` or `skip` over a failing assertion, a loosened line in `.pre-commit-config.yaml` — ships only with the owner's approval of that specific site. Proposing one names the gate, the site, why the code cannot satisfy it, and what it costs. Widening an existing one is a new exemption. Removal needs no approval.
- **No lazy imports, ever.** Every import is at module level: no import inside a function, no `try`/`except` around one, no conditional import. `ruff` `PLC0415` enforces the first; the other two are the rule and not the gate. Relative imports past the top-level package are banned (`TID252`); absolute imports only.
- **Unused parameters are removed, not renamed.** Never `_` an argument to silence a check; delete it and update every call site.
- **The version is the owner's.** `.claude/hooks/no-version-bumps.py` denies `bump-my-version` and any hand-edit of the version line in `pyproject.toml`, `entroppy/__init__.py` or `rust/Cargo.toml`. When work is ready to ship, say so and ask which version; never infer one.

## Agent conduct

- **Do work in the order the user gave it.**
- **Plan gate, two stages, each with its own approval word.** Stage 1 is prose only: it opens with the owner's brief quoted under `brief:`, one `delivered:` or `dropped:` line per brief sentence, then what is wrong, what changes, files touched, caller-side delta, cost, and only open questions that are genuinely the owner's. Stage 2 is a spec block in the grammar `/tests` §1 gives: the `kind:`, stage 1's brief carried down, the numbered behaviors each carrying `kills:`, a measured `bite:` and `existing:`, then the public entry points, the applicable fixtures and the `CHANGELOG.md` line; it goes to the blind `spec-reviewer` before the owner reads one, on the same loop as stage 1, and is presented only on `READY`. Every stage 1 plan goes to `plan-reviewer` before the owner reads one and is presented only on `READY`; `ANOTHER PASS` goes back to the same agent by `SendMessage`, and so does the owner's ruling on an `ESCALATE: QUESTION`; findings reach the owner as plain English, never the report. An open question that is genuinely the owner's goes to them the moment it surfaces and never rides to them behind a `READY`; work stops until they rule. Required for anything touching more than one file, anything under `rust/`, and any change to a file under `.claude/`; a single in-tree edit whose blast radius is the file itself is exempt. Load `plan-gate` before drafting.
- **Grounding gate.** Write the plan's touched list first; whole-file reads are legal for the files on it and for nothing else. A grounding question needing a file outside the list goes to one read-only locator in a single batched brief, and each pointer you will cite is verified by reading only the cited range. The plan's second header line records it: `grounding: investigator`, or `grounding: inline` when every citation lies inside the touched list; the plan-reviewer counts. Every load-bearing claim carries a citation (`file:line`, command output) or an `ASSUMED` tag, legal only when settling it needs a metered action, a run, or the owner's decision. Revising a plan after reading material that was free to read before presenting it is a defect. Procedure in `plan-gate`.
- **Approval is explicit words only, once per stage**: go / approved / continue / proceed / yes or a plain equivalent. Everything else is discussion, answered in words; re-present a revision and ask again. Stage 1's word does not carry to stage 2; no `Write`, `Edit` or metered action until stage 2's word.
- **Commit without asking; never push without asking.** `git push` and the promotion of `dev` to `main` happen on the owner's word alone. `git commit` is metered.
- **STOP means stop.** On "STOP": cease writing, cease reading, cease diagnosing, and wait. On "ANSWER THE QUESTION": answer that question and nothing else — no excuses, no restatement of the task.

## Delegation

- **Subagents are a context filter, not a labor pool.** Test: do I need the intermediate material, or only the conclusion? Delegate when the byproduct is big and the answer small, and always for locating the lines a plan will cite. Do it yourself when you know the file, when the material is the output, when it is a judgment call or otherwise behind the plan gate, or when being wrong is expensive and not cheaply checkable.
- Prefer the read-only locator agent type; ask for pointers (`file:line` plus one-line role), not prose. Grounding is one locator per plan, every question in one brief, so returns reach the same agent; every other question is one delegation each, independent questions spawned in one message.
- **You own the result.** A subagent's report is your input, never the owner's output: verify what you rely on and write your own plain English; a failed check or a useless agent is said out loud. Change budget and plan gate follow you into delegation.
- **Continue an existing agent with `SendMessage`; a fresh `Agent` call for a question one already holds is a defect**, except after `REJECTED: STEERING` or `REJECTED: EVASION`, when that agent is finished and the bare brief goes to a fresh one, named as abandoned in the report.
- **Three of the agent types are blind or measured, and their briefs are closed.** `test-writer` takes the committed spec path and the target path and nothing else; `spec-reviewer` takes the bare block; both are kept out of `entroppy/` by `.claude/hooks/no-impl-reads.py`, so neither can be told what the code does and neither should be. `bite-prober` is not blind — it reads freely and returns measured values — but its brief is the slug, the lines and the surface, and an expected value in it is refused as steering. Padding any of the three costs a round.
- **Rote work is delegated, not typed.** A rename across files, the same edit at N call sites, boilerplate on an existing pattern, a sweep with no decisions: state the rule, hand it to a builder, check the diff. Anything with a decision in it stays yours, however small.

## Tests

- **Tests are written blind, by the `test-writer`, from an approved spec block.** `/tests` runs the chain: stage 2's block, the pair of worktrees `scripts/pair.sh` cuts, one test per behavior line written by an agent that has never read `entroppy/`, and a red run in a tree holding no implementation to prove they bite. `.claude/hooks/tests-lane.py` enforces it at the write — under `tests/` no other hand may `Write`, `Edit` or use a shell that types, in any tree, and that includes mine. Reads, `pytest`, `git add` and `git commit` naming `tests/` all still pass. A landed test changes only by a re-approved spec line and a delta to the writer, never by hand; procedure in `docs/testing.md`, which is binding in full.
- **A bug is reproduced by a failing test before it is fixed.** The test verifies behavior, never implementation, and carries one assertion. It fails for the reason the bug exists, and the fix is what turns it green.
- **A failing test is adjudicated, never softened.** Exactly one of two things is true and you say which, in words, before any edit: the code is wrong, or the test's premise about the behavior is wrong. `xfail`, `skip` and a loosened assertion are none of them — each is a gate exemption and takes the owner's approval of that site. A known-failing test marked `xfail` and left is a defect that the suite reports as green.
- One assertion per test, enforced by `.pre-commit-hooks/check_single_assertion.py`. A test with two assertions is two tests.
- Slow tests carry `@pytest.mark.slow`; pre-commit runs `-m "not slow"`, so a test parked behind that marker is a test that runs at commit for nobody.
- `ruff` runs over `tests/` too. Clean it there before reporting done.

## Verification and definition of done

- **`pre-commit run --all-files` green before every commit**, and before reporting any work done. It is the whole gate: ruff and ruff-format, mypy, pylint, the file-length and single-assertion hooks, `vulture`, `xenon`, and the `-m "not slow"` pytest suite. `--no-verify`, `SKIP=` and edits that weaken `.pre-commit-config.yaml` stay off the table.
- **After any edit under `rust/`, rebuild before believing a test run.** `entroppy/rust_ext.abi3.so` is a build artifact; until `maturin develop` runs, the suite is testing the last-built extension and its green is about code that is no longer there.
- **Done also means the record is updated**: a concise `CHANGELOG.md` entry under `## Unreleased` for anything a user would notice, `docs/ALGORITHMS.md` where the change alters an algorithm, and `README.md` where it alters the interface. The changelog line is written at stage 2, approved before implementation, and lands verbatim.

## Change budget (hard rule)

- `.claude/hooks/change-budget.py` meters actions you cannot take back, **one leash of 8**: `sudo`, docker, `git commit`, `git push`, mutating `curl`, `rm`, `python -c` / `python script.py`, package installs, `maturin`, `cargo build`, writes outside the repo. A trip stops you and forces a report: what you did, found, plan next in one to three lines.
- **In-tree `Write`/`Edit`/`NotebookEdit` are free and uncapped.** Only prose the user typed resets the leash; slash commands and local-command output buy nothing, except the first human row after a trip.
- **Free, never counted:** reads, `Grep`/`Glob`, web, read-only agent types, `SendMessage`, and read-only Bash on the closed allowlist in `.claude/hooks/free_bash.py` — the gate suite (`pytest`, `mypy`, `pylint`, `vulture`, `xenon`, `ruff check`, `pre-commit run`, `cargo check|clippy|test`) and investigation (`grep`, `sed -n`, `find`, `jq`, read-only `git`). One unrecognized stage meters the whole pipeline; the hook names the token that decided it.
- **Batch commands, not edits.** Report like it matters at a trip. **Hooks stay on and unweakened**, same tier as the binding rules above; if an investigative command metered incorrectly, say so. Load `change-budget` at the first metered command for the free list, the misfires and this repo's traps.

## Repo rules

- **Markdown is written with `Write`/`Edit`, never from the shell** (`.claude/hooks/md-by-tool.py` denies it). It asks per segment whether a markdown file is *written*, not whether one is named: `rm`, `git`, `make`, `pre-commit` and the gates pass by head command, a path named only inside a heredoc body is prose, a copy landing outside every checkout has no gate to skip, and a read passes whatever the change budget makes of it.
- **Files stay under 500 lines** (`.pre-commit-hooks/check_file_length.py`) and functions, modules and the average all stay at `xenon` grade B. Both push work outward; the repair is a split with its callers moved, not a threshold.
- Public functions and classes carry google-convention docstrings (`ruff` `D`); `tests/` and `examples/` are exempt by `per-file-ignores`, and that exemption is the config's, not yours to extend.
- **Branches**: `dev` is where work lands, `main` is the release branch. Promotion is the user's call.
- Credentials: placeholders only in commits.

## Dev

- Run: `venv/bin/entroppy`, or `venv/bin/python -m entroppy`. The virtualenv is `venv/`, not `.venv/`.
- Layout: `entroppy/{cli,core,matching,processing,resolution,platforms,reports,utils}` plus `data/`; the Rust extension is built from `rust/` by maturin into `entroppy.rust_ext`. Runtime inputs live in `settings/` (`config.json`, `config_qmk.json`, the word and exclusion lists).
- Tests: `tests/unit`, `tests/integration`, and `tests/test_iterative_solver.py`. `venv/bin/pytest -m "not slow"` is what the gate runs; the full suite adds the `slow` marker back.
- Docs: `docs/ALGORITHMS.md` is the normative description of how the generator works. `docs/` also builds with sphinx (`make -C docs html`), which writes `docs/_build` and meters.
