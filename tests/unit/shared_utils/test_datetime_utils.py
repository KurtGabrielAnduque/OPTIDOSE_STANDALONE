"""OptiDose datetime tests. Run with unittest discovery from the project root."""

import unittest
from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch

from app.utils import datetime_utils as dt


class ClockTests(unittest.TestCase):
    def test_current_utc_timestamp_round_trips(self):
        value = dt.get_current_utc_timestamp()
        self.assertTrue(value.endswith("Z"))
        self.assertEqual(datetime.fromisoformat(value).utcoffset(), timedelta(0))
        self.assertEqual(dt.parse_timestamp(value), datetime.fromisoformat(value))

    def test_service_timestamp_preserves_microseconds(self):
        now = datetime(2026, 12, 28, 6, 35, 20, 123456, tzinfo=UTC)
        with patch.object(dt, "_now_utc", return_value=now):
            self.assertEqual(dt.get_current_utc_timestamp(), "2026-12-28T06:35:20.123456Z")

    def test_current_manila_date_changes_at_1600_utc(self):
        for hour, minute, expected in (
            (15, 59, date(2026, 12, 31)),
            (16, 0, date(2027, 1, 1)),
        ):
            now = datetime(2026, 12, 31, hour, minute, tzinfo=UTC)
            with self.subTest(now=now), patch.object(dt, "_now_utc", return_value=now):
                self.assertEqual(dt.get_current_manila_date(), expected)


class ParseTimestampTests(unittest.TestCase):
    def test_equivalent_offsets_normalize_to_one_utc_instant(self):
        expected = datetime(2026, 12, 28, 6, 35, 20, tzinfo=UTC)
        for value in (
            "2026-12-28T06:35:20Z",
            "2026-12-28T06:35:20+00:00",
            "2026-12-28T14:35:20+08:00",
            "2026-12-28T01:35:20-05:00",
            "2026-12-28T12:05:20+05:30",
        ):
            with self.subTest(value=value):
                parsed = dt.parse_timestamp(value)
                self.assertEqual(parsed, expected)
                self.assertIs(parsed.tzinfo, UTC)

    def test_aware_datetime_input_is_preserved(self):
        source = datetime(2026, 12, 28, 14, 35, 20, tzinfo=dt.MANILA_TZ)
        result = dt.parse_timestamp(source)
        self.assertEqual(result.isoformat(), "2026-12-28T06:35:20+00:00")
        self.assertEqual(source.isoformat(), "2026-12-28T14:35:20+08:00")

    def test_fractional_seconds_and_surrounding_whitespace(self):
        source = "  2026-11-19T10:15:59.009215Z  "
        self.assertEqual(dt.parse_timestamp(source).microsecond, 9215)
        self.assertEqual(dt.format_datetime(source), "2026-11-19 18:15:59")

    def test_missing_and_wrong_types_are_unavailable(self):
        for value in (None, "", "  ", 0, 1234, True, [], {}, date(2026, 12, 1)):
            with self.subTest(value=value):
                self.assertIsNone(dt.parse_timestamp(value))

    def test_naive_timestamps_are_never_assigned_the_pc_timezone(self):
        for value in ("2026-12-01T09:45:00", datetime(2026, 12, 1, 9, 45)):
            with self.subTest(value=value):
                self.assertIsNone(dt.parse_timestamp(value))
                self.assertIsNone(dt.convert_to_manila_time(value))

    def test_rejects_invalid_calendar_dates_and_clock_values(self):
        for value in (
            "2026-02-29T06:35:20Z",
            "2026-04-31T00:00:00Z",
            "2026-13-01T00:00:00Z",
            "2026-12-28T24:00:00Z",
            "2026-12-28T06:60:00Z",
            "2026-12-28T06:35:61Z",
        ):
            with self.subTest(value=value):
                self.assertIsNone(dt.parse_timestamp(value))

    def test_rejects_incomplete_or_malformed_timestamps(self):
        for value in (
            "bad-date",
            "2026-12-28",
            "2026-12-28T06:35Z",
            "2026-12-28X06:35:20Z",
            "2026-12-28T06:35:20+08",
            "2026-12-28T06:35:20+07:60",
            "2026-12-28T06:35:20-24:00",
            "2026-12-28T06:35:20Zextra",
        ):
            with self.subTest(value=value):
                self.assertIsNone(dt.parse_timestamp(value))

    def test_out_of_range_conversions_do_not_crash(self):
        self.assertIsNone(dt.parse_timestamp("0001-01-01T00:00:00+08:00"))
        self.assertIsNone(dt.convert_to_manila_time("9999-12-31T20:00:00Z"))
        self.assertEqual(dt.format_datetime("9999-12-31T20:00:00Z"), "Unavailable")


