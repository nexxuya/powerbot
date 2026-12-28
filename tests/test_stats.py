import unittest

from stats import calculate_weekly_durations


class WeeklyDurationsTests(unittest.TestCase):
    def test_carries_state_across_the_start_of_the_period(self):
        start = 1_000
        end = start + 7 * 24 * 60 * 60
        on_change = start + 2 * 24 * 60 * 60
        off_change = start + 5 * 24 * 60 * 60

        self.assertEqual(
            calculate_weekly_durations(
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
            calculate_weekly_durations(
                start, end, [(first_change, 1), (second_change, 0)]
            ),
            (24 * 60 * 60, 4 * 24 * 60 * 60, 5 * 24 * 60 * 60),
        )

    def test_transition_at_period_start_establishes_initial_state(self):
        self.assertEqual(
            calculate_weekly_durations(100, 160, [(100, 0)]),
            (0, 60, 60),
        )

    def test_keeps_database_order_for_transitions_with_the_same_timestamp(self):
        self.assertEqual(
            calculate_weekly_durations(100, 160, [(100, 0), (100, 1)]),
            (60, 0, 60),
        )

    def test_returns_zero_coverage_when_history_is_empty(self):
        self.assertEqual(calculate_weekly_durations(100, 160, []), (0, 0, 0))


if __name__ == "__main__":
    unittest.main()
