# repo_map.md

## Purpose
This file is the planned-vs-actual repository map for the optimizer. It exists so implementation work reasons from the intended architecture, not only from whatever files happen to exist today.

At the beginning of implementation, most runtime files are expected to be absent. That is not drift by itself. Drift begins when the actual tree diverges from the approved plan, when files appear in the wrong phase, or when a seam crosses an unplanned boundary.

## Status vocabulary
- **planned absent** — file is expected by the architecture, but should not exist yet at the current baseline
- **planned present** — file exists and matches the expected phase position
- **present but phase-misaligned** — file exists earlier or later than the approved phase plan
- **present but unexpected** — file exists but is not part of the approved architecture
- **future memory artifact** — docs/codex artifact intentionally not created yet
- **directory placeholder** — directory exists or will exist before its contents are implemented

## Pre-implementation baseline
This repo map assumes the baseline is **before optimizer runtime coding begins**.

Known/expected baseline state:
- `AGENTS.md` and the `docs/codex/` memory pack exist.
- Git has been initialized at the repo root.
- `docs/codex/phase_briefs/` exists. `P1_baseline_harness.md` is detailed; detailed human-authored briefs now cover P1-P6 while later phases may still be placeholders until approved.
- `docs/codex/handoffs/` exists; the pre-runtime baseline was empty, and current intra-phase handoffs plus phase-exit signoffs now record P1-P6 seam work, review fixes, and verification outcomes.
- Phase 0 support files exist under `tools/phase0/`, `docs/setup/`, and `benchmarks/public/`.
- Public benchmark DCPs from the official contest archive are present outside the repo under `C:\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\`.
- Optimizer runtime files under `src/`, `java/`, `tcl/`, `schemas/`, `configs/`, and `tests/` are planned but absent until their create phases.
- Any runtime file that appears before its create phase is phase-misaligned unless explicitly approved.

## Top-level planned tree
| Path | Kind | Create phase | Status at baseline | Risk | Boundary notes |
|---|---|---:|---|---|---|
| `.gitignore` | git hygiene | P0 | planned present | medium | excludes DCPs, archives, generated tool outputs, and run artifacts |
| `.gitattributes` | git file classification | P0 | planned present | low | marks DCP/archive/PDF binaries and text line endings |
| `AGENTS.md` | durable repo guidance | P0 | planned present | high | root auto-loaded guidance; P5.5 seam 3 aligns canonical checkpoint ownership with lifecycle working-best/candidate generations |
| `docs/setup/phase0_windows.md` | setup guide | P0 | planned present | low | human-facing Phase 0 checks and benchmark convention |
| `docs/sources/README.md` | source-caveat guide | P0 | planned present | medium | explains sources are context, not ground truth |
| `docs/codex/README.md` | repo memory routing map | P0 | planned present | low | minimum context guide for agents |
| `docs/codex/repo_map.md` | repo memory | P0 | planned present | medium | planning baseline |
| `docs/codex/module_ownership.md` | repo memory | P0 | planned present | medium | ownership baseline |
| `docs/codex/dependency_map.md` | repo memory | P0 | planned present | high | risky seams baseline |
| `docs/codex/interface_inventory.md` | repo memory | P0 | planned present | high | boundary contracts baseline |
| `docs/codex/invariants_checklist.md` | repo memory | P0 | planned present | high | non-negotiable rules |
| `docs/codex/test_inventory.md` | repo memory | P0 | planned present | medium | phase test baseline |
| `docs/codex/assumptions_ledger.md` | repo memory | P0 | planned present | medium | tracked uncertainty |
| `docs/codex/open_issues_ledger.md` | repo memory | P0 | planned present | medium | unresolved decisions |
| `docs/codex/phase_briefs/` | phase scope docs | P0 | planned present | high | P1-P6 detailed as phase work reaches them; later placeholders remain human-authored scope controls |
| `docs/codex/handoffs/` | handoff memos | P0 | directory placeholder | medium | current intra-phase notes live under `docs/codex/handoffs/intra_phase/` |
| `tools/phase0/` | setup checks | P0 | planned present | low | checks versions, paths, layout, and write permissions |
| `artifacts/` | generated evidence and run output root | P0 | directory placeholder | medium | tracked via `.gitkeep`; generated contents ignored |
| `benchmarks/public/` | public benchmark metadata | P0 | planned present | medium | manifest only; DCPs live outside the repo |
| `pyproject.toml` | Python packaging | P1 | planned present | medium | Python toolchain; created in P1 seam 1 |
| `README.md` | user-facing project doc | P1 | planned present | medium | human-facing integration doc; created in P1 seam 1 |
| `configs/` | config directory | P1 | planned present | high | policy/config boundary; `default.yaml` created in P1 seam 1 |
| `schemas/` | JSON schema directory | P1 | planned present | high | schema boundary; `candidate_result.schema.json` created in P1 seam 4 |
| `src/fpl26_agent/` | Python runtime root | P1 | planned present | high | control-plane root; seam 1 entry/config/utils only |
| `java/rw_worker/` | Java worker root | P2 | planned present | high | Python↔Java boundary; P2 seam 1 server/build scaffold present |
| `tcl/` | Vivado Tcl helpers | P1 | planned absent | high | Python↔Tcl boundary |
| `tests/` | test root | P1 | planned present | medium | unit tests created in P1 seam 1 |

## Phase 0 support inventory
These files support repository setup and benchmark hygiene. They are not optimizer runtime files.

| Path | Purpose | Status | Notes |
|---|---|---|---|
| `tools/phase0/run_all.ps1` | run all Phase 0 checks | planned present | Windows-native setup check wrapper |
| `tools/phase0/check_versions.ps1` | check local tool availability | planned present | detects local Gradle under `C:\THESIS\tools`; Vivado/Maven may report `missing-deferred` before later phases |
| `tools/phase0/check_paths.ps1` | check required setup paths and DCP count | planned present | expects 12 public DCPs |
| `tools/phase0/check_repo_layout.ps1` | check git and pre-runtime layout | planned present | warns if runtime directories appear early |
| `tools/phase0/check_write_permissions.ps1` | check writable artifact roots | planned present | probes artifact and benchmark landing directories |
| `tools/phase0/gradle.ps1` | repo-local Gradle launcher | planned present | uses `C:\THESIS\tools\gradle-9.5.0` with repo-local `.gradle/` and `.tmp/` |
| `benchmarks/public/README.md` | benchmark layout and read-only input convention | planned present | DCPs are local inputs, not source code |
| `benchmarks/public/manifest.yaml` | benchmark path/checksum manifest | planned present | records official archive URL, archive MD5, DCP MD5s, sizes, and contest clock |
| `C:\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\*.dcp` | official public benchmark inputs | present outside repo | 12 read-only DCP files from official v1.0.0 archive |
| `C:\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\MD5SUM` | official extracted checksum file | present outside repo | provided by archive |
| `C:\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\LICENSE-BENCHMARKS.txt` | benchmark license text | present outside repo | provided by archive |
| `C:\THESIS\fpl26-benchmarks\Input\archives\` | downloaded benchmark archive storage | present outside repo | archive and official `.md5` live here |
| `docs/setup/phase0_windows.md` | setup and path convention | planned present | resolves Phase 0 benchmark placement convention |
| `docs/sources/README.md` | source material caveats | planned present | prevents treating derived/source docs as authoritative tool truth |

## Planned runtime file inventory
The table below is the authoritative starting map for planned runtime files. “Boundary” marks whether the file participates directly in a cross-language, schema, external-tool, or checkpoint/equivalence seam.

| Path | Module / purpose | Create | Expected edit phases | Risk | Boundary | Baseline status |
|---|---|---:|---|---|---|---|
| `pyproject.toml` | Python package/tooling root | P1 | P1 | medium | no | planned present |
| `README.md` | repo usage and qualification overview | P1 | P2, P9, P10 | medium | no | planned present |
| `configs/default.yaml` | default thresholds, feature-extraction settings, and run config | P1 | P3, P4, P5, P8, P9 | high | config | planned present; P5 adds single-run `resources.*` and `vivado.max_threads` knobs for deterministic Vivado thread-budget resolution |
| `configs/public_benchmarks.yaml` | benchmark-specific overrides | P8 | P3 exception | high | config | prompt-approved P3 exception; minimal schema-versioned policy/feature threshold overrides |
| `configs/action_presets.yaml` | action preset catalog | P3 | P5, P6, P7, P8, P9, P10 | high | config | planned present; P5 hardening defaults physopt to scoped contest path-group modes and reroute to RW-localized `branch_subtree` damage plus bounded Vivado repair; P6 clustered replication presets expose timing-estimate config, bounded comparative timing ranking, conservative timing pruning, and config-governed FF/LUT/short-cone benefit-threshold fields; LUT boundary/benefit, FF large-fanout benefit, and short-cone benefit gates now default to `timing_prune_only` so clean legal candidates can reach pre-apply TimingModel ranking; small keeps a 4-candidate TimingModel budget and medium uses 12; P7 seam 1 adds complete non-executable `move.detour_guided` and `move.detour_guided_fence_aware` presets with exact-hash movement params, empty-site-only policy, bounded targeted-net repair, and occupied-site movement blocked |
| `schemas/policy_request.schema.json` | LLM request schema | P9 | P9 | high | schema | planned absent |
| `schemas/policy_response.schema.json` | LLM response schema | P9 | P9 | high | schema | planned absent |
| `schemas/feature_snapshot.schema.json` | feature snapshot schema | P3 | P3 | high | schema | planned present; P3 seam 1 |
| `schemas/candidate_result.schema.json` | candidate result schema | P1 | P4 | high | schema | planned present; P4 seam 1 expanded to before/after candidate attempts |
| `schemas/equivalence_result.schema.json` | equivalence result schema | P4 | P4 | high | schema | planned present; P4 seam 1 concrete result contract |
| `schemas/recipe_provenance.schema.json` | recipe provenance schema | P5 | P5 | high | schema | planned present; P5 physical-only recipe certificates are backed by these provenance payloads; reroute provenance carries RW-selected branch evidence, RW candidate-scope rejection counts, route damage, and net-only repair evidence |
| `schemas/replication_certificate.schema.json` | P6 topology-changing replication certificate schema | P6 | P6 | high | schema/equiv | planned present; P6 seam 1 introduces clustered-replication certificate fields, sink partition proof, variant proof blocks, changed-object/repair scope evidence, and digest validation; seam 5 requires equivalent-driver structural proof fields, LUT replica pin-map evidence, and short-cone clone mapping/property/boundary/internal-connectivity/input-coverage/placement proof; selected planner caps now include config-governed scoring/admission threshold fields |
| `schemas/movement_proof.schema.json` | P7 detour movement proof artifact schema | P7 | P7 | high | schema/equiv | planned present; P7 seam 1 defines audit-only `detour_physical_move_v1` proof shape for exact-hash movement attempts, including moved-cell, target-legality, fence, logical-immutability, changed-object, repair-scope, proof-stage, and `detour-move-proof-sha256` digest fields; logical immutability booleans are affirmative-only constants |
| `src/fpl26_agent/main.py` | CLI entry point | P1 | P1 | medium | no | planned present |
| `src/fpl26_agent/config.py` | config load/validation helpers, including P3 `FeatureExtractionConfig` | P1 | P2, P3, P5 | medium | config | planned present; P5 adds `ResourceConfig` and `VivadoConfig.max_threads` parsing for `auto` or positive integer thread budgets |
| `src/fpl26_agent/resources.py` | single-run runtime resource resolver | P5 | P5 | medium | config/tool-startup | planned present; resolves `resources.logical_cores`, `resources.reserve_cores`, and `vivado.max_threads` into a deterministic per-run `ResourcePlan` without scheduler, affinity, or multi-job behavior |
| `src/fpl26_agent/types.py` | shared dataclasses/enums | P1 | P2, P3, P4 | high | schema/DTO | planned present |
| `src/fpl26_agent/controller.py` | orchestration loop | P1 | P2, P4, P5, P5.5, P6, P7, P8, P9, P10 | high | multi-boundary | planned present; P6 seam 6 introduces explicit-phase general `run_control_loop(...)` for implemented P5/P6 lifecycle recipes, including P5 physopt/reroute, P6 clustered replication preplanning, scoped no-repeat keys, provenance/certificate writing, promotion-gate validation, dirty/stale cleanup, auditable planning/post-plan failure records, and no default phase; phase-specific P5/P6 loops are compatibility delegates; P7 seam 2 adds `run_phase7_control_loop(...)`, P7 detour action phase recognition, `PlannedControlAction.movement_plan`, and safe structured movement planning/execution-unavailable rejection paths that create no scratch or mutation while worker/recipe support is absent |
| `src/fpl26_agent/sessions/vivado_session.py` | persistent Vivado wrapper | P1 | P4, P5, P5.5 | high | external-tool | planned present; P5 hybrid reroute uses bounded `run_route_repair(...)` parsing for named repair helpers; P5.5 seam 1 adds bounded current-design logical EDIF export, checked close-before-open checkpoint loading, Tcl status record escaping, and conservative Tcl word brace rejection while keeping explicit checkpoint open/save literal; P5 resource seam applies optional session-level `set_param general.maxThreads` once after startup and records `FPL26_VIVADO_THREADS` |
| `src/fpl26_agent/sessions/rw_worker_client.py` | Python client for RW worker | P2 | P3, P5, P6, P7 | high | Python↔Java | planned present; P3 feature calls require Vivado contest critical-path evidence, P5 selective reroute uses a structured localize/unroute/write-candidate worker method that requires RW-selected branch evidence and candidate checkpoint identity, P6 clustered-replication apply validates schema-shaped responses, recomputed plan digests, embedded plan source/action/params/cap agreement with the request, and copy-aware short-cone placement targets, and P7 now validates both `detour_move_plan(...)` and `detour_move_apply(...)` boundaries, including movement plan/request contract, candidate identity, changed objects, repair scope, proof digest, logical immutability, and exact-hash-plus-Vivado signoff authority |
| `src/fpl26_agent/sessions/llm_client.py` | OpenRouter client wrapper | P9 | P9 | high | external service/schema | planned absent |
| `src/fpl26_agent/metrics/contest_clock.py` | contest timing and contest critical-path parsers | P1 | P1, P3 | medium | Tcl/Vivado | planned present; P3 exports top contest paths with aligned per-net branch pins for feature extraction |
| `src/fpl26_agent/metrics/route_status.py` | route completeness helpers | P1 | P1 | medium | Tcl/Vivado | planned present |
| `src/fpl26_agent/metrics/hold_pulse.py` | hold/pulse helpers | P1 | P1 | medium | Tcl/Vivado | planned present |
| `src/fpl26_agent/metrics/promotion_metrics.py` | promotion metric packaging | P4 | P4 | medium | no | planned present; P4 seam 3 contest-clock Fmax delta helper |
| `src/fpl26_agent/features/baseline.py` | baseline feature extraction | P3 | P3 | medium | Python↔Java | planned present; P3 seam 3 |
| `src/fpl26_agent/features/path_signature.py` | critical-path signature extraction | P3 | P3 | medium | Python↔Java | planned present; P3 seam 3 |
| `src/fpl26_agent/features/fanout.py` | fanout clustering features | P3 | P3 | medium | Python↔Java | planned present; P3 seam 3 |
| `src/fpl26_agent/features/detour.py` | detour metrics | P3 | P7 | medium | Python↔Java | planned present; P3 seam 3 calculator only |
| `src/fpl26_agent/features/geometry.py` | geometry scoring and donor-site logic | P3 | P7 | high | Python↔Java | planned present; P3 seam 3 analysis only |
| `src/fpl26_agent/features/congestion.py` | congestion/fragility proxies | P3 | P3 | medium | Python↔Java | planned present; P3 seam 3 |
| `src/fpl26_agent/features/pathology_classifier.py` | deterministic pathology labeler | P3 | P3 | medium | no | planned present; P3 seam 3 |
| `src/fpl26_agent/features/snapshot.py` | final FeatureSnapshot assembly and schema validation | P3 | P3 | high | schema/Python↔Java/Vivado | planned present; P3 QA hardening |
| `src/fpl26_agent/policy/rules.py` | deterministic action admission/rules | P4 | P5, P6, P7, P8, P10 | high | config/actions | planned present; P5 hardening gates implemented P5 recipes by feature relevance and strong hold margin for reroute; P6 seam 6 admits implemented clustered-replication actions when fanout-cluster, hot-fanout, or shared-fanout evidence is relevant |
| `src/fpl26_agent/policy/bandit.py` | contextual bandit/lightweight ranker | P8 | P8 | medium | no | planned absent |
| `src/fpl26_agent/policy/llm_policy.py` | bounded LLM arbitration | P9 | P10 | high | schema/runtime LLM | planned absent |
| `src/fpl26_agent/policy/action_catalog.py` | action catalog and gating | P4 | P5, P6, P7, P9, P10 | high | config/recipes | planned present; P5 marks physopt and reroute entries implemented with `required_equivalence_mode=RECIPE_CERTIFICATE`; P6 seam 6 marks clustered small/medium replication implemented at phase 6 with replication recipe certificates |
| `src/fpl26_agent/policy/action_ranker.py` | deterministic/ranker scoring | P4 | P5, P6, P8, P9 | medium | no | planned present; P4 seam 4 side-effect-free ranker; P6 seam 2 scores replication candidates from cluster, hot-fanout, and shared-fanout evidence |
| `src/fpl26_agent/recipes/base.py` | recipe interface | P5 | P5, P5.5 | medium | no | planned present; P5.5 seam 2 adds an opt-in request flag for running recipes on an already-loaded design; current P5 recipe results/provenance require `P5_PHYSICAL_ONLY_EQUIVALENCE = RECIPE_CERTIFICATE` |
| `src/fpl26_agent/recipes/physopt_portfolio.py` | physopt wrappers | P5 | P5, P5.5 | medium | Tcl/Vivado | planned present; P5 hardening exposes scoped `-routing_opt` / `-placement_opt -routing_opt` with contest `-path_groups` only and emits physical-only certificate evidence |
| `src/fpl26_agent/recipes/selective_reroute.py` | selective reroute recipe | P5 | P5 | high | Python↔Java/Tcl/Vivado | planned present; P5 hybrid reroute plans bounded timing-evidence candidate pools, lets RapidWright validate/select final route branches and damage exact route resources, reloads/repairs the candidate in Vivado, records RW route damage/repair/candidate-scope evidence, and preserves stable scoped attempt keys |
| `src/fpl26_agent/recipes/clustered_replication.py` | topology-changing replication | P6 | P6 | high | Python↔Java/equiv | planned present; P6 seam 6 keeps deterministic params/cap normalization, common plan objects, zero-replica equivalent-driver plan support, bounded/copy-aware short-cone plan fields requiring every cone cell in every selected `replica_i` copy, plan/scope digests, worker request helpers, direct non-controller execution, `RwWorkerClientError` apply validation classification, and `execute_planned(...)` for controller-owned lifecycle execution of FF fanout, LUT clone, equivalent-driver rewire, and short-cone certificates |
| `src/fpl26_agent/recipes/detour_local_move.py` | local movement recipe | P7 | P7 | high | Python↔Java/equiv | planned present; P7 seam 1 adds contract-only detour movement params, hard safety cap normalization, cap reason tags, plan/apply/proof dataclasses, `detour-move-plan-sha256` and `detour-move-scope-sha256` digest helpers, and movement proof schema validation without adding worker mutation endpoints; validation rejects contradictory false logical-immutability evidence |
| `src/fpl26_agent/recipes/block_register_opt.py` | specialist block-register wrapper | P10 | P10 | medium | Tcl/Vivado | planned absent |
| `src/fpl26_agent/recipes/localized_pblock_repack.py` | specialist local repack flow | P10 | P10 | high | Tcl/Vivado | planned absent |
| `src/fpl26_agent/recipes/tightened_clock_bootstrap.py` | tightened-clock bootstrap | P10 | P10 | high | Tcl/Vivado/constraints | planned absent |
| `src/fpl26_agent/recipes/clock_opt.py` | specialist clock optimization wrapper | P10 | P10 | high | Tcl/Vivado | planned absent |
| `src/fpl26_agent/validation/fast_gate.py` | quick reject gate | P4 | P4 | high | checkpoint/equiv | planned present; P4 seam 3 wraps Vivado fast-gate evidence into stable rejection reasons |
| `src/fpl26_agent/validation/promotion_gate.py` | final promotion gate | P4 | P5, P5.5, P6 | high | checkpoint/equiv | planned present; P5.5 seam 2 accepts lifecycle proof to skip candidate reopen, requires prebuilt current-best logical cache for loaded-current exact hash, reconciles lifecycle-present path fallback, and reloads only dirty/stale engines; P6 no-gain diagnosis can replace generic `no_contest_fmax_gain` with certificate-backed FF/LUT/short-cone physical diagnoses while still rejecting and never treating TimingModel evidence as Vivado truth |
| `src/fpl26_agent/validation/checkpoint_manager.py` | official/scratch ownership | P1 | P2, P4 | high | filesystem/tools | planned present |
| `src/fpl26_agent/validation/checkpoint_lifecycle.py` | P5.5 generation and engine-state coordinator above checkpoint manager and tool sessions | P5.5 | P5.5, P6, P7 | high | checkpoint/tools | planned present; P5.5 seam 2 integrates P5 physopt, hardens loaded-candidate promotion restore including stale RW state after failed/mismatched required reload, reconciles path fallback, and fail-closes reserved RW-current/reload-policy contract surface |
| `src/fpl26_agent/validation/edif_semantics.py` | semantic EDIF canonicalizer | P5 | P5, P6, P7 | high | schema/validation | planned present; exact logical hash uses semantic EDIF canonicalization and preserves interface port declarations/directions |
| `src/fpl26_agent/validation/equivalence.py` | equivalence subsystem | P1 | P4, P5, P5.5, P6, P7 | high | schema/validation | planned present; P5.5 seam 2 supports current-design after EDIF export for lifecycle-proven exact-hash candidates only after a prebuilt before-fingerprint cache hit, with path fallback when lifecycle proof is absent; current P5 physopt/reroute hot path uses recipe-certificate validation, and P6 seam 1 dispatches dedicated clustered-replication certificates for replication actions |
| `src/fpl26_agent/validation/recipe_certificates.py` | recipe-certificate validators | P5 | P5, P6 | high | schema/validation | planned present; validates P5 physical-only physopt/reroute certificates and P6 clustered-replication certificates with distinct schema/digest/sink-partition/variant proof semantics, including exact changed logical/physical object set proof before changed counts/caps are trusted, complete FF-driver boundary-pin proof, LUT INIT/boundary/placement/actual pin-map proof, equivalent-driver structural proof with recomputed semantic digest, and short-cone root/depth/topology/internal-net/clone/property/boundary/input-coverage/placement proof with root-clone driver binding for `replica_map`, selected sink reassignment, output-pin-only internal edge drivers tied to mapped source/replica output-pin evidence, non-identity physical-to-logical pin mappings, exact internal edge net mapping, and internal replica nets disjoint from replica output, original cone, source, and boundary nets |
| `src/fpl26_agent/history/action_history.py` | action-memory store | P8 | P8 | medium | no | planned absent |
| `src/fpl26_agent/history/candidate_store.py` | candidate/result artifact store | P4 | P5, P6, P7, P8 | medium | no | planned present; P4 candidate/equivalence JSON, P5 append-only recipe provenance artifacts, P6 append-only replication certificate artifacts, and P7 append-only movement proof artifacts |
| `src/fpl26_agent/history/regression_log.py` | regression/failure log | P4 | P8 | medium | no | planned present; P4 seam 1 compact JSONL records |
| `src/fpl26_agent/utils/logging.py` | structured logging helpers | P1 | P1 | low | no | planned present |
| `src/fpl26_agent/utils/timing_math.py` | Fmax/timing math helpers | P1 | P1 | low | no | planned present |
| `src/fpl26_agent/utils/json_io.py` | JSON schema IO helpers | P1 | P6 | low | schema | planned present; atomic JSON writes retry transient Windows replace `PermissionError` so late timeline/artifact flushes do not fail a completed run |
| `java/rw_worker/build.gradle` | Java build root | P2 | P2 | medium | Java toolchain | planned present; P2 seam 1 |
| `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java` | persistent worker entry point | P2 | P2, P7 | high | Python↔Java | planned present; P2 seam 1 health/shutdown only; P7 dispatches `detour_move_plan` and bounded `detour_move_apply` through `EditService` |
| `java/rw_worker/src/main/java/com/fpl26/rw/DcpStore.java` | loaded-design ownership | P2 | P2 | high | checkpoint | planned present; P2 seam 2 resident RapidWright `Design` |
| `java/rw_worker/src/main/java/com/fpl26/rw/FeatureService.java` | feature extraction service | P2 | P3 | high | Python↔Java | planned present; P3 worker subset now backed by Vivado contest-path identity plus RapidWright tile/route extraction |
| `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java` | bounded ECO application | P2 | P5, P6, P7 | high | Python↔Java/equiv | planned present; P5 adds selective-reroute candidate-pool validation, route-tree localization, safe local unroute, candidate DCP write, selected branch evidence, candidate-scope rejection counts, and structured no-scope reasons; P6 seam 5 supports FF fanout, LUT clone, equivalent-driver rewire, and bounded multi-cell short-cone plan/apply paths with plan digest checks, embedded plan/request agreement, source-driver proof, full pre-mutation source-net sink recovery, shared region-aware sink partitioning, ECOTools EDIF uniqueness precondition, LUT INIT/actual pin-map/boundary preservation with distinct replica-cell versus replica-net response fields, equivalent-driver exact structural proof, short-cone acyclic topology/internal-net/property/boundary proof with fail-closed boundary-net safety, deterministic planner behavior evidence for short-cone default reachability, post-mutation certificate evidence, and recovery reload identity after failed mutation; P7 routes detour movement plan/apply to `DetourMoveService` |
| `java/rw_worker/src/main/java/com/fpl26/rw/edit/DetourMoveService.java` | P7 detour movement planner/apply primitive | P7 | P7 | high | Python↔Java/RapidWright | planned present; P7 seam 4 validates `detour_move_plan` action params, source checkpoint identity, Vivado contest critical paths, and feature snapshot evidence, requires `DcpStore.requireCurrentForIdentity(...)`, and runs a read-only minimal conservative planner over contest-path detour evidence, supported placed LUT/FF cells, empty-site `PlacementSearch` targets, same-clock-region/fence filters, impacted-net caps, placement bucket evidence, and P7 plan/scope digests; P7 seam 5 adds bounded `detour_move_apply` that revalidates source identity, plan digest/scope digest, request/plan contract, original placement, target legality, incident-net coverage, and repair-scope subset before mutation, unroutes only declared impacted nets, moves one existing cell through RapidWright placement APIs, writes the candidate DCP, returns changed objects/repair scope/schema-shaped movement proof, and reloads the source checkpoint after mutation failures |
| `java/rw_worker/src/main/java/com/fpl26/rw/GeometryService.java` | site search/region scoring | P2 | P3, P7 | high | Python↔Java | planned present; P3 analysis-only support data from critical-path geometry and fabric/site resources |
| `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java` | contest-path physical support extraction | P3 | P3 | medium | Python↔Java | planned present; P3 repeated-object, high-fanout, explicit-branch routed-detour, and tile support around Vivado contest paths |
| `java/rw_worker/src/main/java/com/fpl26/rw/edit/LogicalNetIndex.java` | reusable RW logical-net index for topology tactics | P6 | P6 | medium | RapidWright/internal | planned present; indexes logical output drivers by net, logical sink pins by net, supported LUT output-pin mapping, and multi-driver ambiguity evidence so short-cone discovery avoids repeated full-design scans |
| `java/rw_worker/src/main/java/com/fpl26/rw/edit/BoundaryProof.java` | shared structured boundary reconnect proof model for FF/LUT/short-cone planning | P6 | P6 | medium | RapidWright/internal | planned present; converts bounded boundary evidence into machine-readable route-class, repairability, site-local reproducibility, BEL pin compatibility, site-wire conflict, confidence, and rejection fields; proof is functional planner evidence only and is not TimingModel, RWRoute, certificate, or Vivado signoff truth |
| `java/rw_worker/src/main/java/com/fpl26/rw/edit/LoadReliefPathImpact.java` | shared branch-level load-relief path-impact proof for FF/LUT/short-cone scoring | P6 | P6 | medium | RapidWright/internal | planned present; emits `LoadReliefProof` evidence for critical-sink movement and strict geometric load relief with original/retained/moved fanout, route/span proxies, branch outlier score, thresholds, boundary-proof status, exact rejection reason, and soft flags; proof only admits structurally plausible candidates for TimingModel/ranking and is not timing, certificate, RWRoute, or Vivado signoff truth |
| `java/rw_worker/src/main/java/com/fpl26/rw/edit/PlacementSearch.java` | shared placement target search and index helpers | P6 | P6, P7 | medium | RapidWright/internal | planned present; hosts FF placement indexing plus the LUT per-source clock-region placement index so `lut_cell_replication_v1` no longer scans all device sites for every partition/alternative lookup while preserving compatibility and `only_use_empty_sites`; target ordering is now deterministic by distance, BEL-local placement quality evidence, then placement key; placement target evidence now uses structured legality buckets for occupied BELs, incompatible BELs, site-wire conflicts, FF control-set mismatches, clock-region mismatches, boundary-route cost, RapidWright legality failures, and legal empty/occupied-site targets, with streaming aggregate counts and capped rejected samples |
| `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java` | shared cross-tactic replication candidate envelope and ranker | P6 | P6 | medium | RapidWright/internal | planned present; wraps FF, LUT, short-cone, and neutral equivalent-driver candidates after tactic-local generation so mixed clustered replication selects the best ranked legal candidate instead of fixed FF/equivalent/short-cone/LUT priority, while forced one-tactic calls still route through the same selector; candidate summaries expose BEL-local placement quality evidence, structured placement bucket evidence, structured boundary proof evidence, branch-level load-relief proof evidence, diversity-aware TimingModel allocation evidence, and FF local timing-rank evidence; cross-tactic rank floors are diagnostic ordering evidence and do not hard-prune otherwise structurally legal FF/LUT/short-cone candidates; when equivalent-driver is rank leader and post-rewire sandbox is enabled, complete sandbox evidence is mandatory for rank confidence, with incomplete/unavailable sandbox evidence pruning equivalent-driver candidates before reranking remaining tactics |
| `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfDriverFanoutReplication.java` | FF clone candidate generation and apply-plan selection | P6 | P6 | medium | RapidWright/internal | planned present; exact recovered fanout below 2 remains a hard precondition, while fanout below the configured green threshold but at or above `ff_model_eligible_min_fanout` can proceed as TimingModel-ranked evidence without weakening sink recovery, FF boundary proof, placement legality, or certificate checks; FF local TimingModel ranking uses effective timing value before completeness with planner-score fallback evidence, and emits `ReplicationCandidateEnvelope` objects for shared cross-tactic ranking while preserving forced FF selection |
| `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfReplicationScoring.java` | FF clone scoring/admission and TimingModel evidence | P6 | P6 | medium | RapidWright/internal | planned present; emits FF admission-tier evidence, blends geometry with BEL-local placement quality, uses shared branch-level `LoadReliefProof` so critical-sink-retained FF moves are `MODEL_ELIGIBLE` only with strict fanout/span/outlier/boundary proof, treats low-fanout and clean large-fanout benefit concerns as soft scoring flags under default `timing_prune_only`, and keeps hard rejection for missing path-impact proof plus exact source/sink/structured-boundary/placement safety failures |
| `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutReplicationScoring.java` | LUT clone candidate scoring/admission and TimingModel evidence | P6 | P6 | medium | RapidWright/internal | planned present; hard rejects only proof/safety failures or missing path-impact proof, requires every used LUT input to carry repairable/reproducible structured boundary proof, uses shared branch-level `LoadReliefProof` so non-critical LUT branch moves require strict fanout/span/outlier/boundary proof before TimingModel eligibility, blends geometry with BEL-local placement quality, while clean benefit concerns such as small moved groups, boundary-cost dominance, high replica overhead, and borderline geometry are emitted as `soft_scoring_flags` with `planner_admission_tier=MODEL_ELIGIBLE` so bounded pre-apply TimingModel ranking can decide whether a legal LUT clone deserves a Vivado attempt |
| `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutCellReplicationPlanner.java` | ranked LUT clone candidate selection | P6 | P6 | medium | RapidWright/internal | planned present; preserves tactic-local LUT geometry/TimingModel ranking and forced LUT behavior, then emits `ReplicationCandidateEnvelope` objects with cross-tactic rank evidence so mixed mode can compare LUT clones against FF and short-cone candidates |
| `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeSourceClassifier.java` | conservative short-cone source classifier | P6 | P6 | medium | RapidWright/internal | planned present; classifies data/control/protocol/state/reset-like short-cone roots from source names, sink mixes, cone names, and net-safety flags before short-cone planning can admit mutation |
| `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeBoundaryPlanner.java` | short-cone boundary-input admission evidence | P6 | P6 | medium | RapidWright/internal | planned present; records one structured proof row per external cone boundary input net with physical/logical driver, site-pin/PIP, NetSafety, safe-repair, route class, repairability, site-wire/BEL compatibility diagnostics, and TimingModel planner-hook fields marked not signoff truth |
| `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplicationScoring.java` | short-cone rank score and TimingModel planner evidence | P6 | P6 | medium | RapidWright/internal | planned present; scores topology, sink movement, cone overhead, boundary cost, geometry plus BEL-local placement quality, geometry slack, source risk, wraps shared no-mutation TimingModel evidence for comparative pre-Vivado ranking only, emits short-cone-specific hard rejection reasons for proof/safety/path-impact failures, uses shared branch-level `LoadReliefProof` for strict non-critical branch admission, and turns clean benefit concerns into `short_cone_soft_scoring_flags`/admission-tier evidence under the default `timing_prune_only` mode |
| `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplicationPlanner.java` | ranked short-cone candidate selection | P6 | P6 | medium | RapidWright/internal | planned present; ranks accepted short-cone candidates, bounds TimingModel calls by `timing_estimate_max_candidates`, optionally reorders complete timing-estimated candidates, records incomplete estimates without pruning, reports search summaries plus timing-pruned candidate samples through planner diagnostics, and emits `ReplicationCandidateEnvelope` objects so one-cell short-cone and LUT candidates can compete in mixed mode |
| `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplication.java` | controlled short-cone topology mutation and proof | P6 | P6 | high | RapidWright/internal/equiv | planned present; applies one or more selected cone copies by cloning every cone LUT per `replica_i`, preserving INIT and physical-to-logical pin mapping, creating unique internal and root-output nets, exact planned placements, atomic sink-group moves, and strict post-apply proof for per-copy clone maps, internal-net maps, root-output driver/net maps, boundary preservation, changed objects, and original-plus-copy sink repartition |
| `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimateService.java` | shared RapidWright TimingModel estimate helper for driver-split artifacts | P6 | P6 | medium | RapidWright/internal | planned present; comparative pre-apply ranking helper that caches built device-level `TimingModel` by part/device identity, uses detached timing-only site/pin objects for hypothetical replica targets, records pre-apply baseline status, does not cache design-level timing graphs/managers, emits `model_status`, and feeds bounded FF/LUT/short-cone `planner_score_components` evidence plus optional secondary candidate ordering without changing geometry scores, certificate, equivalence, or signoff paths |
| `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimateModels.java` | tactic-neutral timing-estimate request/result artifact models | P6 | P6 | medium | no | planned present; carries `DriverSplitTimingRequest`, `DriverSplitTimingEstimate`, per-sink/per-net records, unresolved pin/net counts, comparative/not-signoff timing-model scope, and explicit `pre_apply_planning`/not-post-route-signoff/baseline-status evidence |
| `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimatePruning.java` | calibrated TimingModel pruning/rank-penalty helper | P6 | P6 | medium | no | planned present; complete-estimate-only planner-budget pruning gated by `timing_estimate_use_for_pruning` and `timing_estimate_pruning_mode` (`strong_only`, `boundary_hard`, `score_only`), with boundary/no-marginal TimingModel concerns emitted as `rw_timing_rank_penalty_*` under the default policy while retaining explicit approximate/not-signoff/pre-apply baseline evidence |
| `java/rw_worker/src/main/java/com/fpl26/rw/CheckpointService.java` | scratch writes and reloads | P2 | P2 | high | checkpoint | planned present; P2 seam 2 load/write/reload/clone facade |
| `java/rw_worker/src/main/java/com/fpl26/rw/dto/FeatureRequest.java` | feature request DTO | P2 | P2 | high | DTO/schema | planned present; P2 seam 4 shell |
| `java/rw_worker/src/main/java/com/fpl26/rw/dto/FeatureResponse.java` | feature response DTO | P2 | P3 | high | DTO/schema | planned present; P3 worker subset includes critical-path evidence count/source |
| `java/rw_worker/src/main/java/com/fpl26/rw/dto/EditRequest.java` | edit request DTO | P2 | P6, P7 | high | DTO/schema | planned present; P2 seam 4 shell |
| `java/rw_worker/src/main/java/com/fpl26/rw/dto/EditResponse.java` | edit response DTO | P2 | P6, P7 | high | DTO/schema | planned present; P2 seam 4 shell |
| `java/rw_worker/src/main/java/com/fpl26/rw/dto/PlacementCandidate.java` | movement candidate DTO | P2 | P7 | medium | DTO | planned present; P2 seam 4 shell |
| `tcl/contest_clock.tcl` | contest-clock metric and critical-path query helper | P1 | P1, P3 | high | Python↔Tcl | planned present; P3 adds bounded top contest-path export and hard-fails if branch pins cannot be aligned one-to-one with nets |
| `tcl/fast_gate.tcl` | quick legality/timing helper | P1 | P1 | high | Python↔Tcl | planned present |
| `tcl/promotion_gate.tcl` | final promotion helper | P4 | P4 | high | Python↔Tcl | planned absent |
| `tcl/physopt_presets.tcl` | physopt/clock preset wrapper | P5 | P10 | high | Python↔Tcl | planned present; P5 hardening exposes named scoped physopt modes only, exact path-group resolution, and no retime/force-replication/clock options |
| `tcl/route_repair.tcl` | route repair wrapper | P5 | P5 | high | Python↔Tcl | planned present; P5 hybrid reroute exposes bounded net-scoped `targeted_nets_auto_delay` and `targeted_nets_delay` repair only, with exact object filtering, immediate route-clean validation, and no unroute/global fallback |
| `tests/unit/` | unit tests | P1 | P1–P10 | medium | no | planned present |
| `tests/integration/` | integration tests | P1 | P1–P10 | medium | multi-boundary | planned present |
| `tests/golden/` | golden/schema/fingerprint tests | P1 | P4–P10 | medium | schema/validation | planned present for P1 candidate schema coverage |
| `tests/benchmarks/` | benchmark qualification | P8 | P8–P10 | high | benchmark/runtime | planned absent |

## High-risk files from the start
These files should be treated as review-trigger files once they exist:

- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/sessions/vivado_session.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `src/fpl26_agent/validation/checkpoint_manager.py`
- `src/fpl26_agent/validation/checkpoint_lifecycle.py`
- `src/fpl26_agent/validation/equivalence.py`
- `src/fpl26_agent/validation/promotion_gate.py`
- `src/fpl26_agent/types.py`
- `schemas/*.json`
- `java/rw_worker/.../RwWorkerServer.java`
- `java/rw_worker/.../EditService.java`
- `tcl/*.tcl`
- `configs/default.yaml`
- `configs/public_benchmarks.yaml`
- `configs/action_presets.yaml`

## Refresh rules
Refresh this map when:

- a phase finishes,
- a planned file first appears,
- a new unexpected file appears,
- a file moves or is renamed,
- a schema or DTO changes,
- a worktree is abandoned and restarted after scope drift,
- benchmark qualification adds or removes tests,
- a later-phase dependency is discovered unexpectedly.
