# Debug Report Missing Information Analysis

**Date:** 2025-12-12
**Report Type:** Issue Analysis
**Status:** Investigation Complete

---

## Executive Summary

Debug typo reports are missing significant amounts of logged information that appears in the debug log files. The issue affects platform conflicts, stage events (Stage 4, 6, 7), and related typo information.

---

## Problem Statement

When generating debug typo reports (e.g., `debug_typo_hve.txt`), the reports contain only a fraction of the debug information that is logged to the console/log files. Users expect comprehensive visibility into the typo processing lifecycle, but critical information is being filtered out or not collected.

**Example Discrepancy:**
- **Log file shows:** 50+ debug events for "hve" and related typos across multiple stages
- **Report shows:** Only 2 platform conflicts and 1 solver trace entry

---

## Observed Missing Information

### 1. Missing Platform Conflicts

**Observed:**
- Report shows: 2 conflicts (both for "hve")
- Log shows: 4+ conflict events (2 for "hve" + 2 for "ahve")

**Specific Missing Items:**
- Platform conflicts for related typos (e.g., "ahve" conflicts when debugging "hve")
- Conflicts with `iteration=None` or `iteration=0`
- Conflicts logged before `state.start_iteration()` is called

**Location in Code:**
- `entroppy/reports/debug_typos.py:122-133` - `_add_platform_conflicts_to_iterations()`
  - Line 129: `if conflict.typo == typo:` - Filters by exact typo match
  - Line 130: `iteration = conflict.iteration or 0` - Converts None to 0
- `entroppy/reports/debug_report_writers.py:282-283` - Skips iteration 0

### 2. Missing Stage 4 (Pattern Generalization) Events

**Observed:**
- Log shows: 4 occurrences of `[Stage 4] Processing in pattern generalization`
- Report shows: No Stage 4 information

**Root Causes (Confirmed by Tests):**
1. `PatternGeneralizationPass.run()` doesn't pass `state.debug.debug_messages` to `log_if_debug_correction()` (line 97-103)
2. `_build_typo_lifecycle_from_state()` doesn't add `state.debug.debug_messages` to `iter_data.other_messages`

**Test Coverage:** ✅ Tests implemented (see Test Implementation Status section)

### 3. Missing Stage 6 (Platform Constraints) Events

**Observed:**
- Log shows: 5 occurrences of `[Stage 6] Kept - passed platform constraints check`
- Report shows: No Stage 6 information

### 4. Missing Stage 7 (Ranking) Events

**Observed:**
- Log shows: Complete ranking information including:
  - Separation tier information
  - Scoring details
  - Ranking positions
  - Cutoff reasons
- Report shows: No Stage 7 information

**Root Causes (Confirmed by Tests):**
1. `log_ranking_position()` and `log_max_corrections_limit()` call `log_debug_correction()` without passing `state.debug.debug_messages` parameter, so messages are logged but not stored
2. `_build_typo_lifecycle_from_state()` doesn't collect `state.debug.ranking_info` into `lifecycle.stage7_events`

**Test Coverage:** ✅ Tests implemented (see Test Implementation Status section)

---

## Impact Assessment

### Severity: High

**User Impact:**
- Debug reports are incomplete and misleading
- Users cannot rely on reports for debugging
- Must manually parse log files to get complete information
- Defeats the purpose of structured debug reporting

**Data Loss:**
- Estimated 70-80% of logged debug information is missing from reports
- Critical decision points (Stage 4, 6, 7) are invisible in reports

**Testing Impact:**
- Current tests verify data is stored but not that it appears in reports
- Tests don't catch iteration filtering issues
- Tests don't verify completeness of report output

---

## Testing Gaps

### Current Test Coverage

**What Tests Cover:**
- ✅ Platform conflicts are stored in `state.debug.platform_conflicts`
- ✅ Conflicts with `iteration=1` appear in reports (when manually created)
- ✅ Report structure includes platform conflicts section

