# P6 Remove Legacy Timing Rank Handoff

## Scope

Prompt 8 cleanup is complete. Clustered replication no longer contains the old Java pre-apply TimingModel rank/prune implementation or the old equivalent-driver-only sandbox class. Production clustered selection remains the structural `ReplicationCandidateEnvelope` -> `ClusteredCandidate` -> `StructuralRanker` -> `FinalConsiderationSetBuilder` path with the optional generic sandbox final chooser from Prompt 7.

This pass intentionally did not add a compatibility shim or fallback mode for the deleted ranker. Historical certificate validation still accepts old `rw_timing_*` evidence in fixtures/certificates so older artifacts remain readable, but production Java selection no longer emits or consumes the deleted TimingEstimate model classes.

## Deleted Legacy Paths

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimateService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimateModels.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimatePruning.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/equivalent/EquivalentDriverPostRewireSandboxTiming.java`

## Main Changes

- `ReplicationCandidateEnvelope.java` is now structural-selection plus optional generic sandbox final choice only.
- FF/LUT/short-cone candidate paths no longer call TimingEstimate services, timing pruning, timing-ranked helpers, or `rw_timing_*` rank evidence.
- Equivalent-driver planning no longer has ED-only post-rewire sandbox confidence or current-wiring TimingModel baseline selection hooks.
- `SandboxMeasurement` and `tools/phase6/tmp/replay_generic_sandbox.py` use the current generic sandbox evidence keys:
  - `sandbox_rw_measurement_scope`
  - `sandbox_rw_delay_source`
- Source tests now assert the legacy Java classes/fields are absent from production clustered selection.
- Repo memory was updated in `repo_map.md`, `interface_inventory.md`, `dependency_map.md`, and `test_inventory.md`.

The unrelated root `.gitignore` edit was present before this prompt and was not part of this cleanup.

## Verification

Required unit/golden slice:

```powershell
python -m pytest tests/unit/test_action_presets.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/golden/test_replication_certificate_schema.py -q
```

Result:

```text
257 passed, 120 subtests passed in 4.00s
```

Direct Java compile:

```powershell
$jar = python -c "from fpl26_agent.config import discover_rapidwright_jar; print(discover_rapidwright_jar())"; $build = "java/rw_worker/build/classes/java/main"; New-Item -ItemType Directory -Force -Path $build | Out-Null; $sources = Get-ChildItem -Path java/rw_worker/src/main/java -Recurse -Filter *.java | ForEach-Object { $_.FullName }; javac -cp $jar -d $build $sources
```

Result: exit code `0`. `javac` still prints the known RapidWright jar close diagnostic:

```text
java.nio.file.AccessDeniedException: ...\rapidwright-2025.2.1-standalone-win64.jar
```

Whitespace check:

```powershell
git -c safe.directory=C:/fpl26/THESIS/fpl26-agent diff --check
```

Result: exit code `0`; only line-ending warnings.

## RG Evidence

Production Java absence check:

```powershell
rg -n "TimingEstimate|rw_timing|cross_tactic_effective_rank_score|equivalent_driver_post_rewire_sandbox|EquivalentDriverPostRewireSandboxTiming|timingRankedIfEnabled" java/rw_worker/src/main/java
```

Result: no matches.

Full requested check:

```powershell
rg -n "TimingEstimate|rw_timing|cross_tactic_effective_rank_score|equivalent_driver_post_rewire_sandbox|EquivalentDriverPostRewireSandboxTiming|timingRankedIfEnabled" java/rw_worker/src/main/java tests configs src
```

Allowed leftovers:

- `src/fpl26_agent/validation/recipe_certificates.py`: historical certificate validation for `rw_timing_*` evidence.
- `tests/unit/test_replication_certificates.py`: historical certificate positive/negative tests for `rw_timing_*` evidence.
- `tests/p6_replication_fixtures.py`: historical fixture evidence.

No production Java, action preset, clustered-replication recipe, worker client, active worker-source test, or config path contains the deleted rank/sandbox class names or old ED sandbox config key.

## Benchmark Decision

No new Prompt 8 benchmark was run. This was deliberate per the user's benchmark-conservative instruction: Prompt 7 had just completed the behavior-relevant sandbox verification and benchmark smokes, and Prompt 8 removed unreachable legacy rank/sandbox code with compile/source proof rather than changing the structural/generic-sandbox behavior.

Recent Prompt 7 benchmark artifacts retained as behavior evidence:

- VTR sandbox enabled promoted FF: `tools/phase6/outputs/20260518T214244071226Z/vtr_mcml_2025.1/replicate.clustered.medium/`
- Logicnets sandbox enabled no-op: `tools/phase6/outputs/20260518T213720465153Z/logicnets_jscl_2025.1/replicate.clustered.medium/`
- Rosetta ED sandbox enabled no-op: `tools/phase6/outputs/20260518T214013140116Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/`

If future edits change structural ranking, sandbox operation lowering, route repair, or candidate apply behavior, run a focused benchmark for the affected tactic/design instead of relying on these Prompt 7 artifacts.

## Risks

- Public action params still include timing-estimate-named geometry/diagnostic fields for contract continuity, but there is no Java TimingEstimate service/ranker/pruner left in production clustered selection.
- Historical certificate validator tests still cover `rw_timing_*` evidence. Those hits are artifact compatibility, not rank fallback.
- Generic sandbox remains k=1.

## Commit

Commit required after this handoff.
