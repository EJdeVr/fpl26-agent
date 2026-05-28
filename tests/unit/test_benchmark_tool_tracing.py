from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fpl26_agent.diagnostics.policy import RunDiagnosticsPolicy
from tools.benchmark.tool_tracing import (
    CountingRwWorker,
    CountingVivadoSession,
    event_count_summary,
)


class BenchmarkToolTracingTests(unittest.TestCase):
    def test_counts_fake_vivado_and_rapidwright_calls_without_changing_return_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            timeline = _Timeline(Path(tmp) / "logs" / "timeline.json")
            vivado = CountingVivadoSession(_FakeVivado(), timeline)
            rw = CountingRwWorker(_FakeRwWorker(), timeline)

            opened = vivado.open_checkpoint(Path(tmp) / "input.dcp")
            physopt = vivado.run_physopt_preset(
                preset_name="runtime",
                physopt_mode="runtime",
                path_group=None,
                timeout_sec=1,
            )
            reloaded = rw.reload_from(Path(tmp) / "input.dcp")
            counts = event_count_summary(vivado, rw)

            self.assertEqual(opened, "opened")
            self.assertEqual(physopt, "physopt")
            self.assertEqual(reloaded.result, {"ok": True})
            self.assertEqual(counts["vivado_open_checkpoint_count"], 1)
            self.assertEqual(counts["vivado_physopt_call_count"], 1)
            self.assertEqual(counts["rw_reload_count"], 1)
            self.assertTrue(any(event["event_type"] == "vivado.open_checkpoint" for event in timeline.events))

    def test_production_event_summary_keeps_counts_without_per_call_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            policy = RunDiagnosticsPolicy.production()
            timeline = _Timeline(Path(tmp) / "logs" / "timeline.json")
            vivado = CountingVivadoSession(_FakeVivado(), timeline, diagnostics_policy=policy)
            rw = CountingRwWorker(_FakeRwWorker(), timeline, diagnostics_policy=policy)

            vivado.open_checkpoint(Path(tmp) / "input.dcp")
            vivado.run_physopt_preset(
                preset_name="runtime",
                physopt_mode="runtime",
                path_group=None,
                timeout_sec=1,
            )
            rw.reload_from(Path(tmp) / "input.dcp")
            counts = event_count_summary(vivado, rw, diagnostics_policy=policy)

            self.assertEqual(counts["vivado_open_checkpoint_count"], 1)
            self.assertEqual(counts["vivado_open_checkpoint_paths"], [])
            self.assertEqual(counts["rw_reload_count"], 1)
            self.assertEqual(counts["rw_reload_paths"], [])
            self.assertEqual(counts["per_call_details"], "compact")


class _Timeline:
    def __init__(self, timeline_json: Path) -> None:
        self.timeline_json = timeline_json
        self.events: list[dict] = []

    def event(self, event_type: str, **kwargs) -> dict:
        record = {"event_type": event_type, **kwargs}
        self.events.append(record)
        return record


class _FakeVivado:
    executable = "vivado"
    thread_budget = None

    def open_checkpoint(self, path):
        return "opened"

    def run_physopt_preset(self, **kwargs):
        return "physopt"

    def save_checkpoint(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text("dcp", encoding="utf-8")
        return "saved"


class _FakeRwWorker:
    java_executable = "java"
    main_class = "Worker"

    def reload_from(self, path):
        return _Response({"ok": True})


class _Response:
    def __init__(self, result: dict) -> None:
        self.result = result


if __name__ == "__main__":
    unittest.main()
