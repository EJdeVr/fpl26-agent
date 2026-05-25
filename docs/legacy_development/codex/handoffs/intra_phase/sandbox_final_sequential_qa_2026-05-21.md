# Sandbox Final Sequential QA - 2026-05-21

## Scope Completed

- Ran final sequential QA for the bounded affected-path sandbox model.
- Verified replay first for the latest LogicNets, VTR, and Rosetta ED artifacts before running benchmarks.
- Ran the requested focused Python test slice and direct Java compile.
- Ran exactly one benchmark at a time:
  - LogicNets clustered medium
  - VTR MCML clustered medium
  - Rosetta regressed ED-only clustered medium
- Fixed one replay/evidence bug: summary replay now unwraps `sandbox_rejection_evidence` so no-op-winner artifacts expose the same sandbox score and coverage fields as normal plan artifacts.

## Model Contract Checked

The current production sandbox story remains:

- `sandbox_score_mode = bounded_affected_path_full_probe_worst_rw_delay`
- edit-plan semantics produce affected branch seeds
- scoped repair audit inspects only declared repair-scope nets
- resolved full-path probes are scored
- unresolved seeds are coverage evidence, not timing evidence
- no-op is measured once and treated as candidate zero
- failed sandbox jobs cannot become a valid no-op win
- sibling reserve is capped by the single `clustered_sandbox_probe_budget` budget family
- no full-design physical diff, design cache, mandatory two-stage runner, full-design RW max-delay query, or raw branch-delay scoring is in the production sandbox path

Source check:

- `rg -n "physical_diff_probe_union|SandboxPhysicalSnapshot|SandboxPhysicalDiff|SandboxDesignCache|full-design|maxDelay|full design max|selectedPathTouchedEdit" java/rw_worker/src/main/java src tools tests docs/codex/interface_inventory.md`
- Production hits are limited to the interface inventory description, source comments/tests asserting absence, and unrelated historical code-health reports.

Generated DCP check:

- `rg --files -g "*.dcp" -g "*.edf"`
- Only tracked placeholder fixture was visible to git-aware file search: `tests/unit/fixtures/input_placeholder.dcp`.
- One VTR rejected candidate DCP/EDF was intentionally preserved under ignored `tools/phase6/outputs/.../preserved_candidates/` for post-reject path forensics because the VTR benchmark rejected.

## Verification

Replay syntax:

- `python -m py_compile tools/phase6/tmp/replay_generic_sandbox.py`
- Result: passed

Focused Python tests:

- `python -m pytest tests/unit/test_action_presets.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/unit/test_phase6_benchmark_tool.py tests/golden/test_replication_certificate_schema.py -q`
- Result: `270 passed, 138 subtests passed in 9.46s`

Direct Java compile:

- Compiled 101 Java sources under `java/rw_worker/src/main/java` with the discovered RapidWright standalone JAR `rapidwright-2025.2.1-standalone-win64.jar`.
- A sandboxed compile returned `javac_ok` but printed a Java file-manager `AccessDeniedException` while closing the RapidWright jar under Python site-packages.
- The same compile was rerun outside the sandbox and completed cleanly:
  - `java_sources 101`
  - `javac_ok`

## Replay Inputs Before Benchmarks

Latest pre-benchmark replay outputs:

- LogicNets:
  - `tools/phase6/tmp/sandbox_replay_stage12_logicnets_latest_summary.json`
  - status `ok`, score mode `bounded_affected_path_full_probe_worst_rw_delay`
  - decision `affected_path_edit_winner`
- VTR:
  - `tools/phase6/tmp/sandbox_replay_stage12_vtr_latest_summary.json`
  - status `ok`, score mode `bounded_affected_path_full_probe_worst_rw_delay`
  - decision `affected_path_edit_winner`
  - timing context still lacked bit-6 sibling evidence in the saved artifact
- Rosetta:
  - `tools/phase6/tmp/sandbox_replay_stage12_rosetta_latest_summary_fixed.json`
  - status `ok`, score mode `bounded_affected_path_full_probe_worst_rw_delay`
  - decision `affected_path_noop_winner`
  - this replay required the `sandbox_rejection_evidence` unwrapping fix

## Benchmark 1: LogicNets

Command:

- `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 2`

Artifact:

- `tools/phase6/outputs/20260521T003826874090Z/logicnets_jscl_2025.1/replicate.clustered.medium`

Replay:

- `tools/phase6/tmp/sandbox_replay_stage12_logicnets_20260521T003826_summary.json`

Result:

