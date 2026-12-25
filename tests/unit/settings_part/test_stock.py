"""Stock solution tests. Exercise the same Qt controls an operator uses."""

import unittest

import test_modal
from PySide6.QtCore import Qt
from PySide6.QtGui import QDoubleValidator
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel
from test_modal import app, req


class Stock(unittest.TestCase):
    tearDown = test_modal.Cases.tearDown
    click = test_modal.Cases.click
    pump = test_modal.Cases.pump
    stage = test_modal.Cases.stage
    check_block = test_modal.Cases.check_block

    def setUp(self):
        test_modal.Cases.setUp(self)
        self.v = self.m.stock_solution_volume_input
        self.g = self.m.alum_mass_input
        self.label = self.m.stock_concentration_label
        self.stage()
        self.scroll_down()

    def scroll_down(self):
        self.m.scroll.verticalScrollBar().setValue(self.m.scroll.verticalScrollBar().maximum())
        self.pump()

    def change(self, field, txt):
        field.setFocus()
        field.selectAll()
        if txt:
            QTest.keyClicks(field, txt)
        else:
            QTest.keyClick(field, Qt.Key.Key_Backspace)
        self.pump()

    def result(self, value):
        self.assertEqual(self.label.text(), f"{value} g/L ({value} mg/mL)")
        self.assertFalse(self.label.property("invalid"))
        self.assertFalse(self.label.toolTip())

    def submit(self):
        self.click(self.save)
        self.assertEqual(len(self.sent), 1)
        c = self.sent[0]["concentration_config"]
        self.assertEqual(set(c), {"stock_solution_volume_l", "alum_mass_g"})
        self.assertTrue(all(isinstance(n, float) for n in c.values()))
        return c

    def test_field_design(self):
        names = [l.text() for l in self.m.findChildren(QLabel)]
        self.assertIn("Final Stock Solution Volume (L)", names)
        self.assertIn("Aluminum Sulfate Mass (g)", names)
        self.assertIn("Calculated Stock Concentration", names)
        self.assertIsInstance(self.label, QLabel)
        for f in (self.g, self.v):
            self.assertFalse(f.isReadOnly())
            self.assertEqual(f.validator().notation(), QDoubleValidator.Notation.StandardNotation)
            self.assertEqual(f.validator().decimals(), 2)
            self.assertEqual(f.validator().bottom(), 0.01)
            self.assertEqual(f.validator().top(), 100000)

    def test_default_example(self):
        self.result("2.00")
        self.assertEqual(self.submit(), req["concentration_config"])

    def test_edit_either_live(self):
        self.change(self.v, "0.50")
        self.result("4.00")
        self.change(self.g, "1.50")
        self.result("3.00")
        self.change(self.v, "0.25")
        self.result("6.00")
        self.change(self.v, "2.50")
        self.result("0.60")
        self.assertFalse(self.sent)
        self.assertEqual(self.m.available_time_label.text(), "3 sec")

    def test_smaller_batch(self):
        self.change(self.v, "0.50")
        self.change(self.g, "0.25")
        self.result("0.50")
        self.assertEqual(self.submit(), dict(stock_solution_volume_l=0.5, alum_mass_g=0.25))

    def test_larger_container(self):
        self.change(self.v, "4.50")
        self.change(self.g, "13.50")
        self.result("3.00")
        self.assertEqual(self.submit(), dict(stock_solution_volume_l=4.5, alum_mass_g=13.5))

    def test_does_not_reuse_previous_reading(self):
        self.v.clear()
        self.assertEqual(self.label.text(), "—")
        self.check_block(self.v, "required")
        self.change(self.v, "2")
        self.result("1.00")
        self.g.clear()
        self.assertEqual(self.label.text(), "—")
        self.check_block(self.g, "required")
        self.change(self.g, "2")
        self.result("1.00")

    def test_volume_invalid(self):
        self.change(self.v, "0")
        self.assertEqual(self.label.text(), "Check stock volume")
        self.assertTrue(self.label.property("invalid"))
        self.assertFalse(self.m.error_banner.isVisible())
        self.check_block(self.v, "greater than zero")
        self.change(self.v, "0.25")
        self.result("8.00")
        self.assertFalse(self.m.error_banner.isVisible())

    def test_mass_invalid(self):
        self.change(self.g, "0.0")
        self.assertEqual(self.label.text(), "Check alum mass")
        self.check_block(self.g, "greater than zero")
        self.change(self.g, "0.25")
        self.result("0.25")
        self.assertFalse(self.m.error_banner.isVisible())

    def test_malformed_legacy_values(self):
        for f in (self.g, self.v):
            orig = f.text()
            for val in [
                "1e2",
                "0.001",
                "1e999",
                "-0.2",
                "0",
                "1,000",
                "0,5",
                "inf",
                "NaN",
                "100001",
                "1.002",
                "abc",
                ".",
                "-",
            ]:
                with self.subTest(txt=val, vol=f == self.v):
                    f.setText(val)
                    self.assertTrue(self.label.property("invalid"))
                    self.assertTrue(self.label.toolTip())
                    self.check_block(f, "")
                    f.setText(orig)
                    self.result("2.00")

    def test_invalid_paste(self):
        self.v.selectAll()
        app.clipboard().setText("1e4")
        self.v.paste()
        self.assertEqual(self.v.text(), "1e4")
        self.assertFalse(self.v.hasAcceptableInput())
        self.check_block(self.v, "Final stock solution volume")

    def test_invalid_keystrokes_never_make_a_different_valid_number(self):
        for bad in ["-2", "1e2", "1e999", "1,5", "1.002", "0.125", "2e-3", "1,000"]:
            with self.subTest(bad=bad):
                self.change(self.g, bad)
                self.assertEqual(self.g.text(), bad)
                self.assertFalse(self.g.hasAcceptableInput())
                self.assertTrue(self.label.property("invalid"))
                self.check_block(self.g, "")
                self.assertEqual(self.g.text(), bad)
        self.change(self.g, "1.50")
        self.result("1.50")
        self.assertEqual(self.submit()["alum_mass_g"], 1.5)

    def test_focus_change_never_autorounds_input(self):
        self.change(self.v, "1.002")
        self.g.setFocus()
        self.pump()
        self.assertEqual(self.v.text(), "1.002")
        self.assertFalse(self.v.hasAcceptableInput())
        self.check_block(self.v, "")

    def test_single_halfway_digit_rounded_for_display_only(self):
        self.change(self.v, "2")
        self.change(self.g, "2.01")
        self.result("1.01")
        self.assertEqual(self.submit(), dict(stock_solution_volume_l=2.0, alum_mass_g=2.01))

    def test_small_and_large_limits(self):
        self.v.setText("0.01")
        self.g.setText("100000.00")
        self.result("10000000.00")
        self.scroll_down()
        self.assertEqual(self.m.scroll.horizontalScrollBar().maximum(), 0)
        self.assertEqual(self.submit(), dict(stock_solution_volume_l=0.01, alum_mass_g=100000.0))

    def test_low_concentration_not_displayed_as_zero(self):
        self.v.setText("100000.00")
        self.g.setText("0.01")
        self.result("0.00000010")
        self.assertEqual(self.submit(), dict(stock_solution_volume_l=100000.0, alum_mass_g=0.01))

    def test_readout_rounds_only(self):
        self.v.setText("3.00")
        self.g.setText("1.00")
        self.result("0.33")
        self.assertEqual(self.submit(), dict(stock_solution_volume_l=3.0, alum_mass_g=1.0))

    def test_correction_does_not_mask_unrelated_error(self):
        self.m.name_input.setText(" ")
        self.check_block(self.m.name_input, "required")
        self.change(self.g, "4")
        self.result("4.00")
        self.assertTrue(self.m.error_banner.isVisible())

    def test_unchanged_time_rules(self):
        self.m.dispense_timing_input.setText("8")
        self.result("2.00")
        self.check_block(self.m.dispense_timing_input, "before flash mixing ends")
        self.m.dispense_timing_input.setText("0")
        self.assertEqual(self.m.available_time_label.text(), "8 sec")
        self.assertEqual(self.submit(), req["concentration_config"])
