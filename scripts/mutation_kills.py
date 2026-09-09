#!/usr/bin/env python3
"""Per-test mutant kill attribution over a mutmut corpus.

mutmut records whether each mutant was killed, never by which test: its
`.meta` files carry an `exit_code_by_key` map and nothing else. That answers
"where is the code under-tested", which is the inverse of "which test is
useless". This module supplies the missing half. It reads the corpus, reruns
every killed mutant against the tests that reach it with `MUTANT_UNDER_TEST`
set, and records every test that fails — so a test that kills nothing, or
nothing another test does not already kill, can be found and read.

The two report functions are pure and take a mapping the caller supplies. The
driver around them shells out to pytest inside the `mutants/` tree, because
that is where the mutated sources live.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence, Set as AbstractSet
from concurrent.futures.thread import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import subprocess
import sys

#: mutmut names each mutant `<mangled function name>__mutmut_<n>`.
MUTANT_SUFFIX = re.compile(r"__mutmut_\d+$")
#: `exit_code_by_key` values: the mutant's test run failed, so the mutant died.
KILLED = 1
#: pytest's `-rf` short summary names each failure on a line of this shape.
FAILED_LINE = re.compile(r"^FAILED (\S+)")
#: Seconds one mutant's test run may take. A mutant can turn a bounded loop
#: unbounded -- mutmut recorded seven of its own as timeouts -- and without a
#: cap here one hung run blocks every result queued behind it.
RUN_TIMEOUT = 120


def zero_kill_tests(kills_by_test: Mapping[str, AbstractSet[str]]) -> list[str]:
    """Tests that kill no mutant in the corpus.

    Args:
        kills_by_test: Each test node id mapped to the mutant keys it kills.

    Returns:
        The node ids whose kill set is empty, in the mapping's iteration order.
    """
    return [test for test, kills in kills_by_test.items() if not kills]


def _first_subsumer(
    test: str,
    position: int,
    order: Sequence[str],
    kills_by_test: Mapping[str, AbstractSet[str]],
) -> str | None:
    """The earliest test whose kill set covers this one's, or None."""
    kills = kills_by_test[test]
    for other_position, other in enumerate(order):
        if other == test:
            continue
        other_kills = kills_by_test[other]
        if not kills <= other_kills:
            continue
        if kills == other_kills and other_position > position:
            continue
        return other
    return None


def subsumed_tests(kills_by_test: Mapping[str, AbstractSet[str]]) -> list[tuple[str, str]]:
    """Tests whose kill set another test's kill set already covers.

    A test with an empty kill set is excluded, because the empty set is a
    subset of every other set; `zero_kill_tests` reports those. Two tests with
    equal kill sets yield at most one pair, the later supplied reported as
    covered by the earlier.

    Args:
        kills_by_test: Each test node id mapped to the mutant keys it kills.

    Returns:
        (subsumed, subsumer) node id pairs, in the mapping's iteration order.
    """
    order = list(kills_by_test)
    pairs = []
    for position, test in enumerate(order):
        if not kills_by_test[test]:
            continue
        subsumer = _first_subsumer(test, position, order, kills_by_test)
        if subsumer is not None:
            pairs.append((test, subsumer))
    return pairs


def _function_of(mutant_key: str) -> str:
    """The mangled function name a mutant key belongs to."""
    return MUTANT_SUFFIX.sub("", mutant_key)


def killed_mutants(mutants_dir: Path) -> list[str]:
    """Every mutant key mutmut recorded as killed.

    Args:
        mutants_dir: The `mutants/` tree a mutmut run produced.

    Returns:
        The killed mutants' keys, sorted, across every `.meta` file found.
    """
    keys: list[str] = []
    for meta in sorted(mutants_dir.rglob("*.py.meta")):
        recorded = json.loads(meta.read_text(encoding="utf-8"))
        by_key = recorded.get("exit_code_by_key", {})
        keys.extend(key for key, code in by_key.items() if code == KILLED)
    return sorted(keys)


