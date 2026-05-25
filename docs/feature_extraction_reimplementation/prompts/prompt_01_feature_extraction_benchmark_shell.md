Prompt 1

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Feature Extraction Benchmark Shell

Implement Prompt 1 from `docs/feature_extraction_reimplementation/implementation_plan.md`: create the real `tools/feature_extraction/feature_extraction_benchmark.py` shell. Prompt 0 owns production contracts and schemas; this prompt owns the benchmark harness that exercises those contracts with real Vivado and RapidWright sessions.

Keep this prompt narrow. Do not implement Vivado timing export, candidate grouping, selector validation, `group_path` validation, RapidWright enrichment, global context extraction, runtime integration, legacy cleanup, or physopt integration.

## What This Prompt Is For

The benchmark is a small, real-tool smoke harness for the feature extraction reimplementation. It should prove that the repository can:

- discover or accept a small routed DCP
- prepare a case-local checkpoint for tool loading
- start Vivado through the existing session wrapper
- start or reload RapidWright through the existing worker wrapper
- verify both tools are looking at the same checkpoint identity
- write the production artifact filenames from Prompt 0
- keep unimplemented extractor outputs honest and non-synthetic
- clean up bulky generated DCPs by default

This is not the recipe portfolio benchmark and must not become a broad optimizer benchmark. It is the place where later prompts add one real feature extraction artifact at a time.

## Relevant Context From `context.md`

Preserve these context rules:

- Vivado is timing truth; RapidWright provides physical/routing evidence only.
- The LLM receives evidence, not root-cause labels, action scores, or recommended actions.
- Candidate groups will eventually be deterministic top-K groups in current criticality order.
- Stable IDs are based on canonical selector JSON, not rank.
- Use `net_delay_percent`, not `route_delay_percent`.
- Keep Vivado congestion separate from RapidWright route-pressure.
- Do not use `anchor_candidate_group`, `related_candidate_groups`, `congestion_available`, `root_cause`, or `recommended_action`.
- Do not send full netlists, full PIP dumps, all constraints, all paths, or all high-fanout nets.

Prompt 1 must not populate later-prompt evidence with fake values. Until a producer exists, each artifact should clearly record that the producer is not implemented yet.

Use the artifact filenames frozen by Prompt 0:

- `schema_contracts.json`
- `vivado_critical_paths.json`
- `candidate_path_group_snapshot.json`
- `selector_validation.json`
- `vivado_path_group_validation.json`
- `global_context.json`
- `rapidwright_mapping_report.json`
- `rapidwright_enrichment.json`
- `final_feature_extraction.json`

For this prompt, `schema_contracts.json` should contain real contract/schema metadata from Prompt 0, and `final_feature_extraction.json` should contain real benchmark run, session, artifact, and checkpoint evidence plus explicit not-implemented statuses for feature producers that later prompts own. The other artifact files must exist but must not contain synthetic timing paths, fake candidate groups, fake RapidWright data, or mock feature values.

## DCP Retention Requirement

Generated DCPs are large. By default, the feature extraction benchmark must not leave case-local DCP copies behind after a run.

The benchmark may create a case-local `official_output.dcp` or equivalent temporary DCP because the existing checkpoint/session helpers need an explicit checkpoint path. After evidence has been recorded and tool sessions have been closed, delete benchmark-created DCPs by default, including:

- `official_output.dcp`
- temporary copied input DCPs
- scratch or intermediate DCPs created by this benchmark
- generated sidecar files that exist only to support those temporary DCPs, when safe to delete

Never delete the original input DCP. Before any cleanup, resolve paths and verify the target is inside the benchmark case work/output directory.

Add an optional flag to retain the output DCP for debugging:

```powershell
--save-output-dcp
```

