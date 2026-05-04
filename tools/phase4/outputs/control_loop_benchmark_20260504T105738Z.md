# Phase 4 Control Loop Benchmark

- Generated UTC: 2026-05-04T12:08:09.084143+00:00
- Repo root: `C:\fpl26\THESIS\fpl26-agent`
- Public input DCPs are copied into isolated official outputs; original inputs are not mutated.
- Expected P4 success is a rejected `p4.validation_noop` candidate with `no_contest_fmax_gain`.

## Per-DCP Summary

| Benchmark | Status | Elapsed(s) | Loop(s) | VivadoStart(s) | RWStart(s) | Candidates | Promoted | Stop | Outcome | Reject | Scratch | EqSmoke | Error |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|---|---|---|
| `amd_mini-isp_2025.1` | succeeded | 107.945 | 61.297 | 3.267 | 0.102 | 1 | 0 | no_executable_action | REJECTED | no_contest_fmax_gain | clean | passed |  |
| `boom_soc_2025.1` | succeeded | 909.198 | 582.728 | 3.069 | 0.103 | 1 | 0 | no_executable_action | REJECTED | no_contest_fmax_gain | clean | passed |  |
| `corescore_500_mod_2025.1` | succeeded | 552.964 | 329.409 | 3.281 | 0.130 | 1 | 0 | no_executable_action | REJECTED | no_contest_fmax_gain | clean | passed |  |
| `finn_radioml_2025.1` | succeeded | 346.815 | 203.408 | 3.141 | 0.136 | 1 | 0 | no_executable_action | REJECTED | no_contest_fmax_gain | clean | passed |  |
| `ispd16_example2_2025.1` | succeeded | 1061.343 | 697.638 | 3.104 | 0.132 | 1 | 0 | no_executable_action | REJECTED | no_contest_fmax_gain | clean | passed |  |
| `logicnets_jscl_2025.1` | succeeded | 149.611 | 85.298 | 3.224 | 0.129 | 1 | 0 | no_executable_action | REJECTED | no_contest_fmax_gain | clean | passed |  |
| `rosetta_3d-rendering_2025.1` | succeeded | 139.411 | 83.882 | 3.554 | 0.100 | 1 | 0 | no_executable_action | REJECTED | no_contest_fmax_gain | clean | passed |  |
| `rosetta_digit-recognition_2025.1` | succeeded | 179.170 | 100.951 | 3.031 | 0.100 | 1 | 0 | no_executable_action | REJECTED | no_contest_fmax_gain | clean | passed |  |
| `rosetta_optical-flow_2025.1` | succeeded | 224.804 | 131.119 | 3.208 | 0.104 | 1 | 0 | no_executable_action | REJECTED | no_contest_fmax_gain | clean | passed |  |
| `rosetta_spam-filter_2025.1` | succeeded | 201.269 | 120.454 | 4.025 | 0.120 | 1 | 0 | no_executable_action | REJECTED | no_contest_fmax_gain | clean | passed |  |
| `vexriscv_re-place_2025.1` | succeeded | 94.630 | 51.808 | 3.199 | 0.102 | 1 | 0 | no_executable_action | REJECTED | no_contest_fmax_gain | clean | passed |  |
| `vtr_mcml_2025.1` | succeeded | 262.289 | 169.242 | 3.164 | 0.097 | 1 | 0 | no_executable_action | REJECTED | no_contest_fmax_gain | clean | passed |  |

## Artifact Details

### `amd_mini-isp_2025.1`

- Input DCP: `C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\amd_mini-isp_2025.1.dcp`
- Official output: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\amd_mini-isp_2025.1\official_output.dcp`
- Input hash: `31214db16b5a69e8e526ce499de7544a7816ac986e3af9cb98d971887fbd5fa6`
- Final official hash: `31214db16b5a69e8e526ce499de7544a7816ac986e3af9cb98d971887fbd5fa6`
- Stage timings:
  - `load_config`: 0.005s
  - `fingerprint_input`: 0.011s
  - `vivado_startup`: 3.267s
  - `rw_worker_startup`: 0.102s
  - `control_loop_total`: 61.297s
  - `collect_artifacts`: 0.010s
  - `equivalence_smoke_total`: 46.620s
- Candidate artifacts: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\amd_mini-isp_2025.1\artifacts\runs\amd_mini-isp_2025.1\20260504T105738Z\0001_0001_p4-validation_noop.candidate.json`
- Equivalence artifacts: 
- Regression log: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\amd_mini-isp_2025.1\artifacts\runs\amd_mini-isp_2025.1\20260504T105738Z\regressions.jsonl`
- Equivalence smoke: `passed`

### `boom_soc_2025.1`

- Input DCP: `C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\boom_soc_2025.1.dcp`
- Official output: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\boom_soc_2025.1\official_output.dcp`
- Input hash: `f71f2a2f255dd6753329057d77465f9ca0b4888e0fed290aeefeb630b1fd5127`
- Final official hash: `f71f2a2f255dd6753329057d77465f9ca0b4888e0fed290aeefeb630b1fd5127`
- Stage timings:
  - `load_config`: 0.005s
  - `fingerprint_input`: 0.308s
  - `vivado_startup`: 3.069s
  - `rw_worker_startup`: 0.103s
  - `control_loop_total`: 582.728s
  - `collect_artifacts`: 0.328s
  - `equivalence_smoke_total`: 325.826s
