# Implementation Deviations

## Prompt 12 boom_soc benchmark nworst

Prompt 12's larger benchmark example uses `--nworst 100`, but the current
feature-extraction hard-limit policy caps `nworst` at 64. The benchmark command
failed fast with `--nworst requested value 100 exceeds production hard maximum
64`, so the cleanup verification uses `--nworst 64` for `boom_soc_2025.1`
instead of weakening production limits.

## Prompt 12 boom_soc benchmark Vivado command timeout

The `boom_soc_2025.1` cleanup benchmark reached the new seed-pool and
RapidWright branch-extraction stages, then timed out at the default 300-second
Vivado command timeout during emit-through object resolution. The larger-DCP
verification is rerun with `--vivado-command-timeout-sec 900` so the benchmark
can test the same production path without changing path-group semantics.
