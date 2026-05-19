# P6 Sandbox Architecture Final QA - 2026-05-20

## Scope

Final QA pass for the cleaned clustered-replication sandbox architecture after prompts 1-10.

Target architecture checked:

- clustered candidates carry official apply factories and exact sandbox plan factories;
- sandbox pool construction is lazy, bounded, and deduped before execution;
- sandbox runner submits one shared no-op plus N edit jobs;
- timing uses one fixed Vivado critical-path ensemble and RapidWright-to-RapidWright comparison;
- failed edit measurements cannot become valid no-op wins;
- Vivado remains promotion/signoff truth.

## Source Invariants Checked

- No affected-branch sandbox timing, corridor max-path timing, full-design `getMaxDelayPath`, or Vivado baseline plus RW arithmetic remains in production.
- No sandbox gate based on `VIVADO_ELIGIBLE` remains. `HARD_REJECT` stays excluded; `MODEL_ELIGIBLE` remains selectable when an exact sandbox plan can be built.
- Production sandbox selection calls `candidate.buildSandboxEditPlan(...)` and does not call `SandboxPlanLowering.fromPlanJson(...)`.
- `SandboxPlanLowering` is now a transitional JSON adapter only; production LUT, short-cone, and ED use `ClusteredSandboxEditPlanFactory.fromClusteredPlanFields(...)`.
- FF sandbox plans use `ControlledFfCloneOp` and `FfControlledCloneApplier`, not generic FF clone/connect lowering.
- Sandbox runner submits exactly one `original_noop` job plus edit jobs.
- Sandbox comparator fails on any failed edit job before considering no-op wins.
- Equal-delay edit ties now preserve sandbox candidate order via `candidateOrder`, not candidate id lexical order.
- Sandbox timing mode remains `vivado_path_ensemble_rw_exact_delta` with fixed top-K unique Vivado skeletons.

Source grep command:

```text
rg -n "candidateId\\(\\)\\.compareTo|SandboxPlanLowering\\.fromPlanJson|SandboxPlanLowering\\.fromClusteredPlanFields|getMaxDelayPath|bounded_affected_net_timing_model_worst_branch|bounded_critical_corridor_timing_graph_max_path|vivado_baseline_delay|datapathDelayNs\\(\\) \\+|pathTouchesAnchors|editPlanOperationKeys|sandboxFinalChooserEligible|PlannerAdmissionTier\\.VIVADO_ELIGIBLE.name\\(\\)\\.equals" java/rw_worker/src/main/java tests/unit/test_worker_feature_source.py -S
```

Result:

- No production matches for forbidden sandbox paths.
- The only `candidateId().compareTo` production match is in `StructuralRanker`, not `SandboxComparator`.
- Remaining matches are negative source-test assertions.

## Code Changes In This QA Pass

- `SandboxComparator.compareEdits(...)` now breaks equal-delay edit ties by `candidateOrder`.
- `tests/unit/test_clustered_replication.py` now proves equal-delay edit ties preserve sandbox pool order.
- `tests/unit/test_worker_feature_source.py` now asserts the sandbox comparator no longer uses candidate-id lexical tie-breaks.

## Tests And Compile

Commands run:

```text
python -m pytest tests/unit/test_action_presets.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/golden/test_replication_certificate_schema.py -q
```

Result:

```text
260 passed, 120 subtests passed
```

Direct Java compile:

```text
$jar = python -c "from fpl26_agent.config import discover_rapidwright_jar; print(discover_rapidwright_jar())"
$build = "java/rw_worker/build/classes/java/main"
New-Item -ItemType Directory -Force -Path $build | Out-Null
$sources = Get-ChildItem -Path java/rw_worker/src/main/java -Recurse -Filter *.java | ForEach-Object { $_.FullName }
javac -cp $jar -d $build $sources
```

Result: passed outside the sandbox so `javac` could read the installed RapidWright jar.

`git diff --check` result: exit 0; CRLF normalization warnings only.

## Benchmarks

All benchmark commands used `--compile-worker always`, sandbox enabled, and six sandbox workers.

### logicnets_jscl_2025.1

Command:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6
```

Artifacts:

- Summary: `tools/phase6/outputs/20260519T230422415682Z/logicnets_jscl_2025.1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260519T230422415682Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`

Outcome:

- Status: succeeded.
- Promoted: 1.
- Fmax delta: `+0.979493 MHz`.
- Sandbox status: `inconclusive`.
- Sandbox reason: `clustered_sandbox_vivado_skeleton_timing_tie`.
- Sandbox pool: 5 edit jobs plus 1 shared no-op.
- Path ensemble size: 18.
- No sandbox exceptions.
- Dedupe rows: 2 duplicate LUT/short-cone operations logged before execution.
- Selected by structural leader after sandbox tie.

### vtr_mcml_2025.1

Command:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6
```

