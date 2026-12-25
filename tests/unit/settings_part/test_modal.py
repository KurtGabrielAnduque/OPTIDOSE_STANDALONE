"""Settings dialog regression tests, including inline slow mixing rows."""

import os
from pathlib import Path
from unittest import TestCase, main

from app.mock_data.settings_payload import create_settings_payload as req
from app.ui.pages.settings.components.lab_config_modal import LabConfigModal
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton
from PySide6.QtGui import QFontDatabase

root = Path("app/ui")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

app = QApplication.instance() or QApplication([])

# Load Windows fonts when running automated UI tests
if "WINDIR" in os.environ and app.platformName() == "offscreen":
    fonts = Path(os.environ["WINDIR"]) / "Fonts"

    for filename in ("segoeui.ttf", "segoeuib.ttf"):
        QFontDatabase.addApplicationFont(str(fonts / filename))


class Cases(TestCase):
    def setUp(self):
        m = self.m = LabConfigModal()
        self.sent = []
        m.configuration_submitted.connect(self.sent.append)
        self.save = m.findChild(QPushButton, "ModalSaveBtn")
        m.resize(680, 480)
        m.show()
        self.pump()
        for key, data in {
            "name": req["name"],
            "stirring_speed": 120,
            "stirring_dur": 60,
            "flash_speed": 185,
            "flash_dur": 8,
            "dispense_timing": 5,
            "settling_dur": 960,
            "stock_solution_volume": "1.00",
            "alum_mass": "2.00",
        }.items():
            getattr(m, key + "_input").setText(str(data))
        self.pump()

    def tearDown(self):
        if self.m._is_saving:
            self.m.on_save_success()
        else:
            self.m.reject()
        self.m.deleteLater()
        self.pump()

    def pump(self):
        for _ in range(4):
            app.processEvents()

    def click(self, button):
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.pump()

    def stage(self, rpm=85, dur=100):
        self.click(self.m.add_seq_btn)
        row = self.m._sequence_rows[-1]
        row.rpm_input.setText(str(rpm))
        row.duration_input.setText(str(dur))
        self.pump()
        return row

    def check_block(self, target, fragment):
        self.click(self.save)
        m = self.m
        self.assertEqual(self.sent, [])
        self.assertTrue(m.isVisible())
        self.assertTrue(m.error_banner.isVisible())
        self.assertIn(fragment, m.error_banner.text())
        self.assertIs(target, app.focusWidget())
        vp = m.scroll.viewport()
        self.assertTrue(vp.rect().contains(target.mapTo(vp, target.rect().center())))
        self.assertTrue(m.rect().contains(m.error_banner.mapTo(m, m.error_banner.rect().center())))

    def test_blank_operator(self):
        self.stage()
        self.m.name_input.clear()
        self.check_block(self.m.name_input, "Operator name")

    def test_whitespace_operator(self):
        self.stage()
        self.m.name_input.setText("    ")
        self.m.scroll.verticalScrollBar().setValue(99999)
        self.check_block(self.m.name_input, "Operator name")
        self.m.name_input.setText("   Kurt  ")
        self.assertFalse(self.m.error_banner.isVisible())
        self.click(self.save)
        self.assertEqual(self.sent[0]["name"], "Kurt")

    def test_no_stage(self):
        self.check_block(self.m.add_seq_btn, "at least one")
        self.stage()
        self.assertFalse(self.m.error_banner.isVisible())
        self.click(self.save)
        self.assertEqual(len(self.sent), 1)

    def test_remove_last(self):
        r = self.stage()
        self.click(r.findChild(QPushButton, "RemoveSeqBtn"))
        self.pump()
        self.assertTrue(self.m.empty_seq_label.isVisible())
        self.check_block(self.m.add_seq_btn, "at least one")

    def test_missing_rpm(self):
        r = self.stage("", 30)
        self.check_block(r.rpm_input, "Sequence 1")

    def test_missing_duration(self):
        self.stage()
        r = self.stage(40, "")
        self.check_block(r.duration_input, "Sequence 2")

    def test_late_row(self):
        for _ in range(8):
            self.stage()
        r = self.stage(40, 86401)
        self.m.scroll.verticalScrollBar().setValue(0)
        self.check_block(r.duration_input, "Sequence 9")

    def test_out_of_range(self):
        r = self.stage(5001, 75)
        self.check_block(r.rpm_input, "5,000")
        r.rpm_input.setText("120")
        self.assertFalse(self.m.error_banner.isVisible())
        self.click(self.save)
        self.assertEqual(len(self.sent), 1)

    def test_zero_speed(self):
        r = self.stage(0)
        self.check_block(r.rpm_input, "speed")

    def test_zero_duration(self):
        r = self.stage(33, 0)
        self.check_block(r.duration_input, "duration")

    def test_limits(self):
        self.stage(1, 1)
        self.stage(5000, 86400)
        self.click(self.save)
        self.assertEqual(len(self.sent), 1)

    def test_renumber(self):
        self.stage()
        r = self.stage(45, 60)
        last = self.stage(30, 120)
        self.click(r.findChild(QPushButton, "RemoveSeqBtn"))
        self.assertEqual(last.badge.text(), "Seq 2")
        self.click(self.save)
        self.assertEqual(
            self.sent[0]["coagulation_config"]["slow_mixing_configurations"][1],
            dict(sequence_no=2, rpm=30, duration=120),
        )

    def test_typical(self):
        self.stage()
        self.stage(45, 60)
        self.stage(30, 120)
        self.click(self.save)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0]["coagulation_config"], req["coagulation_config"])
        self.assertEqual(self.sent[0]["name"], req["name"])

    def test_visible_banner(self):
        self.stage()
        self.m.alum_mass_input.clear()
        self.m.scroll.verticalScrollBar().setValue(99999)
        self.click(self.save)
        self.assertTrue(self.m.error_banner.isVisible())
        self.assertGreater(self.m.error_banner.y(), self.m.scroll.height() - 1)
        self.assertTrue(self.m.rect().contains(self.m.error_banner.geometry()))


if __name__ == "__main__":
    main()
