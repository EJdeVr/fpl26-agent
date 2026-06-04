from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_ROOT = REPO_ROOT / "src"
BENCHMARK_TOOL_ROOT = REPO_ROOT / "tools" / "benchmark"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
if str(BENCHMARK_TOOL_ROOT) not in sys.path:
    sys.path.insert(0, str(BENCHMARK_TOOL_ROOT))

from discovery import discover_dcps
from fpl26_agent.config import default_config_path, load_config
from fpl26_agent.sessions.factories import build_vivado_session
from fpl26_agent.sessions.vivado_session import VivadoSession, tcl_word


DEFAULT_BENCHMARKS = (
    "vexriscv_re-place_2025.1",
    "boom_soc_2025.1",
)


def main() -> int:
    args = parse_args()
    config = load_config(args.config)
    benchmarks_root = args.benchmarks_root.resolve()
    results: list[dict[str, Any]] = []
    for benchmark_id in args.benchmark:
        dcp_path = find_one_dcp(benchmarks_root, benchmark_id)
        print(
            json.dumps(
                {
                    "event": "open_checkpoint_start",
                    "benchmark_id": benchmark_id,
                    "dcp_path": str(dcp_path),
                },
                sort_keys=True,
            ),
            flush=True,
        )
        session = build_vivado_session(config)
        try:
            session.start()
            open_started = time.perf_counter()
            session.open_checkpoint(dcp_path)
            open_runtime_sec = time.perf_counter() - open_started
            print(
                json.dumps(
                    {
                        "event": "open_checkpoint_end",
                        "benchmark_id": benchmark_id,
                        "runtime_sec": round(open_runtime_sec, 6),
                    },
                    sort_keys=True,
                ),
                flush=True,
            )
            benchmark_results = run_probe(
                session,
                benchmark_id=benchmark_id,
                repetitions=args.repetitions,
            )
            results.extend(benchmark_results)
            runtimes = [float(item["report_runtime_sec"]) for item in benchmark_results]
            print(
                json.dumps(
                    {
                        "event": "summary",
                        "benchmark_id": benchmark_id,
                        "repetitions": len(runtimes),
                        "report_runtime_sec_min": round(min(runtimes), 6),
                        "report_runtime_sec_mean": round(statistics.fmean(runtimes), 6),
                        "report_runtime_sec_max": round(max(runtimes), 6),
                    },
                    sort_keys=True,
                ),
                flush=True,
            )
        finally:
            session.close()
    print(
        json.dumps(
            {
                "event": "complete",
                "benchmarks": list(args.benchmark),
                "record_count": len(results),
            },
            sort_keys=True,
        ),
        flush=True,
    )
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Measure Vivado report_timing_summary -return_string "
            "-no_detailed_paths runtime on selected benchmark DCPs."
        )
    )
    parser.add_argument(
        "--benchmarks-root",
        type=Path,
        default=REPO_ROOT.parent / "fpl26-benchmarks",
    )
    parser.add_argument("--config", type=Path, default=default_config_path())
    parser.add_argument(
        "--benchmark",
        action="append",
        choices=DEFAULT_BENCHMARKS,
        default=None,
        help="Benchmark id to probe. Repeat to select multiple benchmarks.",
    )
    parser.add_argument("--repetitions", type=int, default=3)
    args = parser.parse_args()
    if args.benchmark is None:
        args.benchmark = list(DEFAULT_BENCHMARKS)
    if args.repetitions <= 0:
        parser.error("--repetitions must be positive")
    return args


def find_one_dcp(benchmarks_root: Path, benchmark_id: str) -> Path:
    paths, _ = discover_dcps(
        benchmarks_root,
        benchmark_id,
        1,
        include_output_dcps=False,
    )
    if len(paths) != 1:
        raise FileNotFoundError(
            f"Expected exactly one input DCP for {benchmark_id!r}; found {len(paths)}"
        )
    return paths[0]


