# P3 Selected Branch Source Egress Fix - 2026-05-02

## Scope
- Fixed RapidWright worker feature extraction when Vivado selected a logical LUT source pin whose routed branch leaves the selected source site through a separate physical mux egress `SitePinInst`.
- Kept the `FeatureSnapshot` contract unchanged; no schema, DTO, Python dataclass, policy, recipe, validation, promotion, or LLM behavior changed.

## Root Cause
- Some routed nets expose multiple output `SitePinInst`s on the selected Vivado source cell/site, such as `G_O` plus `GMUX` or `F_O` plus `FMUX`.
- The previous selected-branch walk tried only one mapped source pin and all selected-sink candidates. On failing DCPs, the mapped logical `/O` node was not connected to the inter-site PIP chain for the selected sink, while the same source site/net mux egress was connected.
- This was not a whole-net route issue; it was an incomplete physical source candidate mapping for the selected Vivado branch.

## Changes
- `TimingGraphService.routeEvidence(...)` now tries selected source-cell/source-site output candidates on the same RapidWright net, paired with the existing selected sink candidates.
- The branch is accepted only if `routedBranchWalk(net, candidateSourceNode, candidateSinkNode)` resolves the actual routed PIP chain.
- Candidate ordering is deterministic: the exact mapped Vivado source pin stays first when present, and same-site alternates are sorted by `SitePinInst` name.
- Failure remains visible if no selected source/sink candidate pair can resolve a routed branch.
- `tools/phase3/.gitignore` now ignores scratch diagnostic output under `tools/phase3/tmp/`.

## Evidence
- Standalone RapidWright diagnostics on `corescore_500_mod_2025.1.dcp` showed net `corescorecore/core_108/serving/cpu/decode/mem_reg_bram_0_i_33_n_0` has source-site outputs `G_O` and `GMUX`; the selected sink branch walks from `GMUX`, not `G_O`.
- Standalone RapidWright diagnostics on `boom_soc_2025.1.dcp` showed net `system/tile_prci_domain/tile_reset_domain_boom_tile/core/rename_stage/freelist/stq_tail_reg[2]_157` has source-site outputs `F_O` and `FMUX`; external selected sinks walk from `FMUX`, while the site-local sink walks from `F_O`.

## Tests Run
- `python -m unittest tests.unit.test_worker_feature_source`
- `python -m unittest discover -s tests\unit`
- `python -m unittest discover -s tests\golden`
- `python -m unittest tests.integration.test_rw_worker_feature_snapshot`
- `python -m unittest discover -s tests\integration`

## External Tool Notes
- Bounded benchmark smoke was attempted with `tools\phase3\run_feature_extractor_benchmark.py --filter corescore_500_mod --max-dcps 1 --rw-request-timeout-sec 600 --vivado-command-timeout-sec 600`.
- The smoke did not reach feature extraction because Vivado 2025.1 exited during startup with `ERROR: [Common 17-356] Failed to install all user apps` and `ERROR: [Common 17-39] 'load_features' failed due to earlier errors.`
- RapidWright-only diagnostics loaded the benchmark DCPs read-only and confirmed the candidate-source fix targets the failing nets.

## Remaining Risks
- Full warm-session benchmark confirmation still needs a Vivado environment that can start cleanly.
- The fix remains intentionally conservative: it only considers output pins on the selected Vivado source cell/site and the resolved RapidWright net, then requires the selected branch route walk to prove connectivity.
