"""Dictionary state management for the iterative solver."""

from collections import defaultdict
import time
from typing import TYPE_CHECKING

from entroppy.core.boundaries import BoundaryType
from entroppy.core.types import Correction
from entroppy.resolution.history import (
    CorrectionHistoryEntry,
    GraveyardHistoryEntry,
    PatternHistoryEntry,
    RejectionReason,
)
from entroppy.resolution.state_caching import StateCaching
from entroppy.resolution.state_debug import is_debug_target
from entroppy.resolution.state_types import DebugTraceEntry, GraveyardEntry
from entroppy.utils.debug import DebugTypoMatcher, log_if_debug_correction

if TYPE_CHECKING:
    from entroppy.core.config import Config


class _StateDebug:
    """Debug-related state and history tracking."""

    def __init__(
        self,
        debug_words: set[str] | None = None,
        debug_typo_matcher: DebugTypoMatcher | None = None,
        debug_graveyard: bool = False,
        debug_patterns: bool = False,
        debug_corrections: bool = False,
    ) -> None:
        """Initialize debug state."""
        self.debug_words = debug_words or set()
        self.debug_typo_matcher = debug_typo_matcher
        self.debug_trace: list[DebugTraceEntry] = []
        self.debug_messages: list[str] = []

        # Structured debug data for reports
        self.pattern_extractions: list = []
        self.pattern_validations: list = []
        self.platform_conflicts: list = []
        self.ranking_info: list = []
        self.stage2_word_events: list = []

        # Debug flags for comprehensive history tracking
        self.debug_graveyard = debug_graveyard
        self.debug_patterns = debug_patterns
        self.debug_corrections = debug_corrections

        # History tracking
        self.graveyard_history: list[GraveyardHistoryEntry] = []
        self.pattern_history: list[PatternHistoryEntry] = []
        self.correction_history: list[CorrectionHistoryEntry] = []


