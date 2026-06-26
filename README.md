# fpl26-agent

`fpl26-agent` is a contest-clock optimizer control plane for already implemented UltraScale+ `xcvu3p` design checkpoints. It coordinates persistent Vivado and RapidWright sessions, measures the current best design, asks a bounded planner for registered actions, executes deterministic recipes, and promotes only candidates that pass legality, timing, and equivalence gates.

The installed CLI and general benchmark harness both run `fpl26_agent.runtime.loop.run_optimizer_loop(...)`. The default CLI planner is a local scripted planner that attempts one `physopt.design` action; use `--planner null` or `--max-iterations 0` for measure-only startup.

## Repository Shape

- `src/fpl26_agent/runtime/` - runtime loop, context, results, `MeasurementProvider`, measurement compatibility API, and tool-state tracking
- `src/fpl26_agent/features/` - evidence extraction, `FeatureProvider`, feature-stage cache/design state, compact feature views, and artifact contracts
- `src/fpl26_agent/planner_boundary/` - structured feature/action request boundary for controller-style planners and benchmarks
- `src/fpl26_agent/planning/` - pure planner interfaces plus null/scripted planners
- `src/fpl26_agent/actions/` - action metadata registry and executable action objects
- `src/fpl26_agent/sessions/` - persistent Vivado and RapidWright process clients
- `src/fpl26_agent/validation/` - fast gate, promotion gate, equivalence, checkpoint lifecycle, certificates
- `src/fpl26_agent/recipes/` - deterministic tool-facing recipe implementations
- `java/rw_worker/` - RapidWright worker services for checkpoint loading, candidate-group enrichment, physical analysis, and local edit helpers
- `tools/benchmark/` - general control-loop benchmark and restructuring safety harness
- `docs/` - current architecture docs, API references, source material, and preserved legacy development docs

Historical development material is preserved under `docs/legacy_development/`. The old `tools/phase6` and `tools/phase7` directories are historical and are not part of current runtime cleanup.

## Unused Java Sources

The current production recipe surface uses the top-level RapidWright worker services such as `SimpleDetourMoveService`, `FanoutSplitService`, `LocalReplaceScopeService`, `HardBlockNeighbourScopeService`, `HardblockInterfaceCloneService`, `RouteRegionRepairScopeService`, and `HardblockInterfaceRerouteScopeService`. The following Java sources are legacy/unused by that production surface and are kept only as old implementation material or old worker RPC support. `edit/EditJson.java` is intentionally not listed because active services still import it as a JSON helper.

- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/LutCloneService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/BoundaryEvidence.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/BoundaryProof.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/CandidatePlanFactory.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/CandidateSandboxPlanFactory.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredCandidate.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredSandboxEditPlanFactory.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/DetourMoveService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/EditErrors.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/EditSize.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/FinalConsiderationSetBuilder.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/FunctionalProof.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/LoadReliefPathImpact.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/LogicalNetIndex.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/NetSafety.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/PlacementSearch.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/PostMutationEvidence.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCertificateBuilder.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationContracts.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationModels.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationTactic.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/RouteLocalizationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/RouteRepair.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/SandboxCandidateEntry.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/SandboxPlanLowering.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/SinkPartitioning.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/SinkRecovery.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/SourceSuspicionProof.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/StructuralImpact.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/StructuralImpactClass.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/StructuralRankEvidence.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/StructuralRanker.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/equivalent/EquivalentDriverRewire.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfBoundaryPlanner.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfControlledCloneApplier.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfDriverFanoutReplication.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfReplicationScoring.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfSinkPartitioner.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfSourceClassifier.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutBoundaryPlanner.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutCellReplication.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutCellReplicationPlanner.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutReplicationScoring.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutSourceClassifier.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeBoundaryPlanner.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeBuilder.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeEdge.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeModel.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplication.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplicationPlanner.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplicationScoring.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeSourceClassifier.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/BurdenProbePath.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/CellCloneOp.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/CellPlaceOp.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/ControlledFfCloneOp.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/NetCreateOp.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/NetFanoutCutOp.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/NetRemap.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/NetUnrouteOp.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/PathPinRemap.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/PinConnectOp.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/PinDisconnectOp.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/RouteRepairScopeSpec.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxAffectedBranchKind.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxAffectedBranchSeed.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxAffectedPathResolver.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxComparator.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxDataTimingProbeFilter.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxEditApplier.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxEditPlan.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxMeasurement.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxPlanProvider.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxProbeCoverageSummary.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxRepairScopeAudit.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxRequest.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxResolvedPathProbe.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxResult.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxRunner.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxTimingIntent.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxTimingMeasurement.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxWorker.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SinkMoveOp.java`

## CLI Runtime Path

```powershell
python -m fpl26_agent.main --input-dcp <input.dcp> --output-dcp <output.dcp> --contest-clock clk_fpl26contest
```

### CLI Input Flags

Required flags:

- `--input-dcp <path>` - implemented placed-and-routed checkpoint to optimize.
- `--output-dcp <path>` - authoritative output checkpoint path. The parent directory must be writable.
- `--contest-clock <name>` - timing clock used for Fmax measurement and timing-facing APIs, for example `clk_fpl26contest`.

General runtime flags:

- `--config <path>` - YAML config path. Defaults to `configs/default.yaml`.
- `--log-level <level>` - overrides the config logging level, for example `INFO` or `DEBUG`.
- `--json-logs` - emits structured JSON log lines instead of plain text logs.
- `--max-iterations <n>` - maximum optimizer-loop iterations. Use `0` for measure-only startup.
- `--planner scripted|null|llm-openrouter` - chooses the planner. `scripted` runs one configured action repeatedly through the normal loop, `null` performs no optimization action, and `llm-openrouter` uses the LLM planner through OpenRouter.

Scripted-planner flag:

- `--action-id <id>` - registered action used by `--planner scripted`. Defaults to `physopt.design`.

OpenRouter LLM flags:

- `--openrouter-api-key <key>` - API key for `--planner llm-openrouter`. If omitted, the CLI uses `OPENROUTER_API_KEY` or `llm.openrouter_api_key` from config.
- `--openrouter-model <model>` - OpenRouter model override, for example `deepseek/deepseek-v4-flash`.
- `--openrouter-reasoning-effort <level>` - reasoning effort override, for example `high`.
- `--openrouter-api-url <url>` - OpenRouter chat-completions endpoint override.
- `--llm-prompt-mode <mode>` - prompt-mode override. Defaults to `llm.prompt_mode` from config.
- `--llm-debug` - enables LLM debug mode for the run.

This path validates arguments, loads config, starts persistent Vivado and RapidWright sessions, builds a `RunContext`, measures the current best, asks the selected local planner for a bounded registered action, executes through the action registry, and promotes only through the promotion gate.

The default runtime-loop path constructs `MeasurementProvider`, which owns current-best measurement and exposes a `FeatureProvider` for cached feature views and planner context. The public `runtime.measurement.measure_current_best(...)` function remains as a compatibility API and test seam, but the loop uses the provider directly when no custom measurement function is supplied. Controller-style planner-boundary scenarios use structured Python requests over `FeatureProvider` and `ActionGateway`; they do not call recipes, Vivado, RapidWright, checkpoints, or raw Tcl directly.

## Benchmark Path

Dry run without FPGA tools:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --manifest tools/benchmark/benchmark_manifest.example.yaml --dry-run
```

Feature-only controller smoke without FPGA tools:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --runtime loop --planner null --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --dry-run
```

Light real smoke, when Vivado, RapidWright, and DCP inputs are available:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.design --max-dcps 1 --max-iterations 1
python tools/benchmark/run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter amd_mini-isp_2025.1 --scenarios physopt.design --max-dcps 1 --max-iterations 1
```

Real benchmark runs should be launched outside restrictive sandboxes so Vivado and Java can start. By default the benchmark deletes bulky output and scratch DCP bundles after recording checkpoint identities and evidence. Use `--save-output-dcp` and `--save-scratch-dcps` only when forensic DCP retention is needed.

## Current Docs

- `docs/architecture.md`
- `docs/runtime_loop.md`
- `docs/action_registry.md`
- `docs/planning.md`
- `docs/benchmarking.md`
- `docs/artifacts.md`
- `docs/codex/README.md`
