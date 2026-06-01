from __future__ import annotations

import argparse
import json
import logging
from dataclasses import replace
from pathlib import Path
from typing import Sequence

from fpl26_agent.actions import build_default_action_registry
from fpl26_agent.config import load_config, resolve_path
from fpl26_agent.planning import NullPlanner, PlannedAction, ScriptedPlanner
from fpl26_agent.resources import resolve_resource_plan
from fpl26_agent.runtime.context import RunContext, RunIdentity
from fpl26_agent.runtime.loop import run_optimizer_loop
from fpl26_agent.sessions.factories import (
    SessionFactory,
    build_rw_worker_client,
    build_vivado_session,
)
from fpl26_agent.types import ActionId
from fpl26_agent.utils.logging import configure_logging


LOGGER = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fpl26-agent",
        description="FPL 2026 optimizer control-plane entry point.",
    )
    parser.add_argument("--input-dcp", required=True, help="Implemented input DCP to read.")
    parser.add_argument(
        "--output-dcp",
        required=True,
        help="Destination DCP path reserved for the authoritative output.",
    )
    parser.add_argument(
        "--contest-clock",
        required=True,
        help="Contest clock name to use for all timing-facing APIs.",
    )
    parser.add_argument(
        "--config",
        default=None,
        help="Path to the YAML config file. Defaults to configs/default.yaml.",
    )
    parser.add_argument(
        "--log-level",
        default=None,
        help="Override the config logging level for this invocation.",
    )
    parser.add_argument(
        "--json-logs",
        action="store_true",
        help="Emit one JSON object per log line.",
    )
    parser.add_argument(
        "--max-iterations",
        type=int,
        default=1,
        help="Maximum runtime-loop iterations. Use 0 for measure-only.",
    )
    parser.add_argument(
        "--planner",
        choices=("scripted", "null"),
        default="scripted",
        help="Local planner implementation to use. scripted chooses --action-id once.",
    )
    parser.add_argument(
        "--action-id",
        default=ActionId.PHYSOPT_RUNTIME.value,
        help="Registered action ID used by --planner scripted.",
    )
    return parser


def run_optimizer(
    argv: Sequence[str] | None = None,
    *,
    vivado_session_factory: SessionFactory | None = None,
    rw_worker_factory: SessionFactory | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    input_dcp = resolve_path(args.input_dcp)
    benchmark_id = input_dcp.stem
    config = load_config(args.config, benchmark_id=benchmark_id)
    log_level = args.log_level or config.logging.level
    json_logs = args.json_logs or config.logging.json
    configure_logging(level=log_level, json_logs=json_logs)

    output_dcp = resolve_path(args.output_dcp)
    contest_clock = args.contest_clock.strip()

    if not contest_clock:
        raise ValueError("--contest-clock must not be empty")
    if not input_dcp.is_file():
        raise FileNotFoundError(f"Input DCP not found: {input_dcp}")
    if output_dcp.suffix.lower() != ".dcp":
        raise ValueError(f"--output-dcp must point to a .dcp file: {output_dcp}")
    if args.max_iterations < 0:
        raise ValueError("--max-iterations must be non-negative")

    LOGGER.info("startup_begin")
    LOGGER.info("config_path=%s", config.config_path)
    LOGGER.info("benchmark_id=%s", benchmark_id)
    LOGGER.info("benchmark_overrides_path=%s", config.benchmark_overrides_path)
    LOGGER.info("benchmark_override_applied=%s", config.benchmark_override_applied)
    LOGGER.info("input_dcp=%s", input_dcp)
    LOGGER.info("output_dcp=%s", output_dcp)
    LOGGER.info("contest_clock=%s", contest_clock)
    LOGGER.info(
        "feature_extraction=%s",
        json.dumps(config.feature_extraction.to_dict(), sort_keys=True),
    )
    LOGGER.info("policy_thresholds=%s", json.dumps(config.policy.to_dict(), sort_keys=True))
    config = replace(config, contest_clock=contest_clock)
    resource_plan = resolve_resource_plan(config)
    registry = build_default_action_registry()
    registry.validate_action_id(args.action_id)
    planner = (
        NullPlanner()
        if args.planner == "null" or args.max_iterations == 0
        else ScriptedPlanner(
            [
                PlannedAction(
                    action_id=args.action_id,
                    params={},
                    rationale="cli scripted action",
                    source="cli",
                )
            ]
        )
    )
    vivado_factory = vivado_session_factory or (
        lambda: build_vivado_session(config, resource_plan)
    )
    rw_factory = rw_worker_factory or (lambda: build_rw_worker_client(config))
    context = RunContext.from_config(
        identity=RunIdentity(run_id=benchmark_id, benchmark_id=benchmark_id, scenario_id="cli"),
        config=config,
        input_dcp=input_dcp,
        official_output=output_dcp,
        max_iterations=args.max_iterations,
        resource_plan=resource_plan,
        vivado_session=vivado_factory(),
        rw_worker=rw_factory(),
        action_registry=registry,
        planner=planner,
    )
    result = run_optimizer_loop(context)
    LOGGER.info("official_output=%s", result.official_output)
    if result.final_metrics is not None:
        LOGGER.info("contest_fmax_mhz=%.6f", result.final_metrics["fmax_mhz"])
    LOGGER.info("runtime_status=%s", result.status)
    LOGGER.info("stop_reason=%s", result.stop_reason)
    LOGGER.info("candidate_count=%d", result.candidate_count)
    LOGGER.info("promoted_count=%d", result.promoted_count)
    LOGGER.info("startup_complete")
    return 0 if result.status == "completed" else 1


def main(argv: Sequence[str] | None = None) -> int:
    return run_optimizer(argv)


if __name__ == "__main__":
    raise SystemExit(main())
