"""Unit tests for word processing behavior.

Tests verify word processing logic that generates corrections from typos with all
filtering applied. Each test has a single assertion and focuses on behavior.
"""

from unittest.mock import patch

from entroppy.resolution.word_processing import process_word
from entroppy.resolution.word_processing_logging import add_debug_message


class TestProcessWordGeneratesCorrections:
    """Test process_word generates corrections from typos."""

    def test_returns_empty_list_when_no_valid_typos(self) -> None:
        """When all typos are filtered, returns empty corrections list."""
        word = "a"
        validation_set = {"a", "aa"}  # Word and all generated typos in validation set
        source_words = set()
        typo_freq_threshold = 0.0
        adj_letters_map = None
        exclusions = set()

        corrections, _ = process_word(
            word,
            validation_set,
            source_words,
            typo_freq_threshold,
            adj_letters_map,
            exclusions,
        )

        assert not corrections


class TestProcessWordFiltersSourceWords:
    """Test process_word filters typos that are source words."""

    def test_filters_typo_that_is_source_word(self) -> None:
        """When typo is in source words, it is filtered out."""
        word = "test"
        validation_set = set()
        source_words = {"tset"}  # Typo is a source word
        typo_freq_threshold = 0.0
        adj_letters_map = None
        exclusions = set()
        with patch("entroppy.utils.helpers.cached_word_frequency", return_value=0.0):
            corrections, _ = process_word(
                word,
                validation_set,
                source_words,
                typo_freq_threshold,
                adj_letters_map,
                exclusions,
            )

        typos = [typo for typo, _ in corrections]
        assert "tset" not in typos


class TestProcessWordFiltersValidationWords:
    """Test process_word filters typos that are validation words."""

    def test_filters_typo_that_is_validation_word(self) -> None:
        """When typo is in validation set, it is filtered out."""
        word = "test"
        validation_set = {"tset"}  # Typo is a validation word
        source_words = set()
        typo_freq_threshold = 0.0
        adj_letters_map = None
        exclusions = set()

        corrections, _ = process_word(
            word,
            validation_set,
            source_words,
            typo_freq_threshold,
            adj_letters_map,
            exclusions,
        )

        typos = [typo for typo, _ in corrections]
        assert "tset" not in typos


class TestProcessWordAppliesFrequencyThreshold:
    """Test process_word applies frequency threshold."""

    def test_skips_frequency_check_when_threshold_is_zero(self) -> None:
        """When threshold is zero, frequency check is skipped."""
        word = "test"
        validation_set = set()
        source_words = set()
        typo_freq_threshold = 0.0  # Zero threshold
        adj_letters_map = None
        exclusions = set()

        with patch("entroppy.utils.helpers.cached_word_frequency") as mock_freq:
            process_word(
                word,
                validation_set,
                source_words,
                typo_freq_threshold,
                adj_letters_map,
                exclusions,
            )

        # Frequency should not be called when threshold is 0.0
        assert mock_freq.call_count == 0


class TestProcessWordReturnsDebugMessages:
    """Test process_word returns debug messages for debug words and typos."""

    def test_returns_debug_message_for_debug_word(self) -> None:
        """When word is in debug words, debug message is returned."""
        word = "test"
        validation_set = set()
        source_words = set()
        typo_freq_threshold = 0.0
        adj_letters_map = None
        exclusions = set()
        debug_words = frozenset({"test"})

        with patch("entroppy.utils.helpers.cached_word_frequency", return_value=0.0):
            _, debug_messages = process_word(
                word,
                validation_set,
                source_words,
                typo_freq_threshold,
                adj_letters_map,
                exclusions,
                debug_words=debug_words,
            )

        assert any("DEBUG WORD: 'test'" in msg for msg in debug_messages)

    def test_returns_no_debug_messages_when_not_debugging(self) -> None:
        """When word and typo are not being debugged, no debug messages returned."""
        word = "test"
        validation_set = set()
        source_words = set()
        typo_freq_threshold = 0.0
        adj_letters_map = None
        exclusions = set()

        with patch("entroppy.utils.helpers.cached_word_frequency", return_value=0.0):
            _, debug_messages = process_word(
                word,
                validation_set,
                source_words,
                typo_freq_threshold,
                adj_letters_map,
                exclusions,
            )

        # No debug messages when not debugging
        assert not debug_messages