- Candidate artifacts: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\boom_soc_2025.1\artifacts\runs\boom_soc_2025.1\20260504T105738Z\0001_0001_p4-validation_noop.candidate.json`
- Equivalence artifacts: 
- Regression log: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\boom_soc_2025.1\artifacts\runs\boom_soc_2025.1\20260504T105738Z\regressions.jsonl`
- Equivalence smoke: `passed`

### `corescore_500_mod_2025.1`

- Input DCP: `C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\corescore_500_mod_2025.1.dcp`
- Official output: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\corescore_500_mod_2025.1\official_output.dcp`
- Input hash: `42e981683b5cc6252106924ffc6a7546deaf0e03c76da63379ea8f9eb23da2d9`
- Final official hash: `42e981683b5cc6252106924ffc6a7546deaf0e03c76da63379ea8f9eb23da2d9`
- Stage timings:
  - `load_config`: 0.009s
  - `fingerprint_input`: 0.155s
  - `vivado_startup`: 3.281s
  - `rw_worker_startup`: 0.130s
  - `control_loop_total`: 329.409s
  - `collect_artifacts`: 0.147s
  - `equivalence_smoke_total`: 223.242s
- Candidate artifacts: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\corescore_500_mod_2025.1\artifacts\runs\corescore_500_mod_2025.1\20260504T105738Z\0001_0001_p4-validation_noop.candidate.json`
- Equivalence artifacts: 
- Regression log: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\corescore_500_mod_2025.1\artifacts\runs\corescore_500_mod_2025.1\20260504T105738Z\regressions.jsonl`
- Equivalence smoke: `passed`

### `finn_radioml_2025.1`

- Input DCP: `C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\finn_radioml_2025.1.dcp`
- Official output: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\finn_radioml_2025.1\official_output.dcp`
- Input hash: `b1e8fa674d2abdafdbbb99addb0ac13a553995a8593604cf2f3933ecefd30e6a`
- Final official hash: `b1e8fa674d2abdafdbbb99addb0ac13a553995a8593604cf2f3933ecefd30e6a`
- Stage timings:
  - `load_config`: 0.006s
  - `fingerprint_input`: 0.133s
  - `vivado_startup`: 3.141s
  - `rw_worker_startup`: 0.136s
  - `control_loop_total`: 203.408s
  - `collect_artifacts`: 0.112s
  - `equivalence_smoke_total`: 143.153s
- Candidate artifacts: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\finn_radioml_2025.1\artifacts\runs\finn_radioml_2025.1\20260504T105738Z\0001_0001_p4-validation_noop.candidate.json`
- Equivalence artifacts: 
- Regression log: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\finn_radioml_2025.1\artifacts\runs\finn_radioml_2025.1\20260504T105738Z\regressions.jsonl`
- Equivalence smoke: `passed`

### `ispd16_example2_2025.1`

