from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from fpl26_agent.config import load_config
from fpl26_agent.features.extraction import FeatureEvidenceExtractionConfig
from fpl26_agent.resources import resolve_resource_plan
from fpl26_agent.sessions.vivado_session import (
    VivadoSession,
    VivadoTclTimeoutError,
    tcl_word,
)
from fpl26_agent.utils.json_io import write_json_atomic


def default_dcp_path() -> Path:
    return (
        REPO_ROOT.parent
        / "fpl26-benchmarks"
        / "Input"
        / "fpl26_contest_benchmarks"
        / "boom_soc_2025.1.dcp"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Split the production path-group seed-pool Vivado Tcl into "
            "get_timing_paths and detailed timing-path record emission."
        )
    )
    parser.add_argument("--dcp", type=Path, default=default_dcp_path())
    parser.add_argument("--target-clock", default="clk_fpl26contest")
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--timeout-sec", type=int, default=1800)
    parser.add_argument("--output-dir", type=Path, default=None)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_dir = args.output_dir or (
        Path(__file__).resolve().parent
        / (
            "boom_soc_seed_pool_split_"
            + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        )
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    summary_path = output_dir / "summary.json"

    config = load_config(args.config)
    resource_plan = resolve_resource_plan(config)
    feature = FeatureEvidenceExtractionConfig.from_runtime_config(
        feature_extraction=config.feature_extraction,
        thresholds=config.policy,
    )
    summary: dict[str, Any] = {
        "status": "started",
        "repo_root": str(REPO_ROOT),
        "dcp": str(args.dcp.resolve()),
        "target_clock": args.target_clock,
        "timeout_sec": args.timeout_sec,
        "output_dir": str(output_dir.resolve()),
        "limits": {
            "seed_pool_size": feature.path_group_seed_pool_size,
            "seed_pool_nworst": feature.path_group_seed_pool_nworst,
            "timing_path_max_ordered_pins": feature.timing_path_max_ordered_pins,
            "timing_path_max_ordered_cells": feature.timing_path_max_ordered_cells,
            "timing_path_max_branch_records": feature.timing_path_max_branch_records,
            "timing_path_branch_pair_scan_limit": (
                feature.timing_path_branch_pair_scan_limit
            ),
            "timing_path_segment_fallback_limit": (
                feature.timing_path_segment_fallback_limit
            ),
        },
        "steps": [],
    }

    started = time.perf_counter()
    try:
        with VivadoSession(
            executable=config.vivado.executable,
            startup_timeout_sec=config.vivado.startup_timeout_sec,
            command_timeout_sec=args.timeout_sec,
            max_threads=resource_plan.vivado_max_threads_effective,
            project_root=REPO_ROOT,
        ) as vivado:
            _run_step(
                summary,
                "open_checkpoint",
                output_dir,
                lambda: vivado.open_checkpoint(args.dcp),
            )
            _run_step(
                summary,
                "get_timing_paths_only",
                output_dir,
                lambda: vivado.run_tcl(
                    _get_timing_paths_script(args, feature),
                    timeout_sec=args.timeout_sec,
                    operation="diagnose_seed_pool_get_timing_paths",
                ),
            )
            _run_step(
                summary,
                "emit_detailed_path_records_only",
                output_dir,
                lambda: vivado.run_tcl(
                    _emit_detailed_records_script(feature),
                    timeout_sec=args.timeout_sec,
                    operation="diagnose_seed_pool_emit_detailed_records",
                ),
            )
        summary["status"] = "ok"
    except Exception as exc:
        summary["status"] = "failed"
        summary["error_type"] = exc.__class__.__name__
        summary["error"] = str(exc)
        if isinstance(exc, VivadoTclTimeoutError):
            summary["timeout_diagnostics"] = exc.diagnostics
    finally:
        summary["elapsed_sec"] = round(time.perf_counter() - started, 6)
        write_json_atomic(summary_path, summary)
        print(json.dumps(summary, indent=2, sort_keys=True))
        print(f"Summary: {summary_path}")
    return 0 if summary["status"] == "ok" else 1


def _run_step(summary: dict[str, Any], name: str, output_dir: Path, fn) -> None:
    print(f"[diag] starting {name}", flush=True)
    started = time.perf_counter()
    record: dict[str, Any] = {"step": name, "status": "started"}
    summary["steps"].append(record)
    try:
        result = fn()
        elapsed = time.perf_counter() - started
        stdout_path = output_dir / f"{name}.stdout.txt"
        stdout_path.write_text(result.stdout, encoding="utf-8")
        record.update(
            {
                "status": "ok",
                "elapsed_sec": round(elapsed, 6),
                "stdout_path": str(stdout_path.resolve()),
                "stdout_line_count": len(result.stdout.splitlines()),
                "diagnostic_records": _diagnostic_records(result.stdout),
            }
        )
        print(f"[diag] completed {name} in {elapsed:.3f}s", flush=True)
    except Exception as exc:
        elapsed = time.perf_counter() - started
        record.update(
            {
                "status": "failed",
                "elapsed_sec": round(elapsed, 6),
                "error_type": exc.__class__.__name__,
                "error": str(exc),
            }
        )
        if isinstance(exc, VivadoTclTimeoutError):
            record["timeout_diagnostics"] = exc.diagnostics
        print(f"[diag] failed {name} in {elapsed:.3f}s: {exc}", flush=True)
        raise


def _get_timing_paths_script(args: argparse.Namespace, feature: Any) -> str:
    tcl_path = REPO_ROOT / "tcl" / "feature_extraction.tcl"
    return "\n".join(
        [
            f"source {tcl_word(tcl_path)}",
            "set ::fpl26_diag_step get_timing_paths",
            (
                "set ::fpl26_diag_seed_pool [get_timing_paths "
                "-setup "
                f"-group {tcl_word(args.target_clock)} "
                f"-max_paths {int(feature.path_group_seed_pool_size)} "
                f"-nworst {int(feature.path_group_seed_pool_nworst)} "
                "-unique_pins "
                "-sort_by slack "
                "-slack_lesser_than 0.0 "
                "-no_report_unconstrained]"
            ),
            "set ::fpl26_diag_seed_pool_count [llength $::fpl26_diag_seed_pool]",
            (
                "fpl26_feature_put_record FPL26_DIAG_GET_TIMING_PATHS "
                "[list schema_version 1 status ok "
                "source {Vivado get_timing_paths} "
                "queried_path_count $::fpl26_diag_seed_pool_count]"
            ),
        ]
    )


def _emit_detailed_records_script(feature: Any) -> str:
    tcl_path = REPO_ROOT / "tcl" / "feature_extraction.tcl"
    return "\n".join(
        [
            f"source {tcl_word(tcl_path)}",
            (
                "if {![info exists ::fpl26_diag_seed_pool]} "
                "{error {diagnostic seed pool is not available}}"
            ),
            "fpl26_feature_reset_net_name_cache",
            "set ::fpl26_diag_path_rank 0",
            "foreach path $::fpl26_diag_seed_pool {",
            "  incr ::fpl26_diag_path_rank",
            (
                "  fpl26_feature_emit_timing_path "
                "$::fpl26_diag_path_rank $path "
                f"{int(feature.timing_path_max_ordered_pins)} "
                f"{int(feature.timing_path_max_ordered_cells)} "
                f"{int(feature.timing_path_max_branch_records)} "
                f"{int(feature.timing_path_branch_pair_scan_limit)} "
                f"{int(feature.timing_path_segment_fallback_limit)}"
            ),
            "}",
            (
                "fpl26_feature_put_record FPL26_DIAG_EMIT_DETAILED_RECORDS "
                "[list schema_version 1 status ok "
                "emitted_path_count $::fpl26_diag_path_rank]"
            ),
        ]
    )


def _diagnostic_records(stdout: str) -> list[str]:
    prefixes = (
        "FPL26_DIAG_",
        "FPL26_PATH_GROUP_SEED_POOL_ERROR",
        "FPL26_TIMING_PATH_ERROR",
    )
    return [
        line
        for line in stdout.splitlines()
        if any(line.startswith(prefix) for prefix in prefixes)
    ]


if __name__ == "__main__":
    raise SystemExit(main())