def run_probe(
    session: VivadoSession,
    *,
    benchmark_id: str,
    repetitions: int,
) -> list[dict[str, Any]]:
    tcl_path = REPO_ROOT / "tcl" / "feature_extraction.tcl"
    records: list[dict[str, Any]] = []
    for repetition_index in range(repetitions):
        output = session.run_tcl(
            "\n".join(
                [
                    f"source {tcl_word(tcl_path)}",
                    "set fpl26_probe_t0 [clock microseconds]",
                    "set fpl26_probe_summary [report_timing_summary -return_string -no_detailed_paths]",
                    "set fpl26_probe_t1 [clock microseconds]",
                    "set fpl26_probe_values [fpl26_feature_parse_timing_summary_values $fpl26_probe_summary]",
                    "set fpl26_probe_setup_wns [fpl26_feature_summary_value $fpl26_probe_values {wnsns} setup_wns_ns]",
                    "set fpl26_probe_setup_tns [fpl26_feature_summary_value $fpl26_probe_values {tnsns} setup_tns_ns]",
                    "set fpl26_probe_setup_failing [fpl26_feature_summary_int_value $fpl26_probe_values {tnsfailingendpoints} setup_num_failing_endpoints]",
                    "set fpl26_probe_hold_whs [fpl26_feature_summary_value $fpl26_probe_values {whsns} hold_whs_ns]",
                    "set fpl26_probe_hold_ths [fpl26_feature_summary_value $fpl26_probe_values {thsns} hold_ths_ns]",
                    "set fpl26_probe_hold_failing [fpl26_feature_summary_int_value $fpl26_probe_values {thsfailingendpoints} hold_num_failing_endpoints]",
                    "set fpl26_probe_runtime_sec [expr {($fpl26_probe_t1 - $fpl26_probe_t0) / 1000000.0}]",
                    "fpl26_feature_put_record FPL26_PROBE_REPORT_TIMING_SUMMARY [list "
                    "schema_version 1 status ok "
                    f"benchmark_id {tcl_word(benchmark_id)} "
                    f"repetition_index {repetition_index} "
                    "runtime_sec [format %.6f $fpl26_probe_runtime_sec] "
                    "setup_wns_ns [format %.6f $fpl26_probe_setup_wns] "
                    "setup_tns_ns [format %.6f $fpl26_probe_setup_tns] "
                    "setup_num_failing_endpoints $fpl26_probe_setup_failing "
                    "hold_whs_ns [format %.6f $fpl26_probe_hold_whs] "
                    "hold_ths_ns [format %.6f $fpl26_probe_hold_ths] "
                    "hold_num_failing_endpoints $fpl26_probe_hold_failing "
                    "summary_text_length [string length $fpl26_probe_summary]]",
                ]
            ),
            operation="probe_report_timing_summary",
        ).stdout
        record = parse_probe_record(output)
        print(json.dumps(record, sort_keys=True), flush=True)
        records.append(record)
    return records


def parse_probe_record(output: str) -> dict[str, Any]:
    prefix = "FPL26_PROBE_REPORT_TIMING_SUMMARY "
    for line in output.splitlines():
        if line.startswith(prefix):
            fields = parse_status_fields(line[len(prefix) :])
            return {
                "event": "report_timing_summary",
                "benchmark_id": fields["benchmark_id"],
                "repetition_index": int(fields["repetition_index"]),
                "report_runtime_sec": float(fields["runtime_sec"]),
                "setup_wns_ns": float(fields["setup_wns_ns"]),
                "setup_tns_ns": float(fields["setup_tns_ns"]),
                "setup_num_failing_endpoints": int(fields["setup_num_failing_endpoints"]),
                "hold_whs_ns": float(fields["hold_whs_ns"]),
                "hold_ths_ns": float(fields["hold_ths_ns"]),
                "hold_num_failing_endpoints": int(fields["hold_num_failing_endpoints"]),
                "summary_text_length": int(fields["summary_text_length"]),
            }
    raise RuntimeError(f"Probe record missing from Vivado output:\n{output}")


def parse_status_fields(payload: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for token in payload.strip().split():
        key, separator, value = token.partition("=")
        if not separator or not key:
            raise RuntimeError(f"Malformed status token {token!r} in: {payload}")
        result[key] = percent_decode(value)
    return result


def percent_decode(value: str) -> str:
    output: list[str] = []
    index = 0
    while index < len(value):
        if (
            value[index] == "%"
            and index + 2 < len(value)
            and all(char in "0123456789ABCDEFabcdef" for char in value[index + 1 : index + 3])
        ):
            output.append(chr(int(value[index + 1 : index + 3], 16)))
            index += 3
            continue
        output.append(value[index])
        index += 1
    return "".join(output)


if __name__ == "__main__":
    raise SystemExit(main())