**What Tests Don't Cover:**
- ✅ Stage 4 events appearing in reports (tests added - see below)
- ✅ Stage 6 events appearing in reports (test added - see below)
- ✅ Stage 7 events appearing in reports (tests added - see below)
- ✅ Conflicts with `iteration=None` or `iteration=0` being filtered out (tests added - see below)
- ❌ End-to-end report completeness verification
- ✅ Iteration number correctness during actual pipeline execution (tests added - see below)

### Missing Test Scenarios

1. **Iteration Filtering Tests:**
   - ✅ Test that conflicts with `iteration=None` become `0` and are filtered (IMPLEMENTED - see below)
   - ✅ Test that conflicts with `iteration=0` are skipped (IMPLEMENTED - see below)
   - ✅ Test that conflicts logged before iteration starts are lost (IMPLEMENTED - see below)

2. **Typo Filtering Tests:**
   - Test that conflicts for related typos don't appear
   - Test that multiple corrections for same word appear correctly

3. **Stage Event Tests:**
   - ✅ Test that Stage 4 events appear in reports (IMPLEMENTED - see below)
   - ✅ Test that Stage 6 events appear in reports (IMPLEMENTED - see below)
   - ✅ Test that Stage 7 ranking information appears (IMPLEMENTED - see below)

4. **Completeness Tests:**
   - Test that all stored conflicts appear in reports (when iteration is correct)
   - Test end-to-end: run pipeline, collect all stored data, verify all appears in report

---

## Technical Details

### Code Locations

**Iteration Handling:**
- `entroppy/reports/debug_typos.py:79, 104, 130`
- `entroppy/reports/debug_words.py:113, 130, 147, 279`
- `entroppy/reports/debug_report_writers.py:282-283`

**Typo Filtering:**
- `entroppy/reports/debug_typos.py:129` - `if conflict.typo == typo:`
- `entroppy/reports/debug_typos.py:156` - `_get_solver_events_for_typo()`

**Data Collection:**
- `entroppy/resolution/passes/platform_constraints.py` - Stage 6 logging
- `entroppy/core/patterns/logging.py` - Stage 4 logging
- `entroppy/platforms/qmk/ranking/sorter.py` - Stage 7 ranking

### Data Flow

1. **Logging:** Events logged via `log_debug_word()` / `log_debug_typo()`
2. **Storage:** Some events stored in `state.debug.*` structures
3. **Collection:** Report builder collects from structured data only
4. **Filtering:** Multiple filters applied (iteration, typo match)
5. **Output:** Filtered data written to report

**Gap:** Events logged but not stored in structured format never reach step 3.

---

## Test Implementation Status

### Stage 4 Tests (IMPLEMENTED - 2025-12-12)

Three tests have been added across multiple test files to expose the Stage 4 bugs:

1. **`test_log_if_debug_correction_without_debug_messages_does_not_store_stage4_message()`**
   - **Type:** Unit test
   - **Purpose:** Verifies that `log_if_debug_correction` correctly stores messages when `debug_messages` parameter is provided
   - **Status:** ✅ PASSES (confirms function works correctly when parameter is provided)
   - **Location:** `tests/integration/test_debug_logging_functions.py:93`

2. **`test_pattern_generalization_pass_does_not_store_stage4_message()`**
   - **Type:** Minimal integration test
   - **Purpose:** Exposes bug that `PatternGeneralizationPass.run()` doesn't store Stage 4 messages because it doesn't pass `state.debug.debug_messages` to `log_if_debug_correction`
   - **Status:** ❌ FAILS (correctly exposes bug - messages logged but not stored)
   - **Location:** `tests/integration/test_debug_pass_integration.py:163`
   - **Bug Location:** `entroppy/resolution/passes/pattern_generalization.py:97-103`

