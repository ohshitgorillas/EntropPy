# Testing policy — binding for all contributors, human or agent

This file is policy, not advice. The `/tests` chain enforces it: the `spec-reviewer` checks a draft spec block against these rules by number, and the `test-writer` reads this file before writing a line. Where a spec block quotes a rule and this file disagrees, this file wins.

## Core rules

1. **Test behavior and intent, never implementation.** A test asserts an observable contract: given this input, the public API yields this result. A refactor that preserves behavior but breaks the test means the test is defective. Module layout, private helpers, internal state, call sequences and log text are all off-limits.

2. **One assertion per test.** Each test asserts one condition — one `assert` statement, or one `pytest.raises` block. A failure then names one broken behavior. Case sweeps use `@pytest.mark.parametrize`, one condition per generated case, never an assert-in-a-loop or a stack of asserts. A boolean conjunction is one assertion per operand, and `all()` or `any()` over a generator is an unparametrized sweep. `is not None and x["k"] == v` is the common dodge; the repair is the empty value of the declared type in place of `None` — `(x or {})["k"] == v` for a mapping, `(x or [])[i] == v` for a sequence — so a `None` fails on the missing key with one assertion and no ignore. `.pre-commit-hooks/check_single_assertion.py` enforces the count.

3. **Public API only.** A test exercises the same surface a caller would. No reaching into `_private` attributes, no monkeypatching internals.

4. **Fakes and fixtures over mocks of our own code.** To test a stage, hand it real inputs and read its real outputs. Never stub a module's own methods to test that module: a mock of our own code asserts that the code calls itself the way you expected, which is rule 1 by another route. The Rust extension is not a mock target either — `entroppy.rust_ext` is exercised through the Python surface that calls it.

5. **Anchor on stable contract facts, not golden dumps.** Compare specific fields with known meaning, never whole-structure equality against a snapshot. A snapshot re-asserts the implementation back at itself and breaks on every harmless change.

6. **Test names state behavior**: `test_<behavior in plain words>` — `test_word_with_apostrophe_keeps_its_boundary`, not `test_boundaries_3`.

7. **No test waits on the wall clock.** A retry, verify or poll loop is tested for how many passes it makes and what it concludes, never for how long it takes. Production code that paces itself does so through an injectable clock, and the suite virtualizes it.

8. **New tests must bite.** A test written for new or changed behavior must fail against the pre-change code. A test that is green both with and without the change constrains nothing, however well-shaped it looks to the mechanical gates. The `/tests` chain proves this with the red run: the tests are committed and run in a worktree holding no implementation, and an assertion failure is the only result that proves bite. A collection or import error proves the test names a symbol that does not exist yet, which every test of a new surface does regardless of what it asserts; it is not weak evidence, it is no evidence. Where the surface is new and no red run can say anything, the obligation is discharged statically instead: the spec block names the null stub each line fails — the module present, exports named, every function returning its zero value. Tests with no pre-change state to fail against — characterization of existing behavior, tests accompanying a pure refactor — are exempt, and the exemption is stated in the block's `kind:` rather than assumed silently.

9. **A test asserts only values it supplied itself, plus contract identifiers.** Every string born inside `entroppy/`, `data/` or `settings/` is owner-owned data, reworded and re-tuned at will: the word lists, the exclusion lists, the curated corrections, a report's prose, a log line, a CLI help string, the order and count of a generated suggestion set. The test: to know this literal, would the writer have to read `entroppy/` or open a data file? Then it is data, and it stays out of the assertion. A word the fixture handed in is the test's own and may be asserted; the correction the generator wraps around it may not, unless the line pins the transformation rather than the vocabulary. Contract identifiers are the exception and pinning those is correct: config keys, platform names, CLI flags, exception types, the fields of a report structure.