When `--save-output-dcp` is present, retain the case-local `official_output.dcp` and record its path in the summary/artifacts. When the flag is absent, record that it was deleted. If later prompts add scratch DCP creation to this benchmark, follow the same default-cleanup policy and add a separate explicit retention flag only when needed.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: persistent sessions, checkpoint ownership, benchmark DCP retention controls, and generated artifact rules.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: Prompt 1 plus Prompt 0 only, to understand the contract/benchmark split.
- `docs/feature_extraction_reimplementation/context.md`: top-level evidence model, do/do-not list, and artifact intent.
- `src/fpl26_agent/features/contracts.py`: schema version constants, artifact filenames, and JSON helper behavior from Prompt 0.
- `src/fpl26_agent/sessions/vivado_session.py`: `VivadoSession.start`, `open_checkpoint`, `run_tcl`, `stop`/cleanup style, and `tcl_word` if needed.
- `src/fpl26_agent/sessions/rw_worker_client.py`: `RwWorkerClient.start`, `reload_from`, `command`, and stop/cleanup style.
- `src/fpl26_agent/validation/checkpoint_manager.py`: `initialize_official`, `reload_engines`, and `fingerprint_checkpoint`.
- `tools/benchmark/runner.py`: `prepare_worker_classpath` only.
- `tools/benchmark/discovery.py`: DCP discovery/filtering only.
- `tools/benchmark/dcp_retention.py`: current benchmark retention conventions, if useful.
- `src/fpl26_agent/utils/json_io.py`: `write_json_atomic`.

Useful only if blocked:

- `src/fpl26_agent/config.py` for config field names.
- `docs/benchmarking.md`, `docs/testing.md`, and `docs/artifacts.md` for concise documentation updates if the new benchmark needs user-facing mention.

Do not inspect broad test suites. Keep changes narrowly scoped to the benchmark script, a short README/doc mention if helpful, and tiny support code only if necessary.

## Documentation And API Verification

Before coding, verify the small set of tool behaviors this benchmark uses. Use local docs first and official docs or upstream references only when local docs are insufficient. Do not rely on memory for Vivado, RapidWright, checkpoint, or cleanup behavior.

Local documentation to consult:

- `docs/api_refs/vivado/session_and_checkpointing.md`: `open_checkpoint`, `close_design`, `write_checkpoint`, persistent Tcl caveats, and object lifetime after reload.
- `docs/api_refs/rapidwright/checkpoint_io.md`: `Design.readCheckpoint(...)`, EDIF sidecar caveats, and checkpoint compatibility.

External documentation targets only if useful:

- AMD UG835 pages for `open_checkpoint`, `close_design`, and `write_checkpoint`.
- RapidWright Design Checkpoints documentation and `Design` Javadoc for checkpoint loading.

## Implementation Guidance

Create or edit:

- `tools/feature_extraction/feature_extraction_benchmark.py`
- `tools/feature_extraction/README.md` only if a short usage note is helpful
- `docs/benchmarking.md`, `docs/testing.md`, or `docs/artifacts.md` only if the new benchmark or DCP cleanup/default retention behavior needs a concise mention

