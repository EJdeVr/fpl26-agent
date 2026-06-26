from __future__ import annotations

import argparse
import json
import logging
import os
from dataclasses import replace
from pathlib import Path
from typing import Sequence

from fpl26_agent.actions import build_default_action_registry
from fpl26_agent.config import load_config, resolve_path
from fpl26_agent.llm.clients import OpenRouterChatBackend
from fpl26_agent.planning import NullPlanner, PlannedAction, ScriptedPlanner
from fpl26_agent.planning.llm_planner import LlmPlanner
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
        choices=("scripted", "null", "llm-openrouter"),
        default="scripted",
        help=(
            "Planner implementation to use. scripted chooses --action-id once; "
            "llm-openrouter runs the full LLM planner through OpenRouter."
        ),
    )
    parser.add_argument(
        "--action-id",
        default=ActionId.PHYSOPT_DESIGN.value,
        help="Registered action ID used by --planner scripted.",
    )
    parser.add_argument(
        "--openrouter-api-key",
        default=None,
        help=(
            "OpenRouter API key for --planner llm-openrouter. "
            "Defaults to OPENROUTER_API_KEY or llm.openrouter_api_key."
        ),
    )
    parser.add_argument(
        "--openrouter-model",
        default=None,
        help="OpenRouter model override. Defaults to llm.openrouter_model.",
    )
    parser.add_argument(
        "--openrouter-reasoning-effort",
        default=None,
        help="OpenRouter reasoning effort override. Defaults to llm.openrouter_reasoning_effort.",
    )
    parser.add_argument(
        "--openrouter-api-url",
        default=None,
        help="OpenRouter chat completions URL override. Defaults to llm.openrouter_api_url.",
    )
    parser.add_argument(
        "--llm-prompt-mode",
        default=None,
        help="LLM prompt mode override. Defaults to llm.prompt_mode.",
    )
    parser.add_argument(
        "--llm-debug",
        action="store_true",
        help="Enable LLM debug mode for --planner llm-openrouter.",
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
    LOGGER.info("input_dcp=%s", input_dcp)
    LOGGER.info("output_dcp=%s", output_dcp)
    LOGGER.info("contest_clock=%s", contest_clock)
    LOGGER.info(
        "feature_extraction=%s",
        json.dumps(config.feature_extraction.to_dict(), sort_keys=True),
    )
    LOGGER.info("policy_thresholds=%s", json.dumps(config.policy.to_dict(), sort_keys=True))
    config = replace(config, contest_clock=contest_clock)
    if args.planner == "llm-openrouter" and args.max_iterations != 0:
        openrouter_api_key = (
            args.openrouter_api_key
            or os.environ.get("OPENROUTER_API_KEY")
            or config.llm.openrouter_api_key
        )
        if not openrouter_api_key:
            raise ValueError(
                "--planner llm-openrouter requires --openrouter-api-key, "
                "OPENROUTER_API_KEY, or llm.openrouter_api_key"
            )
        config = replace(
            config,
            llm=replace(
                config.llm,
                enabled=True,
                backend="openrouter",
                debug=args.llm_debug or config.llm.debug,
                openrouter_api_key=openrouter_api_key,
                openrouter_model=args.openrouter_model or config.llm.openrouter_model,
                openrouter_reasoning_effort=(
                    args.openrouter_reasoning_effort
                    or config.llm.openrouter_reasoning_effort
                ),
                openrouter_api_url=args.openrouter_api_url or config.llm.openrouter_api_url,
                prompt_mode=args.llm_prompt_mode or config.llm.prompt_mode,
            ),
        )
    resource_plan = resolve_resource_plan(config)
    registry = build_default_action_registry()
    if args.planner == "scripted":
        registry.validate_action_id(args.action_id)
    planner = _build_planner(args, config=config, registry=registry)
    vivado_factory = vivado_session_factory or (
        lambda: build_vivado_session(config, resource_plan)
    )
    rw_factory = rw_worker_factory or (lambda: build_rw_worker_client(config))
    progress_callback = _cli_iteration_progress_printer()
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
        live_report_callback=progress_callback,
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


def _build_planner(
    args: argparse.Namespace,
    *,
    config: object,
    registry: object,
) -> object:
    if args.planner == "null" or args.max_iterations == 0:
        return NullPlanner()
    if args.planner == "scripted":
        return ScriptedPlanner(
            [
                PlannedAction(
                    action_id=args.action_id,
                    params={},
                    rationale="cli scripted action",
                    source="cli",
                )
            ]
        )
    if args.planner == "llm-openrouter":
        return LlmPlanner(
            backend=OpenRouterChatBackend(
                api_key=config.llm.openrouter_api_key,
                model=config.llm.openrouter_model,
                reasoning_effort=config.llm.openrouter_reasoning_effort,
                api_url=config.llm.openrouter_api_url,
            ),
            action_registry=registry,
            llm_config=config.llm,
        )
    raise ValueError(f"Unsupported planner: {args.planner!r}")


def _cli_iteration_progress_printer():
    printed = 0

    def callback(payload: object) -> None:
        nonlocal printed
        if not isinstance(payload, dict):
            return
        records = payload.get("candidate_records")
        if not isinstance(records, list):
            return
        while printed < len(records):
            record = records[printed]
            printed += 1
            if not isinstance(record, dict):
                continue
            iteration = record.get("iteration", printed)
            action_id = record.get("action_id", "<unknown>")
            outcome = record.get("outcome", "<unknown>")
            delta = record.get("delta_fmax_mhz")
            try:
                delta_text = f"{float(delta):+.6f}"
            except (TypeError, ValueError):
                delta_text = "n/a"
            print(
                f"[iteration {iteration}] action={action_id} "
                f"outcome={outcome} delta_fmax_mhz={delta_text}",
                flush=True,
            )

    return callback


def main(argv: Sequence[str] | None = None) -> int:
    return run_optimizer(argv)


if __name__ == "__main__":
    raise SystemExit(main())
