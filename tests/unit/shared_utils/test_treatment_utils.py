"""Part 5.3. Pure Python tests for trial selection and NTU rules.

python -m unittest discover -s tests/unit/shared_utils -p "test_treatment_utils.py" -v
"""

import math
import unittest
from copy import deepcopy
from itertools import permutations

from app.utils import dashboard_computations as dashboard
from app.utils.treatment_utils import (
    TURBIDITY_LIMIT,
    format_turbidity,
    get_final_turbidity,
    get_latest_completed_trial,
    get_trial_number,
    get_trial_status,
    get_trial_turbidity,
    normalize_trial_status,
    number_or_none,
    turbidity_or_none,
    turbidity_status,
)


def trial(number, ntu, status="passed"):
    return {
        "trial_no": number,
        "resulting_water_quality": {"turbidity": ntu},
        "status": status,
    }


class TurbidityTests(unittest.TestCase):
    def test_numeric_strings_and_zero_are_valid(self):
        self.assertEqual(turbidity_or_none(" 4.35 "), 4.35)
        self.assertEqual(turbidity_or_none(0), 0.0)
        self.assertEqual(turbidity_status(0), "passed")
        self.assertEqual(format_turbidity(-0.0), "0.00")

    def test_number_parser_remains_usable_for_non_ntu_values(self):
        self.assertEqual(number_or_none("-2.5"), -2.5)
        self.assertIsNone(turbidity_or_none("-2.5"))
        self.assertIsNone(number_or_none(True))
        self.assertIsNone(number_or_none(10**1000))

    def test_invalid_ntu_is_never_displayed_as_zero_or_scored_as_a_failure(self):
        invalid = (None, True, False, -1, " -2 ", "", " ", "abc", [], {}, math.nan,
                   math.inf, -math.inf, "NaN", "inf", "5 NTU", "1e500")
        for value in invalid:
            with self.subTest(value=value):
                self.assertIsNone(turbidity_or_none(value))
                self.assertEqual(turbidity_status(value), "pending")
                self.assertEqual(format_turbidity(value, with_unit=True), "—")
                self.assertEqual(format_turbidity(value, fallback="--"), "--")

    def test_ordinary_results_keep_two_decimal_places(self):
        for value, text in ((1.2, "1.20"), (4.99, "4.99"), (5, "5.00"),
                            (5.01, "5.01"), ("15.204", "15.20")):
            with self.subTest(value=value):
                self.assertEqual(format_turbidity(value), text)
                self.assertEqual(format_turbidity(value, with_unit=True), text + " NTU")

    def test_limit_is_inclusive_and_assessed_before_formatting(self):
        self.assertEqual(TURBIDITY_LIMIT, 5.0)
        self.assertEqual(turbidity_status(4.999), "passed")
        self.assertEqual(turbidity_status("5.000"), "passed")
        self.assertEqual(turbidity_status(5.001), "failed")
        self.assertEqual(turbidity_status(15.2), "failed")

    def test_formatting_preserves_both_sides_of_the_target(self):
        for value in (4.999, 4.99999, 5.001, 5.0049, 5.00000001):
            with self.subTest(value=value):
                self.assertEqual(format_turbidity(value), str(value))
                self.assertEqual(turbidity_status(format_turbidity(value)), turbidity_status(value))

    def test_closest_float_on_each_side_does_not_collapse_to_five(self):
        below, above = math.nextafter(5, -math.inf), math.nextafter(5, math.inf)
        self.assertLess(float(format_turbidity(below)), 5)
        self.assertGreater(float(format_turbidity(above)), 5)
        self.assertEqual(turbidity_status(above), "failed")
        self.assertEqual(turbidity_status(below), "passed")

    def test_previous_dashboard_imports_still_work(self):
        self.assertEqual(dashboard.TURBIDITY_LIMIT, TURBIDITY_LIMIT)
        self.assertIs(dashboard.number_or_none, number_or_none)
        self.assertIs(dashboard.normalize_trial_status, normalize_trial_status)


