from __future__ import annotations

import inspect
import unittest

import fpl26_agent.controller as controller


class P55ControllerSourceTests(unittest.TestCase):
    def test_stale_measure_current_snapshot_reload_helper_is_absent(self) -> None:
        source = inspect.getsource(controller)

        self.assertNotIn("def _measure_current_snapshot", source)
        self.assertNotIn("return _measure_baseline(\n        manager=manager", source)


if __name__ == "__main__":
    unittest.main()
