"""Part 4. Exercise the real Settings page, modal and mock service together."""

import json
from copy import deepcopy
from datetime import datetime, timedelta
from time import monotonic
from unittest import TestCase

from app.mock_services.mock_settings_service import MockSettingsService
from app.mock_data.settings_payload import settings_payload
from app.ui.pages.settings.settings_page import SettingsPage
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QPushButton
from test_modal import app, req


def wait_for(done):
    deadline = monotonic() + 2
    while not done():
        if monotonic() > deadline:
            raise AssertionError("Timed out waiting for a mock service reply")
        QTest.qWait(5)


def fill(dialog, request):
    analysis = request["analysis_config"]
    coag = request["coagulation_config"]
    stock = request["concentration_config"]
    dialog.name_input.setText(request["name"])
    dialog.stirring_speed_input.setText(str(analysis["stirring_speed"]))
    dialog.stirring_dur_input.setText(str(analysis["stirring_duration"]))
    dialog.flash_speed_input.setText(str(coag["flash_mixing_speed"]))
    dialog.flash_dur_input.setText(str(coag["flash_mixing_duration"]))
    dialog.dispense_timing_input.setText(str(coag["coagulant_dispense_timing"]))
    dialog.settling_dur_input.setText(str(coag["settling_duration"]))
    dialog.stock_solution_volume_input.setText(str(stock["stock_solution_volume_l"]))
    dialog.alum_mass_input.setText(str(stock["alum_mass_g"]))
    for seq in coag["slow_mixing_configurations"]:
        dialog.add_seq_btn.click()
        row = dialog._sequence_rows[-1]
        row.rpm_input.setText(str(seq["rpm"]))
        row.duration_input.setText(str(seq["duration"]))


class PageSaves(TestCase):
    def setup_page(self, seed=settings_payload):
        self.page = SettingsPage(deepcopy(seed))
        self.page.show()
        self.service = self.page.settings_service
        self.service._timer.setInterval(25)
        self.sent, self.saved, self.errors, self.finished = [], [], [], []
        self.page.settings_submitted.connect(self.sent.append)
        self.service.configuration_saved.connect(self.saved.append)
        self.service.save_failed.connect(self.errors.append)
        app.processEvents()

    def open_form(self, request=req):
        if self.page.create_btn.isVisible():
            self.page.create_btn.click()
        else:
            self.page.empty_state_widget.findChild(QPushButton).click()
        modal = self.page._modal
        modal.finished.connect(self.finished.append)
        fill(modal, request)
        app.processEvents()
        return modal

    def tearDown(self):
        self.page.close()
        self.page.deleteLater()
        QTest.qWait(2)

    def test_first_save_from_empty_page_matches_finalized_payload(self):
        self.setup_page(None)
        self.assertTrue(self.page.empty_state_widget.isVisible())
        m = self.open_form()
        m.save_btn.click()
        self.assertEqual(json.dumps(self.sent, sort_keys=True), json.dumps([req], sort_keys=True))
        self.assertIsNone(self.service.get_active_configuration())
        self.assertEqual(self.finished, [])
        wait_for(lambda: self.page._modal is None)
        self.assertEqual(self.finished, [QDialog.DialogCode.Accepted])
        self.assertEqual(len(self.saved), 1)
        saved = self.saved[0]
        self.assertEqual(set(saved), set(settings_payload))
        self.assertEqual(
            saved, {**req, "id": 1, "is_active": True, "created_at": saved["created_at"]}
        )
        self.assertEqual(datetime.fromisoformat(saved["created_at"]).utcoffset(), timedelta(0))
        self.assertEqual(self.page._active_settings, saved)
        self.assertEqual(self.service.get_active_configuration(), saved)
        self.assertTrue(self.page.scroll_area.isVisible())
        self.assertFalse(self.page.empty_state_widget.isVisible())

    def test_custom_request_switches_active_only_after_success(self):
        self.setup_page()
        edited = deepcopy(req)
        edited["name"] = "Test operator"
        edited["analysis_config"]["stirring_speed"] = 181
        edited["coagulation_config"]["coagulant_dispense_timing"] = 0
        edited["coagulation_config"]["slow_mixing_configurations"].pop()
        edited["concentration_config"] = {"stock_solution_volume_l": 1.75, "alum_mass_g": 3.25}
        m = self.open_form(edited)
        m.save_btn.click()
        self.assertEqual(self.sent, [edited])
        self.assertEqual(self.page._active_settings, settings_payload)
        self.assertEqual(self.service.list_configurations(), [settings_payload])
        wait_for(lambda: self.page._modal is None)
        old, new = self.service.list_configurations()
        self.assertEqual(old, {**settings_payload, "is_active": False})
        self.assertEqual(
            new, {**edited, "id": 2, "is_active": True, "created_at": new["created_at"]}
        )
        self.assertEqual(self.page.operator_lbl.text(), "Operator: Test operator")
        self.assertEqual(self.page._active_settings, new)
        self.assertTrue(self.page.display_widget.isVisible())

    def test_failure_keeps_entries_and_permits_one_retry(self):
        self.setup_page()
        self.service.fail_next_save = True
        m = self.open_form()
        m.name_input.setText("Retry test")
        m.save_btn.click()
        wait_for(lambda: self.errors)
        self.assertEqual(self.finished, [])
        self.assertTrue(m.isVisible())
        self.assertTrue(m.error_banner.isVisible())
        self.assertEqual(m.error_banner.text(), self.errors[0])
        self.assertTrue(
            m.scroll.isEnabled() and m.save_btn.isEnabled() and m.cancel_btn.isEnabled()
        )
        self.assertEqual(m.save_btn.text(), "Save Configuration")
        self.assertEqual(self.service.list_configurations(), [settings_payload])
        self.assertEqual(self.page._active_settings, settings_payload)
        self.assertEqual(self.saved, [])
        m.save_btn.click()
        self.assertFalse(m.error_banner.isVisible())
        wait_for(lambda: self.page._modal is None)
        self.assertEqual(self.sent, [{**req, "name": "Retry test"}] * 2)
        self.assertEqual(len(self.saved), 1)
        self.assertEqual(self.saved[0]["id"], 2)
        self.assertEqual(self.page.operator_lbl.text(), "Operator: Retry test")

    def test_pending_submit_blocks_duplicate_cancel_escape_and_close(self):
        self.setup_page()
        m = self.open_form()
        m.save_btn.click()
        self.assertEqual(m.save_btn.text(), "Saving...")
        self.assertFalse(m.scroll.isEnabled())
        self.assertFalse(m.cancel_btn.isEnabled())
        self.assertFalse(m.save_btn.isEnabled())
        m.save_btn.click()
        m._handle_submit()
        m.cancel_btn.click()
        QTest.keyClick(m, Qt.Key.Key_Escape)
        m.close()
        self.assertTrue(m.isVisible())
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.finished, [])
        wait_for(lambda: self.page._modal is None)
        self.assertEqual(self.finished, [QDialog.DialogCode.Accepted])
        self.assertEqual(len(self.saved), 1)
        self.assertEqual(len(self.service.list_configurations()), 2)

    def test_invalid_form_never_reaches_service(self):
        self.setup_page()
        m = self.open_form()
        m.dispense_timing_input.setText(m.flash_dur_input.text())
        m.save_btn.click()
        self.assertTrue(m.error_banner.isVisible())
        self.assertTrue(m.save_btn.isEnabled())
        self.assertFalse(self.service._timer.isActive())
        self.assertEqual(self.sent, [])
        self.assertEqual(self.service.list_configurations(), [settings_payload])
        m.cancel_btn.click()

    def test_cancel_and_reopen_without_duplicate_connections(self):
        self.setup_page()
        m = self.open_form()
        m.cancel_btn.click()
        self.assertIsNone(self.page._modal)
        self.assertEqual(self.sent, [])
        for name in ("First save", "Second save"):
            m = self.open_form({**req, "name": name})
            m.save_btn.click()
            wait_for(lambda: self.page._modal is None)
        self.assertEqual(len(self.sent), 2)
        self.assertEqual([s["id"] for s in self.saved], [2, 3])
        self.assertEqual(
            [s["is_active"] for s in self.service.list_configurations()], [False, False, True]
        )
        self.assertEqual(self.page.operator_lbl.text(), "Operator: Second save")

    def test_utc_timestamp_displays_manila_date(self):
        self.setup_page({**settings_payload, "created_at": "2026-11-19T16:00:00Z"})
        self.assertEqual(self.page.date_lbl.text(), "Created: Nov 20, 2026 • 12:00 AM")


