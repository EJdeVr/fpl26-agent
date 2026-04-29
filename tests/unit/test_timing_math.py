from __future__ import annotations

import math
import unittest

from fpl26_agent.utils.timing_math import contest_fmax_mhz


class TimingMathTests(unittest.TestCase):
    def test_contest_fmax_uses_period_minus_wns_for_negative_slack(self) -> None:
        self.assertAlmostEqual(contest_fmax_mhz(4.0, -0.25), 235.294117647, places=9)

    def test_contest_fmax_uses_period_minus_wns_for_positive_slack(self) -> None:
        self.assertAlmostEqual(contest_fmax_mhz(4.0, 0.5), 285.714285714, places=9)

    def test_contest_fmax_rejects_nonpositive_effective_period(self) -> None:
        with self.assertRaises(ValueError):
            contest_fmax_mhz(1.0, 1.0)

    def test_contest_fmax_rejects_nonfinite_values(self) -> None:
        with self.assertRaises(ValueError):
            contest_fmax_mhz(math.inf, 0.0)


if __name__ == "__main__":
    unittest.main()
