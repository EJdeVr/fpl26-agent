# fpl26-agent

Deterministic baseline harness for the FPL 2026 FPGA backend optimizer.

Phase 1 established the Python entry point, default configuration, logging shape, Vivado-backed contest-clock measurement, and checkpoint ownership. Phase 2 has begun with a narrow RapidWright worker service: Python can start a persistent local Java worker, health-check it over a bounded line-delimited JSON stdio protocol, and round-trip real DCPs through RapidWright `Design.readCheckpoint` / `writeCheckpoint`.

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

Run the Phase 2 worker lifecycle smoke with:

```powershell
$env:PYTHONPATH='src'; python -m unittest tests.integration.test_rw_worker_lifecycle
```

Run the Phase 2 checkpoint roundtrip smoke with:

```powershell
$env:PYTHONPATH='src'; python -m unittest tests.integration.test_rw_worker_checkpoint_roundtrip
```

The worker server entry point is `com.fpl26.rw.RwWorkerServer`. Until the Gradle build is wired into broader automation, the integration test compiles the server with `javac` into an ignored temporary directory under `tests/integration/work` and adds the pip-installed RapidWright standalone jar to the Java classpath.
