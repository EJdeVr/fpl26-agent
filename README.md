# fpl26-agent

Deterministic baseline harness for the FPL 2026 FPGA backend optimizer.

Phase 1 is intentionally narrow: it establishes the Python entry point, default configuration, logging shape, and later seams for Vivado-backed contest-clock measurement and checkpoint ownership. It does not run optimization recipes, RapidWright, policy selection, or online model calls.

## Seam 1 CLI

The current executable skeleton accepts:

```powershell
python -m fpl26_agent.main --input-dcp <path> --output-dcp <path> --contest-clock clk_fpl26contest
```

Optional flags:

```powershell
--config configs/default.yaml
--log-level INFO
--json-logs
```

`--input-dcp` is validated as an existing file. `--output-dcp` is normalized but not written by seam 1. Later Phase 1 seams will canonicalize that path to `official_output.dcp`, start Vivado, and manage scratch checkpoints.

## Development

Run the seam 1 unit tests with:

```powershell
python -m unittest discover -s tests/unit
```