class MockSaves(TestCase):
    def setUp(self):
        self.service = MockSettingsService(settings_payload, delay_ms=1)
        self.saved, self.errors = [], []
        self.service.configuration_saved.connect(self.saved.append)
        self.service.save_failed.connect(self.errors.append)

    def tearDown(self):
        self.service.deleteLater()
        QTest.qWait(2)

    def test_invalid_direct_requests_leave_active_record_untouched(self):
        for group, key, bad in [
            (None, "is_active", True),
            (None, "created_at", "today"),
            (None, "id", 42),
            (None, "name", "   "),
            ("coagulation_config", "coagulant_dispense_timing", 8),
            ("coagulation_config", "coagulant_dispense_timing", -1),
            ("coagulation_config", "slow_mixing_configurations", []),
            (
                "coagulation_config",
                "slow_mixing_configurations",
                [dict(sequence_no=2, rpm=50, duration=5)],
            ),
            ("analysis_config", "stirring_speed", True),
            ("concentration_config", "stock_solution_volume_l", 0),
            ("concentration_config", "alum_mass_g", float("nan")),
            ("concentration_config", "alum_mass_g", 1.234),
            ("concentration_config", "stock_concentration", 2),
        ]:
            with self.subTest(field=key, bad=bad):
                draft = deepcopy(req)
                target = draft[group] if group else draft
                target[key] = bad
                self.errors.clear()
                self.service.create_configuration(draft)
                wait_for(lambda: self.errors)
                self.assertEqual(self.saved, [])
                self.assertEqual(self.service.list_configurations(), [settings_payload])

    def test_nested_input_and_reply_are_independent_of_stored_record(self):
        draft = deepcopy(req)
        self.service.create_configuration(draft)
        draft["concentration_config"]["alum_mass_g"] = 888
        wait_for(lambda: self.saved)
        self.saved[0]["analysis_config"]["stirring_duration"] = 999
        self.service.list_configurations()[1]["name"] = "Changed copy"
        current = self.service.get_active_configuration()
        self.assertEqual({k: current[k] for k in req}, req)
        self.assertTrue(settings_payload["is_active"])

    def test_duplicate_during_pending_save_is_ignored(self):
        self.service.create_configuration(req)
        self.service.create_configuration({**req, "name": "Extra"})
        wait_for(lambda: self.saved)
        self.assertEqual([s["name"] for s in self.saved], [req["name"]])
        self.assertEqual(len(self.service.list_configurations()), 2)

    def test_legacy_seed_without_id(self):
        legacy = deepcopy(settings_payload)
        del legacy["id"]
        service = MockSettingsService(legacy, delay_ms=1)
        service.configuration_saved.connect(self.saved.append)
        service.create_configuration(req)
        wait_for(lambda: self.saved)
        self.assertEqual([s["id"] for s in service.list_configurations()], [1, 2])
        self.assertNotIn("id", legacy)
