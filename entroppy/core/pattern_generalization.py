"""Pattern generalization for typo corrections."""

from typing import TYPE_CHECKING, Callable

from entroppy.core.boundaries import BoundaryType
from entroppy.core.patterns.extraction.parallel import extract_patterns_parallel
from entroppy.core.patterns.logging import is_debug_pattern
from entroppy.core.patterns.validation import (
    build_validation_indexes,
    extract_and_merge_patterns,
    extract_debug_typos,
    run_parallel_validation,
    run_single_threaded_validation,
)
from entroppy.core.types import Correction, MatchDirection

if TYPE_CHECKING:
    from entroppy.core.config import Config
    from entroppy.resolution.state import DictionaryState
    from entroppy.utils.debug import DebugTypoMatcher


def _extract_debug_typos_sets(
    debug_typo_matcher: "DebugTypoMatcher | None",
) -> tuple[set[str], set[str]]:
    """Extract debug typos into exact and wildcard sets."""
    debug_typos_result = extract_debug_typos(debug_typo_matcher)
    if debug_typos_result is not None:
        exact, wildcard = debug_typos_result
        return exact, wildcard
    return set(), set()


def _filter_graveyard_patterns(
    patterns_to_validate: dict,
    is_in_graveyard: Callable[[str, str, BoundaryType], bool] | None,
    debug_typo_matcher: "DebugTypoMatcher | None",
    verbose: bool,
) -> dict:
    """Filter out patterns already in graveyard to prevent infinite loops."""
    if is_in_graveyard is None:
        return patterns_to_validate

    filtered_patterns = {}
    skipped_count = 0
    for (typo, word, boundary), occurrences in patterns_to_validate.items():
        if is_in_graveyard(typo, word, boundary):
            skipped_count += 1
            if debug_typo_matcher and is_debug_pattern(typo, occurrences, debug_typo_matcher):
                # pylint: disable=logging-fstring-interpolation
                print(
                    f"[GRAVEYARD FILTER] Skipping pattern already in graveyard: "
                    f"'{typo}' → '{word}' ({boundary.value})"
                )
        else:
            filtered_patterns[(typo, word, boundary)] = occurrences

    if skipped_count > 0 and verbose:
        print(f"Filtered {skipped_count} patterns already in graveyard")

    return filtered_patterns


def _run_validation(
    patterns_to_validate: dict,
    validation_set: set[str],
    source_words: set[str],
    match_direction: MatchDirection,
    min_typo_length: int,
    debug_words: set[str],
    corrections: list[Correction],
    indexes,
    debug_typo_matcher: "DebugTypoMatcher | None",
    jobs: int,
    verbose: bool,
    state: "DictionaryState | None" = None,
) -> tuple[
    list[Correction],
    set[Correction],
    dict[Correction, list[Correction]],
    list[tuple[str, str, BoundaryType, str]],
]:
    """Run validation using parallel or single-threaded approach."""
    if jobs > 1 and len(patterns_to_validate) > 10:
        return run_parallel_validation(
            patterns_to_validate,
            validation_set,
            source_words,
            match_direction,
            min_typo_length,
            debug_words,
            corrections,
            jobs,
            verbose,
            debug_typo_matcher,
            state,
        )
    # pylint: disable=duplicate-code
    # This parameter list duplication with batch_processor is expected and acceptable.
    # Both locations call the same validation function with the same parameter order.
    # The similarity is inherent to the validation API design, not actual logic duplication.
    return run_single_threaded_validation(
        patterns_to_validate,
        min_typo_length,
        validation_set,
        source_words,
        match_direction,
        corrections,
        indexes,
        debug_words,
        debug_typo_matcher,
        verbose,
        state,
    )


def _generalize_patterns_parallel(
    corrections: list[Correction],
    is_in_graveyard: Callable[[str, str, BoundaryType], bool] | None,
    verbose: bool,
    state: "DictionaryState",
    config: "Config",
) -> dict:
    """Run pattern extraction in parallel."""
    suffix_patterns, suffix_worker_states = extract_patterns_parallel(
        corrections, True, config, is_in_graveyard, verbose
    )
    for worker_state in suffix_worker_states:
        state.merge(worker_state)

    prefix_patterns, prefix_worker_states = extract_patterns_parallel(
        corrections, False, config, is_in_graveyard, verbose
    )
    for worker_state in prefix_worker_states:
        state.merge(worker_state)

    found_patterns = suffix_patterns
    for key, value in prefix_patterns.items():
        if key not in found_patterns:
            found_patterns[key] = []
        found_patterns[key].extend(value)
    return found_patterns


def _generalize_patterns_single_threaded(
    corrections: list[Correction],
    debug_typos_exact: set[str],
    debug_typos_wildcard: set[str],
    verbose: bool,
    is_in_graveyard: Callable[[str, str, BoundaryType], bool] | None,
    pattern_cache: dict[
        tuple[str, str, BoundaryType, bool], list[tuple[str, str, BoundaryType, int]]
    ]
    | None,
    state: "DictionaryState" | None,
) -> dict:
    """Run pattern extraction in a single thread."""
    return extract_and_merge_patterns(
        corrections,
        debug_typos_exact,
        debug_typos_wildcard,
        verbose,
        is_in_graveyard,
        pattern_cache,
        state,
    )


def generalize_patterns(
    corrections: list[Correction],
    validation_set: set[str],
    source_words: set[str],
    min_typo_length: int,
    match_direction: MatchDirection,
    verbose: bool = False,
    debug_words: set[str] | None = None,
    debug_typo_matcher: "DebugTypoMatcher | None" = None,
    jobs: int = 1,
    is_in_graveyard: Callable[[str, str, BoundaryType], bool] | None = None,
    pattern_cache: (
        dict[
            tuple[str, str, BoundaryType, bool],
            list[tuple[str, str, BoundaryType, int]],
        ]
        | None
    ) = None,
    state: "DictionaryState | None" = None,
) -> tuple[
    list[Correction],
    set[Correction],
    dict[Correction, list[Correction]],
    list[tuple[str, str, BoundaryType, str]],
]:
    """Find repeated patterns, create generalized rules, and return corrections to be removed."""
    if debug_words is None:
        debug_words = set()

    indexes = build_validation_indexes(validation_set, source_words, match_direction, corrections)

    debug_typos_exact, debug_typos_wildcard = _extract_debug_typos_sets(debug_typo_matcher)

    if jobs > 1 and state and state.config:
        found_patterns = _generalize_patterns_parallel(
            corrections, is_in_graveyard, verbose, state, state.config
        )
    else:
        found_patterns = _generalize_patterns_single_threaded(
            corrections,
            debug_typos_exact,
            debug_typos_wildcard,
            verbose,
            is_in_graveyard,
            pattern_cache,
            state,
        )

    patterns_to_validate = {k: v for k, v in found_patterns.items() if len(v) >= 2}

    patterns_to_validate = {
        (typo, word, boundary): occurrences
        for (typo, word, boundary), occurrences in patterns_to_validate.items()
        if len(typo) >= min_typo_length
    }

    patterns_to_validate = _filter_graveyard_patterns(
        patterns_to_validate, is_in_graveyard, debug_typo_matcher, verbose
    )

    return _run_validation(
        patterns_to_validate,
        validation_set,
        source_words,
        match_direction,
        min_typo_length,
        debug_words,
        corrections,
        indexes,
        debug_typo_matcher,
        jobs,
        verbose,
        state,
    )