def covering_tests(mutants_dir: Path) -> dict[str, list[str]]:
    """The tests mutmut's stats pass associated with each mangled function.

    Args:
        mutants_dir: The `mutants/` tree a mutmut run produced.

    Returns:
        Each mangled function name mapped to the test node ids reaching it.
    """
    stats = json.loads((mutants_dir / "mutmut-stats.json").read_text(encoding="utf-8"))
    by_function: dict[str, list[str]] = stats.get("tests_by_mangled_function_name", {})
    return by_function


def failing_tests(mutants_dir: Path, mutant_key: str, tests: Sequence[str]) -> list[str]:
    """Run one mutant against its covering tests and report which fail.

    Args:
        mutants_dir: The `mutants/` tree to run inside.
        mutant_key: The mutant to activate through `MUTANT_UNDER_TEST`.
        tests: Node ids to run, as mutmut's stats pass recorded them.

    Returns:
        The node ids pytest reported as failing, empty when none did and empty
        when the run exceeded `RUN_TIMEOUT`. A timed-out mutant is reported as
        unattributable rather than credited to a test, because the run proved
        nothing about which assertion would have caught it.
    """
    env = dict(os.environ, MUTANT_UNDER_TEST=mutant_key, PYTHONDONTWRITEBYTECODE="1")
    try:
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-p",
                "no:cacheprovider",
                "-q",
                "--tb=no",
                "-rf",
                *tests,
            ],
            cwd=mutants_dir,
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=RUN_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return []
    found = (FAILED_LINE.match(line) for line in completed.stdout.splitlines())
    return [match.group(1) for match in found if match]


def attribute(mutants_dir: Path, jobs: int) -> dict[str, set[str]]:
    """Attribute every killed mutant to the tests that actually kill it.

    A killed mutant whose rerun produces no failing node id is dropped: the
    kill came from a timeout, a collection error or a fixture error rather
    than from a test's assertion, and counting it would make the covering
    tests read as killing nothing.

    Args:
        mutants_dir: The `mutants/` tree a mutmut run produced.
        jobs: How many pytest subprocesses to keep in flight.

    Returns:
        Each test node id mapped to the mutant keys it kills. Every test the
        stats pass names is a key, including those that kill nothing.
    """
    by_function = covering_tests(mutants_dir)
    kills_by_test: dict[str, set[str]] = {
        test: set() for tests in by_function.values() for test in tests
    }
    work = [(key, by_function.get(_function_of(key), [])) for key in killed_mutants(mutants_dir)]
    work = [(key, tests) for key, tests in work if tests]
    dropped = 0
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        runs = pool.map(lambda item: failing_tests(mutants_dir, *item), work)
        for done, ((key, _), failures) in enumerate(zip(work, runs, strict=True), start=1):
            if done % 100 == 0:
                print(f"  {done}/{len(work)}", flush=True)
            if not failures:
                dropped += 1
                continue
            for test in failures:
                kills_by_test.setdefault(test, set()).add(key)
    print(f"attributed {len(work) - dropped} killed mutants, dropped {dropped} unattributable")
    return kills_by_test


def _report(kills_by_test: Mapping[str, AbstractSet[str]]) -> None:
    """Print the two candidate lists to stdout."""
    zero = zero_kill_tests(kills_by_test)
    subsumed = subsumed_tests(kills_by_test)
    print(f"\n== {len(zero)} tests kill nothing ==")
    for test in zero:
        print(f"  {test}")
    print(f"\n== {len(subsumed)} tests covered by another test ==")
    for test, subsumer in subsumed:
        print(f"  {test}\n      covered by {subsumer}")


def main(argv: Sequence[str]) -> int:
    """Run the attribution over a mutmut corpus and print the two reports.

    Args:
        argv: Command-line arguments after the program name.

    Returns:
        A process exit status; 0 when the corpus was read and reported.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mutants", type=Path, default=Path("mutants"))
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    args = parser.parse_args(argv)
    kills_by_test = attribute(args.mutants, args.jobs)
    _report(kills_by_test)
    out = args.mutants / "attribution.json"
    out.write_text(
        json.dumps({test: sorted(kills) for test, kills in kills_by_test.items()}, indent=2),
        encoding="utf-8",
    )
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
