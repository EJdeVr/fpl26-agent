# P6 Final Structural Ranking And Generic Sandbox Qualification Handoff

## Scope

Prompt 10 qualification is complete for the structural clustered-replication ranker and optional generic sandbox system. No production code changes were needed during this pass. Repo memory was updated because `interface_inventory.md` still described removed FF TimingModel local-rank and ED-only sandbox behavior.

The unrelated root `.gitignore` edit was present before this prompt and was not staged.

## Pre-Benchmark Verification

Required unit/golden slice:

```powershell
python -m pytest tests/unit/test_action_presets.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/golden/test_replication_certificate_schema.py -q
```

Result:

```text
258 passed, 120 subtests passed in 4.05s
```

Direct Java compile:

```powershell
$jar = python -c "from fpl26_agent.config import discover_rapidwright_jar; print(discover_rapidwright_jar())"; $build = "java/rw_worker/build/classes/java/main"; New-Item -ItemType Directory -Force -Path $build | Out-Null; $sources = Get-ChildItem -Path java/rw_worker/src/main/java -Recurse -Filter *.java | ForEach-Object { $_.FullName }; javac -cp $jar -d $build $sources
```

Result: exit code `0`; `javac` still printed the known RapidWright standalone-jar close diagnostic:

```text
java.nio.file.AccessDeniedException: ...\rapidwright-2025.2.1-standalone-win64.jar
```

## Seven-DCP Qualification

All benchmarks were run one DCP at a time outside the sandbox with the exact requested default commands. Generic clustered sandbox final chooser was disabled by default in these runs, so Prompt 10's sandbox evidence requirement is not applicable for the seven default commands. The latest sandbox-enabled evidence remains from Prompt 9:

- `tools/phase6/tmp/sandbox_replay_20260518T230610351243Z.json`
- `tools/phase6/tmp/sandbox_replay_20260518T230633825758Z.json`
- `tools/phase6/outputs/20260518T231112338477Z/logicnets_jscl_2025.1/replicate.clustered.medium/`
- `tools/phase6/outputs/20260518T231326149813Z/vtr_mcml_2025.1/replicate.clustered.medium/`

| Benchmark | Run | Outcome | Delta MHz | Rejection | Selected Type | Rank/Consider | Vivado Opens | RW Reloads |
|---|---|---:|---:|---|---|---:|---:|---:|
| `logicnets_jscl_2025.1` | `20260518T232528689120Z` | PROMOTED | `+0.979493` |  | `lut_cell_replication_v1` | `8/8` | 2 | 2 |
| `amd_mini-isp_2025.1` | `20260518T232953137730Z` | REJECTED | `0.000000` | `pre_apply_lut_control_source` | pre-rank rejection | `0/0` | 1 | 1 |
| `vtr_mcml_2025.1` | `20260518T233058945413Z` | REJECTED | `-0.518726` | `route_repair_changed_criticality_unfavorably` | `lut_cell_replication_v1` | `8/8` | 3 | 2 |
| `ispd16_example2_2025.1` | `20260518T233621514663Z` | PROMOTED | `+0.383732` |  | `short_cone_replication_v1` | `8/8` | 2 | 2 |
| `rosetta_digit-recognition_2025.1` | `20260518T234909273172Z` | REJECTED | `-3.071458` | `route_repair_changed_criticality_unfavorably` | `lut_cell_replication_v1` | `8/8` | 3 | 2 |
| `rosetta_3d-rendering_2025.1` | `20260518T235237638139Z` | REJECTED | `-33.343162` | `equivalent_driver_source_relief_no_fmax_gain` | `equivalent_driver_rewire_v1` | `8/8` | 3 | 2 |
| `boom_soc_2025.1` | `20260518T235541024965Z` | REJECTED | `0.000000` | `pre_apply_reset_or_clock_like_source` | pre-rank rejection | `0/0` | 1 | 1 |

## Artifact Roots

- `tools/phase6/outputs/20260518T232528689120Z/logicnets_jscl_2025.1/replicate.clustered.medium/`
- `tools/phase6/outputs/20260518T232953137730Z/amd_mini-isp_2025.1/replicate.clustered.medium/`
- `tools/phase6/outputs/20260518T233058945413Z/vtr_mcml_2025.1/replicate.clustered.medium/`
- `tools/phase6/outputs/20260518T233621514663Z/ispd16_example2_2025.1/replicate.clustered.medium/`
- `tools/phase6/outputs/20260518T234909273172Z/rosetta_digit-recognition_2025.1/replicate.clustered.medium/`
- `tools/phase6/outputs/20260518T235237638139Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/`
- `tools/phase6/outputs/20260518T235541024965Z/boom_soc_2025.1/replicate.clustered.medium/`

The matching root benchmark records are:

- `tools/phase6/outputs/phase6_recipe_benchmark_20260518T232528689120Z.json`
- `tools/phase6/outputs/phase6_recipe_benchmark_20260518T232953137730Z.json`
- `tools/phase6/outputs/phase6_recipe_benchmark_20260518T233058945413Z.json`
- `tools/phase6/outputs/phase6_recipe_benchmark_20260518T233621514663Z.json`
- `tools/phase6/outputs/phase6_recipe_benchmark_20260518T234909273172Z.json`
- `tools/phase6/outputs/phase6_recipe_benchmark_20260518T235237638139Z.json`
- `tools/phase6/outputs/phase6_recipe_benchmark_20260518T235541024965Z.json`

## Evidence Checks

- Rankable plans emitted `structural_rank_policy=structural_rank_v1`, `structural_ranked_candidates`, and `final_consideration_set`.
- Default plans emitted `sandbox_enabled=false` / `sandbox_status=disabled`; sandbox-enabled behavior was not rerun in Prompt 10 because the requested seven commands did not enable it and Prompt 9 had just produced worker-count-2 sandbox replay and benchmark evidence.
- No seven-DCP plan JSON contained `cross_tactic_effective_rank_score`, `rw_timing_candidate_ordering_score`, `equivalent_driver_post_rewire_sandbox_enabled`, or `EquivalentDriverPostRewireSandboxTiming`.
- `vtr_mcml_2025.1` default structural-only run still retained FF candidates in the final consideration set; the selected default structural leader was LUT and rejected for Vivado Fmax regression.
- `amd_mini-isp_2025.1` and `boom_soc_2025.1` rejected before structural ranking because no safe/rankable candidate survived source/pre-apply gates. Those are valid structured planner rejections, not missing ranker evidence.
- All candidates that reached Vivado repair passed route/hold/pulse fast gate. Promoted candidates also passed P6 certificate equivalence.
- Vivado attempts remained bounded at one candidate per DCP; opens were 1 for pre-rank rejections, 2 for promotions, and 3 for post-apply rejected candidates that rolled back to the baseline checkpoint.

## Repo Memory Updates

- `docs/codex/interface_inventory.md`: replaced stale FF TimingModel local-rank and ED-only sandbox bullets with current structural rank/generic sandbox contract.
- `docs/codex/test_inventory.md`: added this seven-DCP qualification outcome.

## Risks

- Optional generic sandbox was not re-run in this Prompt 10 pass because the requested benchmark commands leave `clustered_sandbox_enabled=false`; the current supporting evidence is the Prompt 9 replay and two benchmark smokes.
- Some historical docs/tests still mention `rw_timing_*` as certificate diagnostic/not-signoff evidence. That is intentionally separate from clustered selection and remains validated by certificate tests.

## Commit

Commit this handoff plus the repo-memory updates. Do not include the unrelated `.gitignore` edit.
