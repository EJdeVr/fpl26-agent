from __future__ import annotations

import argparse
import sys
from pathlib import Path


TOOL_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOL_DIR.parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from manifest import (
    DEFAULT_SCENARIOS,
    LIMIT_DEFAULT_SENTINEL,
    PLANNER_MODES,
    parse_limit_arg,
)
from runner import run_benchmark
from fpl26_agent.diagnostics.policy import VALID_DIAGNOSTICS_PROFILES


DEFAULT_OUTPUT_DIR = TOOL_DIR / "outputs"
DEFAULT_WORK_DIR = TOOL_DIR / "_work"


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    result = run_benchmark(args)
    return result.exit_code


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    return build_arg_parser().parse_args(argv)


def parse_args_for_test(argv: list[str]) -> argparse.Namespace:
    return build_arg_parser().parse_args(argv)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run the control-loop recipe portfolio benchmark over DCPs. "
            "This general harness records final-shaped scenario artifacts while "
            "exercising the production runtime loop."
        )
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="Optional benchmark manifest YAML. CLI flags remain available for ad hoc runs.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate manifest/scenario expansion and write benchmark artifacts without launching Vivado or RapidWright.",
    )
    parser.add_argument(
        "--benchmarks-root",
        type=Path,
        default=REPO_ROOT.parent / "fpl26-benchmarks",
        help="Root to search recursively for .dcp files.",
    )
    parser.add_argument("--config", type=Path, default=None, help="Optional config YAML path.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--work-dir", type=Path, default=DEFAULT_WORK_DIR)
    parser.add_argument("--records", type=Path, default=None, help="Optional pretty JSON records output path.")
    parser.add_argument("--summary", type=Path, default=None, help="Optional markdown summary path.")
    parser.add_argument("--filter", default=None, help="Substring filter applied to absolute DCP paths.")
    parser.add_argument("--max-dcps", type=int, default=None, help="Bounded smoke mode: process at most N DCPs.")
    parser.add_argument(
        "--scenarios",
        default=None,
        help=(
            "Comma-separated scenario list. Valid values: "
            "physopt.design, physopt.directive, policy, feature_extraction. "
            "With a manifest, this filters manifest scenario ids."
        ),
    )
    parser.add_argument(
        "--runtime",
        choices=("loop",),
        default="loop",
        help="Runtime engine for CLI scenarios. tools/benchmark uses the production runtime.loop path.",
    )
    parser.add_argument(
        "--planner",
        choices=tuple(sorted(PLANNER_MODES)),
        default="current-policy",
        help="Planner mode for CLI scenarios when no manifest scenarios are supplied.",
    )
    parser.add_argument(
        "--max-iterations",
        type=lambda value: parse_limit_arg(value, field_name="--max-iterations"),
        default=LIMIT_DEFAULT_SENTINEL,
        help=(
            "Override iterations for every scenario. Default: policy=4, forced "
            "recipe scenarios=1. Use none/null/unlimited/off/0 for no limit."
        ),
    )
    parser.add_argument(
        "--strict-policy",
        action="store_true",
        help=(
            "Do not relax policy thresholds for forced one-recipe scenarios. "
            "Without this flag, forced scenarios lower feature gates so the selected recipe is attempted when tool evidence allows it."
        ),
    )
    parser.add_argument(
        "--include-output-dcps",
        action="store_true",
        help=(
            "Include DCPs under benchmark Output/Scratch directories. By default, "
            "generated optimizer outputs are skipped so public inputs are not double counted."
        ),
    )
    parser.add_argument(
        "--vivado-command-timeout-sec",
        type=lambda value: parse_limit_arg(
            value,
            field_name="--vivado-command-timeout-sec",
        ),
        default=LIMIT_DEFAULT_SENTINEL,
        help=(
            "Optional override for Vivado command timeout in the benchmark config. "
            "Use none/null/unlimited/off/0 for no command timeout."
        ),
    )
    parser.add_argument(
        "--compile-worker",
        choices=("auto", "always", "never"),
        default="auto",
        help=(
            "Compile Java worker classes into tools/benchmark/_work before starting RW. "
            "'auto' compiles when javac is available; 'never' uses config classpath."
        ),
    )
    parser.add_argument(
        "--save-output-dcp",
        action="store_true",
        help=(
            "Keep each scenario's final official_output.dcp. By default the benchmark "
            "records the final checkpoint identity and deletes the DCP bundle to save disk."
        ),
    )
    parser.add_argument(
        "--save-scratch-dcps",
        action="store_true",
        help=(
            "Keep scratch, lifecycle working-best, and preserved forensic candidate DCPs. "
            "By default the benchmark deletes these DCP bundles after recording JSON/MD evidence."
        ),
    )
    parser.add_argument(
        "--diagnostics-profile",
        choices=tuple(sorted(VALID_DIAGNOSTICS_PROFILES)),
        default="benchmark",
        help=(
            "Diagnostics policy profile for benchmark artifacts. The default keeps "
            "current benchmark-oriented diagnostics; use production to verify compact output."
        ),
    )
    parser.add_argument(
        "--llm-debug",
        action="store_true",
        help=(
            "Enable LLM debug prompt/schema mode for llm-manual, llm-codex, "
            "or llm-openrouter runs."
        ),
    )
    parser.add_argument(
        "--llm-print-conversation",
        action="store_true",
        help=(
            "Print each LLM prompt and raw response to the terminal live for "
            "llm-manual, llm-codex, or llm-openrouter benchmark runs."
        ),
    )
    parser.add_argument(
        "--llm-print-previous-attempts",
        action="store_true",
        help=(
            "Print only the latest entry from the LLM prompt Previous Attempts "
            "section to the terminal live for llm-manual, llm-codex, or "
            "llm-openrouter benchmark runs."
        ),
    )
    parser.add_argument(
        "--llm-prompt-timeout-sec",
        type=int,
        default=None,
        help="Override llm.prompt_timeout_sec for benchmark LLM planner modes.",
    )
    parser.add_argument(
        "--codex-cli-executable",
        default=None,
        help="Override llm.codex_cli_executable for llm-codex benchmark runs.",
    )
    parser.add_argument(
        "--codex-reasoning-effort",
        default=None,
        help="Override llm.codex_reasoning_effort for llm-codex benchmark runs.",
    )
    parser.add_argument(
        "--openrouter-api-key",
        default=None,
        help=(
            "Override llm.openrouter_api_key for llm-openrouter benchmark runs. "
            "OPENROUTER_API_KEY is also supported."
        ),
    )
    parser.add_argument(
        "--openrouter-model",
        default=None,
        help="Override llm.openrouter_model for llm-openrouter benchmark runs.",
    )
    parser.add_argument(
        "--openrouter-reasoning-effort",
        default=None,
        help=(
            "Override llm.openrouter_reasoning_effort for llm-openrouter runs "
            "(default: high)."
        ),
    )
    parser.add_argument(
        "--openrouter-api-url",
        default=None,
        help="Override llm.openrouter_api_url for llm-openrouter benchmark runs.",
    )
    parser.add_argument(
        "--llm-max-feature-request-rounds",
        type=int,
        default=None,
        help="Override llm.max_feature_request_rounds_per_iteration.",
    )
    parser.add_argument(
        "--replay-boundary-requests",
        action="store_true",
        help=(
            "After a measure-only planner-boundary scenario, replay configured feature "
            "requests against a fresh checkpoint/session to produce optional boundary "
            "proof artifacts. Off by default to avoid extra Vivado runtime."
        ),
    )
    return parser


if __name__ == "__main__":
    raise SystemExit(main())
