"""Exercise the real PySide6 widgets with simulated input only."""

import os
import unittest
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QEvent, QTimer
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication

from app.main import load_stylesheet
from app.mock_data.dosage_data import (
    advanced_dosage_recommendation_payload,
    dosage_recommendation_payload,
)
from app.mock_data.settings_payload import create_settings_payload, settings_payload
from app.ui.main_window import MainWindow
from app.ui.pages.dosage_recommendation.dosage_recommendation_page import (
    DosageRecommendationPage,
)


def settle():
    for _ in range(4):
        QCoreApplication.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


class QtCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])
        if "WINDIR" in os.environ and cls.app.platformName() == "offscreen":
            for name in ("segoeui.ttf", "segoeuib.ttf"):
                path = Path(os.environ["WINDIR"]) / "Fonts" / name
                if path.is_file():
                    QFontDatabase.addApplicationFont(str(path))
        cls.previous_style = cls.app.styleSheet()
        load_stylesheet(cls.app)

    @classmethod
    def tearDownClass(cls):
        cls.app.setStyleSheet(cls.previous_style)

    def close_widget(self, widget):
        widget.close()
        widget.deleteLater()
        settle()


class PredictionCardTests(QtCase):
    def setUp(self):
        self.settings = deepcopy(settings_payload)
        self.page = DosageRecommendationPage(get_settings=lambda: self.settings)
        self.addCleanup(self.close_widget, self.page)
        self.page.resize(756, 576)
        self.page.show()
        self.card = self.page.prediction_panel
        self.bar = self.page.action_bar
        self.received = []
        self.page.validate_dosage_requested.connect(self.received.append)
        self.manual = dict(advanced_dosage_recommendation_payload["raw_water_quality"])
        settle()

    def test_analysis_time_converts_offsets_and_keeps_original_timestamp(self):
        label = self.page.parameter_table.timestamp_lbl
        cases = {
            "2026-12-27T17:05:00Z": "2026-12-28 01:05:00",
            "2026-12-28T01:05:00+08:00": "2026-12-28 01:05:00",
            "2026-12-27T12:05:00-05:00": "2026-12-28 01:05:00",
            "2026-12-31T15:59:59.999999Z": "2026-12-31 23:59:59",
            "2026-12-31T16:00:00+00:00": "2027-01-01 00:00:00",
        }
        for stamp, expected in cases.items():
            with self.subTest(stamp=stamp):
                sample = dict(dosage_recommendation_payload, analyzed_at=stamp)
                self.page.show_prediction(sample)
                self.assertEqual(label.text(), f"Analyzed {expected}")
                self.assertEqual(label.toolTip(), "Philippine time (UTC+08:00)")
                self.assertEqual(self.page._current_data["analyzed_at"], stamp)
                self.assertEqual(sample["analyzed_at"], stamp)

    def test_unavailable_analysis_time_clears_previous_label_and_keeps_results(self):
        table = self.page.parameter_table
        missing = object()
        for stamp in (missing, None, "", "bad-date", 1234, "2026-12-28T00:01:02"):
            with self.subTest(stamp=stamp):
                self.page.show_prediction(dosage_recommendation_payload)
                sample = deepcopy(dosage_recommendation_payload)
                if stamp is missing:
                    sample.pop("analyzed_at")
                else:
                    sample["analyzed_at"] = stamp
                self.page.show_prediction(sample)
                self.assertEqual(table.timestamp_lbl.text(), "Analysis time unavailable")
                self.assertEqual(table.timestamp_lbl.toolTip(), "")
                self.assertEqual(table.status_lbl.text(), "Analysis complete")
                self.assertEqual(self.card.dosage_val_lbl.text(), "28.00")
                self.assertEqual(table._cards["ph"].value_lbl.text(), "6.00")

    def test_idle_and_analyzing_clear_the_previous_timezone_tooltip(self):
        table = self.page.parameter_table
        for state, expected in (
            ("idle", "Awaiting water analysis"),
            ("analyzing", "Simulating water analysis…"),
        ):
            with self.subTest(state=state):
                self.page.show_prediction(dosage_recommendation_payload)
                self.assertTrue(table.timestamp_lbl.toolTip())
                table.set_state(state)
                self.assertEqual(table.timestamp_lbl.text(), expected)
                self.assertEqual(table.timestamp_lbl.toolTip(), "")

    def test_advanced_prediction_preserves_timestamp_when_comparing_chemicals(self):
        fixed = datetime(2026, 12, 31, 16, 5, 7, 123456, tzinfo=UTC)
        with patch("app.utils.datetime_utils._now_utc", return_value=fixed):
            self.page._handle_advance_model_submit(self.manual)
        label = self.page.parameter_table.timestamp_lbl
        self.assertEqual(label.text(), "Analyzed 2027-01-01 00:05:07")
        self.card.alt_btn.click()
        self.assertEqual(label.text(), "Analyzed 2027-01-01 00:05:07")
        self.assertEqual(label.toolTip(), "Philippine time (UTC+08:00)")
        self.assertEqual(self.page._current_data["analyzed_at"], "2026-12-31T16:05:07.123456Z")

    def test_chamber_confirmation_required_for_standard_only(self):
        self.bar.start_btn.click()
        self.assertFalse(self.page.prediction_service.is_busy)
        self.assertIsNone(self.page._current_data)
        self.assertEqual(self.bar.chamber_box.objectName(), "ChamberConfirmBoxWarning")
        self.page._handle_advance_model_submit(self.manual)
        self.assertEqual(self.page._current_data["input_source"], "manual")
        self.assertFalse(self.page.prediction_service.is_busy)

    def test_cancel_button_stops_timer_and_preserves_first_id(self):
        self.bar.chamber_switch.setChecked(True)
        self.bar.start_btn.click()
        self.assertTrue(self.bar.reset_btn.isVisible())
        self.assertEqual(self.bar.reset_btn.text(), "Cancel Analysis")
        self.bar.reset_btn.click()
        self.assertFalse(self.page.prediction_service.is_busy)
        self.assertTrue(self.bar.start_btn.isVisible())
        self.assertFalse(self.bar.chamber_switch.isChecked())
        self.page._handle_advance_model_submit(self.manual)
        self.assertEqual(self.page._current_data["sample_ref_number"], "SMPL-0001")

    def test_standard_completion_uses_settings_at_start(self):
        self.bar.chamber_switch.setChecked(True)
        self.bar.start_btn.click()
        self.assertTrue(self.page.prediction_service.is_busy)
        self.assertFalse(self.card.advance_model.isEnabled())
        self.settings["concentration_config"]["alum_mass_g"] = 10
        self.page.prediction_service._timer.start(0)
        settle()
        self.assertEqual(self.card.chemical_lbl.text(), "Aluminum sulfate")
        self.assertEqual(self.card.dosage_val_lbl.text(), "28.00")
        self.assertEqual(self.card.volume_val_lbl.text(), "14.00 mL")
        self.assertTrue(self.bar.validate_btn.isEnabled())
        self.assertTrue(self.card.advance_model.isEnabled())

    def test_no_active_settings_blocks_both_modes(self):
        self.settings = None
        self.bar.chamber_switch.setChecked(True)
        self.bar.start_btn.click()
        self.page._handle_advance_model_submit(self.manual)
        self.assertIn("Settings", self.page.note.text())
        self.assertIsNone(self.page._current_data)
        self.assertFalse(self.page.prediction_service.is_busy)

    def test_manual_modal_replaces_previous_sample_and_keeps_flow_off_screen(self):
        self.page.show_prediction(dosage_recommendation_payload)
        previous = self.page._current_data
        fields = []
        self.manual.update(flow_rate=860, ph=7.25, turbidity=355)

        def submit_manual():
            dialog = self.app.activeModalWidget()
            if dialog is None:
                return
            try:
                fields.append(dialog._inputs["flow_rate"].text())
                for key, value in self.manual.items():
                    dialog._inputs[key].setText(str(value))
                dialog._handle_submit()
            finally:
                if dialog.isVisible():
                    dialog.reject()

        QTimer.singleShot(0, submit_manual)
        self.card.advance_model.click()
        settle()
        self.assertEqual(fields, [""])
        data = self.page._current_data
        self.assertNotEqual(data["analysis_request_id"], previous["analysis_request_id"])
        self.assertEqual(data["raw_water_quality"], self.manual)
        table = self.page.parameter_table
        self.assertEqual(table.sample_id_lbl.text(), data["sample_ref_number"])
        self.assertEqual(set(table._cards), set(self.manual) - {"flow_rate"})
        for key, card in table._cards.items():
            self.assertEqual(card.value_lbl.text(), f"{self.manual[key]:.2f}")
        self.assertEqual(self.card.chemical_lbl.text(), "PACl")
        self.assertEqual(self.card.dosage_val_lbl.text(), "21.00")

    def test_switching_only_changes_the_view(self):
        self.page.show_prediction(dosage_recommendation_payload)
        original = deepcopy(self.page._current_data)
        self.assertEqual(self.card.alt_btn.accessibleName(), "Check Alternative Prediction")
        for _ in range(3):
            self.card.alt_btn.click()
            self.assertIsNone(self.app.activeModalWidget())
            self.assertEqual(self.card.role_badge.text(), "Alternative")
            self.assertEqual(self.card.chemical_lbl.text(), "PACl")
            self.assertEqual(self.card.dosage_val_lbl.text(), "18.00")
            self.assertTrue(self.card.warning_lbl.isVisible())
            self.assertTrue(self.card.volume_val_lbl.isVisible())
            self.assertEqual(self.card.volume_val_lbl.text(), "6.00 mL")
            self.assertEqual(self.card.dispense_caption.text(), "Comparison volume")
            self.assertFalse(self.bar.validate_btn.isEnabled())
            self.card.alt_btn.click()
            self.assertEqual(self.card.role_badge.text(), "Recommended")
            self.assertEqual(self.card.chemical_lbl.text(), "Aluminum sulfate")
            self.assertEqual(self.card.volume_val_lbl.text(), "14.00 mL")
            self.assertEqual(self.card.dispense_caption.text(), "Stock solution to dispense")
            self.assertNotIn("PACl", self.card.sample_concentration_caption.text())
            self.assertFalse(self.card.warning_lbl.isVisible())
            self.assertTrue(self.bar.validate_btn.isEnabled())
        self.assertEqual(self.page._current_data, original)
        self.assertEqual(self.received, [])

    def test_pacl_warning_and_validation_guard(self):
        self.page.show_prediction(advanced_dosage_recommendation_payload)
        self.assertTrue(self.card.warning_lbl.isVisible())
        self.assertEqual(
            self.card.warning_lbl.text(),
            "PACl treatment is currently unsupported by the dispensing system. This prediction is provided for comparison purposes only.",
        )
        self.assertEqual(self.card.role_badge.text(), "Recommended")
        self.assertFalse(self.bar.validate_btn.isEnabled())
        self.bar.validate_btn.click()
        self.page._handle_validate()
        self.assertEqual(self.received, [])

    def test_pacl_comparison_never_appears_as_dispensing(self):
        self.page.prediction_service.pacl_stock_mg_per_ml = 3
        self.page._handle_advance_model_submit(self.manual)
        self.assertIn("3.00 mg/mL", self.card.sample_concentration_caption.text())
        self.assertEqual(self.card.volume_val_lbl.text(), "7.00 mL")
        self.assertEqual(self.card.dispense_caption.text(), "Comparison volume")
        self.assertTrue(self.card.dispense_caption.isVisible())
        self.assertTrue(self.card.volume_val_lbl.isVisible())
        self.assertTrue(self.card.warning_lbl.isVisible())
        self.assertFalse(self.bar.validate_btn.isEnabled())

    def test_missing_pacl_stock_clears_previous_volume_and_still_allows_alum(self):
        self.page.prediction_service.pacl_stock_mg_per_ml = 3
        self.page._handle_advance_model_submit(self.manual)
        self.assertEqual(self.card.volume_val_lbl.text(), "7.00 mL")
        self.page.prediction_service.pacl_stock_mg_per_ml = None
        self.page._handle_advance_model_submit(self.manual)
        self.assertEqual(self.card.volume_val_lbl.text(), "— mL")
        self.assertIn("unavailable", self.card.sample_concentration_caption.text())
        self.assertTrue(self.card.warning_lbl.isVisible())
        self.assertFalse(self.bar.validate_btn.isEnabled())
        self.card.alt_btn.click()
        self.assertEqual(self.card.volume_val_lbl.text(), "16.00 mL")
        self.bar.validate_btn.click()
        self.assertEqual(self.received[0]["selected_for_validation"], "alternative_prediction")

    def test_pacl_volume_rounds_only_for_display(self):
        self.page.prediction_service.pacl_stock_mg_per_ml = 11
        self.page._handle_advance_model_submit(self.manual)
        self.assertEqual(self.card.volume_val_lbl.text(), "1.91 mL")
        self.assertAlmostEqual(
            self.page._current_data["main_prediction"]["volume_to_dispense"], 21 / 11
        )

    def test_only_explicit_validation_selects_alternative(self):
        self.page.show_prediction(advanced_dosage_recommendation_payload)
        self.card.alt_btn.click()
        self.assertTrue(self.bar.validate_btn.isEnabled())
        self.assertIn("Alternative", self.bar.validate_btn.text())
        self.assertIn("PACl", self.card.model_caption.text())
        self.assertFalse(self.card.warning_lbl.isVisible())
        self.assertFalse(self.received)
        self.bar.validate_btn.click()
        self.assertEqual(len(self.received), 1)
        request = self.received[0]
        self.assertEqual(request["selected_for_validation"], "alternative_prediction")
        self.assertEqual(request["main_prediction"]["predicted_treatment"], "PACL")
        self.assertEqual(request["alternative_prediction"]["predicted_dosage"], 32)
        self.assertNotIn("recommendation", request)
        self.assertIsNone(self.page._current_data["selected_for_validation"])

    def test_new_manual_prediction_returns_to_main(self):
        self.page._handle_advance_model_submit(self.manual)
        self.card.alt_btn.click()
        self.manual["ph"] = 5.7
        self.page._handle_advance_model_submit(self.manual)
        self.assertEqual(self.card.role_badge.text(), "Recommended")
        self.assertTrue(self.card.warning_lbl.isVisible())
        self.assertEqual(self.page.parameter_table._cards["ph"].value_lbl.text(), "5.70")

    def test_settings_change_requires_a_fresh_prediction(self):
        self.page.show_prediction(dosage_recommendation_payload)
        self.settings["id"] += 1
        self.bar.validate_btn.click()
        self.assertFalse(self.received)
        self.assertIn("Settings changed", self.page.note.text())

    def test_reset_clears_warning_card_values_and_pending_analysis(self):
        self.page.show_prediction(advanced_dosage_recommendation_payload)
        self.bar.reset_btn.click()
        self.assertFalse(self.card.warning_lbl.isVisible())
        self.assertFalse(self.card.alt_btn.isVisible())
        self.assertIsNone(self.page._current_data)
        self.assertEqual(self.page.parameter_table._cards["ph"].value_lbl.text(), "--")
        self.bar.chamber_switch.setChecked(True)
        self.bar.start_btn.click()
        self.page._reset()
        self.page.prediction_service._finish_prediction()
        self.assertIsNone(self.page._current_data)
        self.assertFalse(self.page.prediction_service.is_busy)
        self.assertTrue(self.card.advance_model.isEnabled())


