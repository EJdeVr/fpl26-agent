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
- public benchmark DCPs are present under `C:\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\`,
- official benchmark inputs are treated as read-only,
- benchmark output and scratch directories are writable,
- missing Vivado or RapidWright is reported as a later-phase blocker, not as a repo-layout failure.

## Local Tool Installs

Gradle may be installed locally under:

```text
C:\THESIS\tools\gradle-9.5.0
```

The Phase 0 version checker recognizes this local install even if `gradle` is not on the global Windows `PATH`.

Agents should prefer the repo wrapper:

```powershell
tools\phase0\gradle.ps1 --version
```

The wrapper pins Gradle's user home and Java temp directory to ignored repo-local directories so Gradle can run cleanly in sandboxed sessions.

## Benchmark Convention

Use one native Windows path universe. Do not mix these paths with WSL paths during Phase 0 or Phase 1.

The repo lives under:

```text
C:\THESIS\fpl26-agent\
```

The public DCPs live outside the repo under:

```text
C:\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\
```

Those DCPs are original inputs. Do not write optimizer outputs beside them. Mutable output and scratch state belong under:

```text
C:\THESIS\fpl26-benchmarks\Output\<benchmark_id>\<run_id>\
C:\THESIS\fpl26-benchmarks\Scratch\<benchmark_id>\<run_id>\
```

Future runtime code should create per-run files such as:

```text
official_output.dcp
scratch_000001.dcp
```

inside the run directory.

## Deferred Tooling

Vivado and RapidWright are intentionally optional in Phase 0 on this machine. Phase 1 cannot complete without Vivado. Phase 2 cannot complete without RapidWright.
