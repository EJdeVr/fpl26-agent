from __future__ import annotations

from pathlib import Path

try:
    from .manifest import BenchmarkSpec
except ImportError:  # pragma: no cover - direct script loading path
    from manifest import BenchmarkSpec


def discover_dcps(
    root: Path,
    path_filter: str | None,
    max_dcps: int | None,
    *,
    include_output_dcps: bool = False,
) -> tuple[list[Path], list[Path]]:
    if not root.is_dir():
        raise FileNotFoundError(f"Benchmark root not found: {root}")
    all_paths = sorted(path.resolve() for path in root.rglob("*.dcp") if path.is_file())
    skipped_paths: list[Path] = []
    if include_output_dcps:
        paths = all_paths
    else:
        paths = []
        for path in all_paths:
            if is_generated_benchmark_dcp(path, root):
                skipped_paths.append(path)
            else:
                paths.append(path)
    if path_filter:
        needle = path_filter.lower()
        paths = [path for path in paths if needle in str(path).lower()]
        skipped_paths = [path for path in skipped_paths if needle in str(path).lower()]
    if max_dcps is not None:
        if max_dcps <= 0:
            raise ValueError("--max-dcps must be positive when provided")
        paths = paths[:max_dcps]
    return paths, skipped_paths


def is_generated_benchmark_dcp(path: Path, root: Path) -> bool:
    try:
        relative_parts = path.resolve().relative_to(root.resolve()).parts
    except ValueError:
        relative_parts = path.resolve().parts
    generated_roots = {"output", "scratch"}
    return any(part.lower() in generated_roots for part in relative_parts)


def discover_benchmark_cases(
    benchmark_specs: tuple[BenchmarkSpec, ...],
    *,
    benchmarks_root: Path,
    max_dcps: int | None,
    include_output_dcps: bool,
    dry_run: bool,
) -> tuple[list[tuple[BenchmarkSpec, Path]], list[Path]]:
    cases: list[tuple[BenchmarkSpec, Path]] = []
    skipped: list[Path] = []
    if dry_run:
        selected_specs = (
            benchmark_specs
            if max_dcps is None
            else benchmark_specs[:max_dcps]
        )
        for spec in selected_specs:
            cases.append((spec, Path(f"{spec.id}.dcp")))
        return cases, skipped
    for spec in benchmark_specs:
        dcp_paths, skipped_paths = discover_dcps(
            benchmarks_root,
            spec.path_filter,
            max_dcps,
            include_output_dcps=include_output_dcps,
        )
        skipped.extend(skipped_paths)
        cases.extend((spec, path) for path in dcp_paths)
    return cases, skipped