class DictionaryState:
    """Central state manager for the iterative solver."""

    def __init__(
        self,
        raw_typo_map: dict[str, list[str]],
        config: "Config | None" = None,
        debug_words: set[str] | None = None,
        debug_typo_matcher: DebugTypoMatcher | None = None,
        debug_graveyard: bool = False,
        debug_patterns: bool = False,
        debug_corrections: bool = False,
    ) -> None:
        """Initialize the dictionary state."""
        self.raw_typo_map = raw_typo_map
        self.config = config
        self.active_corrections: set[Correction] = set()
        self.active_patterns: set[Correction] = set()
        self.graveyard: dict[tuple[str, str, BoundaryType], GraveyardEntry] = {}
        self.is_dirty = True
        self.current_iteration = 0

        self.debug = _StateDebug(
            debug_words,
            debug_typo_matcher,
            debug_graveyard,
            debug_patterns,
            debug_corrections,
        )

        self._coverage_map: dict[str, set[Correction]] = defaultdict(set)
        self.pattern_replacements: dict[Correction, list[Correction]] = {}
        self._formatted_cache: dict[Correction, str] = {}
        self.caching = StateCaching()

    def is_in_graveyard(self, typo: str, word: str, boundary: BoundaryType) -> bool:
        """Check if a correction is in the graveyard."""
        return (typo, word, boundary) in self.graveyard

    def is_rejected_for_platform_constraint(self, typo: str, word: str) -> bool:
        """Check if a typo+word was rejected for platform constraints."""
        for (g_typo, g_word, _), entry in self.graveyard.items():
            if (
                g_typo == typo
                and g_word == word
                and entry.reason == RejectionReason.PLATFORM_CONSTRAINT
            ):
                return True
        return False

    def add_to_graveyard(
        self,
        typo: str,
        word: str,
        boundary: BoundaryType,
        reason: RejectionReason,
        blocker: str | None = None,
        pass_name: str = "unknown",
    ) -> None:
        """Add a correction to the graveyard."""
        entry = GraveyardEntry(
            typo=typo,
            word=word,
            boundary=boundary,
            reason=reason,
            blocker=blocker,
            iteration=self.current_iteration,
        )
        self.graveyard[(typo, word, boundary)] = entry

        if self.debug.debug_graveyard:
            self.debug.graveyard_history.append(
                GraveyardHistoryEntry(
                    iteration=self.current_iteration,
                    pass_name=pass_name,
                    typo=typo,
                    word=word,
                    boundary=boundary,
                    reason=reason,
                    blocker=blocker,
                    timestamp=time.time(),
                )
            )

        if is_debug_target(
            typo, word, boundary, self.debug.debug_words, self.debug.debug_typo_matcher
        ):
            self.debug.debug_trace.append(
                DebugTraceEntry(
                    iteration=self.current_iteration,
                    pass_name=pass_name,
                    action="rejected",
                    typo=typo,
                    word=word,
                    boundary=boundary,
                    reason=f"{reason.value}: {blocker}" if blocker else reason.value,
                )
            )

    def add_correction(self, typo: str, word: str, boundary: BoundaryType, pass_name: str) -> bool:
        """Add a correction to the active set."""
        correction = (typo, word, boundary)
        if correction in self.active_corrections:
            return False

        self.active_corrections.add(correction)
        self._coverage_map[typo].add(correction)
        self.is_dirty = True
        self.caching.get_uncovered_typos().discard(typo)
        self.caching.invalidate_pattern_coverage_for_typo(typo)

        if self.debug.debug_corrections:
            self.debug.correction_history.append(
                CorrectionHistoryEntry(
                    iteration=self.current_iteration,
                    pass_name=pass_name,
                    action="added",
                    typo=typo,
                    word=word,
                    boundary=boundary,
                    reason=None,
                    timestamp=time.time(),
                )
            )

        if is_debug_target(
            typo, word, boundary, self.debug.debug_words, self.debug.debug_typo_matcher
        ):
            self.debug.debug_trace.append(
                DebugTraceEntry(
                    iteration=self.current_iteration,
                    pass_name=pass_name,
                    action="added",
                    typo=typo,
                    word=word,
                    boundary=boundary,
                )
            )
            stage = {"CandidateSelection": "Stage 3"}.get(pass_name, "")
            if stage:
                log_if_debug_correction(
                    correction,
                    f"Added correction (boundary: {boundary.value})",
                    self.debug.debug_words,
                    self.debug.debug_typo_matcher,
                    stage,
                )
        return True

    def remove_correction(
        self,
        typo: str,
        word: str,
        boundary: BoundaryType,
        pass_name: str,
        reason: str | None = None,
    ) -> bool:
        """Remove a correction from the active set."""
        correction = (typo, word, boundary)
        if correction not in self.active_corrections:
            return False

        self.active_corrections.remove(correction)
        self._coverage_map[typo].discard(correction)
        self.is_dirty = True
        if not self._coverage_map.get(typo) and not self.caching.is_typo_covered_by_pattern(
            typo, self.active_patterns
        ):
            self.caching.get_uncovered_typos().add(typo)
        self.caching.invalidate_pattern_coverage_for_typo(typo)

        if self.debug.debug_corrections:
            # pylint: disable=duplicate-code
            # This dataclass field assignment pattern is duplicated in state_history module.
            # The similarity is inherent to creating history entries with the same fields.
            # Extracting this would require generic factories that add complexity without benefit.
            self.debug.correction_history.append(
                CorrectionHistoryEntry(
                    iteration=self.current_iteration,
                    pass_name=pass_name,
                    action="removed",
                    typo=typo,
                    word=word,
                    boundary=boundary,
                    reason=reason,
                    timestamp=time.time(),
                )
            )

        if is_debug_target(
            typo, word, boundary, self.debug.debug_words, self.debug.debug_typo_matcher
        ):
            self.debug.debug_trace.append(
                DebugTraceEntry(
                    iteration=self.current_iteration,
                    pass_name=pass_name,
                    action="removed",
                    typo=typo,
                    word=word,
                    boundary=boundary,
                    reason=reason,
                )
            )
        return True

    def add_pattern(self, typo: str, word: str, boundary: BoundaryType, pass_name: str) -> bool:
        """Add a pattern to the active set."""
        pattern = (typo, word, boundary)
        if pattern in self.active_patterns:
            return False

        self.active_patterns.add(pattern)
        self.is_dirty = True
        self.caching.invalidate_pattern_coverage_cache()

        if self.debug.debug_patterns:
            self.debug.pattern_history.append(
                PatternHistoryEntry(
                    iteration=self.current_iteration,
                    pass_name=pass_name,
                    action="added",
                    typo=typo,
                    word=word,
                    boundary=boundary,
                    reason=None,
                    timestamp=time.time(),
                )
            )

        if is_debug_target(
            typo, word, boundary, self.debug.debug_words, self.debug.debug_typo_matcher
        ):
            self.debug.debug_trace.append(
                DebugTraceEntry(
                    iteration=self.current_iteration,
                    pass_name=pass_name,
                    action="added_pattern",
                    typo=typo,
                    word=word,
                    boundary=boundary,
                )
            )
        return True

    def remove_pattern(
        self,
        typo: str,
        word: str,
        boundary: BoundaryType,
        pass_name: str,
        reason: str | None = None,
    ) -> bool:
        """Remove a pattern from the active set."""
        pattern = (typo, word, boundary)
        if pattern not in self.active_patterns:
            return False

        self.active_patterns.remove(pattern)
        self.is_dirty = True
        self.caching.invalidate_pattern_coverage_cache()

        if self.debug.debug_patterns:
            # pylint: disable=duplicate-code
            # This dataclass field assignment pattern is duplicated in state_history module.
            # The similarity is inherent to creating history entries with the same fields.
            # Extracting this would require generic factories that add complexity without benefit.
            self.debug.pattern_history.append(
                PatternHistoryEntry(
                    iteration=self.current_iteration,
                    pass_name=pass_name,
                    action="removed",
                    typo=typo,
                    word=word,
                    boundary=boundary,
                    reason=reason,
                    timestamp=time.time(),
                )
            )

        if is_debug_target(
            typo, word, boundary, self.debug.debug_words, self.debug.debug_typo_matcher
        ):
            self.debug.debug_trace.append(
                DebugTraceEntry(
                    iteration=self.current_iteration,
                    pass_name=pass_name,
                    action="removed_pattern",
                    typo=typo,
                    word=word,
                    boundary=boundary,
                    reason=reason,
                )
            )
        return True

    def is_typo_covered(self, typo: str) -> bool:
        """Check if a raw typo is covered."""
        return self.caching.is_typo_covered(typo, self._coverage_map, self.active_patterns)

    def get_formatted_cache(self) -> dict[Correction, str]:
        """Get the formatted correction cache."""
        return self._formatted_cache

    def clear_dirty_flag(self) -> None:
        """Mark the state as clean."""
        self.is_dirty = False

    def start_iteration(self) -> None:
        """Mark the start of a new iteration."""
        self.current_iteration += 1
        self.clear_dirty_flag()
        self.caching.clear_false_trigger_cache()

    def merge(self, other: "DictionaryState") -> None:
        """Merge another DictionaryState object into this one."""
        self.debug.pattern_extractions.extend(other.debug.pattern_extractions)
        self.debug.pattern_validations.extend(other.debug.pattern_validations)
        self.debug.platform_conflicts.extend(other.debug.platform_conflicts)
        self.debug.stage2_word_events.extend(other.debug.stage2_word_events)
