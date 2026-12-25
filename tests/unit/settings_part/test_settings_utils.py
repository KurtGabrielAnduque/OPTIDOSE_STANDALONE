"""Run from the OptiDose project root with unittest discovery."""

from copy import deepcopy
from decimal import Decimal
from unittest import TestCase

from app.mock_data.settings_payload import create_settings_payload
from app.ui.pages.settings.utilities.settings_utils import (
    calculate_available_dispensing_time,
    calculate_stock_concentration,
    calculate_total_slow_mixing_duration,
    calculate_total_treatment_duration,
    format_duration,
    format_stock_concentration,
)


class StockTests(TestCase):
    def test_stock_volume_and_mass(self):
        result = calculate_stock_concentration(stock_solution_volume_l=1.5, alum_mass_g=3.0)
        self.assertEqual(result, Decimal(2))
        self.assertEqual(format_stock_concentration(result), "2.00 g/L (2.00 mg/mL)")

    def test_round_only_when_formatting(self):
        result = calculate_stock_concentration(2.0, 2.01)
        self.assertEqual(result, Decimal("1.005"))
        self.assertEqual(format_stock_concentration(result), "1.01 g/L (1.01 mg/mL)")

    def test_dilute_stock_remains_visible(self):
        result = calculate_stock_concentration(100000.0, 0.01)
        self.assertEqual(format_stock_concentration(result), "0.00000010 g/L (0.00000010 mg/mL)")

    def test_invalid_stock_values(self):
        for invalid in (0, -1, True, "1.00", None, float("nan"), float("inf")):
            with self.subTest(value=invalid):
                with self.assertRaises(ValueError):
                    calculate_stock_concentration(invalid, 2.0)
                with self.assertRaises(ValueError):
                    calculate_stock_concentration(1.0, invalid)


class TimingTests(TestCase):
    def test_available_time(self):
        self.assertEqual(calculate_available_dispensing_time(8, 5), 3)
        self.assertEqual(calculate_available_dispensing_time(8, 0), 8)
        self.assertEqual(calculate_available_dispensing_time(8, 7), 1)

    def test_invalid_flash_timing(self):
        for duration, start in [(8, 8), (8, 9), (0, 0), (8, -1), (8, 1.5), (8, False)]:
            with self.subTest(duration=duration, start=start), self.assertRaises(ValueError):
                calculate_available_dispensing_time(duration, start)

    def test_slow_mixing_sums_every_row(self):
        rows = [{"duration": 100}, {"duration": 60}, {"duration": 120}]
        self.assertEqual(calculate_total_slow_mixing_duration(rows), 280)

    def test_invalid_slow_mixing(self):
        for rows in ([], [{}], [{"duration": 0}], [{"duration": 1}, {"duration": "2"}]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                calculate_total_slow_mixing_duration(rows)

    def test_dispense_start_has_no_effect_on_treatment_duration(self):
        coag = {
            "flash_mixing_duration": 8,
            "slow_mixing_configurations": [{"duration": 100}, {"duration": 60}, {"duration": 120}],
            "settling_duration": 960,
        }
        for start in (0, 5, 7):
            with self.subTest(start=start):
                coag["coagulant_dispense_timing"] = start
                self.assertEqual(calculate_total_treatment_duration(coag), 1248)

    def test_duration_formatting(self):
        cases = {
            0: "0 sec",
            3: "3 sec",
            60: "60 sec (1 min)",
            280: "280 sec (4 min 40 sec)",
            960: "960 sec (16 min)",
            1248: "1,248 sec (20 min 48 sec)",
            3600: "3,600 sec (1 hr)",
            3661: "3,661 sec (1 hr 1 min 1 sec)",
        }
        for seconds, label in cases.items():
            with self.subTest(seconds=seconds):
                self.assertEqual(format_duration(seconds), label)
        self.assertEqual(format_duration(1248, include_breakdown=False), "1,248 sec")

    def test_invalid_duration(self):
        for invalid in (True, -1, 1.2, "60"):
            with self.subTest(seconds=invalid), self.assertRaises(ValueError):
                format_duration(invalid)


class PayloadTests(TestCase):
    def test_finalized_payload_stays_unchanged(self):
        draft = deepcopy(create_settings_payload)
        stock = draft["concentration_config"]
        coag = draft["coagulation_config"]
        concentration = calculate_stock_concentration(**stock)
        self.assertGreater(concentration, 0)
        self.assertGreater(
            calculate_available_dispensing_time(
                coag["flash_mixing_duration"], coag["coagulant_dispense_timing"]
            ),
            0,
        )
        self.assertGreater(calculate_total_treatment_duration(coag), 0)
        self.assertEqual(draft, create_settings_payload)
