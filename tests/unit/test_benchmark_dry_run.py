from __future__ import annotations

import inspect
import tempfile
import unittest
from pathlib import Path

from tools.benchmark import dry_run
from tools.benchmark.dcp_retention import DcpRetentionOptions
from tools.benchmark.manifest import ScenarioSpec
from tools.benchmark.paths import scenario_paths


class BenchmarkDryRunTests(unittest.TestCase):
    def test_dry_run_module_does_not_import_real_tool_runtime(self) -> None:
        source = inspect.getsource(dry_run)

        self.assertNotIn("VivadoSession", source)
        self.assertNotIn("RwWorkerClient", source)
        self.assertNotIn("run_optimizer_loop", source)
        self.assertNotIn("run_compatible_control_loop", source)

    def test_dry_run_scenario_writes_fake_artifact_contract(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = scenario_paths(
                Path(tmp) / "outputs",
                Path(tmp) / "work",
                run_id="run",
                benchmark_id="bench",
                scenario="dry",
            )
            record = dry_run.run_dry_scenario(
                dcp_path=Path("bench.dcp"),
                benchmark_id="bench",
                scenario_spec=ScenarioSpec(id="dry", planner="null", runtime="loop"),
                started=0.0,
                run_id="run",
                paths=paths,
                timeline=_Timeline(paths.timeline_json),
                dcp_retention=DcpRetentionOptions(),
            )

            self.assertTrue(record["dry_run"])
            self.assertEqual(record["stop_reason"], "dry_run")
            self.assertTrue(paths.scenario_summary_json.exists())
            self.assertTrue(paths.planner_trace_jsonl.exists())

    def test_dry_run_records_boundary_request_trace(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = scenario_paths(
                Path(tmp) / "outputs",
                Path(tmp) / "work",
                run_id="run",
                benchmark_id="bench",
                scenario="boundary",
            )
            record = dry_run.run_dry_scenario(
                dcp_path=Path("bench.dcp"),
                benchmark_id="bench",
                scenario_spec=ScenarioSpec(
                    id="boundary",
                    planner="boundary",
                    runtime="loop",
                    controller="planner_boundary",
                    action_id="physopt.runtime",
                ),
                started=0.0,
                run_id="run",
                paths=paths,
                timeline=_Timeline(paths.timeline_json),
                planner_traces=(
                    {
                        "trace_type": "planner_boundary_requests",
                        "boundary_request_trace": [
                            {
                                "controller": "planner_boundary",
                                "request_index": 0,
                                "request_kind": "boundary_physopt_request",
                                "request_class": "BoundaryPhysoptRequest",
                                "handled_by": "ActionGateway",
                                "ok": True,
                                "raw_tcl_accepted": False,
                            }
                        ],
                    },
                ),
                dcp_retention=DcpRetentionOptions(),
            )

            self.assertEqual(record["controller"], "planner_boundary")
            self.assertEqual(
                record["boundary_request_trace"][0]["handled_by"],
                "ActionGateway",
            )


class _Timeline:
    def __init__(self, timeline_json: Path) -> None:
        self.timeline_json = timeline_json
        self.events: list[dict] = []

    def event(self, event_type: str, **kwargs) -> dict:
        record = {"event_type": event_type, **kwargs}
        self.events.append(record)
        return record


if __name__ == "__main__":
    unittest.main()
