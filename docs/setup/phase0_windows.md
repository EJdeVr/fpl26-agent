# Phase 0 Windows Setup

This repo is prepared for Windows-native setup, while runtime code should remain portable.

## Required Now

Run these checks from the repo root:

```powershell
tools\phase0\run_all.ps1
```

Phase 0 is considered locally ready when:

- git is initialized,
- Python, Java, and Git are discoverable,
- the repo layout matches the pre-implementation baseline,
- public benchmark DCPs are present under `benchmarks/public/fpl26_contest_benchmarks/`,
- official benchmark inputs are treated as read-only,
- artifact directories are writable,
- missing Vivado or RapidWright is reported as a later-phase blocker, not as a repo-layout failure.

## Benchmark Convention

The public DCPs live under:

```text
benchmarks/public/fpl26_contest_benchmarks/
```

Those DCPs are original inputs. Do not write optimizer outputs beside them. Mutable run state belongs under:

```text
artifacts/runs/<benchmark_id>/<run_id>/
```

Future runtime code should create per-run files such as:

```text
official_output.dcp
scratch_000001.dcp
```

inside the run directory.

## Deferred Tooling

Vivado and RapidWright are intentionally optional in Phase 0 on this machine. Phase 1 cannot complete without Vivado. Phase 2 cannot complete without RapidWright.