class CompletedTrialTests(unittest.TestCase):
    def test_trial_numbers_must_be_positive_whole_numbers(self):
        for n in (2, "2", " 02 ", 2.0):
            self.assertEqual(get_trial_number({"trial_no": n}), 2)
        for bad in (None, False, True, 0, -1, "abc", 1.1, math.nan, math.inf):
            self.assertIsNone(get_trial_number({"trial_no": bad}))

    def test_missing_or_malformed_inputs_do_not_raise(self):
        for value in (None, 0, {}, "bad", [], [None, 3, "bad", {}]):
            self.assertIsNone(get_latest_completed_trial(value))
            self.assertIsNone(get_final_turbidity(value))
        for value in (None, {}, [], {"resulting_water_quality": "bad"}):
            self.assertIsNone(get_trial_turbidity(value))
            self.assertEqual(get_trial_status(value), "pending")

    def test_last_completed_trial_is_independent_of_list_order_and_database_ids(self):
        rows = [dict(trial(1, 15.2, "failed"), id=100), dict(trial(2, 1.2), id=4),
                dict(trial(3, 2, "pending"), id=105)]
        for order in permutations(rows):
            self.assertIs(get_latest_completed_trial(order), rows[1])
            self.assertEqual(get_final_turbidity(order), 1.2)

    def test_selection_does_not_mutate_any_payload(self):
        rows = [trial(3, 7.2, "failed"), trial(1, 10), trial(2, 8)]
        original = deepcopy(rows)
        self.assertEqual(get_final_turbidity(rows), 7.2)
        self.assertEqual(rows, original)

    def test_final_failure_is_eligible_even_after_an_earlier_pass(self):
        rows = [trial(1, 1.2), trial(2, 9.5, "failed")]
        self.assertIs(get_latest_completed_trial(rows), rows[1])
        self.assertEqual(get_final_turbidity(rows), 9.5)

    def test_string_trial_numbers_are_sorted_numerically(self):
        self.assertEqual(get_final_turbidity([trial("10", 1.5), trial("2", 3.5)]), 1.5)

    def test_no_fallback_to_position_or_database_id(self):
        malformed = [trial(0, 6), trial(1.9, 7), trial(True, 2), trial(-1, 3)]
        malformed.append({"id": 99, "resulting_water_quality": {"turbidity": 1}})
        self.assertIsNone(get_final_turbidity(malformed))
        self.assertEqual(get_final_turbidity([trial(1, 2.4), *malformed]), 2.4)

    def test_pending_unknown_and_bad_readings_cannot_replace_a_completed_result(self):
        ok = trial(1, 0.0)
        for bad in ("pending", "in_progress", "cancelled", "unknown", "", None):
            self.assertIs(get_latest_completed_trial([ok, trial(2, 9.0, bad)]), ok)
        for invalid in (None, True, math.inf, math.nan, -1, "bad"):
            self.assertIs(get_latest_completed_trial([ok, trial(2, invalid)]), ok)

    def test_legacy_measurement_without_status_is_readable(self):
        row = {"trial_no": 1, "resulting_water_quality": {"turbidity": "5.001"}}
        self.assertEqual(get_trial_status(row), "failed")
        self.assertEqual(get_final_turbidity([row]), 5.001)
        self.assertNotIn("status", row)

    def test_legacy_aliases_and_stale_labels_use_the_measured_result(self):
        for label in ("PASS", " successful ", "success", "passed"):
            self.assertEqual(normalize_trial_status(label), "passed")
            self.assertEqual(get_trial_status(trial(1, 5.001, label)), "failed")
        for label in ("FAIL", "failed", "failure", "validation_failed"):
            self.assertEqual(normalize_trial_status(label), "failed")
            self.assertEqual(get_trial_status(trial(1, 5.0, label)), "passed")

    def test_duplicate_highest_numbers_have_no_unambiguous_result(self):
        rows = [trial(1, 2), trial(2, 3), trial("2", 8, "failed")]
        for order in permutations(rows):
            self.assertIsNone(get_latest_completed_trial(order))
            self.assertEqual(get_final_turbidity([*order, trial(3, 4.2)]), 4.2)

    def test_missing_turbidity_never_borrows_the_raw_reading(self):
        row = {"trial_no": 1, "status": "passed", "raw_water_quality": {"turbidity": 2}}
        self.assertIsNone(get_final_turbidity([row]))


if __name__ == "__main__":
    unittest.main()