class TreatmentHandoffTests(QtCase):
    def setUp(self):
        self.window = MainWindow()
        self.addCleanup(self.close_widget, self.window)
        self.page = self.window.dosage_recommendation
        self.treatment = self.window.treatment
        self.window._navigate_to(self.page)
        self.window.show()
        settle()

    def test_navigation_toggle_and_validation_preserve_service_counter(self):
        service = self.window.prediction_service
        self.assertIs(service, self.page.prediction_service)
        manual = advanced_dosage_recommendation_payload["raw_water_quality"]
        self.page._handle_advance_model_submit(manual)
        self.assertEqual(self.page._current_data["sample_ref_number"], "SMPL-0001")
        self.page.prediction_panel.alt_btn.click()
        self.page.action_bar.validate_btn.click()
        self.assertEqual(self.treatment._validation_data["sample_ref_number"], "SMPL-0001")
        self.window._navigate_to(self.window.settings)
        self.window._navigate_to(self.page)
        self.page._handle_advance_model_submit(manual)
        self.assertIs(self.window.prediction_service, service)
        self.assertEqual(self.page._current_data["sample_ref_number"], "SMPL-0002")

    def test_main_alum_handoff(self):
        self.page.show_prediction(dosage_recommendation_payload)
        self.page.action_bar.validate_btn.click()
        self.assertIs(self.window.pages.currentWidget(), self.treatment)
        self.assertEqual(
            self.treatment._validation_data["selected_for_validation"], "main_prediction"
        )
        self.assertEqual(self.treatment._current_dosage, 28)
        self.assertEqual(self.treatment._current_volume, 14)

    def test_alternative_handoff_preserves_both_predictions(self):
        self.page.show_prediction(advanced_dosage_recommendation_payload)
        self.page.prediction_panel.alt_btn.click()
        self.page.action_bar.validate_btn.click()
        data = self.treatment._validation_data
        self.assertIs(self.window.pages.currentWidget(), self.treatment)
        self.assertEqual(data["selected_for_validation"], "alternative_prediction")
        self.assertEqual(
            data["main_prediction"], advanced_dosage_recommendation_payload["main_prediction"]
        )
        self.assertEqual(
            data["alternative_prediction"],
            advanced_dosage_recommendation_payload["alternative_prediction"],
        )
        self.assertEqual(data["raw_water_quality"]["flow_rate"], 800)
        self.assertEqual(self.treatment._current_dosage, 32)
        self.assertEqual(self.treatment._current_volume, 16)
        self.assertEqual(self.treatment.summary_bar.pred_val.text(), "32.00 mg/L")
        self.assertIn("ALUMINUM SULFATE", self.treatment.summary_bar.dose_title.text())
        self.assertEqual(data["recommendation"]["predicted_treatment"], "ALUMINUM_SULFATE")
        data["recommendation"]["predicted_dosage"] = 999
        self.assertEqual(data["alternative_prediction"]["predicted_dosage"], 32)
        self.assertNotIn("recommendation", self.page._current_data)

    def test_direct_pacl_or_missing_selection_never_opens_treatment(self):
        for key in ("main_prediction", None):
            data = dict(advanced_dosage_recommendation_payload, selected_for_validation=key)
            self.window._handle_validate_dosage(data)
            self.assertIsNone(self.treatment._validation_data)
            self.assertIs(self.window.pages.currentWidget(), self.page)

    def test_pacl_volume_cannot_replace_the_selected_alum_target(self):
        manual = advanced_dosage_recommendation_payload["raw_water_quality"]
        self.window.prediction_service.pacl_stock_mg_per_ml = 3
        self.page._handle_advance_model_submit(manual)
        result = deepcopy(self.page._current_data)
        self.page.action_bar.validate_btn.click()
        self.assertIsNone(self.treatment._validation_data)
        self.page.prediction_panel.alt_btn.click()
        self.page.action_bar.validate_btn.click()
        sample = self.treatment._validation_data
        self.assertEqual(sample["main_prediction"]["predicted_treatment"], "PACL")
        self.assertEqual(sample["main_prediction"]["volume_to_dispense"], 7)
        self.assertEqual(sample["recommendation"]["volume_to_dispense"], 16)
        self.assertEqual(sample["recommendation"]["id"], result["alternative_prediction"]["id"])
        self.assertEqual(self.treatment._current_volume, 16)
        self.assertEqual(self.treatment.summary_bar.vol_val.text(), "16.00 mL")

    def test_live_settings_service_controls_next_prediction(self):
        request = deepcopy(create_settings_payload)
        request["concentration_config"]["alum_mass_g"] = 4
        service = self.window.settings.settings_service
        service.create_configuration(request)
        service._timer.start(0)
        settle()
        self.page._handle_advance_model_submit(
            advanced_dosage_recommendation_payload["raw_water_quality"]
        )
        self.page.prediction_panel.alt_btn.click()
        self.assertEqual(self.page.prediction_panel.volume_val_lbl.text(), "8.00 mL")
        self.page.action_bar.validate_btn.click()
        self.assertEqual(self.treatment._current_volume, 8)
        self.assertEqual(self.treatment._alum_mass_g, 4)

    def test_small_and_default_windows_keep_five_cards_and_warning_visible(self):
        self.page.show_prediction(advanced_dosage_recommendation_payload)
        for size in [(800, 500), (1024, 600)]:
            self.window.resize(*size)
            settle()
            panel = self.page.prediction_panel
            stamp = self.page.parameter_table.timestamp_lbl
            self.assertTrue(stamp.isVisible())
            self.assertGreaterEqual(stamp.width(), stamp.minimumSizeHint().width())
            self.assertTrue(self.page.rect().contains(panel.geometry()))
            self.assertTrue(panel.warning_lbl.isVisible())
            self.assertTrue(panel.rect().contains(panel.warning_lbl.geometry()))
            self.assertTrue(panel.volume_val_lbl.isVisible())
            self.assertTrue(panel.rect().contains(panel.volume_val_lbl.geometry()))
            self.assertLess(
                panel.volume_val_lbl.geometry().bottom(), panel.warning_lbl.geometry().top()
            )
            self.assertLess(
                panel.warning_lbl.geometry().bottom(), panel.advance_model.geometry().top()
            )
            for card in self.page.parameter_table._cards.values():
                self.assertTrue(card.isVisible())
                self.assertGreaterEqual(
                    card.value_lbl.width(), card.value_lbl.minimumSizeHint().width()
                )


if __name__ == "__main__":
    unittest.main()
