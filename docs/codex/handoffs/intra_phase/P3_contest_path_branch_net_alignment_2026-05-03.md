# P3 Contest Path Branch-Net Alignment - 2026-05-03

## Scope
- Fixed the Vivado contest-path export boundary that could align a selected timing branch source/sink pin pair with the wrong net name.
- Kept the `FPL26_CONTEST_PATH` row shape, `FeatureSnapshot` public contract, schema fields, DTO names, Python dataclass names, policy, recipes, validation, promotion, and LLM behavior unchanged.

## Root Cause
- `contest_clock.tcl` previously emitted `nets` from `get_nets -quiet -of_objects $path`, while `net_source_pins` and `net_sink_pins` were derived separately from adjacent different-cell timing pins.
- The VTR `vtr_mcml_2025.1.dcp` failure showed those independently built lists can have matching counts but different ordering/identity: Vivado exported a CARRY8 site-local sink pin on one zero-PIP branch while the same `nets[i]` entry named an unrelated routed high-fanout branch.
- RapidWright then correctly refused to map that sink pin as a `SitePinInst` for the unrelated routed net, producing a visible selected-branch evidence error instead of silently falling back to whole-net evidence.
- A first strict branch-pair resolver broke `amd_mini-isp_2025.1.dcp`: the branch source pin `isp_int/skidbuffer2_inst/skid_tvalid_reg/Q` and sink pin `isp_int/ccm_inst/pipe_3_tlast_i_1/I1` reported different immediate hierarchical net names (`isp_int/skidbuffer2_inst/skid_tvalid` and `isp_int/ccm_inst/skid_tvalid`) even though `get_nets -segments` showed one shared electrical segment set.
- After Tcl emitted the correct VTR zero-PIP site-local net `u_calc/dropSpin/scattererReflector/squareRoot1_6/op__11_q[63]_i_182__0_n_0`, `TimingGraphService.resolveContestNet` still overrode it with a SitePinInst-derived routed net on the same cell/site. That reintroduced the old unrelated-net error inside RapidWright.

## Changes
- `tcl/contest_clock.tcl` now builds branch records from adjacent different-cell timing pins and resolves the net for each record from the same source/sink pin pair.
- Hierarchical branch resolution now compares `get_nets -segments -of_objects <pin>` for the two pins and prefers an immediate endpoint net that belongs to the shared segment set.
- The existing `nets`, `net_source_pins`, and `net_sink_pins` output keys are still emitted, but now all three positional lists come from one aligned branch record population.
- Ambiguous or unresolved branch-net identity fails visibly in Tcl before an invalid `FPL26_CONTEST_PATH` row is emitted.
- `TimingGraphService.resolveContestNet` now honors an explicitly exported zero-PIP branch net before trying to replace it with SitePinInst-derived net evidence. This preserves site-local/direct branches that RapidWright represents without inter-site PIPs or pins.
- Source-level Tcl contract tests now guard against reintroducing path-level `get_nets -of_objects $path` for emitted contest-path nets.

## Tests Run
- `python -m unittest tests.unit.test_tcl_contracts tests.unit.test_timing_math tests.unit.test_vivado_session`
- `python -m py_compile src\fpl26_agent\sessions\vivado_session.py src\fpl26_agent\metrics\contest_clock.py`
- `python -m unittest discover -s tests\unit`
- `python -m unittest discover -s tests\golden`
- `python -m unittest discover -s tests\integration`
- `python -m unittest tests.unit.test_tcl_contracts tests.unit.test_worker_feature_source tests.unit.test_timing_math tests.unit.test_vivado_session`

## External Tool Notes
- Bounded live smoke was attempted with `python tools\phase3\run_feature_extractor_benchmark.py --filter vtr_mcml --max-dcps 1 --rw-request-timeout-sec 600 --vivado-command-timeout-sec 600`.
- Initial sandboxed Vivado runs failed during startup with `ERROR: [Common 17-356] Failed to install all user apps` followed by `ERROR: [Common 17-39] 'load_features' failed due to earlier errors.`
- Running Vivado outside the sandbox confirmed the AMD raw failure cause and then confirmed `amd_mini-isp_2025.1.dcp` succeeds through the full feature benchmark after hierarchical segment matching.
- Running Vivado outside the sandbox confirmed VTR Tcl now emits the zero-PIP site-local branch net paired with the CARRY8 `S[6]` sink pin, and the bounded full benchmark for `vtr_mcml_2025.1.dcp` now succeeds after preserving explicit zero-PIP nets in Java.

## Remaining Risks
- This fix relies on Vivado `get_nets -segments -of_objects <pin>` exposing a shared segment set for hierarchical branch endpoints. If Vivado returns multiple shared segments but neither immediate endpoint net is in that set, the helper errors visibly rather than guessing.