- Benchmark status: `succeeded`
- Candidate outcome: `REJECTED`
- Delta Fmax: `-24.619838 MHz`
- Reject reason from summary: `large_fanout_boundary_cost_dominates_q_savings`
- Promoted: `0`

Sandbox decision:

- Decision: `affected_path_edit_winner`
- Candidates: `5`
- Failed sandbox jobs: `0`
- No-op score: `2349.100067 ps`
- Best edit score: `2260.600098 ps`
- Delta vs no-op: `-88.499969 ps`
- Selected candidate: FF driver fanout replication on `layer1_reg/data_out_reg[21]_rep__0`, placed at `SLICE_X42Y265/AFF`
- Worst no-op probe: `vivado_critical_path`
- Worst selected-edit probe: `vivado_critical_path`

Coverage:

- Vivado critical paths: generated/resolved `60/60`
- Edit-family sibling paths: generated/resolved/capped `79/8/71`
- FF clone Q moved sink: generated/resolved/unresolved `336/0/336`
- FF original Q moved-sink no-op counterpart: generated/resolved/unresolved/capped `336/0/78/258`
- Repair-scope branch: generated/resolved/unresolved/capped `133/0/64/69`
- Repair audit: `4` scoped nets scanned, `3` changed, `1` PIP-changed, `2` sink-set changed, unrouted pins `84 -> 0`

Interpretation:

- The sandbox did not fail or hide failed candidates.
- The final Vivado rejection is a model-quality issue: direct FF and repair-scope semantic probes were generated but mostly unresolved, so the selected edit was still chosen by Vivado-critical-path relief and a small sibling reserve.
- This is logged evidence, not silent confidence. No production bug was fixed after this run.

## Benchmark 2: VTR MCML

Command:

- `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 2 --keep-rejected-candidates`

Artifact:

- `tools/phase6/outputs/20260521T004955209575Z/vtr_mcml_2025.1/replicate.clustered.medium`

Replay:

- `tools/phase6/tmp/sandbox_replay_stage12_vtr_20260521T004955_summary.json`

Result:

- Benchmark status: `succeeded`
- Candidate outcome: `REJECTED`
- Delta Fmax: `-5.241078 MHz`
- Reject reason from summary: `clean_topology_no_fmax_gain`
- Promoted: `0`

Sandbox decision:

- Decision: `affected_path_edit_winner`
- Candidates: `5`
- Failed sandbox jobs: `0`
- No-op score: `7746.899979 ps`
- Best edit score: `7401.199951 ps`
- Delta vs no-op: `-345.700027 ps`
- Selected candidate: FF driver fanout replication on `one__7_q_reg[16]`, placed at `SLICE_X57Y87/AFF`
- Worst no-op probe: `vivado_critical_path`
- Worst selected-edit probe: `vivado_critical_path`

Coverage:

- Vivado critical paths: generated/resolved `2/2`
- Sibling reserve: eligible/selected/capped `0/0/0`
- FF clone Q moved sink: generated/resolved/unresolved `20/0/20`
- FF original Q moved-sink no-op counterpart: generated/resolved/unresolved `20/2/18`
- Repair-scope branch: generated/resolved/unresolved/capped `87/0/64/23`
- Repair audit: `3` scoped nets scanned, `2` changed, `2` PIP-changed, unrouted pins `14 -> 0`

Post-reject Vivado path query:

- Command:
  - `vivado -mode batch -source tools/phase6/tmp/query_candidate_contest_paths.tcl -tclargs tools/phase6/outputs/20260521T004955209575Z/vtr_mcml_2025.1/replicate.clustered.medium/preserved_candidates/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__clean_topology_no_fmax_gain.dcp clk_fpl26contest 8`
- Vivado reported:
  - Fmax `57.006043 MHz`
  - WNS `-16.004 ns`
  - datapath delay `17.490 ns`
  - net delay `11.488 ns`
  - logic delay `6.002 ns`
  - startpoint `.../squareRoot1_6/one__7_q_reg[6]/C`
  - first branch `.../one__7_q[6]`: `one__7_q_reg[6]/Q -> op__11_q[63]_i_487__0/I1`
  - endpoint `.../scatterer_0/pipeReg36/o_uxQuotient_reg[17]/D`
  - diversity evidence from the candidate DCP query: requested `8`, emitted `1`, skipped duplicates `7`, `unique_pins=1`

Interpretation:

