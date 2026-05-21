#!/usr/bin/env python3
"""Inspect candidate-generation roots implied by exported critical paths.

This is a read-only diagnostic for the clustered-replication planning root
explosion. It does not start Vivado, RapidWright, sandbox replay, or benchmark
execution. Given a scenario artifact directory, it parses ``critical_paths`` and
reports how many branch-level exploration scopes and coarser source planning
roots the current critical-path context implies.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_ARTIFACT = (
    REPO_ROOT
    / "tools"
    / "phase6"
    / "outputs"
    / "20260521T135234707070Z"
    / "logicnets_jscl_2025.1"
    / "replicate.clustered.medium"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--artifact-dir",
        type=Path,
        default=DEFAULT_ARTIFACT,
        help="Scenario artifact directory or its logs directory.",
    )
    parser.add_argument(
        "--critical-paths-json",
        type=Path,
        default=None,
        help="Explicit critical_paths JSON. Overrides --artifact-dir lookup.",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=12,
        help="Number of top repeated/slack roots to include.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON only.",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=None,
        help="Optional path to write the machine-readable report.",
    )
    return parser.parse_args()


def scenario_logs_dir(artifact_dir: Path) -> Path:
    artifact = artifact_dir.resolve()
    return artifact if artifact.name == "logs" else artifact / "logs"


def critical_paths_path(args: argparse.Namespace) -> Path:
    if args.critical_paths_json is not None:
        path = args.critical_paths_json.resolve()
    else:
        path = scenario_logs_dir(args.artifact_dir) / "critical_paths_0001.json"
    if not path.exists():
        raise FileNotFoundError(f"critical path JSON not found: {path}")
    return path


def load_critical_paths(path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    if isinstance(data, list):
        paths = data
        diversity: dict[str, Any] = {}
    elif isinstance(data, dict):
        raw_paths = data.get("critical_paths", [])
        if not isinstance(raw_paths, list):
            raise ValueError(f"{path} has non-list critical_paths")
        paths = raw_paths
        raw_diversity = data.get("critical_path_diversity", {})
        diversity = raw_diversity if isinstance(raw_diversity, dict) else {}
    else:
        raise ValueError(f"{path} is neither a critical-path list nor object")
    return [p for p in paths if isinstance(p, dict)], diversity


def logical_cell(pin: str) -> str:
    if not pin or "/" not in pin:
        return ""
    return pin.rsplit("/", 1)[0]


def string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]


def safe_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def path_index(path: dict[str, Any], fallback: int) -> int:
    value = path.get("path_index", fallback)
    if isinstance(value, bool):
        return fallback
    if isinstance(value, int):
        return max(0, value)
    if isinstance(value, str):
        try:
            return max(0, int(value))
        except ValueError:
            return fallback
    return fallback


@dataclass
class RootStats:
    source_cell: str
    net_name: str
    source_pin: str
    evidence_count: int = 0
    branch_scope_count: int = 0
    sink_pins: set[str] = field(default_factory=set)
    path_indices: set[int] = field(default_factory=set)
    endpoint_pins: set[str] = field(default_factory=set)
    slacks_ns: list[float] = field(default_factory=list)
    first_branch_count: int = 0

    def key(self) -> str:
        return "|".join((self.source_cell, self.net_name, self.source_pin))

    def best_slack_ns(self) -> float | None:
        return min(self.slacks_ns) if self.slacks_ns else None

    def to_dict(self, worst_slack_ns: float | None = None) -> dict[str, Any]:
        best = self.best_slack_ns()
        deficit_ps = None
        if best is not None and worst_slack_ns is not None:
            deficit_ps = max(0.0, (best - worst_slack_ns) * 1000.0)
        return {
            "root_key": self.key(),
            "source_cell": self.source_cell,
            "net_name": self.net_name,
            "source_pin": self.source_pin,
            "evidence_count": self.evidence_count,
            "branch_scope_count": self.branch_scope_count,
            "sink_count": len(self.sink_pins),
            "path_count": len(self.path_indices),
            "endpoint_count": len(self.endpoint_pins),
            "first_branch_count": self.first_branch_count,
            "best_slack_ns": best,
            "best_slack_deficit_ps": deficit_ps,
            "touches_path_index_1": 1 in self.path_indices,
            "sink_samples": sorted(self.sink_pins)[:5],
            "path_indices": sorted(self.path_indices)[:12],
            "endpoint_samples": sorted(self.endpoint_pins)[:5],
        }


def first_branch_key(path: dict[str, Any]) -> tuple[str, str, str] | None:
    nets = string_list(path.get("nets"))
    sources = string_list(path.get("net_source_pins"))
    sinks = string_list(path.get("net_sink_pins"))
    if not nets or not sources or not sinks:
        return None
    if not nets[0] or not sources[0] or not sinks[0]:
        return None
    return (nets[0], sources[0], sinks[0])


def inspect(paths: list[dict[str, Any]], diversity: dict[str, Any], top: int) -> dict[str, Any]:
    raw_branch_evidence = 0
    branch_scopes: set[tuple[str, str, str, str]] = set()
    first_branches: set[tuple[str, str, str]] = set()
    startpoints: set[str] = set()
    endpoints: set[str] = set()
    source_cells: set[str] = set()
    root_map: dict[tuple[str, str, str], RootStats] = {}
    root_first_branch_hits: Counter[tuple[str, str, str]] = Counter()
    branch_scope_repeats: Counter[tuple[str, str, str, str]] = Counter()

    all_slacks: list[float] = []
    for fallback_index, path in enumerate(paths, start=1):
        slack = safe_float(path.get("slack_ns"))
        if slack is not None:
            all_slacks.append(slack)
        idx = path_index(path, fallback_index)
        endpoint = path.get("endpoint_pin")
        if isinstance(endpoint, str) and endpoint:
            endpoints.add(endpoint)
        startpoint = path.get("startpoint_pin")
        if isinstance(startpoint, str) and startpoint:
            startpoints.add(startpoint)
        first = first_branch_key(path)
        if first is not None:
            first_branches.add(first)

        nets = string_list(path.get("nets"))
        sources = string_list(path.get("net_source_pins"))
        sinks = string_list(path.get("net_sink_pins"))
        for net_name, source_pin, sink_pin in zip(nets, sources, sinks):
            if not net_name or not source_pin or not sink_pin:
                continue
            source_cell = logical_cell(source_pin)
            if not source_cell:
                continue
            raw_branch_evidence += 1
            source_cells.add(source_cell)
            branch_key = (source_cell, net_name, source_pin, sink_pin)
            branch_scopes.add(branch_key)
            branch_scope_repeats[branch_key] += 1
            root_key = (source_cell, net_name, source_pin)
            root = root_map.get(root_key)
            if root is None:
                root = RootStats(
                    source_cell=source_cell,
                    net_name=net_name,
                    source_pin=source_pin,
                )
                root_map[root_key] = root
            root.evidence_count += 1
            root.sink_pins.add(sink_pin)
            root.path_indices.add(idx)
            if isinstance(endpoint, str) and endpoint:
                root.endpoint_pins.add(endpoint)
            if slack is not None:
                root.slacks_ns.append(slack)
            if first is not None and (net_name, source_pin, sink_pin) == first:
                root_first_branch_hits[root_key] += 1

    for root_key, root in root_map.items():
        root.branch_scope_count = sum(
            1 for scope in branch_scopes if scope[:3] == root_key
        )
        root.first_branch_count = root_first_branch_hits[root_key]

    worst_slack = min(all_slacks) if all_slacks else None
    repeated_roots = sorted(
        root_map.values(),
        key=lambda root: (
            -root.evidence_count,
            -root.branch_scope_count,
            root.best_slack_ns() if root.best_slack_ns() is not None else float("inf"),
            root.key(),
        ),
    )
    slack_roots = sorted(
        root_map.values(),
        key=lambda root: (
            root.best_slack_ns() if root.best_slack_ns() is not None else float("inf"),
            -len(root.path_indices),
            -root.evidence_count,
            root.key(),
        ),
    )
    top_repeated_branch_scopes = [
        {
            "branch_scope_key": "|".join(scope),
            "repeat_count": count,
        }
        for scope, count in branch_scope_repeats.most_common(top)
        if count > 1
    ]

    return {
        "schema_version": 1,
        "emitted_path_count": len(paths),
        "raw_branch_evidence_count": raw_branch_evidence,
        "dedup_branch_scope_count": len(branch_scopes),
        "planning_root_count": len(root_map),
        "unique_source_cell_count": len(source_cells),
        "unique_startpoint_count": len(startpoints),
        "unique_endpoint_count": len(endpoints),
        "unique_first_branch_count": len(first_branches),
        "worst_slack_ns": worst_slack,
        "critical_path_diversity": diversity,
        "top_repeated_roots": [
            root.to_dict(worst_slack) for root in repeated_roots[: max(0, top)]
        ],
        "top_roots_by_path_slack": [
            root.to_dict(worst_slack) for root in slack_roots[: max(0, top)]
        ],
        "top_repeated_branch_scopes": top_repeated_branch_scopes,
    }


def print_human(report: dict[str, Any], path: Path) -> None:
    print(f"critical_paths_json: {path}")
    for key in (
        "emitted_path_count",
        "raw_branch_evidence_count",
        "dedup_branch_scope_count",
        "planning_root_count",
        "unique_source_cell_count",
        "unique_startpoint_count",
        "unique_endpoint_count",
        "unique_first_branch_count",
        "worst_slack_ns",
    ):
        print(f"{key}: {report.get(key)}")
    diversity = report.get("critical_path_diversity") or {}
    if diversity:
        print("critical_path_diversity:")
        for key in (
            "requested",
            "raw_seed_count",
            "emitted_count",
            "mandatory_count",
            "family_pin_count",
            "family_path_query_count",
            "duplicate_skipped_count",
            "duplicate_group_count",
            "max_duplicate_group_size",
            "family_sampled_large",
            "policy",
        ):
            if key in diversity:
                print(f"  {key}: {diversity[key]}")
    print("top_repeated_roots:")
    for root in report.get("top_repeated_roots", []):
        print(
            "  "
            + f"evidence={root['evidence_count']} scopes={root['branch_scope_count']} "
            + f"paths={root['path_count']} best_slack={root['best_slack_ns']} "
            + f"root={root['root_key']}"
        )
    print("top_roots_by_path_slack:")
    for root in report.get("top_roots_by_path_slack", []):
        print(
            "  "
            + f"best_slack={root['best_slack_ns']} "
            + f"deficit_ps={root['best_slack_deficit_ps']} "
            + f"paths={root['path_count']} evidence={root['evidence_count']} "
            + f"root={root['root_key']}"
        )


def main() -> int:
    args = parse_args()
    path = critical_paths_path(args)
    paths, diversity = load_critical_paths(path)
    report = inspect(paths, diversity, args.top)
    if args.output_json is not None:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print_human(report, path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