Artifacts:

- Summary: `tools/phase6/outputs/20260519T230828804141Z/vtr_mcml_2025.1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260519T230828804141Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`

Outcome:

- Status: succeeded.
- Promoted: 0.
- Rejection reason: `clustered_sandbox_original_noop_wins`.
- Sandbox status: `ok`.
- Sandbox pool: 5 edit jobs plus 1 shared no-op.
- Path ensemble size: 1.
- No-op worst RW delay: `9534.300003051758 ps`.
- Best edit worst RW delay: `9618.69995880127 ps`.
- Delta: `+84.39995574951172 ps`.
- No sandbox exceptions; all edit jobs were complete/routed.
- This no-op win was not caused by hidden FF sandbox failures. The final pool contained LUT candidates only.

### regressed rosetta_3d_rendering, ED-only

Command:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --benchmarks-root tools/phase6/tmp/regressed_rosetta_3d_k96 --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d_rendering_regressed_2025_1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6 --include-output-dcps
```

Artifacts:

- Summary: `tools/phase6/outputs/20260519T231242401231Z/rosetta_3d_rendering_regressed_2025_1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260519T231242401231Z/rosetta_3d_rendering_regressed_2025_1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Apply: `tools/phase6/outputs/20260519T231242401231Z/rosetta_3d_rendering_regressed_2025_1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`

Outcome:

- Status: succeeded.
- Promoted: 1.
- Fmax delta: `+10.486206 MHz`.
- Sandbox status: `ok`.
- Sandbox decision: `vivado_skeleton_edit_winner`.
- Sandbox pool: 5 ED edit jobs plus 1 shared no-op.
- Path ensemble size: 4.
- No-op worst RW delay: `2781.7999572753906 ps`.
- Best edit worst RW delay: `2162.300018310547 ps`.
- Delta: `-619.4999389648438 ps`.
- No sandbox exceptions; all edit jobs were complete/routed.

ED candidates that entered the sandbox:

1. source `.../ram_reg_0_255_0_0_i_5_n_6` -> destination `.../ram_reg_0_255_0_0_i_5__0_n_6`, 26 moved sinks.
2. source `.../ram_reg_0_255_0_0_i_5_n_6` -> destination `.../p_512_in`, 26 moved sinks.
3. source `.../ram_reg_0_255_0_0_i_5_n_6` -> destination `.../ram_reg_0_255_0_0_i_5__1_n_6`, 26 moved sinks.
4. source `.../ram_reg_0_255_0_0_i_5_n_6` -> destination `.../ram_reg_0_255_0_0_i_5__0_n_6`, 18 moved sinks.
5. source `.../ram_reg_0_255_0_0_i_5_n_6` -> destination `.../p_512_in`, 18 moved sinks.

The selected official plan moved 26 sinks to `.../ram_reg_0_255_0_0_i_5__0_n_6`.

### original rosetta_3d-rendering_2025.1, optional

Command:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6
```

Artifacts:

- Summary: `tools/phase6/outputs/20260519T231535581619Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260519T231535581619Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`

Outcome:

- Status: succeeded.
- Promoted: 0.
- Vivado rejection: `equivalent_driver_source_relief_no_fmax_gain`.
- Fmax delta: `-33.343162 MHz`.
- Sandbox status: `ok`.
- Sandbox decision: `vivado_skeleton_edit_winner`.
- Sandbox pool: 5 ED edit jobs plus 1 shared no-op.
- Path ensemble size: 4.
- No sandbox exceptions.
- This remains an accepted limitation of the sandbox model: it can improve the fixed old Vivado skeleton ensemble while Vivado signoff rejects global Fmax regression.

## Final QA Conclusion

The cleaned sandbox architecture is internally consistent:

- no stale timing fallback path is active;
- sandbox candidate count matches the unique executable pool;
- no-op is shared and counted as one parallel job;
- failed edit measurements cannot become no-op wins;
- FF sandbox apply uses the FF-specific physical applier;
- admission tiers are evidence, not sandbox hard gates;
- Vivado remains the only promotion truth.

Remaining limitation:

- ED can still produce a sandbox edit winner that Vivado rejects on original Rosetta because fixed-path ensemble timing is not a global timing oracle. This is expected and correctly handled by final signoff.
