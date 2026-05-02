from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Sequence

from fpl26_agent.config import load_config, resolve_path
from fpl26_agent.controller import SessionFactory, run_baseline_harness
from fpl26_agent.utils.logging import configure_logging


LOGGER = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fpl26-agent",
        description="Baseline harness skeleton for the FPL 2026 optimizer.",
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
    result = run_baseline_harness(
        input_dcp=input_dcp,
        output_dcp=output_dcp,
        contest_clock=contest_clock,
        config=config,
        vivado_session_factory=vivado_session_factory,
        rw_worker_factory=rw_worker_factory,
    )
    LOGGER.info("official_output=%s", result.official_output)
    LOGGER.info("contest_fmax_mhz=%.6f", result.contest_metrics.fmax_mhz)
    LOGGER.info("fast_gate_ok=%s", result.fast_gate.ok)
    LOGGER.info("startup_complete")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_optimizer(argv)


if __name__ == "__main__":
    raise SystemExit(main())
