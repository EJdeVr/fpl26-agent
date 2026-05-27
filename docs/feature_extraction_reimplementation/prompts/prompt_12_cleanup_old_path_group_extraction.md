Prompt 12

First, read `AGENTS.md`. Then rebuild the project context needed for this
prompt, assuming prior conversation context has been compacted or lost.

## Objective

Remove the old exact-selector path-group extraction code, configuration, schema
requirements, benchmark flags, and tests that are unused after the hourglass
path-group creation flow and runtime integration are working.

This prompt corresponds to Seam 12 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

This is a cleanup prompt. It should not add another fallback layer or keep legacy
branches just to support removed extraction artifacts. Keep compatibility only
where it is still actively used by the runtime/controller path after Prompts 10
and 11.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, test maintenance policy, benchmark
    expectations, and directories that should not be edited.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 12 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for the final path-group algorithm and invariants that must
    remain after cleanup.
- `docs/feature_extraction_reimplementation/prompts/prompt_10_feature_snapshot_artifact_integration.md`
  - Feature snapshot and artifact contract that replaced old selector
    validation and old generated exact path-group validation.
- `docs/feature_extraction_reimplementation/prompts/prompt_11_main_controller_loop_integration.md`
  - Runtime/controller contract that consumes generated hourglass path groups.
- `src/fpl26_agent/features/extraction.py`
  - Confirm the production flow uses seed-pool export, hourglass predicate
    building, cheap resolution, new artifacts, enrichment, cross-group context,
    evidence flags, and final matrix generation.
- `src/fpl26_agent/features/path_group_creation.py`
  - New owning module for path-group predicates, metadata, and software masking.
- `src/fpl26_agent/features/vivado_timing.py`
  - Remove old selector-validation code only if it is no longer called. Preserve
    timing export or seed-pool APIs still used by the new flow.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Remove old exact `group_path -from/-to` validation code only if the new
    generated Tcl renderer/resolver has replaced it.
- `src/fpl26_agent/features/candidate_groups.py`
  - Old exact candidate-group builder. Remove it if no live production path or
    compatibility path still imports it.
- `src/fpl26_agent/features/contracts.py`
  - Remove old exact selector contracts and old artifact names when they are no
    longer part of the production artifact contract.
- `src/fpl26_agent/config.py`, `src/fpl26_agent/feature_extraction_limits.py`,
  and `configs/default.yaml`
  - Remove config and limit fields used only by old selector validation and old
    path-group report validation.
- `tcl/feature_extraction.tcl`
  - Remove old Tcl procs used only by selector validation and generated exact
    path-group validation. Preserve shared helpers still used by seed-pool
    export, generated Tcl resolution, blockers, runtime local timing, or other
    live code.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Remove old benchmark CLI flags and summary/status expectations that only
    configure removed selector/path-group validation.
- `schemas/`
  - Update or remove schema files that still require exact selector fields as
    the only valid group representation.
- `tests/evidence_fixtures.py`, focused `tests/unit/`, and focused
  `tests/golden/`
  - Update fixtures and tests so they validate the new path-group contract
    instead of preserving removed exact-selector behavior.
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`
  - Confirm Java no longer rejects non-exact groups; remove any remaining
    exact-only checks if Prompt 9 did not already remove them.
- Current docs that mention feature extraction artifacts, action/runtime
  contracts, or benchmark commands, such as `docs/runtime_loop.md`,
  `docs/action_registry.md`, `docs/artifacts.md`, `docs/benchmarking.md`,
  `docs/testing.md`, and `README.md`.
  - Update only if they still describe old exact-selector artifacts or removed
    validation stages.

Do not inspect or edit `docs/legacy*`, `docs/api_refs/`, `docs/sources/`,
`tools/phase6`, or `tools/phase7` unless explicitly required by a focused
failure and approved by the repo rules.

Before changing code, run targeted searches from the repo root with generated
outputs excluded. Examples:

```powershell
rg -n "exact_startpoint_to_endpoint|selector_validation|path_group_validation|validate_candidate_selectors|validate_vivado_path_groups|build_candidate_path_group_snapshot|first_data_source_pin|through_data_pins" src tools tcl java tests schemas configs
```

Search results in `tools/feature_extraction/outputs/` or other generated
artifact directories are not cleanup targets.

If Prompts 1 through 11 have not been implemented in the codebase, stop and
report that this cleanup prompt is blocked by the prompt sequence. Do not
perform the cleanup before the new path-group flow and controller integration
are proven.

## Final Design To Preserve

The final generated path-group abstraction is:

```text
PG_AUTO_i =
    bounded launch frontier
  + small central seed-path signature set
  + bounded capture frontier