The benchmark should be a direct Windows-friendly script entry point:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py ...
```

Do not add a dry-run mode. This benchmark is for real Vivado/RapidWright smoke proof. If real tools or DCPs are unavailable, report a real environment blocker.

Support at least:

- `--dcp`
- `--benchmarks-root`
- `--filter`
- `--max-dcps`
- `--config`
- `--output-dir`
- `--work-dir`
- `--compile-worker auto|always|never`
- `--vivado-command-timeout-sec`
- `--save-output-dcp`

Expected data flow:

1. Parse CLI args.
2. Resolve the repository root and configuration.
3. Discover candidate DCPs through the existing benchmark discovery helper, or use the explicit `--dcp`.
4. Limit selected DCPs with `--filter` and `--max-dcps`.
5. Prepare a per-run output directory and per-case work directory.
6. Compile the Java worker when requested, using the same approach as `tools/benchmark/runner.py`.
7. For each DCP, create a case-local `official_output.dcp` or equivalent checkpoint via `CheckpointManager.initialize_official()` or the current direct project helper for that operation.
8. Start Vivado.
9. Start RapidWright.
10. Open/reload the case-local checkpoint into both tools.
11. Verify checkpoint identity consistency using existing project helpers.
12. Write all required artifact files using deterministic finite JSON.
13. Close tool sessions.
14. Delete generated DCPs unless `--save-output-dcp` was set.
15. Write a summary that records tool startup status, checkpoint identity, artifact paths, DCP cleanup status, and any blockers.

Use existing project helpers where possible. Do not reimplement broad DCP discovery, Java classpath construction, JSON atomic writes, or checkpoint fingerprinting if a focused helper already exists.

Artifact expectations:

- `schema_contracts.json`: real schema version constants, schema file paths, artifact filenames, and hash-prefix settings from Prompt 0.
- `vivado_critical_paths.json`: explicit not-implemented status until Prompt 2.
- `candidate_path_group_snapshot.json`: explicit not-implemented status until Prompt 3.
- `selector_validation.json`: explicit not-implemented status until Prompt 4.
- `vivado_path_group_validation.json`: explicit not-implemented status until Prompt 5.
- `global_context.json`: explicit not-implemented status until Prompt 6, except for any minimal run metadata clearly marked as benchmark metadata.
- `rapidwright_mapping_report.json`: explicit not-implemented status until Prompt 7.
- `rapidwright_enrichment.json`: explicit not-implemented status until Prompts 8-14.
- `final_feature_extraction.json`: real run/session/checkpoint/artifact summary plus explicit not-implemented producer statuses; no fake feature values.

Each not-implemented artifact should include enough metadata to be useful:

- `artifact_name`
- `schema_or_contract_version` when applicable
- `producer`
- `status: "not_implemented"`
- `implemented_by_prompt`
- `reason`

Error handling expectations:

- Exit nonzero on failed Vivado startup, RapidWright startup, checkpoint open, RapidWright reload, or checkpoint identity mismatch.
- Still write a small failure summary when possible.
- Fail loudly if Prompt 0 contracts are missing.
- Do not swallow exceptions and replace them with fake successful artifacts.
- Cleanup generated DCPs in `finally` blocks where safe, but do not delete the input DCP or paths outside the case work/output directory.

Determinism expectations:

- JSON artifacts use sorted keys and finite values.
- Output directory naming is deterministic except for a run timestamp when no explicit `--output-dir` is supplied.
- Artifact filenames are exactly the Prompt 0 constants.
- Case names derived from DCPs are sanitized consistently.
- No production code, schema name, artifact name, or benchmark status field should use implementation-slice words such as `phase`, `stage`, or `slice`, except domain fields already frozen by Prompt 0 such as `vivado_congestion_summary.stage`.

## Focused Verification

Do not run the full benchmark portfolio. Do not run the full unit-test suite. Do not inspect broad test suites. Do not run pytest for this prompt.

Run:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

Then run the feature extraction benchmark on one small DCP when Vivado, Java/RapidWright, and benchmark DCPs are available:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --compile-worker auto
```

