from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import sentinel, patch

from fpl26_agent.controller import (
    _control_loop_supports_action,
    run_phase7_control_loop,
)
from fpl26_agent.types import ActionId


class Phase7ControllerUnitTests(unittest.TestCase):
    def test_phase7_wrapper_delegates_to_general_loop_with_phase7(self) -> None:
        with patch(
            "fpl26_agent.controller.run_control_loop",
            return_value=sentinel.result,
        ) as run:
            result = run_phase7_control_loop(
                input_dcp=Path("in.dcp"),
                output_dcp=Path("out.dcp"),
                contest_clock="clk_fpl26contest",
                config=sentinel.config,
                run_id="run-p7",
                max_iterations=3,
                vivado_session_factory=sentinel.vivado_factory,
                rw_worker_factory=sentinel.rw_factory,
                candidate_store_factory=sentinel.store_factory,
                action_catalog=(sentinel.entry,),
            )

        self.assertIs(result, sentinel.result)
        kwargs = run.call_args.kwargs
        self.assertEqual(kwargs["current_phase"], 7)
        self.assertEqual(kwargs["run_id"], "run-p7")
        self.assertEqual(kwargs["max_iterations"], 3)
        self.assertIs(kwargs["config"], sentinel.config)
        self.assertIs(kwargs["vivado_session_factory"], sentinel.vivado_factory)
        self.assertIs(kwargs["rw_worker_factory"], sentinel.rw_factory)
        self.assertIs(kwargs["candidate_store_factory"], sentinel.store_factory)
        self.assertEqual(kwargs["action_catalog"], (sentinel.entry,))

    def test_control_loop_supports_prior_phases_and_p7_from_phase7(self) -> None:
        self.assertTrue(
            _control_loop_supports_action(
                ActionId.PHYSOPT_RUNTIME.value,
                current_phase=5,
            )
        )
        self.assertTrue(
            _control_loop_supports_action(
                ActionId.REPLICATE_CLUSTERED_SMALL.value,
                current_phase=6,
            )
        )
        self.assertFalse(
            _control_loop_supports_action(
                ActionId.MOVE_DETOUR_GUIDED.value,
                current_phase=6,
            )
        )
        self.assertTrue(
            _control_loop_supports_action(
                ActionId.MOVE_DETOUR_GUIDED.value,
                current_phase=7,
            )
        )
        self.assertTrue(
            _control_loop_supports_action(
                ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value,
                current_phase=7,
            )
        )
        for action_id in (
            ActionId.BLOCKREG_DSP.value,
            ActionId.BLOCKREG_BRAM.value,
            ActionId.BLOCKREG_URAM.value,
            ActionId.PBLOCK_LOCAL_REPACK.value,
            ActionId.CLOCKOPT_ONCE.value,
            ActionId.TIGHTEN_CLOCK_BOOTSTRAP.value,
        ):
            with self.subTest(action_id=action_id):
                self.assertFalse(
                    _control_loop_supports_action(
                        action_id,
                        current_phase=7,
                    )
                )
                self.assertFalse(
                    _control_loop_supports_action(
                        action_id,
                        current_phase=10,
                    )
                )


if __name__ == "__main__":
    unittest.main()
