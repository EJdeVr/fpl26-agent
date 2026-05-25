from __future__ import annotations

import unittest

from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from tools.phase3.run_feature_extractor_benchmark import fast_gate_to_dict


class FeatureExtractorBenchmarkSerializationTests(unittest.TestCase):
    def test_fast_gate_serialization_preserves_raw_line(self) -> None:
        raw_line = (
            "FPL26_FAST_GATE schema_version=1 route_ok=1 hold_ok=1 "
            "pulse_width_ok=1 hold_wns_ns=0.042 pulse_width_violations=0"
        )
        serialized = fast_gate_to_dict(
            FastGateResult(
                route_ok=True,
                hold_pulse=HoldPulseResult(
                    hold_ok=True,
                    pulse_width_ok=True,
                    hold_wns_ns=0.042,
                    pulse_width_violations=0,
                ),
                raw_line=raw_line,
            )
        )

        self.assertIsNotNone(serialized)
        assert serialized is not None
        self.assertEqual(serialized["raw_line"], raw_line)


if __name__ == "__main__":
    unittest.main()
