from __future__ import annotations

import unittest

from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.promotion_metrics import (
    NO_CONTEST_FMAX_GAIN,
    compare_promotion_metrics,
)


class PromotionMetricsTests(unittest.TestCase):
    def test_compare_uses_contest_clock_fmax_as_primary_gain(self) -> None:
        delta = compare_promotion_metrics(
            contest_before=_metrics(wns=-0.25, fmax=235.294118),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
        )

        self.assertTrue(delta.improved)
        self.assertAlmostEqual(delta.delta_fmax_mhz, 8.608321, places=6)
        self.assertAlmostEqual(delta.delta_wns_ns, 0.15, places=6)
        self.assertIsNone(delta.rejection_reason)

    def test_no_gain_uses_stable_reason_code(self) -> None:
        delta = compare_promotion_metrics(
            contest_before=_metrics(wns=-0.25, fmax=235.294118),
            contest_after=_metrics(wns=-0.25, fmax=235.294118),
        )

        self.assertFalse(delta.improved)
        self.assertEqual(delta.rejection_reason, NO_CONTEST_FMAX_GAIN)

    def test_rejects_different_contest_clock_names(self) -> None:
        with self.assertRaisesRegex(ValueError, "same contest clock"):
            compare_promotion_metrics(
                contest_before=_metrics(clock_name="clk_a", wns=-0.25, fmax=235.0),
                contest_after=_metrics(clock_name="clk_b", wns=-0.10, fmax=243.0),
            )


def _metrics(
    *,
    wns: float,
    fmax: float,
    clock_name: str = "clk_fpl26contest",
) -> ContestClockMetrics:
    return ContestClockMetrics(
        clock_name=clock_name,
        period_ns=4.0,
        wns_ns=wns,
        fmax_mhz=fmax,
        path_group=clock_name,
    )


if __name__ == "__main__":
    unittest.main()