10. **A test discriminates, or it is a tautology.** The question a test answers is not "does the code do something" but "which of these two implementations am I looking at". An assertion the wrong implementation also satisfies constrains nothing, and it costs the same to run and maintain as one that does. Existence checks (`is not None`, a type check, a length, a key's presence) are the common shape that fails this, and they are green from the day the surface exists.

11. **A test guards against a bug, never against a change of mind.** Before a test is kept, write the bug report its failure would file. "Correction fired on a word the exclusion list names" is a bug; "the exclusion list is no longer these 40 words" is a diff. If the only way to turn the test red is for the owner to decide differently, it pins a decision: reshape it into the invariant the decision serves, or delete it.

12. **A test costs.** Run time, maintenance, and every reader's time. A test that constrains nothing another test does not already constrain is deleted, and deletion is a review outcome rather than a coverage regression. Two tests where one cannot fail without the other are one test. A test written to reach a line is rule 1 by another route: a line unreachable through the contract is dead, or the surface is wrong. Fix the code.

13. **Fakes answer from tables, never from logic.** A fake that derives its reply by the algorithm the code uses is a second implementation, wrong together with the first. The test writes the table.

14. **Helpers return values.** No `assert` lives outside a `test_*` function. A helper returns the evidence and the test asserts it; a fixture that must refuse to run raises.

15. **Lowest lane.** A behavior is tested at the lowest lane that observes it: pure function, then the stage that calls it, then the pipeline, then the CLI. An integration test that a unit test already covers is deleted.

16. **No environment coupling.** No test reads hostname, locale, timezone, cwd or `HOME`. Rule 7 covers the clock; this covers the rest.

17. **A green suite proves nothing about a stale extension.** `entroppy/rust_ext.abi3.so` is a build artifact and `.gitignore` spells `*.so`, so it is never what git hands you. After any edit under `rust/`, the suite is testing the last build until `maturin develop` runs, and its green is about code that is no longer there. `scripts/pair.sh merge` refuses when a run touched `rust/` for this reason.

## Excision blocks

A spec block with `kind: excision` removes tests instead of adding them. It pins nothing, so the per-line checks do not apply; each line names one target and the rule it violates.

```
N. excise tests/<file>::<test>
   rule: <n>
   existing: "<the assertion, quoted from the test>"
```

A target with `::` names one test and is the `test-writer`'s to remove with an `Edit`, leaving every other test in the file byte-identical. A target without `::` names a whole file and is **not** the writer's — `.claude/hooks/tests-lane.py` denies every agent the shell that would remove it, so `scripts/pair.sh red` removes it from the committed block, inside the red commit.

A line earns `KEEP` when three things hold: the target is under `tests/`, the rule number is real and the quoted assertion actually violates it, and the violation is visible in the test file alone. A rule number that does not fit the quoted assertion is a cut — "this test is inconvenient" is not a rule.

## Markers

Slow tests carry `@pytest.mark.slow`. `pre-commit` runs `-m "not slow"`, which is the gate, so a test parked behind that marker runs at commit for nobody — use it for tests that genuinely cannot be fast, and know that the gate will not catch a regression they would have caught. The full suite adds the marker back.

`pyproject.toml` sets `--strict-markers`, so an unregistered marker is an error rather than a silent no-op.

## What runs where

The gate is `pre-commit run --all-files`, and it is the whole gate: ruff and ruff-format, mypy, pylint, the file-length and single-assertion hooks, `vulture`, `xenon`, and the `-m "not slow"` pytest suite. `ruff` runs over `tests/` too.

Inside a `/tests` worktree, run the suite from the tree with `PYTHONPATH` set to it, or you are testing the main checkout's code:

```
cd <your tree> && PYTHONPATH=$(pwd) venv/bin/pytest tests/<file> -q
```

## Branches that cannot be reached

A behavior with no public entry point that can deliver its input is not testable at this lane, and the honest report is that it is not testable rather than a test that reaches inside to fake the input. The repair is upstream: either the surface is wrong, or the branch is dead and the code should lose it.

Multiprocessing paths are the standing case. Pattern extraction runs in worker processes, and a test that wants to observe a worker's own state observes it through the merged result the parent receives, never by reaching into a worker.
