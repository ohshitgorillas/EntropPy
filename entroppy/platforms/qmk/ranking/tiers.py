"""Tier separation for QMK ranking."""

from typing import TYPE_CHECKING

from entroppy.core import Correction
from entroppy.core.boundaries import BoundaryType
from entroppy.platforms.qmk.qmk_logging import log_separation_by_type
from entroppy.resolution.state_debug import is_debug_target
from entroppy.resolution.state_types import DebugTraceEntry

if TYPE_CHECKING:
    from entroppy.resolution.state import DictionaryState
    from entroppy.utils.debug import DebugTypoMatcher


def _build_pattern_sets(
    patterns: list[Correction], pattern_replacements: dict[Correction, list[Correction]]
) -> tuple[set[tuple[str, str]], set[tuple[str, str]]]:
    """Build pattern sets for caching.

    Args:
        patterns: List of pattern corrections
        pattern_replacements: Dictionary mapping patterns to their replacements

    Returns:
        Tuple of (pattern_typos, replaced_by_patterns) sets
    """
    pattern_typos = {(p[0], p[1]) for p in patterns}

    replaced_by_patterns = set()
    for pattern in patterns:
        pattern_key = (pattern[0], pattern[1], pattern[2])
        if pattern_key in pattern_replacements:
            for replaced in pattern_replacements[pattern_key]:
                replaced_by_patterns.add((replaced[0], replaced[1]))

    return pattern_typos, replaced_by_patterns


def _build_replaced_by_patterns(
    patterns: list[Correction],
    pattern_replacements: dict[Correction, list[Correction]],
) -> set[tuple[str, str]]:
    """Build set of (typo, word) tuples replaced by patterns."""
    replaced_by_patterns = set()
    for pattern in patterns:
        pattern_key = (pattern[0], pattern[1], pattern[2])
        if pattern_key in pattern_replacements:
            for replaced in pattern_replacements[pattern_key]:
                replaced_by_patterns.add((replaced[0], replaced[1]))
    return replaced_by_patterns


def _process_user_correction(
    correction: Correction,
    user_corrections: list[Correction],
    debug_words: set[str] | None,
    debug_typo_matcher: "DebugTypoMatcher | None",
) -> None:
    """Process a user word correction."""
    user_corrections.append(correction)
    log_separation_by_type(
        correction,
        "user word",
        f"Separated as user word (infinite priority, tier 0, "
        f"total user words: {len(user_corrections)})",
        debug_words or set(),
        debug_typo_matcher,
    )


def _process_pattern_correction(
    correction: Correction,
    pattern_corrections: list[Correction],
    debug_words: set[str] | None,
    debug_typo_matcher: "DebugTypoMatcher | None",
) -> None:
    """Process a pattern correction."""
    pattern_corrections.append(correction)
    log_separation_by_type(
        correction,
        "pattern",
        f"Separated as pattern (tier 1, scored by sum of replacement "
        f"frequencies, total patterns: {len(pattern_corrections)})",
        debug_words or set(),
        debug_typo_matcher,
    )


def _process_direct_correction(
    correction: Correction,
    direct_corrections: list[Correction],
    debug_words: set[str] | None,
    debug_typo_matcher: "DebugTypoMatcher | None",
) -> None:
    """Process a direct correction."""
    direct_corrections.append(correction)
    log_separation_by_type(
        correction,
        "direct",
        f"Separated as direct correction (tier 2, scored by word frequency, "
        f"total direct: {len(direct_corrections)})",
        debug_words or set(),
        debug_typo_matcher,
    )


def _log_filtered_correction_debug_trace(
    typo: str,
    word: str,
    boundary: BoundaryType,
    debug_words: set[str],
    debug_typo_matcher: "DebugTypoMatcher | None",
    state: "DictionaryState | None",
) -> None:
    """Add debug trace entry for a filtered correction if it's a debug target.

    Args:
        typo: The typo string
        word: The correct word
        boundary: The boundary type
        debug_words: Set of words to debug
        debug_typo_matcher: Matcher for debug typos
        state: Optional dictionary state for storing structured debug data
    """
    if state and is_debug_target(typo, word, boundary, debug_words, debug_typo_matcher):
        state.debug.debug_trace.append(
            DebugTraceEntry(
                iteration=state.current_iteration,
                pass_name="Stage7",
                action="filtered",
                typo=typo,
                word=word,
                boundary=boundary,
                reason="Replaced by pattern (not included in ranking)",
            )
        )


def separate_by_type(
    corrections: list[Correction],
    patterns: list[Correction],
    pattern_replacements: dict[Correction, list[Correction]],
    user_words: set[str],
    cached_pattern_typos: set[tuple[str, str]] | None = None,
    cached_replaced_by_patterns: set[tuple[str, str]] | None = None,
    debug_words: set[str] | None = None,
    debug_typo_matcher: "DebugTypoMatcher | None" = None,
    state: "DictionaryState | None" = None,
) -> tuple[list[Correction], list[Correction], list[Correction]]:
    """Separate corrections into user words, patterns, and direct corrections.

    Args:
        corrections: List of corrections to separate
        patterns: List of pattern corrections
        pattern_replacements: Dictionary mapping patterns to their replacements
        user_words: Set of user-defined words
        cached_pattern_typos: Optional cached set of (typo, word) tuples for patterns
        cached_replaced_by_patterns: Optional cached set of (typo, word) tuples replaced by patterns
        debug_words: Set of words to debug (exact matches)
        debug_typo_matcher: Matcher for debug typos (with wildcards/boundaries)
        state: Optional dictionary state for storing structured debug data

    Returns:
        Tuple of (user_corrections, pattern_corrections, direct_corrections)
    """
    user_corrections: list[Correction] = []
    pattern_corrections: list[Correction] = []
    direct_corrections: list[Correction] = []

    # Use cached sets if provided, otherwise build them
    pattern_typos = (
        cached_pattern_typos
        if cached_pattern_typos is not None
        else {(p[0], p[1]) for p in patterns}
    )

    replaced_by_patterns = (
        cached_replaced_by_patterns
        if cached_replaced_by_patterns is not None
        else _build_replaced_by_patterns(patterns, pattern_replacements)
    )

    for typo, word, boundary in corrections:
        correction = (typo, word, boundary)

        if word in user_words:
            _process_user_correction(correction, user_corrections, debug_words, debug_typo_matcher)
        elif (typo, word) in pattern_typos:
            _process_pattern_correction(
                correction, pattern_corrections, debug_words, debug_typo_matcher
            )
        elif (typo, word) not in replaced_by_patterns:
            _process_direct_correction(
                correction, direct_corrections, debug_words, debug_typo_matcher
            )
        else:
            # Correction was replaced by a pattern
            log_separation_by_type(
                correction,
                "replaced",
                "Separated - replaced by pattern (not included in ranking)",
                debug_words or set(),
                debug_typo_matcher,
            )
            # Add debug trace entry if this is a debug target
            _log_filtered_correction_debug_trace(
                typo, word, boundary, debug_words or set(), debug_typo_matcher, state
            )

    return user_corrections, pattern_corrections, direct_corrections
