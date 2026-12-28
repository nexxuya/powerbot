import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from stats import calculate_period_durations, get_period_bounds


KYIV = ZoneInfo("Europe/Kyiv")


class PeriodDurationsTests(unittest.TestCase):
    def test_carries_state_across_the_start_of_the_period(self):
        start = 1_000
        end = start + 7 * 24 * 60 * 60
        on_change = start + 2 * 24 * 60 * 60
        off_change = start + 5 * 24 * 60 * 60

        self.assertEqual(
            calculate_period_durations(
                start,
                end,
                [(start - 1, 1), (on_change, 0), (off_change, 1)],
            ),
            (4 * 24 * 60 * 60, 3 * 24 * 60 * 60, 7 * 24 * 60 * 60),
        )

    def test_reports_partial_coverage_when_no_baseline_exists(self):
        start = 1_000
        end = start + 7 * 24 * 60 * 60
        first_change = start + 2 * 24 * 60 * 60
        second_change = first_change + 24 * 60 * 60

        self.assertEqual(
            calculate_period_durations(
                start, end, [(first_change, 1), (second_change, 0)]
            ),
            (24 * 60 * 60, 4 * 24 * 60 * 60, 5 * 24 * 60 * 60),
        )

    def test_transition_at_period_start_establishes_initial_state(self):
        self.assertEqual(
            calculate_period_durations(100, 160, [(100, 0)]),
            (0, 60, 60),
        )

    def test_keeps_database_order_for_transitions_with_the_same_timestamp(self):
        self.assertEqual(
            calculate_period_durations(100, 160, [(100, 0), (100, 1)]),
            (60, 0, 60),
        )

    def test_returns_zero_coverage_when_history_is_empty(self):
        self.assertEqual(calculate_period_durations(100, 160, []), (0, 0, 0))


class PeriodBoundsTests(unittest.TestCase):
    def test_rolling_periods_end_at_the_current_time(self):
        now = datetime(2026, 12, 28, 14, 0, tzinfo=KYIV)
        now_ts = int(now.timestamp())

        self.assertEqual(
            get_period_bounds("7d", now),
            (now_ts - 7 * 24 * 60 * 60, now_ts),
        )
        self.assertEqual(
            get_period_bounds("3d", now),
            (now_ts - 3 * 24 * 60 * 60, now_ts),
        )

    def test_today_and_yesterday_use_kyiv_calendar_boundaries(self):
        now = datetime(2026, 12, 28, 14, 0, tzinfo=KYIV)
        today_start = datetime(2026, 12, 28, tzinfo=KYIV)
        yesterday_start = datetime(2026, 12, 27, tzinfo=KYIV)

        self.assertEqual(
            get_period_bounds("today", now),
            (int(today_start.timestamp()), int(now.timestamp())),
        )
        self.assertEqual(
            get_period_bounds("yesterday", now),
            (int(yesterday_start.timestamp()), int(today_start.timestamp())),
        )

    def test_unknown_period_is_rejected(self):
        with self.assertRaises(ValueError):
            get_period_bounds("unknown", datetime.now(KYIV))


if __name__ == "__main__":
    unittest.main()