- Input DCP: `C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\ispd16_example2_2025.1.dcp`
- Official output: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\ispd16_example2_2025.1\official_output.dcp`
- Input hash: `15812712fcbf311bb18c77178ba056831fe70d575c13c48fbd44b7dec63a009a`
- Final official hash: `15812712fcbf311bb18c77178ba056831fe70d575c13c48fbd44b7dec63a009a`
- Stage timings:
  - `load_config`: 0.008s
  - `fingerprint_input`: 0.346s
  - `vivado_startup`: 3.104s
  - `rw_worker_startup`: 0.132s
  - `control_loop_total`: 697.638s
  - `collect_artifacts`: 0.418s
  - `equivalence_smoke_total`: 362.931s
- Candidate artifacts: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\ispd16_example2_2025.1\artifacts\runs\ispd16_example2_2025.1\20260504T105738Z\0001_0001_p4-validation_noop.candidate.json`
- Equivalence artifacts: 
- Regression log: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\ispd16_example2_2025.1\artifacts\runs\ispd16_example2_2025.1\20260504T105738Z\regressions.jsonl`
- Equivalence smoke: `passed`

### `logicnets_jscl_2025.1`

- Input DCP: `C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\logicnets_jscl_2025.1.dcp`
- Official output: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\logicnets_jscl_2025.1\official_output.dcp`
- Input hash: `a359141a00ce58255650645732cba0033c6255290ce289b4818f96f2e4fecc02`
- Final official hash: `a359141a00ce58255650645732cba0033c6255290ce289b4818f96f2e4fecc02`
- Stage timings:
  - `load_config`: 0.007s
  - `fingerprint_input`: 0.045s
  - `vivado_startup`: 3.224s
  - `rw_worker_startup`: 0.129s
  - `control_loop_total`: 85.298s
  - `collect_artifacts`: 0.042s
  - `equivalence_smoke_total`: 64.216s
- Candidate artifacts: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\logicnets_jscl_2025.1\artifacts\runs\logicnets_jscl_2025.1\20260504T105738Z\0001_0001_p4-validation_noop.candidate.json`
- Equivalence artifacts: 
- Regression log: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\logicnets_jscl_2025.1\artifacts\runs\logicnets_jscl_2025.1\20260504T105738Z\regressions.jsonl`
- Equivalence smoke: `passed`

### `rosetta_3d-rendering_2025.1`

- Input DCP: `C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\rosetta_3d-rendering_2025.1.dcp`
- Official output: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\rosetta_3d-rendering_2025.1\official_output.dcp`
- Input hash: `87a1816c3bb63bf1f365dfa7e9b498e4ea3fb0e9d2374eb58817d808237b6ddb`
- Final official hash: `87a1816c3bb63bf1f365dfa7e9b498e4ea3fb0e9d2374eb58817d808237b6ddb`
- Stage timings:
  - `load_config`: 0.006s
  - `fingerprint_input`: 0.032s
  - `vivado_startup`: 3.554s
  - `rw_worker_startup`: 0.100s
  - `control_loop_total`: 83.882s
  - `collect_artifacts`: 0.018s
  - `equivalence_smoke_total`: 55.471s
- Candidate artifacts: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\rosetta_3d-rendering_2025.1\artifacts\runs\rosetta_3d-rendering_2025.1\20260504T105738Z\0001_0001_p4-validation_noop.candidate.json`
- Equivalence artifacts: 
- Regression log: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\rosetta_3d-rendering_2025.1\artifacts\runs\rosetta_3d-rendering_2025.1\20260504T105738Z\regressions.jsonl`
- Equivalence smoke: `passed`

### `rosetta_digit-recognition_2025.1`

- Input DCP: `C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\rosetta_digit-recognition_2025.1.dcp`
- Official output: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\rosetta_digit-recognition_2025.1\official_output.dcp`
- Input hash: `6835100549756af70e070a22f487c1c43fff7ffd7d47e0403839c7b04e3be812`
- Final official hash: `6835100549756af70e070a22f487c1c43fff7ffd7d47e0403839c7b04e3be812`
- Stage timings:
  - `load_config`: 0.006s
  - `fingerprint_input`: 0.050s
  - `vivado_startup`: 3.031s
  - `rw_worker_startup`: 0.100s
  - `control_loop_total`: 100.951s
  - `collect_artifacts`: 0.041s
  - `equivalence_smoke_total`: 78.121s
- Candidate artifacts: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\rosetta_digit-recognition_2025.1\artifacts\runs\rosetta_digit-recognition_2025.1\20260504T105738Z\0001_0001_p4-validation_noop.candidate.json`
- Equivalence artifacts: 
- Regression log: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\rosetta_digit-recognition_2025.1\artifacts\runs\rosetta_digit-recognition_2025.1\20260504T105738Z\regressions.jsonl`
- Equivalence smoke: `passed`

### `rosetta_optical-flow_2025.1`

