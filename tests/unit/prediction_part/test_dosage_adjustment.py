"""Check Settings, the prediction service and the Treatment adjustment dialog together."""

import os
from copy import deepcopy
from pathlib import Path
from unittest import TestCase

from PySide6.QtCore import QCoreApplication, QEvent, QTimer
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication, QLabel

from app.mock_data.dosage_data import ALTERNATIVE, manual_prediction_input
from app.mock_data.history_data import history_dashboard_data
from app.mock_services.mock_prediction_service import MockPredictionService
from app.mock_data.settings_payload import settings_payload
from app.ui.main_window import MainWindow
from app.ui.pages.history.components.history_detail_modal import HistoryDetailModal
from app.ui.pages.settings.components.lab_config_modal import LabConfigModal
from app.ui.pages.settings.utilities import settings_utils
from app.ui.pages.treatment.components.dosage_adjustment_modal import DosageAdjustmentModal
from app.utils import dosage_utils


class AdjustmentTests(TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])
        if "WINDIR" in os.environ and cls.app.platformName() == "offscreen":
            for name in ("segoeui.ttf", "segoeuib.ttf"):
                path = Path(os.environ["WINDIR"]) / "Fonts" / name
                if path.is_file():
                    QFontDatabase.addApplicationFont(str(path))

    def keep(self, widget):
        self.addCleanup(self.dispose, widget)
        return widget

    def dispose(self, widget):
        widget.close()
        widget.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def dialog(self, volume_l=2, mass_g=6, sample_ml=1000):
        self.applied = []
        modal = self.keep(DosageAdjustmentModal(32, 32, sample_ml, volume_l, mass_g))
        modal.dosage_adjusted.connect(lambda dose, volume: self.applied.append((dose, volume)))
        return modal

    def test_shared_stock_logic_across_three_pages(self):
        self.assertIs(
            settings_utils.calculate_stock_concentration, dosage_utils.calculate_stock_concentration
        )
        settings = deepcopy(settings_payload)
        settings["concentration_config"].update(stock_solution_volume_l=2.0, alum_mass_g=6.0)
        form = self.keep(LabConfigModal())
        form.stock_solution_volume_input.setText("2.00")
        form.alum_mass_input.setText("6.00")
        self.assertEqual(form.stock_concentration_label.text(), "3.00 g/L (3.00 mg/mL)")
        service = MockPredictionService(lambda: settings, parent=form)
        results = []
        service.prediction_completed.connect(results.append)
        service.run_advanced_prediction(manual_prediction_input)
        alum = results[0][ALTERNATIVE]
        self.assertEqual(alum["stock_concentration_mg_per_ml"], 3.0)
        modal = self.dialog()
        self.assertIn("3.00 g/L", modal.desc.text())
        self.assertEqual(modal.vol_preview_lbl.text(), "10.67 mL")
        self.assertEqual(modal._compute_volume(32), alum["volume_to_dispense"])

    def test_edited_volume_is_previewed_and_emitted_unrounded(self):
        modal = self.dialog()
        modal.dosage_input.setText("28")
        self.assertEqual(modal.vol_preview_lbl.text(), "9.33 mL")
        modal._handle_apply()
        self.assertEqual(len(self.applied), 1)
        self.assertEqual(self.applied[0][0], 28)
        self.assertAlmostEqual(self.applied[0][1], 28 / 3)

    def test_invalid_dosage_does_not_emit_and_can_be_corrected(self):
        modal = self.dialog()
        for value in ("", "nan", "inf", "-1", "0", "5000.01", "2.001", "1,5", "1e2"):
            with self.subTest(value=value):
                modal.dosage_input.setText(value)
                modal._handle_apply()
                self.assertEqual(modal.vol_preview_lbl.text(), "— mL")
                self.assertFalse(modal.error_lbl.isHidden())
                self.assertFalse(self.applied)
        modal.dosage_input.setText("21.00")
        self.assertTrue(modal.error_lbl.isHidden())
        modal._handle_apply()
        self.assertEqual(self.applied, [(21, 7)])

    def test_missing_stock_and_invalid_sample_block_adjustment(self):
        for args in ((0, 2, 1000), (2, 0, 1000), (2, 6, 0)):
            with self.subTest(args=args):
                modal = self.dialog(*args)
                modal._handle_apply()
                self.assertFalse(self.applied)
                self.assertFalse(modal.error_lbl.isHidden())

    def test_retest_keeps_original_sample_and_does_not_advance_counter(self):
        win = self.keep(MainWindow())
        page = win.dosage_recommendation
        page._handle_advance_model_submit(manual_prediction_input)
        page.prediction_panel.alt_btn.click()
        page.action_bar.validate_btn.click()
        baseline = deepcopy(win.treatment._validation_data)

        def adjust():
            dialog = self.app.activeModalWidget()
            if dialog is None:
                return
            try:
                dialog.dosage_input.setText("36.00")
                dialog._handle_apply()
            finally:
                if dialog.isVisible():
                    dialog.reject()

        QTimer.singleShot(0, adjust)
        win.treatment._open_adjust_modal()
        self.assertEqual(win.treatment._current_dosage, 36)
        self.assertEqual(win.treatment._current_volume, 18)
        self.assertEqual(win.treatment._validation_data, baseline)
        self.assertEqual(baseline["sample_ref_number"], "SMPL-0001")
        self.assertEqual(baseline["selected_for_validation"], ALTERNATIVE)
        self.assertEqual(baseline[ALTERNATIVE]["predicted_dosage"], 32)
        page._handle_advance_model_submit(manual_prediction_input)
        self.assertEqual(page._current_data["sample_ref_number"], "SMPL-0002")

    def test_history_shows_canonical_chemical_and_shared_concentration(self):
        record = deepcopy(history_dashboard_data[0])
        record["recommendation"]["concentration_configuration"] = {
            "stock_solution_volume_l": 2,
            "alum_mass_g": 2.01,
        }
        modal = self.keep(HistoryDetailModal(record))
        texts = [lbl.text() for lbl in modal.findChildren(QLabel)]
        self.assertIn("ALUMINUM SULFATE", texts)
        self.assertIn("1.01", texts)

    def test_treatment_rejects_direct_pacl_target(self):
        win = self.keep(MainWindow())
        page = win.dosage_recommendation
        page._handle_advance_model_submit(manual_prediction_input)
        data = deepcopy(page._current_data)
        data["recommendation"] = data["main_prediction"]
        with self.assertRaises(ValueError):
            win.treatment.load_validation_data(data)
        self.assertIsNone(win.treatment._validation_data)

    def test_extra_retest_identifies_reused_mock_and_keeps_sample_id(self):
        win = self.keep(MainWindow())

        page = win.dosage_recommendation

        page._handle_advance_model_submit(manual_prediction_input)

        page.prediction_panel.alt_btn.click()

        page.action_bar.validate_btn.click()

        treatment = win.treatment
        
        bar = treatment.action_bar

        def fire(timer):
            self.assertTrue(timer.isActive())
            timer.stop()
            timer.timeout.emit()

        for trial in (1, 2, 3):
            if trial > 1:
                dose = 32.0 + trial
                treatment._on_dosage_adjusted(dose, dose / 2)
            bar.chamber_switch.setChecked(True)
            bar.start_coag_btn.click()
            fire(treatment._coag_timer)
            bar.chamber_switch.setChecked(True)
            bar.start_assess_btn.click()
            fire(treatment._extraction_timer)
            fire(treatment._assess_timer)
            self.assertEqual(treatment._latest_trial["trial_no"], trial)
            self.assertEqual(treatment._validation_data["sample_ref_number"], "SMPL-0001")
            
        self.assertEqual(len(treatment._validation_data["validation"]["validation_trials"]), 3)

        self.assertIn("REUSED MOCK", treatment.trial_pill.text())

        self.assertEqual(treatment._latest_trial["mock_source_trial"], 2)

        self.assertTrue(treatment._latest_trial["is_mock"])
