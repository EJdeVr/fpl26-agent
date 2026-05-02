# P3 Contest Path Branch-Net Alignment - 2026-05-03

## Scope
- Fixed the Vivado contest-path export boundary that could align a selected timing branch source/sink pin pair with the wrong net name.
- Kept the `FPL26_CONTEST_PATH` row shape, `FeatureSnapshot` public contract, schema fields, DTO names, Python dataclass names, policy, recipes, validation, promotion, and LLM behavior unchanged.

## Root Cause
- `contest_clock.tcl` previously emitted `nets` from `get_nets -quiet -of_objects $path`, while `net_source_pins` and `net_sink_pins` were derived separately from adjacent different-cell timing pins.
- The VTR `vtr_mcml_2025.1.dcp` failure showed those independently built lists can have matching counts but different ordering/identity: Vivado exported a CARRY8 site-local sink pin on one zero-PIP branch while the same `nets[i]` entry named an unrelated routed high-fanout branch.
- RapidWright then correctly refused to map that sink pin as a `SitePinInst` for the unrelated routed net, producing a visible selected-branch evidence error instead of silently falling back to whole-net evidence.

## Changes
- `tcl/contest_clock.tcl` now builds branch records from adjacent different-cell timing pins and resolves the net for each record from the same source/sink pin pair.
- The existing `nets`, `net_source_pins`, and `net_sink_pins` output keys are still emitted, but now all three positional lists come from one aligned branch record population.
- Ambiguous or unresolved branch-net identity fails visibly in Tcl before an invalid `FPL26_CONTEST_PATH` row is emitted.
- Source-level Tcl contract tests now guard against reintroducing path-level `get_nets -of_objects $path` for emitted contest-path nets.

## Tests Run
- `python -m unittest tests.unit.test_tcl_contracts tests.unit.test_timing_math tests.unit.test_vivado_session`
- `python -m py_compile src\fpl26_agent\sessions\vivado_session.py src\fpl26_agent\metrics\contest_clock.py`
- `python -m unittest discover -s tests\unit`
- `python -m unittest discover -s tests\golden`
- `python -m unittest discover -s tests\integration`

## External Tool Notes
- Bounded live smoke was attempted with `python tools\phase3\run_feature_extractor_benchmark.py --filter vtr_mcml --max-dcps 1 --rw-request-timeout-sec 600 --vivado-command-timeout-sec 600`.
- The smoke did not reach DCP extraction because Vivado 2025.1 failed during startup with `ERROR: [Common 17-356] Failed to install all user apps` followed by `ERROR: [Common 17-39] 'load_features' failed due to earlier errors.`
- The expected live regression target remains `vtr_mcml_2025.1.dcp`, where the corrected Tcl should emit the zero-PIP site-local branch net paired with the CARRY8 `S[6]` sink pin instead of the unrelated routed net.

## Remaining Risks
- This fix relies on Vivado `get_nets -of_objects <pin>` resolving the branch net for adjacent timing pins. If Vivado returns multiple common nets for a pair, the helper now errors visibly rather than guessing.