class ManilaTimeTests(unittest.TestCase):
    def test_manila_conversion_preserves_instant(self):
        stamp = datetime(2026, 12, 28, 6, 35, 20, tzinfo=UTC)
        local = dt.convert_to_manila_time(stamp)
        self.assertEqual(local, stamp)
        self.assertEqual(local.utcoffset(), timedelta(hours=8))
        self.assertEqual(local.isoformat(), "2026-12-28T14:35:20+08:00")

    def test_manila_input_is_not_shifted_twice(self):
        self.assertEqual(dt.format_datetime("2026-12-28T14:35:20+08:00"), "2026-12-28 14:35:20")

    def test_midnight_changes_local_calendar_date(self):
        self.assertEqual(dt.format_datetime("2026-11-19T15:59:59Z"), "2026-11-19 23:59:59")
        self.assertEqual(dt.format_datetime("2026-11-19T16:00:00Z"), "2026-11-20 00:00:00")

    def test_month_rollover(self):
        self.assertEqual(dt.format_date("2026-04-30T17:30:00Z"), "2026-05-01")

    def test_year_rollover(self):
        self.assertEqual(dt.format_datetime("2026-12-31T16:05:00Z"), "2027-01-01 00:05:00")

    def test_leap_day_rollover(self):
        self.assertEqual(dt.format_date("2028-02-28T16:00:00Z"), "2028-02-29")
        self.assertEqual(dt.format_date("2028-02-29T16:00:00Z"), "2028-03-01")

    def test_sunday_utc_can_be_monday_in_manila(self):
        stamp = "2026-12-27T17:05:00Z"
        local = dt.convert_to_manila_time(stamp)
        self.assertEqual(local.weekday(), 0)
        self.assertEqual(dt.format_date(stamp), "2026-12-28")
        self.assertEqual(dt.format_time(stamp), "01:05:00")


class DisplayTests(unittest.TestCase):
    def test_year_has_four_digits_on_all_platforms(self):
        self.assertEqual(dt.format_date(date(999, 1, 2)), "0999-01-02")
        self.assertEqual(dt.format_datetime("0999-01-02T00:00:00Z"), "0999-01-02 08:00:00")

    def test_24_hour_display_uses_zero_padded_fields(self):
        stamp = "2026-01-04T05:02:03Z"
        self.assertEqual(dt.format_datetime(stamp), "2026-01-04 13:02:03")
        self.assertEqual(dt.format_date(stamp), "2026-01-04")
        self.assertEqual(dt.format_time(stamp), "13:02:03")

    def test_fractional_seconds_do_not_round_into_next_day(self):
        stamp = "2026-12-31T15:59:59.999999Z"
        self.assertEqual(dt.format_datetime(stamp), "2026-12-31 23:59:59")

    def test_datetime_input_is_converted_before_extracting_day(self):
        instant = datetime(2026, 12, 31, 19, 45, tzinfo=UTC)
        self.assertEqual(dt.format_date(instant), "2027-01-01")

    def test_calendar_dates_remain_calendar_dates(self):
        for value in (date(2026, 12, 28), "2026-12-28"):
            with self.subTest(value=value):
                self.assertEqual(dt.format_date(value), "2026-12-28")
                self.assertIsNone(dt.parse_timestamp(value))
                self.assertEqual(dt.format_time(value), "Unavailable")

    def test_impossible_calendar_date_uses_fallback(self):
        self.assertEqual(dt.format_date("2026-02-30", fallback="Unknown"), "Unknown")

    def test_default_and_custom_fallbacks(self):
        for formatter in (dt.format_datetime, dt.format_date, dt.format_time):
            for value in (None, "bad-date", "2026-12-28T06:35:20"):
                with self.subTest(formatter=formatter.__name__, value=value):
                    self.assertEqual(formatter(value), "Unavailable")
                    self.assertEqual(formatter(value, fallback="Pending"), "Pending")
                    self.assertEqual(formatter(value, fallback=""), "")


if __name__ == "__main__":
    unittest.main()
