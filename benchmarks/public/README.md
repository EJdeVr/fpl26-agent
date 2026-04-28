# Public Benchmarks

This directory tracks metadata for the public FPL 2026 optimization contest checkpoints. The checkpoint binaries themselves live outside the repo.

## Layout

- `manifest.yaml` records the expected checkpoint filenames, sizes, checksums, contest clock, and Windows benchmark roots.
- `C:\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\` contains the extracted official benchmark DCPs.
- `C:\THESIS\fpl26-benchmarks\Input\archives\` contains the downloaded archive and official archive `.md5`.

## Runtime Convention

The original benchmark DCPs under `C:\THESIS\fpl26-benchmarks\Input\` are read-only inputs. Optimizer runs must write mutable outputs under `C:\THESIS\fpl26-benchmarks\Output\` and scratch checkpoints under `C:\THESIS\fpl26-benchmarks\Scratch\`, not beside the original inputs.

The contest clock for these public benchmarks is `clk_fpl26contest`.