- The rejected path is a sibling path in the same arithmetic cone, not the edited bit-16 branch, not the original retained bit-16 branch, not clone D/CE/SR boundary burden, and not one of the declared repair-scope branches.
- The fresh sandbox artifact had no bit-6 sibling in the baseline context and `0` sibling-reserve eligibility, so the bounded model could not score this path.
- This is not an FF apply failure and not a comparator failure. It is a remaining coverage limitation: VTR needs either better upstream critical-path diversity for sibling families or a carefully bounded edit-derived sibling resolver that can find bit-family siblings without broad fanout expansion.

## Benchmark 3: Rosetta Regressed ED-Only

Command:

- `python tools/phase6/run_recipe_portfolio_benchmark.py --benchmarks-root tools/phase6/tmp/regressed_rosetta_3d_k96 --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d_rendering_regressed_2025_1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 2`

Artifact:

- `tools/phase6/outputs/20260521T010513452055Z/rosetta_3d_rendering_regressed_2025_1/replicate.clustered.medium`

Replay:

- `tools/phase6/tmp/sandbox_replay_stage12_rosetta_20260521T010513_summary.json`

Result:

- Benchmark status: `succeeded`
- Candidate outcome: `REJECTED`
- Delta Fmax: `0.000000 MHz`
- Reject reason from summary: `clustered_sandbox_original_noop_wins`
- Promoted: `0`

Sandbox decision:

- Decision: `affected_path_noop_winner`
- Candidates: `5`
- Failed sandbox jobs: `0`
- No-op score: `2432.199982 ps`
- Best edit score: `2574.800018 ps`
- Delta vs no-op: `+142.600037 ps`
- Selected candidate: `original_noop`
- Worst no-op probe: `vivado_critical_path`

Coverage:

- Vivado critical paths: generated/resolved `48/48`
- ED destination existing sink: generated/resolved/unresolved `5/0/5`
- ED destination moved sink: generated/resolved/unresolved `114/0/114`
- ED source moved-sink no-op counterpart: generated/resolved/unresolved `114/8/106`
- ED source retained sink: generated/resolved/unresolved/capped `211/1/182/28`
- Repair-scope branch on sampled edits: generated/resolved/unresolved/capped `103/0/64/39`
- Repair audit on sampled edits: `2` scoped nets scanned, `2` changed, `2` PIP-changed, unrouted pins roughly `123-136 -> 0`

Interpretation:

- Rosetta did not blow up on the high-fanout ED case.
- The no-op win was based on valid measured jobs, not hidden edit failures.
- The useful 12-sink restoration-style partition was still not demonstrated in the sandbox-selected pool. That remains an ED candidate-generation/pool-policy limitation unless a future run proves such a candidate was generated and then dropped by timing.
- ED destination burden probes are present as coverage evidence but mostly unresolved as full RW paths. That is a model-coverage limitation, not a runtime or memory failure.

## Bugs Fixed During QA

- `tools/phase6/tmp/replay_generic_sandbox.py`
  - Added `sandbox_summary_view(...)`.
  - Summary replay now merges top-level plan data with nested `sandbox_rejection_evidence` when no-op/rejection artifacts store sandbox evidence there.
  - This fixed Rosetta no-op-winner replay summaries so score mode, no-op/edit scores, candidate rows, and coverage fields are visible.

No production Java changes were made during the final QA pass itself; the QA pass validated the already implemented bounded affected-path model and exposed remaining model-quality limitations.

## Remaining Limitations

- LogicNets:
  - Direct FF moved-sink and repair-scope seeds are generated but often fail to resolve into full RW timing paths.
  - The sandbox can still select an edit based mostly on Vivado-critical-path relief while Vivado later rejects for large boundary/control burden.
- VTR:
  - The real post-reject path was a bit-6 sibling path outside the edited bit-16 branch and absent from the baseline timing context.
  - Current sibling reserve is safe and capped but did not have an eligible bit-6 path to include.
- Rosetta:
  - High-fanout behavior remains bounded, but ED destination/moved-sink full-path resolution is sparse.
  - The known restoration-style ED partition still appears to be a candidate-generation/pool issue rather than a sandbox timing issue.
- General:
  - RapidWright timing is still approximate evidence only. Vivado signoff remains the authoritative promotion/rejection truth.
  - Unresolved seeds are now visible in replay and plan evidence, but unresolved coverage still limits sandbox confidence.

## Next Smallest Tasks

1. Improve full-path resolution for tactic-owned FF/ED affected branch seeds without switching to full-design timing or broad fanout walks.
2. Add a safe, bounded edit-family sibling resolver for vector/arithmetic families that can find a few sibling startpoints like VTR bit 6 without enumerating all fanout sinks.
3. Investigate LogicNets boundary/control burden path resolution, especially clock/reset/CE load evidence, because Vivado rejection was caused by boundary cost dominating Q relief.