```

Normal groups emit bounded `-from/-through/-to` predicates. Multiple central
signatures are repeated same-name `group_path` calls and have OR semantics:

```text
paths through sig0 OR sig1 OR sig2
```

The rare no-through fallback may omit `-through` only when explicitly marked:

```text
no_through_fallback = true
group_kind = exact_seed_boundary
central_signature_count = 0
```

The final flow must still preserve these invariants:

- discovery does not mutate Vivado timing constraints
- no temporary `set_false_path`
- no active `group_path` objects during discovery
- no DCP reopen/reload solely for path-group creation
- seed selection uses software masking over a fixed seed pool
- normal groups use legal launch/capture frontiers and one to three central
  seed-path signatures
- no-through fallback groups are rare and explicit
- width obeys `|launch_frontier| * |capture_frontier| <= MAX_GROUP_WIDTH`
- generated groups can still be selected by the main controller loop through
  `target_path_group_ids`
- measured enrichment, blockers, cross-group context, evidence flags, and final
  matrix generation still work

Do not store inferred cause labels as part of path-group creation.

## Cleanup Scope

Remove or retire unused old code for:

- exact selector candidate-group construction
- selector validation production path
- generated exact path-group report validation production path
- old Tcl procs used only by selector validation
- old Tcl procs used only by generated exact `group_path -from/-to` validation
- config fields used only by selector validation
- config fields used only by old path-group report validation
- benchmark CLI flags used only by removed selector/path-group validation
- benchmark status summaries that require removed validation artifacts
- schema files or schema sections that require
  `exact_startpoint_to_endpoint` as the only valid group kind
- tests that exist only to enforce old exact-selector contracts
- Java checks that reject non-exact group kinds
- documentation claiming candidate groups are exact startpoint-to-endpoint
  selectors or that generated path groups have no `-through` anchor

Likely old names to remove if they are no longer live:

```text
build_candidate_path_group_snapshot
apply_selector_validation_to_snapshot
validate_candidate_selectors
SelectorValidationExport
VIVADO_SELECTOR_VALIDATION_SCHEMA
validate_vivado_path_groups
VivadoPathGroupValidationExport
apply_path_group_validation_to_snapshot
SELECTOR_VALIDATION_ARTIFACT
VIVADO_PATH_GROUP_VALIDATION_ARTIFACT
selector_validation_max_paths
selector_validation_nworst
path_group_validation_max_paths
path_group_validation_nworst
candidate_path_selector.schema.json
candidate_path_selector_v1
exact_startpoint_to_endpoint as the only supported group kind
```

Do not remove names merely because they contain old-looking words if they are
still active in the new design. For example, raw timing-path evidence may still
carry path-object names, and runtime local timing may still use `report_timing
-group` after a selected generated group is created. Those are not the removed
production validation loop.

## Required Post-Cleanup Behavior

After cleanup:

- production feature extraction does not import or call the old exact candidate
  builder
- production feature extraction does not import or call old selector validation
- production feature extraction does not import or call old generated exact
  path-group validation
- `selector_validation.json` and `vivado_path_group_validation.json` are not
  required production artifacts for the new path
- feature-extraction config no longer exposes knobs that only configure removed
  validation stages
- benchmark CLI no longer exposes knobs that only configure removed validation
  stages
- schema contracts describe the new candidate path-group predicate fields
- fixtures default to hourglass-style groups, not exact selectors
- Java and Python enrichment accept the new group kinds without legacy exact-only
  checks
- runtime physopt selection by `target_path_group_ids` still works using the new
  generated Tcl metadata
- old exact selector compatibility exists only if a live runtime/controller
  contract still needs it, and the code explains why it remains

If removing a field changes a public config, benchmark, or artifact contract,
update the relevant docs and tests in the same cleanup.

## Implementation Guidance

Proceed in small, verifiable steps:

1. Confirm the new flow is active.
   - `extract_feature_evidence` should already use the new seed-pool,
     path-group builder, cheap resolution, and artifact integration from
     Prompts 1 through 10.
   - runtime physopt should already resolve selected generated groups from the
     new snapshot from Prompt 11.
2. Delete or retire the old exact candidate-group builder.
   - If `src/fpl26_agent/features/candidate_groups.py` has no remaining live
     callers, remove the module and stale exports.
   - If a tiny compatibility function remains necessary, move it behind an
     explicit compatibility boundary and document the live caller.
3. Remove old selector validation code.
   - Remove Python validation wrappers, parser types, artifact contract entries,
     and Tcl procs that are used only by selector validation.
4. Remove old generated exact path-group validation code.
   - Remove Python validation wrappers, parser types, artifact contract entries,
     and Tcl procs that create exact `-from/-to` groups for production
     validation.
   - Preserve the new generated Tcl renderer/resolver and runtime physopt
     cleanup logic.
5. Remove obsolete config and limits.
   - Remove validation-only fields from runtime config dataclasses, config
     parsing, config serialization, limit metadata, default YAML, and benchmark
     CLI parsing.
6. Update schemas and fixtures.
   - Candidate group schemas should validate new hourglass groups and explicit
     no-through fallback groups.
   - Remove `candidate_path_selector.schema.json` if no current contract uses
     it. If it remains, it must be for a live compatibility reason, not old
     production extraction.
7. Rewrite or delete obsolete tests.
   - Rewrite tests that protect permanent behavior so they assert the new
     contract.
   - Delete tests only when they protect removed development wording or removed
     exact-selector wrappers and replacement coverage exists.
8. Update current docs.
   - Remove references to removed validation artifacts, exact selectors, and
     no-`-through` generated groups from active docs.
9. Run focused tests, then the required broader checks and benchmark smokes.

Keep changes modular. Do not use this cleanup as an excuse to refactor
unrelated feature extraction, runtime loop, promotion gate, or action registry
behavior.

## Error Handling And Diagnostics

During cleanup, fail fast if a supposedly removed old path is still required by
production code. Do not add shims that silently translate new groups back into
old exact selectors.

If a stale field remains temporarily for compatibility, it must be:

- actively consumed by a live path
- covered by a focused test
- documented in code or tests as compatibility
- not used to reconstruct the old production validation path

After cleanup, targeted `rg` searches should show no live production dependency
on removed validation functions or artifacts. Some remaining matches may be
acceptable in:

- this prompt file
- historical generated outputs
- changelog-like docs if outside active docs and not edited
- explicit compatibility code with a live caller

Do not leave stale TODOs in implemented code paths.

## Internet And Documentation

Internet usage is allowed. Use online documentation, upstream source
references, local API references, official AMD/Vivado documentation, or issue
trackers whenever useful.

If cleanup touches Tcl semantics for generated group cleanup, `group_path`,
`group_path -default`, `get_path_groups`, `report_timing -group`, or
`phys_opt_design -path_groups`, verify the exact behavior before changing it.
Do not rely on memory for Vivado behavior.

## Testing And Benchmark Requirements

This cleanup prompt is larger than earlier seams because it removes old
contracts. Do not run the full benchmark portfolio first, but do run enough tests
to prove the cleanup.

Required focused tests:

- feature snapshot schema tests
- final feature matrix projection tests
- path-group creation unit tests from Prompts 1 through 8
- predicate-aware representative path/enrichment/cross-group tests from Prompt 9
- runtime/controller generated-group selection tests from Prompt 11
- config parsing/serialization tests covering removed validation fields
- benchmark CLI/status tests proving removed validation flags/artifacts are no
  longer required

Suggested focused command:

```powershell
python -m pytest `
  tests/unit/test_feature_snapshot.py `
  tests/unit/test_feature_snapshot_pipeline.py `
  tests/golden/test_feature_snapshot_schema.py `
  tests/unit/test_feature_extraction_limits.py `
  tests/unit/test_feature_modules.py `
  tests/unit/test_physopt_portfolio.py `
  tests/unit/test_vivado_session.py `
  tests/unit/test_runtime_loop_fake.py `
  tests/unit/test_feature_extraction_benchmark_timeline.py `
  -q
