"""Verify that OptiDose services use the shared UTC clock.

Save under tests/unit/ and run from the OPTIDOSE_STANDALONE root:
python -m unittest discover -s tests/unit -p "test_service_timestamps.py" -v
"""

import os
import unittest
from copy import deepcopy
from datetime import UTC, datetime
from unittest.mock import patch

from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QApplication

from app.mock_data.dosage_data import manual_prediction_input
from app.mock_data.settings_payload import create_settings_payload, settings_payload
from app.mock_services.mock_prediction_service import MockPredictionService
from app.mock_services.mock_settings_service import MockSettingsService
from app.utils import datetime_utils

# It is already the next day in Manila. Services should still emit the UTC instant.
FIXED_UTC = datetime(2026, 12, 28, 16, 5, 0, 123456, tzinfo=UTC)
EXPECTED = "2026-12-28T16:05:00.123456Z"


class ServiceTimestampTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        # Freeze only the shared clock. The real formatter and services still run.
        clock = patch.object(datetime_utils, "_now_utc", return_value=FIXED_UTC)
        self.addCleanup(clock.stop)
        self.now = clock.start()

    def _check_timestamp(self, replies, key):
        # Manual predictions finish immediately. The other two paths use a Qt timer.
        if replies.count() == 0:
            self.assertTrue(replies.wait(2000), f"No service response for {key}")
        self.assertEqual(replies.count(), 1)
        payload = replies.at(0)[0]
        self.assertEqual(payload[key], EXPECTED, f"Check the shared UTC helper for {key}")
        self.now.assert_called_once_with()

    def test_settings_created_at_uses_shared_clock(self):
        service = MockSettingsService(delay_ms=0)
        self.addCleanup(service.deleteLater)
        replies = QSignalSpy(service.configuration_saved)
        service.create_configuration(deepcopy(create_settings_payload))
        self._check_timestamp(replies, "created_at")

    def test_standard_analyzed_at_uses_shared_clock(self):
        service = MockPredictionService(lambda: settings_payload, delay_ms=0)
        self.addCleanup(service.deleteLater)
        replies = QSignalSpy(service.prediction_completed)
        service.start_water_analysis()
        self._check_timestamp(replies, "analyzed_at")

    def test_advanced_analyzed_at_uses_shared_clock(self):
        service = MockPredictionService(lambda: settings_payload, delay_ms=0)
        self.addCleanup(service.deleteLater)
        replies = QSignalSpy(service.prediction_completed)
        service.run_advanced_prediction(dict(manual_prediction_input))
        self._check_timestamp(replies, "analyzed_at")


if __name__ == "__main__":
    unittest.main()
