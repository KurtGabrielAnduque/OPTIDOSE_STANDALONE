import unittest

import test_modal
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QGridLayout, QLabel
from test_modal import req


class Timing(unittest.TestCase):
    setUp = test_modal.Cases.setUp
    tearDown = test_modal.Cases.tearDown
    click = test_modal.Cases.click
    pump = test_modal.Cases.pump
    stage = test_modal.Cases.stage
    check_block = test_modal.Cases.check_block

    def change(self, field, new):
        field.setFocus()
        field.selectAll()
        if new:
            QTest.keyClicks(field, new)
        else:
            QTest.keyClick(field, Qt.Key.Key_Backspace)
        self.pump()

    def test_typical_and_no_derived_data(self):
        m = self.m
        self.assertIsInstance(m.available_time_label, QLabel)
        self.assertEqual(m.available_time_label.text(), "3 sec")
        self.assertFalse(m.available_time_label.property("invalid"))
        self.assertIn("Dispense Start Time (sec)", [w.text() for w in m.findChildren(QLabel)])
        self.stage()
        self.stage(45, 60)
        self.stage(30, 120)
        self.click(self.save)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0]["coagulation_config"], req["coagulation_config"])
        self.assertEqual(set(self.sent[0]), set(req))

    def test_zero_offset_is_immediate(self):
        m = self.m
        self.stage()
        self.change(m.dispense_timing_input, "0")
        self.assertEqual(m.available_time_label.text(), "8 sec")
        self.assertTrue(m.dispense_timing_input.hasAcceptableInput())
        self.click(self.save)
        self.assertEqual(self.sent[0]["coagulation_config"]["coagulant_dispense_timing"], 0)

    def test_last_whole_second(self):
        m = self.m
        self.stage()
        self.change(m.dispense_timing_input, "7")
        self.assertEqual(m.available_time_label.text(), "1 sec")
        self.click(self.save)
        self.assertEqual(self.sent[0]["coagulation_config"]["coagulant_dispense_timing"], 7)

    def test_equal_start_and_duration(self):
        m = self.m
        self.stage()
        self.change(m.dispense_timing_input, "8")
        self.assertTrue(m.available_time_label.property("invalid"))
        self.check_block(m.dispense_timing_input, "before flash mixing ends")
        self.change(m.flash_dur_input, "12")
        self.assertEqual(m.available_time_label.text(), "4 sec")
        self.assertFalse(m.error_banner.isVisible())
        self.assertFalse(m.available_time_label.property("invalid"))
        self.click(self.save)
        self.assertEqual(len(self.sent), 1)

    def test_late_start(self):
        m = self.m
        self.stage()
        self.change(m.dispense_timing_input, "9")
        self.check_block(m.dispense_timing_input, "before flash mixing ends")
        self.change(m.dispense_timing_input, "2")
        self.assertFalse(m.error_banner.isVisible())
        self.assertEqual(m.available_time_label.text(), "6 sec")

    def test_duration_edited_after_start(self):
        m = self.m
        self.stage()
        self.change(m.flash_dur_input, "4")
        self.check_block(m.dispense_timing_input, "before flash mixing ends")
        self.change(m.flash_dur_input, "10")
        self.assertEqual(m.available_time_label.text(), "5 sec")
        self.assertFalse(m.error_banner.isVisible())

    def test_incomplete_fields(self):
        m = self.m
        self.stage()
        for field in (m.flash_dur_input, m.dispense_timing_input):
            val = field.text()
            self.change(field, "")
            self.assertEqual(m.available_time_label.text(), "—")
            self.check_block(field, "required")
            self.change(field, val)
            self.assertFalse(m.error_banner.isVisible())
            self.assertEqual(m.available_time_label.text(), "3 sec")

    def test_duration_zero(self):
        self.stage()
        self.change(self.m.flash_dur_input, "0")
        self.assertTrue(self.m.available_time_label.property("invalid"))
        self.check_block(self.m.flash_dur_input, "between")

    def test_speed_zero(self):
        self.stage()
        self.change(self.m.flash_speed_input, "0")
        self.check_block(self.m.flash_speed_input, "between")

    def test_all_integer_fields_enforce_upper_bound(self):
        m = self.m
        self.stage()
        for f in (
            m.stirring_speed_input,
            m.stirring_dur_input,
            m.flash_speed_input,
            m.flash_dur_input,
            m.dispense_timing_input,
            m.settling_dur_input,
        ):
            with self.subTest(name=f.objectName(), value=f.text()):
                orig = f.text()
                self.change(f, "100001")
                self.assertFalse(f.hasAcceptableInput())
                self.check_block(f, "100,000")
                if f in (m.flash_dur_input, m.dispense_timing_input):
                    self.assertTrue(m.available_time_label.property("invalid"))
                f.setText(orig)
                self.assertFalse(m.error_banner.isVisible())

    def test_duration_max(self):
        m = self.m
        self.stage()
        self.change(m.flash_dur_input, "100000")
        self.change(m.dispense_timing_input, "99999")
        self.assertEqual(m.available_time_label.text(), "1 sec")
        self.click(self.save)
        self.assertEqual(len(self.sent), 1)

    def test_negative_and_nonints(self):
        self.stage()
        f = self.m.dispense_timing_input
        for val in ["-1", "2.5", "t", "-", " "]:
            f.setText(val)
            self.check_block(f, "Dispense start time")
            self.assertNotEqual(self.m.available_time_label.text(), "3 sec")

    def test_single_second_mix(self):
        m = self.m
        self.stage()
        self.change(m.flash_dur_input, "1")
        self.change(m.dispense_timing_input, "0")
        self.assertEqual(m.available_time_label.text(), "1 sec")
        self.click(self.save)
        self.assertEqual(len(self.sent), 1)

    def test_grid_configurable_bounds(self):
        m = self.m
        grid = QGridLayout()
        custom = m._grid_input(grid, 0, 0, "RPM", minimum=3, maximum=15)
        for val in [3, 15]:
            custom.setText(str(val))
            self.assertEqual(m._parse_int(custom, "RPM"), val)
        for val in [2, 16]:
            custom.setText(str(val))
            with self.assertRaises(ValueError):
                m._parse_int(custom, "RPM")
        dc = m._grid_input(grid, 1, 0, "decimal", True, minimum=0.25, maximum=3.5)
        self.assertEqual(
            (dc.validator().bottom(), dc.validator().top(), dc.validator().decimals()),
            (0.25, 3.5, 2),
        )

    def test_no_field_overrides_or_early_writes(self):
        m = self.m
        for _ in range(3):
            self.change(m.flash_dur_input, "8")
            self.change(m.dispense_timing_input, "5")
        self.assertTrue(m.dispense_timing_input.hasFocus())
        self.assertFalse(self.sent)
        self.assertFalse(m.error_banner.isVisible())

    def test_non_timing_errors_are_preserved_on_timing_change(self):
        m = self.m
        self.stage()
        m.flash_speed_input.clear()
        self.check_block(m.flash_speed_input, "required")
        self.change(m.dispense_timing_input, "3")
        self.assertTrue(m.error_banner.isVisible())
        self.assertEqual(m.available_time_label.text(), "5 sec")