```

Adjust the focused test list to the actual files touched by earlier prompts.
Do not keep obsolete tests just because they are named in this prompt.

Then run the standard broad checks appropriate for this cleanup:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction tools\benchmark
python -m pytest tests\unit tests\golden -q
python -m pytest tests\integration -q
```

Run a small real feature extraction benchmark first. Prefer one of:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --exercise-physopt-integration `
  --physopt-action physopt.runtime `
  --output-dir tools\feature_extraction\outputs\prompt_12_cleanup_small
```

or:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter amd_mini-isp_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --exercise-physopt-integration `
  --physopt-action physopt.runtime `
  --output-dir tools\feature_extraction\outputs\prompt_12_cleanup_small
```

If the small DCP is stable and real tools/runtime allow it, run the larger
target smoke:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter boom_soc_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --exercise-physopt-integration `
  --physopt-action physopt.runtime `
  --output-dir tools\feature_extraction\outputs\prompt_12_cleanup_boom
```

Run the broader public benchmark set only if runtime allows. Do not require it
before fixing focused failures and one small DCP smoke.

For real benchmark runs in this workspace, follow `AGENTS.md`: request
outside-sandbox execution when Vivado or Java/RapidWright must start.

Inspect benchmark artifacts, logs, and timeline. Success requires:

- candidate snapshots use the new path-group predicate fields
- generated group Tcl uses `-from/-through/-to` for normal groups
- no-through fallback, if present, is explicitly marked
- seed-pool settings and coverage metadata are present
- cheap-resolution metadata is present
- final feature matrix is produced
- physopt integration smoke succeeds
- old `selector_validation.json` and `vivado_path_group_validation.json` are not
  required production artifacts
- timeline does not show old selector validation or old exact path-group
  validation as production stages

A regression includes:

- production feature extraction can only run through exact selectors
- runtime selected groups no longer resolve to generated path-group Tcl
- config still exposes removed validation-only fields
- benchmark CLI still exposes removed validation-only flags
- schemas still reject normal hourglass groups
- Java or Python enrichment rejects non-exact group kinds
- cleanup removes shared Tcl helpers still used by the new flow
- tests are deleted without replacement coverage for the new contract

## Handling Failures

Do not delete failing tests, checks, or benchmark validations merely to make the
run pass.

Rewrite a check only when:

- it asserts old behavior that has intentionally changed
- the new intended behavior is documented in `context.md` or this prompt
- the rewritten check provides equivalent or better coverage
- the final summary explains why the rewrite was correct

Remove a check only when:

- it is obsolete
- it no longer corresponds to a valid requirement
- replacement coverage exists where appropriate
- the final summary explains why removal was correct

Benchmark failures must be investigated. Do not ignore failures that affect
path-group creation, generated Tcl, runtime selection, physopt integration,
feature snapshots, or final matrix generation.

## Completion Criteria

Finish only when:

- old exact selector builder code is not part of the production path
- old selector validation production code and artifacts are removed or isolated
  behind a justified live compatibility boundary
- old generated exact path-group validation production code and artifacts are
  removed or isolated behind a justified live compatibility boundary
- obsolete config fields, limit specs, default YAML entries, and benchmark flags
  are removed
- schemas and fixtures validate the new hourglass/no-through path-group
  contract
- Java and Python feature paths no longer reject non-exact groups
- active docs no longer describe the removed exact-selector extraction flow as
  current behavior
- focused tests pass
- standard unit/golden/integration checks pass, or any environment-specific
  blocker is clearly documented
- one small feature extraction benchmark with physopt integration passes
- `boom_soc_2025.1` cleanup smoke passes if real tools/runtime allow it, or the
  blocker is clearly documented
- output artifacts, logs, and timeline were inspected for correctness
- no known prompt-related regression remains unexplained
- no stale TODOs remain in implemented code paths
- the final response summarizes what changed, how it was verified, what
  external docs or sources were used, what tests or benchmarks were not run, and
  why any remaining compatibility code is still necessary
