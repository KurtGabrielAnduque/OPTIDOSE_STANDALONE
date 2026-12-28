"""These numeric tests run without Qt or the prediction service."""

from decimal import Decimal
from unittest import TestCase

from app.utils.dosage_utils import (
    calculate_dispense_volume,
    calculate_stock_concentration,
    format_amount,
    format_stock_concentration,
)


class DosageUtilsTests(TestCase):
    def test_batch_strength_uses_final_liters(self):
        strength = calculate_stock_concentration(stock_solution_volume_l=2, alum_mass_g=6)
        self.assertEqual(strength, Decimal("3"))
        self.assertEqual(format_stock_concentration(strength), "3.00 g/L (3.00 mg/mL)")

    def test_volume_units(self):
        self.assertEqual(calculate_dispense_volume(28, 1000, 2), Decimal("14"))
        self.assertEqual(calculate_dispense_volume(21, 1000, 3), Decimal("7"))
        # Exercise the units of the math independently of the UI's fixed one-liter sample.
        self.assertEqual(calculate_dispense_volume(28, 500, 2), Decimal("7"))

    def test_precision_kept_until_display(self):
        strength = calculate_stock_concentration(2, 2.01)
        self.assertEqual(strength, Decimal("1.005"))
        self.assertEqual(format_amount(strength), "1.01")
        self.assertEqual(calculate_dispense_volume(20.1, 1000, strength), 20)
        self.assertEqual(calculate_dispense_volume(28, 1000, 3), Decimal(28) / 3)

    def test_dilute_stock_and_small_volumes_stay_visible(self):
        self.assertEqual(format_amount(calculate_stock_concentration(100000, 0.01)), "0.00000010")
        tiny = calculate_dispense_volume(0.01, 1000, 100000)
        self.assertGreater(Decimal(format_amount(tiny, compact=True)), 0)

    def test_invalid_arguments_cannot_produce_a_volume(self):
        for invalid in (
            0,
            -1,
            None,
            True,
            False,
            "3",
            float("inf"),
            float("nan"),
            Decimal("-Infinity"),
            Decimal("NaN"),
        ):
            for fn, values in [
                (calculate_stock_concentration, [1, 2]),
                (calculate_dispense_volume, [28, 1000, 2]),
            ]:
                for i in range(len(values)):
                    args = values.copy()
                    args[i] = invalid
                    with (
                        self.subTest(function=fn.__name__, value=invalid, index=i),
                        self.assertRaises(ValueError),
                    ):
                        fn(*args)
