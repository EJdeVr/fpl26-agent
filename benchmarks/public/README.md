# Public Benchmarks

This directory is the repo-local landing zone for the public FPL 2026 optimization contest checkpoints.

## Layout

- `fpl26_contest_benchmarks_v1.0.0.md5` is the official archive checksum file.
- `fpl26_contest_benchmarks_v1.0.0.tar.gz` is the downloaded official archive and is ignored by git.
- `fpl26_contest_benchmarks/` is the extracted official archive.
- `fpl26_contest_benchmarks/*.dcp` are ignored by git because they are large binary checkpoints.
- `manifest.yaml` records the expected checkpoint filenames, sizes, checksums, and contest clock.

## Runtime Convention

The original benchmark DCPs under `fpl26_contest_benchmarks/` are read-only inputs. Optimizer runs must write mutable outputs and scratch checkpoints under `artifacts/runs/` or another explicit run directory, not beside the original inputs.

The contest clock for these public benchmarks is `clk_fpl26contest`.