3. **`test_stage4_messages_not_in_report_even_if_stored()`**
   - **Type:** Report generation test
   - **Purpose:** Exposes secondary bug that even if Stage 4 messages were stored in `state.debug.debug_messages`, they wouldn't appear in reports because `_build_typo_lifecycle_from_state()` doesn't add them to `iter_data.other_messages`
   - **Status:** ❌ FAILS (correctly exposes bug - stored messages don't appear in reports)
   - **Location:** `tests/integration/test_debug_report_generation.py:155`
   - **Bug Location:** `entroppy/reports/debug_typos.py:136-186` (missing logic to add `debug_messages` to `other_messages`)

**Test Results:**
- Test 1: ✅ PASSES (baseline - confirms correct behavior when parameter provided)
- Test 2: ❌ FAILS with `assert 0 >= 1` (no Stage 4 messages stored)
- Test 3: ❌ FAILS with message not found in report (stored messages not added to report)

**Root Causes Identified:**
1. `PatternGeneralizationPass.run()` calls `log_if_debug_correction()` without `debug_messages=state.debug.debug_messages` parameter
2. `_build_typo_lifecycle_from_state()` doesn't process `state.debug.debug_messages` to add them to `iter_data.other_messages`

### Stage 6 Tests (IMPLEMENTED - 2025-12-12)

One test has been added to expose the Stage 6 bug:

1. **`test_stage6_messages_not_in_report_even_if_stored()`**
   - **Type:** Report generation test
   - **Purpose:** Exposes bug that even if Stage 6 messages were stored in `state.debug.debug_messages`, they wouldn't appear in reports because `_build_typo_lifecycle_from_state()` doesn't add them to `iter_data.other_messages`
   - **Status:** ❌ FAILS (correctly exposes bug - stored messages don't appear in reports)
   - **Location:** `tests/integration/test_debug_report_generation.py:198`
   - **Bug Location:** `entroppy/reports/debug_typos.py:136-186` (missing logic to add `debug_messages` to `other_messages`)

**Test Results:**
- Test fails with message not found in report (stored messages not added to report)

**Note:** Unlike Stage 4, `PlatformConstraintsPass` correctly passes `state.debug.debug_messages` to `log_if_debug_correction()` (line 150), so messages are stored. The bug is only in report generation.

### Stage 7 Tests (IMPLEMENTED - 2025-12-12)

Four tests have been added across multiple test files to expose the Stage 7 bugs:

1. **`test_log_debug_correction_stores_stage7_message_when_debug_messages_provided()`**
   - **Type:** Unit test
   - **Purpose:** Verifies that `log_debug_correction` correctly stores messages when `debug_messages` parameter is provided
   - **Status:** ✅ PASSES (confirms function works correctly when parameter is provided)
   - **Location:** `tests/integration/test_debug_logging_functions.py:116`

2. **`test_stage7_logging_does_not_store_messages()`**
   - **Type:** Minimal integration test
   - **Purpose:** Exposes bug that `log_ranking_position()` doesn't store Stage 7 messages because it doesn't pass `state.debug.debug_messages` to `log_debug_correction()`
   - **Status:** ❌ FAILS (correctly exposes bug - messages logged but not stored)
   - **Location:** `tests/integration/test_debug_logging_functions.py:139`
   - **Bug Location:** `entroppy/platforms/qmk/qmk_logging.py:120-127` (missing `debug_messages` parameter in `log_debug_correction` call)

3. **`test_ranking_info_not_in_report_even_if_stored()`**
   - **Type:** Report generation test
   - **Purpose:** Exposes secondary bug that even if ranking info was stored in `state.debug.ranking_info`, it wouldn't appear in reports because `_build_typo_lifecycle_from_state()` doesn't add it to `lifecycle.stage7_events`
   - **Status:** ❌ FAILS (correctly exposes bug - stored ranking info doesn't appear in reports)
   - **Location:** `tests/integration/test_debug_report_generation.py:241`
   - **Bug Location:** `entroppy/reports/debug_typos.py:136-186` (missing logic to add `ranking_info` to `stage7_events`)

4. **`test_build_typo_lifecycle_does_not_collect_ranking_info()`**
   - **Type:** Unit test
   - **Purpose:** Exposes bug that `_build_typo_lifecycle_from_state()` doesn't populate `lifecycle.stage7_events` from `state.debug.ranking_info`
   - **Status:** ❌ FAILS (correctly exposes bug - ranking info not collected into lifecycle)
   - **Location:** `tests/integration/test_debug_report_generation.py:293`
   - **Bug Location:** `entroppy/reports/debug_typos.py:136-186` (missing logic to collect `ranking_info`)

**Test Results:**
- Test 1: ✅ PASSES (baseline - confirms correct behavior when parameter provided)
- Test 2: ❌ FAILS with `assert 0 >= 1` (no Stage 7 messages stored in `debug_messages`)
- Test 3: ❌ FAILS with ranking info not found in report (stored `ranking_info` not added to `stage7_events`)
- Test 4: ❌ FAILS with `assert 0 >= 1` (`stage7_events` is empty even though `ranking_info` contains data)

**Root Causes Identified:**
1. `log_ranking_position()` and `log_max_corrections_limit()` call `log_debug_correction()` without `debug_messages=state.debug.debug_messages` parameter, so messages are logged to console but not stored
2. `_build_typo_lifecycle_from_state()` doesn't process `state.debug.ranking_info` to populate `lifecycle.stage7_events`

**Note:** Unlike Stage 6, Stage 7 has two bugs: messages aren't stored (similar to Stage 4), AND even the structured data (`ranking_info`) that IS stored doesn't appear in reports because it's not collected into the lifecycle.

### Iteration Filtering Tests (IMPLEMENTED - 2025-12-13)

Three tests have been added to expose the iteration filtering bugs:

1. **`test_conflict_with_iteration_none_is_filtered_from_report()`**
   - **Type:** Report generation test
   - **Purpose:** Exposes bug that conflicts with `iteration=None` are converted to `0` and filtered out
   - **Status:** ❌ FAILS (correctly exposes bug - conflicts with iteration=None don't appear in reports)
   - **Location:** `tests/integration/test_debug_report_generation.py:155`
   - **Bug Location:** `entroppy/reports/debug_typos.py:130` (converts None to 0) and `entroppy/reports/debug_report_writers.py:282-283` (skips iteration 0)

2. **`test_conflict_with_iteration_0_is_filtered_from_report()`**
   - **Type:** Report generation test
   - **Purpose:** Exposes bug that conflicts with `iteration=0` are skipped in the report writer
   - **Status:** ❌ FAILS (correctly exposes bug - conflicts with iteration=0 don't appear in reports)
   - **Location:** `tests/integration/test_debug_report_generation.py:200`
   - **Bug Location:** `entroppy/reports/debug_report_writers.py:282-283` (skips iteration 0)

3. **`test_conflict_logged_before_iteration_starts_is_filtered()`**
   - **Type:** Report generation test
   - **Purpose:** Exposes bug that conflicts logged before `start_iteration()` is called (when `current_iteration=0`) are stored with `iteration=0` and filtered out
   - **Status:** ❌ FAILS (correctly exposes bug - conflicts logged before iteration starts don't appear in reports)
   - **Location:** `tests/integration/test_debug_report_generation.py:242`
   - **Bug Location:** `entroppy/reports/debug_report_writers.py:282-283` (skips iteration 0)

**Test Results:**
- All three tests FAIL with assertion errors (conflicts not found in report)
- Tests verify that conflicts with `iteration=None` or `iteration=0` are filtered out
- Tests will PASS once the filtering bug is fixed

**Root Causes Identified:**
1. `_add_platform_conflicts_to_iterations()` converts `conflict.iteration or 0`, turning `None` into `0`
2. `write_typo_report_from_lifecycle()` skips iteration 0 with `if iteration == 0: continue`

### Iteration Correctness Tests (IMPLEMENTED - 2025-12-14)

Six tests have been added to verify iteration number correctness during actual pipeline execution:

1. **`test_conflicts_logged_during_iteration_1_have_iteration_1()`**
   - **Type:** Integration test (marked as `@pytest.mark.slow`)
   - **Purpose:** Verifies that conflicts logged during iteration 1 have `iteration=1`
   - **Status:** ✅ PASSES (confirms conflicts have correct iteration during execution)
   - **Location:** `tests/integration/test_debug_report_generation.py:473`
   - **Test Behavior:** FAILS if conflicts have `iteration=0`, `iteration=None`, or `iteration != 1`

2. **`test_conflicts_logged_during_iteration_2_have_iteration_2()`**
   - **Type:** Integration test (marked as `@pytest.mark.slow`)
   - **Purpose:** Verifies that conflicts logged during iteration 2 have `iteration=2`
   - **Status:** ✅ PASSES (confirms conflicts have correct iteration during execution)
   - **Location:** `tests/integration/test_debug_report_generation.py:524`
   - **Test Behavior:** FAILS if conflicts have invalid iteration numbers or wrong iteration for iteration 2

3. **`test_no_conflicts_have_iteration_0_during_execution()`**
   - **Type:** Integration test (marked as `@pytest.mark.slow`)
   - **Purpose:** Verifies that no conflicts have `iteration=0` during actual pipeline execution
   - **Status:** ✅ PASSES (confirms no conflicts logged before `start_iteration()`)
   - **Location:** `tests/integration/test_debug_report_generation.py:570`
   - **Test Behavior:** FAILS if any conflicts have `iteration=0` (indicates bug where conflicts logged before iteration starts)

4. **`test_no_conflicts_have_iteration_none_during_execution()`**
   - **Type:** Integration test (marked as `@pytest.mark.slow`)
   - **Purpose:** Verifies that no conflicts have `iteration=None` during actual pipeline execution
   - **Status:** ✅ PASSES (confirms iteration is always set correctly)
   - **Location:** `tests/integration/test_debug_report_generation.py:592`
   - **Test Behavior:** FAILS if any conflicts have `iteration=None` (indicates iteration not properly set)

5. **`test_max_conflict_iteration_does_not_exceed_solver_iterations()`**
   - **Type:** Integration test (marked as `@pytest.mark.slow`)
   - **Purpose:** Verifies that max conflict iteration does not exceed solver iterations
   - **Status:** ✅ PASSES (confirms conflicts don't have future iteration numbers)
   - **Location:** `tests/integration/test_debug_report_generation.py:614`
   - **Test Behavior:** FAILS if `max(conflict.iteration) > solver_result.iterations` (indicates conflicts logged with future iteration numbers)

6. **`test_conflict_iterations_are_sequential()`**
   - **Type:** Integration test (marked as `@pytest.mark.slow`)
   - **Purpose:** Verifies that conflict iterations are sequential and within valid range
   - **Status:** ✅ PASSES (confirms all conflict iterations are in range [1, solver_iterations])
   - **Location:** `tests/integration/test_debug_report_generation.py:648`
   - **Test Behavior:** FAILS if conflict iterations are outside range `[1, solver_result.iterations]` (indicates non-sequential or invalid iterations)

**Test Results:**
- All six tests PASS, confirming that iteration numbers are correctly assigned during actual pipeline execution
- Tests use `_run_pipeline_to_stage_3_6()` from `conftest.py` to run minimal pipeline stages without full pipeline execution
- Tests verify that `state.current_iteration` is correctly set when conflicts are logged via `log_platform_substring_conflict()` in `entroppy/resolution/platform_conflicts/logging.py:61`
- Tests verify that the iterative solver (`entroppy/resolution/solver/iterative_solver.py:294`) correctly calls `state.start_iteration()` before each iteration

**Key Verification Points:**
- Conflicts logged during iteration N have `iteration=N`
- No conflicts have `iteration=0` (logged before `start_iteration()`)
- No conflicts have `iteration=None` (iteration not set)
- Conflict iteration numbers don't exceed solver iterations
- All conflict iterations are within valid sequential range

**Note:** These tests are designed to FAIL if bugs are introduced in iteration tracking. They verify correctness during actual pipeline execution, not just manually created test data.

---

## Conclusion

This report documents the observed discrepancies between debug log output and debug report content. The missing information spans multiple stages of processing and affects the completeness and usefulness of debug reports.

---

**Report Prepared By:** AI Assistant
**Review Status:** Approved