If that DCP is unavailable, use another small DCP such as:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter amd_mini-isp_2025.1 --max-dcps 1 --compile-worker auto
```

If the default benchmark root is wrong, add `--benchmarks-root <path>`.

Inspect the output directory and logs. Passing behavior requires:

- Vivado starts.
- RapidWright starts.
- A case-local checkpoint such as `official_output.dcp` is created only as temporary tool input.
- Vivado opens the case-local checkpoint.
- RapidWright reloads the same checkpoint.
- Checkpoint identity agrees.
- All required artifact files exist.
- `schema_contracts.json` contains real Prompt 0 contract information.
- `final_feature_extraction.json` contains real run/session/checkpoint/artifact evidence.
- Later-prompt artifacts clearly say their producers are not implemented.
- No artifact contains fake timing paths, fake candidate groups, fake RapidWright evidence, or mock feature values.
- By default, generated DCPs such as `official_output.dcp` do not remain after the run.
- The summary records whether generated DCPs were deleted or retained.
- `--save-output-dcp` is documented and wired so retained-DCP behavior is explicit. Verify this at minimum through argument parsing/help or a narrow retention check; run a second real-tool smoke with the flag only if it is reasonably cheap.

A regression includes:

- the benchmark writes synthetic feature evidence
- the benchmark leaves generated DCPs behind by default
- cleanup can delete the original input DCP
- tool startup or identity mismatch is hidden behind success artifacts
- artifact names drift from Prompt 0 constants
- broad recipe portfolio benchmark code is copied instead of using focused helpers

## Handling Failing Checks Or Benchmark Failures

Do not delete failing checks or benchmark validations merely to make the run pass. Preserve and fix checks that still represent intended behavior.

A check may be rewritten only when it asserts behavior that intentionally changed, the new intended behavior is documented, the rewritten check provides equivalent or better coverage, and the reason is explained.

A check may be removed only when it is obsolete, no longer corresponds to a valid requirement, replacement coverage exists where appropriate, and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore failures affecting tool startup, checkpoint identity, artifact writing, or default DCP cleanup.

## Completion Criteria

You may finish only after:

- the real feature extraction benchmark shell is implemented
- changes are limited to the necessary files
- Prompt 0 contracts are used instead of duplicated ad hoc strings
- relevant `context.md` constraints above are respected
- Vivado/RapidWright/checkpoint behavior used by the implementation has been verified against local docs and authoritative docs when needed
- focused compile checks pass
- the lightweight feature extraction benchmark has been run on one small DCP, or a real environment blocker is documented
- outputs, logs, and artifacts are inspected for the invariants above
- generated DCP cleanup is verified, including the default delete behavior and the optional `--save-output-dcp` path
- no known prompt-related regression remains unexplained
- no stale TODOs remain in implemented code paths
- final response summarizes what changed, how it was verified, what docs/sources were used, and what remains intentionally deferred to later prompts

## Implementation guidance
Important implementation guidance:

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Do not deviate from the rules, constraints, or workflows defined in AGENTS.md. Use judgment to implement the intended seam correctly, not to redesign unrelated systems.

Before doing any implementation work, check whether previous agents documented any deviations here:

docs/feature_extraction_reimplementation/implementation_deviations.md

If this file exists, read it and account for any relevant prior deviations before continuing. If it does not exist, create it only if you need to document a deviation yourself.

If you deviate from this prompt in any way, even for a justified reason, briefly document the deviation in:

docs/feature_extraction_reimplementation/implementation_deviations.md

The deviation note should be short but specific. It should explain what was changed or not followed, why the deviation was necessary, and what evidence supports the decision. Do this before continuing with implementation work that depends on the deviation, so future agents can understand the altered path.

Implement everything explicitly requested in this prompt. Do not treat any requested item as optional or defer it unless the prompt itself explicitly says otherwise.

In addition, if you identify missing behavior that is necessary for the feature extraction reimplementation to be correct, complete, or compatible with future seams, use your engineering judgment to decide whether to implement it now. If that behavior is not already implemented and is not specifically assigned to a later implementation stage, implement it as part of the current work rather than leaving a gap for future agents.

Do not leave required or necessary behavior unimplemented based on assumptions. If something appears necessary for the current seam, or necessary to prevent the current seam from becoming incomplete or inconsistent with later seams, and there is no explicit evidence that it belongs to a specific later stage, implement it now.

For additional context, consult the implementation overview for each seam here:

docs/feature_extraction_reimplementation/implementation_plan.md

If more context is needed, review the surrounding prompts here:

docs/feature_extraction_reimplementation/prompts

Use the current prompt, the implementation plan, the implementation deviations file, and the neighboring prompts together to determine the correct scope. However, do not use ambiguity as a reason to skip required work. Resolve reasonable ambiguities using the existing architecture, tests, benchmarks, implementation intent, and your engineering judgment.

You may edit the feature extraction benchmark in any way you reasonably determine is necessary to support the current implementation. This includes adding extra log data, generating additional artifacts, fixing benchmark bugs, improving diagnostic output, or making the benchmark compatible with the new implementation changes. Benchmark edits should support verification and debugging; they should not hide failures, weaken correctness checks, or make incomplete implementations appear valid.

You may not stop until you are confident that everything that should be implemented up to this point is fully implemented. Do not allow uncertain, partial, placeholder, or “maybe later” implementations to propagate forward unless there is explicit evidence that the work is intentionally assigned to a specific later seam.

Feature extraction benchmark logs, artifacts, and test results must provide strong evidence that the current implementation is correct, complete, and functioning as intended. The implementation must not be considered complete if benchmark outputs contain suspicious or clearly invalid behavior, including but not limited to:

- Values that always appear to be zero without a valid explanation.
- Metrics, fields, or extraction paths that are only partially implemented.
- Edge cases or unresolved cases being collected into buckets and then ignored.
- Placeholder logic that makes benchmarks appear to pass without proving correctness.
- Silent failures, swallowed exceptions, or default values masking missing functionality.
- Artifacts that do not clearly demonstrate that the implementation works end-to-end.

Do not treat “we collected the unresolved cases” as completion. Any unresolved cases must either be properly handled, explicitly justified as out of scope with evidence from the implementation plan, neighboring prompts, or documented deviations, or converted into actionable failures/tests so they cannot be silently ignored.

Before ending the task, verify the implementation against the relevant tests, benchmarks, logs, and artifacts. Inspect outputs critically rather than assuming success from passing commands alone. Passing tests are not sufficient if the produced feature extraction outputs are obviously incomplete, degenerate, or inconsistent with the intended behavior.

Only finish once you are fully confident that the implementation for this seam is complete, correct, consistent with AGENTS.md, and supported by concrete evidence from the codebase, tests, benchmarks, logs, and generated artifacts.