class TestProcessWordSkipsEqualTypos:
    """Test process_word skips typos equal to word."""

    def test_skips_typo_equal_to_word(self) -> None:
        """When typo equals word exactly, it is skipped."""
        word = "test"
        validation_set = set()
        source_words = set()
        typo_freq_threshold = 0.0
        adj_letters_map = None
        exclusions = set()
        with patch("entroppy.utils.helpers.cached_word_frequency", return_value=0.0):
            corrections, _ = process_word(
                word,
                validation_set,
                source_words,
                typo_freq_threshold,
                adj_letters_map,
                exclusions,
            )

        # Word itself should not appear as a typo
        typos = [typo for typo, _ in corrections]
        assert word not in typos


class TestAddDebugMessage:
    """Test _add_debug_message behavior."""

    def test_adds_message_when_word_is_debugged(self) -> None:
        """When word is being debugged, message is added to list."""
        debug_messages = []
        is_debug = True
        typo_debug_check = False
        word = "test"
        typo = "tset"
        message_word = "Test message"
        message_typo = "Typo message"

        add_debug_message(
            debug_messages,
            is_debug,
            typo_debug_check,
            word,
            typo,
            message_word,
            message_typo,
        )

        assert "DEBUG WORD: 'test'" in debug_messages[0]

    def test_adds_message_when_typo_is_debugged(self) -> None:
        """When typo is being debugged, message is added to list."""
        debug_messages = []
        is_debug = False
        typo_debug_check = True
        word = "test"
        typo = "tset"
        message_word = "Test message"
        message_typo = "Typo message"

        add_debug_message(
            debug_messages,
            is_debug,
            typo_debug_check,
            word,
            typo,
            message_word,
            message_typo,
        )

        assert "DEBUG TYPO: 'tset'" in debug_messages[0]

    def test_adds_two_messages_when_both_debugged(self) -> None:
        """When both word and typo are debugged, two messages are added."""
        debug_messages = []
        is_debug = True
        typo_debug_check = True
        word = "test"
        typo = "tset"
        message_word = "Test message"
        message_typo = "Typo message"

        add_debug_message(
            debug_messages,
            is_debug,
            typo_debug_check,
            word,
            typo,
            message_word,
            message_typo,
        )

        assert len(debug_messages) == 2

    def test_includes_word_message_when_both_debugged(self) -> None:
        """When both word and typo are debugged, word message is included."""
        debug_messages = []
        is_debug = True
        typo_debug_check = True
        word = "test"
        typo = "tset"
        message_word = "Test message"
        message_typo = "Typo message"

        add_debug_message(
            debug_messages,
            is_debug,
            typo_debug_check,
            word,
            typo,
            message_word,
            message_typo,
        )

        assert any("DEBUG WORD: 'test'" in msg for msg in debug_messages)

    def test_includes_typo_message_when_both_debugged(self) -> None:
        """When both word and typo are debugged, typo message is included."""
        debug_messages = []
        is_debug = True
        typo_debug_check = True
        word = "test"
        typo = "tset"
        message_word = "Test message"
        message_typo = "Typo message"

        add_debug_message(
            debug_messages,
            is_debug,
            typo_debug_check,
            word,
            typo,
            message_word,
            message_typo,
        )

        assert any("DEBUG TYPO: 'tset'" in msg for msg in debug_messages)

    def test_adds_no_message_when_neither_debugged(self) -> None:
        """When neither word nor typo is debugged, no message is added."""
        debug_messages = []
        is_debug = False
        typo_debug_check = False
        word = "test"
        typo = "tset"
        message_word = "Test message"
        message_typo = "Typo message"

        add_debug_message(
            debug_messages,
            is_debug,
            typo_debug_check,
            word,
            typo,
            message_word,
            message_typo,
        )

        assert len(debug_messages) == 0

    def test_message_includes_stage_prefix(self) -> None:
        """When message is added, it includes Stage 2 prefix."""
        debug_messages = []
        is_debug = True
        typo_debug_check = False
        word = "test"
        typo = "tset"
        message_word = "Test message"
        message_typo = "Typo message"

        add_debug_message(
            debug_messages,
            is_debug,
            typo_debug_check,
            word,
            typo,
            message_word,
            message_typo,
        )

        assert any("[Stage 2]" in msg for msg in debug_messages)