- Input DCP: `C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\rosetta_optical-flow_2025.1.dcp`
- Official output: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\rosetta_optical-flow_2025.1\official_output.dcp`
- Input hash: `8157ea6615684c202dd9f946f2f36fa9680aed4290a9d935784371e18fd71f11`
- Final official hash: `8157ea6615684c202dd9f946f2f36fa9680aed4290a9d935784371e18fd71f11`
- Stage timings:
  - `load_config`: 0.009s
  - `fingerprint_input`: 0.073s
  - `vivado_startup`: 3.208s
  - `rw_worker_startup`: 0.104s
  - `control_loop_total`: 131.119s
  - `collect_artifacts`: 0.066s
  - `equivalence_smoke_total`: 93.535s
- Candidate artifacts: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\rosetta_optical-flow_2025.1\artifacts\runs\rosetta_optical-flow_2025.1\20260504T105738Z\0001_0001_p4-validation_noop.candidate.json`
- Equivalence artifacts: 
- Regression log: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\rosetta_optical-flow_2025.1\artifacts\runs\rosetta_optical-flow_2025.1\20260504T105738Z\regressions.jsonl`
- Equivalence smoke: `passed`

### `rosetta_spam-filter_2025.1`

- Input DCP: `C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\rosetta_spam-filter_2025.1.dcp`
- Official output: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\rosetta_spam-filter_2025.1\official_output.dcp`
- Input hash: `9b777ead0e366df9917adde4f5eedec2a17e9557a39b8ea4791e53d9b177a2ff`
- Final official hash: `9b777ead0e366df9917adde4f5eedec2a17e9557a39b8ea4791e53d9b177a2ff`
- Stage timings:
  - `load_config`: 0.007s
  - `fingerprint_input`: 0.060s
  - `vivado_startup`: 4.025s
  - `rw_worker_startup`: 0.120s
  - `control_loop_total`: 120.454s
  - `collect_artifacts`: 0.032s
  - `equivalence_smoke_total`: 80.714s
- Candidate artifacts: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\rosetta_spam-filter_2025.1\artifacts\runs\rosetta_spam-filter_2025.1\20260504T105738Z\0001_0001_p4-validation_noop.candidate.json`
- Equivalence artifacts: 
- Regression log: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\rosetta_spam-filter_2025.1\artifacts\runs\rosetta_spam-filter_2025.1\20260504T105738Z\regressions.jsonl`
- Equivalence smoke: `passed`

### `vexriscv_re-place_2025.1`

- Input DCP: `C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\vexriscv_re-place_2025.1.dcp`
- Official output: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\vexriscv_re-place_2025.1\official_output.dcp`
- Input hash: `8baf6451f9b20b8a82f035d14187c7350529a6ea0330e02d93c7100b19753149`
- Final official hash: `8baf6451f9b20b8a82f035d14187c7350529a6ea0330e02d93c7100b19753149`
- Stage timings:
  - `load_config`: 0.005s
  - `fingerprint_input`: 0.005s
  - `vivado_startup`: 3.199s
  - `rw_worker_startup`: 0.102s
  - `control_loop_total`: 51.808s
  - `collect_artifacts`: 0.006s
  - `equivalence_smoke_total`: 42.805s
- Candidate artifacts: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\vexriscv_re-place_2025.1\artifacts\runs\vexriscv_re-place_2025.1\20260504T105738Z\0001_0001_p4-validation_noop.candidate.json`
- Equivalence artifacts: 
- Regression log: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\vexriscv_re-place_2025.1\artifacts\runs\vexriscv_re-place_2025.1\20260504T105738Z\regressions.jsonl`
- Equivalence smoke: `passed`

### `vtr_mcml_2025.1`

- Input DCP: `C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\vtr_mcml_2025.1.dcp`
- Official output: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\vtr_mcml_2025.1\official_output.dcp`
- Input hash: `296345be55c649a7e4a9ad7ce193412cd663fcaea01d9e5827c2e60828d37671`
- Final official hash: `296345be55c649a7e4a9ad7ce193412cd663fcaea01d9e5827c2e60828d37671`
- Stage timings:
  - `load_config`: 0.005s
  - `fingerprint_input`: 0.083s
  - `vivado_startup`: 3.164s
  - `rw_worker_startup`: 0.097s
  - `control_loop_total`: 169.242s
  - `collect_artifacts`: 0.085s
  - `equivalence_smoke_total`: 92.872s
- Candidate artifacts: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\vtr_mcml_2025.1\artifacts\runs\vtr_mcml_2025.1\20260504T105738Z\0001_0001_p4-validation_noop.candidate.json`
- Equivalence artifacts: 
- Regression log: `C:\fpl26\THESIS\fpl26-agent\tools\phase4\outputs\20260504T105738Z\vtr_mcml_2025.1\artifacts\runs\vtr_mcml_2025.1\20260504T105738Z\regressions.jsonl`
- Equivalence smoke: `passed`

