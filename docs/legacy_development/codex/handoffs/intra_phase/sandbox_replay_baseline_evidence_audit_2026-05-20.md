# Sandbox Replay Baseline Evidence Audit - 2026-05-20

## Scope

Updated `tools/phase6/tmp/replay_generic_sandbox.py` as the diagnostic baseline harness after the full-diff sandbox timing rollback. This seam does not change Java sandbox timing semantics.

The replay summary now reports:

- sandbox score/timing mode,
- no-op and edit summary evidence,
- candidate tactic classification for FF/LUT/short-cone/ED-style ids,
- sandbox candidate site/BEL when encoded in candidate ids,
- worst path/probe kind and score fields across old and current artifact shapes,
- critical-path timing-context diversity,
- term coverage in both sandbox evidence and timing-context JSON.

## Replay Artifacts

VTR:

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260520T203934865614Z/vtr_mcml_2025.1/replicate.clustered.medium --summary-only --check-seed-pin "u_calc/dropSpin/scattererReflector/squareRoot1_6/one__7_q_reg[6]/Q" --check-path-pin "u_calc/dropSpin/scattererReflector/squareRoot1_6/one__7_q[6]" --check-endpoint-pin "u_calc/dropSpin/scattererReflector/scatterer_0/pipeReg36/o_uxQuotient_reg[17]/D" --output tools/phase6/tmp/sandbox_replay_stage1_vtr_summary.json
```

LogicNets:

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260520T153739103223Z/official_output/replicate.clustered.medium --summary-only --post-reject-critical-paths tools/phase6/outputs/20260520T145522674537Z/official_output/replicate.clustered.medium/logs/post_reject_critical_paths_0001.json --post-reject-path-index 1 --check-seed-pin "layer1_inst/layer1_N44_inst/data_out[132]_i_37/I0" --check-endpoint-pin "layer2_reg/data_out_reg[132]_rep__2/D" --output tools/phase6/tmp/sandbox_replay_stage1_logicnets_summary.json
```

## Findings

VTR baseline artifact:

- Timing context path count: `64`
- Unique startpoints: `1`
- Unique endpoints: `1`
- Unique first branches: `1`
- Duplicate start/end/first-branch keys: `63`
- Bit-6 sibling seed `one__7_q_reg[6]/Q`: absent from timing context and sandbox evidence.
- Bit-6 net `one__7_q[6]`: absent from timing context and sandbox evidence.
- Endpoint `o_uxQuotient_reg[17]/D`: present.
- Sandbox candidate pool summary: 3 LUT + 2 FF candidates; selected FF at `SLICE_X57Y87/AFF`; second FF at `SLICE_X57Y81/AFF`.

LogicNets baseline artifact:

- Timing context path count: `64`
- Unique startpoints: `8`
- Unique endpoints: `2`
- Unique first branches: `18`
- Duplicate start/end/first-branch keys: `46`
- Requested post-reject seed `layer1_N44_inst/data_out[132]_i_37/I0`: absent from timing context, present in sandbox evidence/full plan.
- Requested post-reject endpoint `layer2_reg/data_out_reg[132]_rep__2/D`: absent from timing context, sandbox evidence, and full plan.
- Replay cannot prove the exact post-reject path was measured by the sandbox.
- Sandbox candidate pool summary: 3 LUT + 2 FF candidates; selected FF at `SLICE_X42Y265/AFF`.

## Verification

```powershell
python -m py_compile tools/phase6/tmp/replay_generic_sandbox.py
python -m pytest tests/unit/test_worker_feature_source.py -q
```

Results:

- `py_compile` passed.
- `124 passed, 55 subtests passed`.

`python -m pytest tests/unit/test_worker_feature_source.py -k replay -q` selected no tests in this checkout, so the full worker-feature source file was run instead.

## Caveats

- This is diagnostic only.
- No Java sandbox timing code was changed.
- No benchmark was run.
- The replay can prove string/evidence presence, candidate classification, and timing-context diversity. It cannot prove exact path measurement unless artifacts contain an explicit full probe path or exact pin sequence.
