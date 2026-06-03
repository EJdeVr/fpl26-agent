from __future__ import annotations

import json
import shutil
import unittest
from pathlib import Path
from unittest.mock import patch

from fpl26_agent.utils.json_io import write_json_atomic


class JsonIoTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path("tests/unit/_tmp_json_io")
        shutil.rmtree(self.root, ignore_errors=True)
        self.root.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def test_write_json_atomic_retries_transient_replace_permission_error(self) -> None:
        destination = self.root / "timeline.json"
        original_replace = Path.replace
        attempts: list[str] = []

        def flaky_replace(path: Path, target: str | Path) -> Path:
            if path.name.startswith(".timeline.json.") and not attempts:
                attempts.append(path.name)
                raise PermissionError("transient lock")
            return original_replace(path, target)

        with patch.object(Path, "replace", flaky_replace), patch(
            "fpl26_agent.utils.json_io.time.sleep"
        ) as sleep:
            write_json_atomic(destination, {"ok": True})

        self.assertEqual(json.loads(destination.read_text(encoding="utf-8")), {"ok": True})
        sleep.assert_called_once_with(0.05)

    def test_write_json_atomic_can_preserve_insertion_order(self) -> None:
        destination = self.root / "planner_boundary_get_all_features.json"

        write_json_atomic(
            destination,
            {"payload": {"implementation_state": 1, "clocking": 2, "timing": 3}},
            sort_keys=False,
        )

        encoded = destination.read_text(encoding="utf-8")
        self.assertLess(encoded.index('"implementation_state"'), encoded.index('"clocking"'))
        self.assertLess(encoded.index('"clocking"'), encoded.index('"timing"'))