class TestProcessWordPreventsDroppingValidSuffixes:
    """Test process_word prevents dropping valid suffixes.

    These tests verify that the program guards against corrections that would drop
    legitimate grammatical suffixes. The guard checks:
    - Does the typo end in 's', 'd', 'r', or 'y'?
    - If 'd' or 'r', is the second-to-last letter 'e'? (for '-ed' or '-er')
    - If 'r', is the second-to-last letter 'o'? (for '-or')
    - Does the typo -> correction drop the last letter?
    If all conditions are met, the correction is filtered.

    Examples of bad corrections that should be filtered:
    - keyboards -> keyboard (drops 's')
    - depreciated -> depreciate (drops 'ed')
    - typer -> type (drops 'er')
    - happy -> happ (drops 'y')
    """

    def test_filters_typo_that_drops_final_s_suffix(self) -> None:
        """Guard filters typo ending in 's' when correction would drop 's'."""
        word = "keyboard"
        validation_set = set()
        source_words = set()
        typo_freq_threshold = 0.0
        adj_letters_map = {"d": "s"}
        exclusions = set()

        corrections, _ = process_word(
            word,
            validation_set,
            source_words,
            typo_freq_threshold,
            adj_letters_map,
            exclusions,
        )

        typos = [typo for typo, _ in corrections]
        assert "keyboards" not in typos

    def test_filters_typo_that_drops_final_ed_suffix(self) -> None:
        """Guard filters typo ending in 'ed' when correction would drop 'ed'."""
        word = "depreciate"
        validation_set = set()
        source_words = set()
        typo_freq_threshold = 0.0
        adj_letters_map = {"e": "d"}
        exclusions = set()

        corrections, _ = process_word(
            word,
            validation_set,
            source_words,
            typo_freq_threshold,
            adj_letters_map,
            exclusions,
        )

        typos = [typo for typo, _ in corrections]
        assert "depreciated" not in typos

    def test_filters_typo_that_drops_final_er_suffix(self) -> None:
        """Guard filters typo ending in 'er' when correction would drop 'er'."""
        word = "type"
        validation_set = set()
        source_words = set()
        typo_freq_threshold = 0.0
        adj_letters_map = {"e": "r"}
        exclusions = set()

        corrections, _ = process_word(
            word,
            validation_set,
            source_words,
            typo_freq_threshold,
            adj_letters_map,
            exclusions,
        )

        typos = [typo for typo, _ in corrections]
        assert "typer" not in typos

    def test_filters_typo_that_drops_final_y_suffix(self) -> None:
        """Guard filters typo ending in 'y' when correction would drop 'y'."""
        word = "luck"
        validation_set = set()
        source_words = set()
        typo_freq_threshold = 0.0
        adj_letters_map = {"k": "y"}
        exclusions = set()

        corrections, _ = process_word(
            word,
            validation_set,
            source_words,
            typo_freq_threshold,
            adj_letters_map,
            exclusions,
        )

        typos = [typo for typo, _ in corrections]
        assert "lucky" not in typos


class TestProcessWordPreventsSwappingDAndSAtEnd:
    """Test process_word prevents swapping final 'd' and 's' (same-length substitution).

    Guards against conflating contractions: 'd = would/had (it'd, he'd),
    's = is/has (it's, he's). Both d->s and s->d at word end are filtered.
    """

    def test_filters_typo_d_to_s_at_end(self) -> None:
        """Guard filters typo it'd when correction would be it's (d->s at end)."""
        word = "it's"
        validation_set = set()
        source_words = set()
        typo_freq_threshold = 0.0
        adj_letters_map = {"s": "d"}
        exclusions = set()

        corrections, _ = process_word(
            word,
            validation_set,
            source_words,
            typo_freq_threshold,
            adj_letters_map,
            exclusions,
        )

        typos = [typo for typo, _ in corrections]
        assert "it'd" not in typos

    def test_filters_typo_s_to_d_at_end(self) -> None:
        """Guard filters typo it's when correction would be it'd (s->d at end)."""
        word = "it'd"
        validation_set = set()
        source_words = set()
        typo_freq_threshold = 0.0
        adj_letters_map = {"d": "s"}
        exclusions = set()

        corrections, _ = process_word(
            word,
            validation_set,
            source_words,
            typo_freq_threshold,
            adj_letters_map,
            exclusions,
        )

        typos = [typo for typo, _ in corrections]
        assert "it's" not in typos
