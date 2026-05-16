# dependency_map.md

## Purpose
This file lists the risky seams and dependency edges that matter for implementation and review. It is not a call graph. It is a boundary map for where bugs are expensive, silent, or likely to cause architectural drift.

## Risk classes
- **Critical** — promotion, rollback, equivalence, schema, or external-tool misuse can invalidate correctness
- **High** — cross-language or cross-process boundary with moderate chance of silent mismatch
- **Medium** — stable internal seam that still needs regression coverage
- **Low** — mostly local implementation detail

## Primary architecture flow
```text
CLI / config
    ↓
Python controller
    ├── VivadoSession ── Tcl helpers ── Vivado (authoritative timing + legality + signoff)
    ├── RWWorkerClient ── Java worker ── RapidWright (warm physical model + bounded edits)
    ├── Features / Policy / Recipes
    ├── Validation / Equivalence / CheckpointManager
    └── History / Logging / Artifact paths
```

## Highest-risk seams
### 1. Python controller → Vivado session → Tcl → Vivado
- **Risk:** Critical
- **Why risky:** this seam owns authoritative contest-clock measurement, route legality, hold/pulse checks, repair flow, and final promotion truth
- **Common failure modes:**
  - contest-clock query accidentally replaced with generic worst-path logic
  - Tcl helper returns a different shape than Python expects
  - subprocess lifecycle issues cause stale or partial tool state
  - repair or validation accidentally runs on the wrong checkpoint
- **Review trigger:** always use separate review when this seam changes materially

### 2. Python controller → RW worker client → Java worker DTOs
- **Risk:** Critical
- **Why risky:** this seam owns warm physical state, feature extraction requests, and edit plans/results
- **Common failure modes:**
  - DTO drift between Python and Java
  - stale worker state after promotion or rollback
  - scratch/best ownership ambiguity
  - edit result omits changed-object scope needed for validation or logging
- **Review trigger:** separate review required for DTO or worker-surface changes

### P2 seam 1 concrete worker lifecycle boundary
- **Risk:** High
- **Current surface:** `RWWorkerClient` starts `RwWorkerServer` as a long-lived local Java process and exchanges one JSON object per line over stdin/stdout.
- **Current methods:** `health` and `shutdown` only.
- **Explicitly absent:** DCP load/write/reload, feature extraction, edit planning, checkpoint fingerprints, and DTO mirrors.
- **Common failure modes:** worker stdout polluted by logs, process exit hidden as timeout, response ID mismatch ignored, or future calls added without updating `interface_inventory.md`.

### P2 seam 2 concrete checkpoint I/O boundary
- **Risk:** High
- **Current surface:** `RWWorkerClient` calls `load_current`, `write_current`, `reload_from`, and `clone_to_scratch` on the persistent Java worker.
- **Current backend:** `DcpStore` keeps a resident RapidWright `Design` loaded with `Design.readCheckpoint(Path)` and writes via `Design.writeCheckpoint(Path)`.
- **Explicitly absent:** Vivado/RapidWright synchronized rollback, checkpoint identity fingerprinting, feature extraction, edit planning, and promotion decisions.
- **Common failure modes:** writing without a loaded checkpoint, path normalization drift between Python and Java, missing RapidWright jar on the worker classpath, RapidWright support-data writes escaping configured scratch/env roots, confusing worker state with canonical `official_output.dcp`, or treating byte-count metadata as a signoff fingerprint.

### P2 seam 3 synchronized reload boundary
- **Risk:** Critical
- **Current surface:** `CheckpointManager.reload_engines(...)`, `promote(..., rw_worker=...)`, and `rollback(..., rw_worker=...)` force Vivado and the RW worker to reload the same `official_output.dcp`.
- **Identity check:** Python computes `{path, byte_count, sha256}` from disk; RW worker responses must match `byte_count` and `sha256`.
- **Explicitly absent:** promotion gate, equivalence gate, recipe execution, and Vivado-side file fingerprint reporting.
- **Common failure modes:** reloading only one engine, continuing after RW identity mismatch, treating SHA-256 as logical equivalence, or allowing rejected scratch state to remain resident in RW memory.

### P5.5 checkpoint lifecycle coordinator boundary
- **Risk:** Critical
- **Current surface:** `CheckpointLifecycle` tracks durable best identity, run-local generation ID, per-engine roles, saved candidate handles, and recipe engine contracts above the literal Vivado/RapidWright session methods.
- **Identity check:** lifecycle may use byte identity plus explicit state provenance to decide that a higher-level caller can avoid an open/reload. It must not change `VivadoSession.open_checkpoint(...)` or `RWWorkerClient.reload_from(...)` into smart-open methods, and checkpoint SHA-256 remains a stale-state/file identity guard rather than logical equivalence.
- **Current coverage:** unit tests prove initial working-best load opens/reloads the working copy once, Vivado-only physopt rejection reloads only Vivado, hybrid reroute rejection restores both dirty engines, loaded Vivado promotion skips Vivado reload while reloading RW once, failed or mismatched post-promotion RW reload leaves RW stale for required rejection restore, lifecycle-present path fallback reconciles successful rollback/promotion to clean best and marks unknown on reload mismatch, inconsistent saved-candidate source/output pairs fail closed before loaded-candidate proof, unsupported future RW-current/reload-policy contract fields fail closed, current-design exact-hash fails closed without a prebuilt before fingerprint, loaded-candidate gate dispatch, and unknown/stale state blocking feature/action readiness. P5 physopt and selective-reroute integration tests count or assert lifecycle behavior through no-gain rejection, promotion, fast-gate failure, exact-hash failure, post-promotion feature extraction, pre-gate cleanup, promoted-persistence failure, and controller-side logical fingerprint prebuild before mutation.
- **Explicitly absent:** Java lifecycle authority, RW-current candidate promotion, and clean-reload-before-execution policy.
- **Common failure modes:** treating same bytes at a different path as proof of current tool state, selecting another action while an engine is dirty/stale/unknown, losing the clean-best restore path after a saved candidate, marking Vivado clean best after promotion without verifying the official copy, leaving RW on an old generation after a Vivado-sourced promotion, restoring lifecycle metadata to `clean_best` after an attempted RW reload failed, failing to reconcile path fallback while lifecycle is present, or relying on reserved future contract flags as implemented behavior.

### 3. Python dataclasses ↔ JSON schemas ↔ Java DTO mirrors
- **Risk:** Critical
- **Why risky:** multiple representations of the same contract exist by design
- **Common failure modes:**
  - enum mismatch
  - optionality mismatch
  - schema updated without dataclass/DTO update
  - field renamed in one layer only
- **Review trigger:** separate review required

### P2 seam 4 DTO shell boundary
- **Risk:** High
- **Current surface:** Python DTO shells in `types.py` mirror Java DTO classes under `java/rw_worker/.../dto`.
- **Current fields:** checkpoint identity, feature request/response shell, edit request/response shell, and placement candidate shell only.
- **Explicitly absent:** feature snapshot schema, policy schema, action catalog parameters, recipe certificates, and rich geometry output.
- **Common failure modes:** adding Phase 3 feature semantics early, schema version drift, or changing Java field names without Python mirror tests.

### P4 seam 1 candidate/equivalence result boundary
- **Risk:** Critical
- **Current surface:** `CandidateResult` in `types.py` mirrors `schemas/candidate_result.schema.json`; `EquivalenceResult` in `types.py` mirrors `schemas/equivalence_result.schema.json`.
- **Current fields:** candidate attempts carry action identity, params, scratch/official paths, before/after contest metrics, deltas, fast-gate evidence, promotion/rejection provenance, and equivalence summary fields. Equivalence results carry mode, verdict, artifact path, stable reason code, exact-hash fingerprint IDs when applicable, and recipe-certificate path/status when applicable.
- **Artifact convention:** candidate records and `regressions.jsonl` live under `artifacts/runs/<benchmark_id>/<run_id>/`; equivalence evidence lives under `artifacts/equivalence/<benchmark_id>/<run_id>/`.
- **Explicitly absent:** fast gate, promotion gate, controller loop execution, and P8 history stop rules.
- **Common failure modes:** schema/dataclass drift, treating missing equivalence as pass, overwriting earlier candidate evidence, or letting regression history make admission decisions before P8.

### P4 seam 2 logical fingerprint/equivalence boundary
- **Risk:** Critical
- **Current surface:** `validation/equivalence.py` compares `EXACT_LOGICAL_HASH` by asking Vivado to export logical EDIF from explicit before/after checkpoint paths, or from the current Vivado design for lifecycle-proven P5.5 candidates, canonicalizing EDIF semantics through `validation/edif_semantics.py`, and comparing `logical-edif-sha256:<sha256>` identifiers.
- **Vivado coupling:** `VivadoSession.write_logical_edif(...)` opens the requested checkpoint and calls `write_edif -force -security_mode all` into the equivalence artifact directory. This is a read/export path for equivalence evidence, not a promotion or recipe path. The wrapper catches `close_design`, `open_checkpoint`, and `write_edif` failures in Tcl and raises in Python unless a bounded success record is emitted.
- **Artifacts:** each comparison records raw EDIF, canonical EDIF, method ID `vivado_write_edif_logical_semantic_v3`, before/after fingerprints, verdict, and stable reason code under the configured equivalence evidence root.
- **Official-cache guard:** `OfficialLogicalFingerprintCache` can reuse only the current official checkpoint's logical fingerprint when `fingerprint_checkpoint(...)` identity `{path, byte_count, sha256}` matches and the cached raw/canonical EDIF evidence still exists. The identity is a stale-cache guard only; logical equivalence remains the before/after EDIF-derived hash comparison. Path-based scratch candidates are exported from disk; lifecycle-proven P5.5 candidates may export the after EDIF from the current Vivado design only after a prebuilt/cache-hit before fingerprint is available. Missing or stale before-cache evidence fails closed instead of reopening official before current-design after export.
- **Stale-artifact guard:** before each exact-hash comparison starts exporting a label, the expected raw/canonical EDIF files for that rebuilt label are deleted. `build_logical_fingerprint()` also deletes the per-label raw/canonical EDIF files before direct extraction. If export fails or writes nothing, `LogicalFingerprintError` prevents stale artifacts from being hashed or left as misleading unattempted evidence.
- **Certificate mode:** `RECIPE_CERTIFICATE` remains fail-closed for unsupported actions. P5 physical-only certificates validate the recipe provenance for the four P5 physopt/reroute actions. P6 adds a separate clustered-replication certificate schema and validator for the two replication action IDs, and seam 6 wires those certificates into the general lifecycle-backed controller loop.
- **Explicitly absent:** formal topology-changing certificate semantics, promotion decisions, rollback, recipe execution, and any use of checkpoint byte SHA-256 as an equivalence proof.
- **Common failure modes:** hashing checkpoint bytes instead of logical EDIF, stripping LUT/RAM INIT values or interface port semantics, letting missing or stale Vivado/fingerprint evidence pass, allowing unsupported certificates to pass, or relying on physical placement/routing state for a logical equivalence verdict.

### P4 seam 3 fast/promotion gate boundary
- **Risk:** Critical
- **Current surface:** `validation/fast_gate.py` maps `VivadoSession.run_fast_gate()` evidence into stable P4 reason codes, `metrics/promotion_metrics.py` compares authoritative contest-clock `ContestClockMetrics`, and `validation/promotion_gate.py` is the sole P4 accept/reject point for scratch candidates.
- **Promotion sequence:** path-based candidates open the scratch checkpoint in Vivado, while lifecycle-proven candidates may skip that open only when `CheckpointLifecycle` proves Vivado is already on the saved candidate. The gate uses supplied fast-gate evidence only to reject known failures, otherwise runs the current-candidate Vivado fast gate, queries candidate contest-clock metrics, rejects no-gain candidates before equivalence, runs the declared equivalence mode, requires equivalence evidence artifacts when equivalence is required, and promotes only through `CheckpointManager.promote(...)` or `CheckpointLifecycle.promote_saved_candidate(...)`.
- **Rollback coupling:** path-based rejection cleanup calls `CheckpointManager.rollback(...)`, reloading Vivado and the RW worker from `official_output.dcp`. When a lifecycle object is present but loaded-candidate proof is false, successful path-based rollback/promotion reconciles lifecycle to the explicit official reload/promotion; rollback, promotion, or reconciliation failure marks lifecycle unknown and does not return a normal candidate result claiming cleanup success. Lifecycle-proven rejection cleanup marks the candidate rejected and reloads only dirty/stale engines. Path-based promotion calls `CheckpointManager.promote(...)`; loaded-candidate promotion calls `CheckpointLifecycle.promote_saved_candidate(...)`, which overwrites `official_output.dcp`, verifies identity, skips Vivado reload for a proven Vivado-current candidate, and reloads RW once after a Vivado-sourced mutation. If that RW reload raises or reports mismatched identity, lifecycle marks RW stale for the restore checkpoint and no normal candidate result may claim rollback success unless the required restore reload succeeds.
- **Cache coupling:** rejected candidates keep the official logical cache after successful rollback; successful promotions update that cache from promoted candidate exact-hash evidence when safe, otherwise invalidate it. Provided failing fast-gate evidence can reject early, but provided clean evidence does not prove legality in P4 and still requires current-scratch Vivado fast-gate validation before timing, gain, equivalence, promotion, or reload requirements.
- **Artifacts:** candidate records and compact regression records can be persisted through the P4 seam 1 `CandidateStore` and `RegressionLog`; equivalence evidence remains under the configured equivalence artifact directory. A persistence failure after promotion is explicit fatal state: `run_promotion_gate(...)` raises `PromotionPersistenceError` after the official output/lifecycle have advanced and does not return a normal promoted or rejected candidate result.
- **Explicitly absent:** policy/ranking changes, new Tcl promotion helper, DRC expansion beyond the existing fast-gate route/hold/pulse contract, and P8 history decisions.
- **Common failure modes:** promoting no-gain candidates due to sign mistakes, treating fast-gate failure as promotable, accepting a missing equivalence artifact, directly copying to `official_output.dcp` from the gate, skipping scratch opens without lifecycle proof, reloading the wrong engine set after rejection/promotion, leaving lifecycle stale after a safe path-based fallback, or silently continuing after promoted-candidate artifact persistence failed.

### P3 seam 2 worker feature boundary
- **Risk:** Critical
- **Current surface:** `RWWorkerClient.get_feature_snapshot(...)` calls the persistent Java worker method `get_feature_snapshot` through the existing line-delimited JSON transport and sends config-backed `feature_extraction` settings, including route-fragility cutoff, site-headroom margin, and design-scale thresholds, plus Vivado-exported contest critical paths.
- **Current backend:** `FeatureService` validates the requested checkpoint identity against the resident `DcpStore` design and returns the P3 worker-side support data needed to construct `FeatureSnapshot`. `TimingGraphService` uses Vivado contest path identity, Vivado path delay split, and aligned explicit per-net branch source/sink pins as the final critical-path population, then supplies RapidWright repeated-object counts, max repeated-object path dominance, critical hot-net max fanout, mean and max high-fanout sink-separability, official contest-style selected-branch source/sink node-chain detour, selected-branch route tile/PIP evidence, clock-region coordinate span, hard-block route-column/interface crossing, alternate-route richness, and CLB-vs-hard-block endpoint mix; `GeometryService` supplies analysis-only critical-path bounding-box spread, expanded-critical-region CLB/Slice site headroom, coordinate clock-region span, selected-branch hard-block crossing, branch route-pressure congestion, local thin-route pressure, and route-fragility evidence.
- **Current Python assembly:** `features/snapshot.py` combines Vivado `ContestClockMetrics`, fast-gate hold margin, validated worker support data, and deterministic classifier output into a schema-valid `FeatureSnapshot`.
- **Explicitly absent:** policy/ranking, recipe planning, edit application, promotion gating, benchmark overrides, and LLM behavior.
- **Common failure modes:** treating worker features as signoff truth, letting RapidWright global max-delay paths replace Vivado contest paths, silently converting missing critical-path evidence into zeros, accepting any `critical_path_source` other than `vivado_contest_paths`, reintroducing whole-design proxy formulas for critical-path fields, compacting unresolved branch pins and shifting `net_source_pins[i]` / `net_sink_pins[i]` away from `nets[i]`, deriving branch identity from global pin-list order, computing fanout clustering as hottest-net path frequency, average pairwise dispersion, or any out-of-range value instead of normalized physical sink separability, confusing `max_hot_net_fanout` with global design `max_net_fanout`, treating max shared path counts as timing impact rather than dominance signals, treating `critical_region_clb_site_headroom` as Vivado legal-placement proof or as DSP/BRAM/URAM freedom, computing path spread as only max sequential cell-to-cell distance or whole-net multisink PIP footprint instead of selected-branch critical-path bounding-box span, counting unique clock-region names instead of coordinate span, omitting FF/LUT CLB endpoints from endpoint mix, treating endpoint hard-block cells, IO columns, or delay-heavy columns as hard-block route crossings, hard-coding design-scale buckets, site-headroom margin, or route-fragility cutoffs outside typed finite config, computing detour from whole routing-tree PIP count, shortest hop count, corridor fallback, or an arbitrary first sink instead of the contest node-chain tile-distance formula, reducing congestion to site occupancy density or branch overlap only, letting zero-PIP/site-local branches appear fragile solely because alternate routing richness is zero, reducing route fragility to a detour-ratio fraction, counting interior cells in endpoint mix, hiding extractor thresholds in Java, widening `RwWorkerServer` into a generic RPC framework, DTO drift between Python and Java, accepting out-of-range bounded proxy scores, or returning unstable feature data across repeated calls.

### 4. Recipe outputs → validation/equivalence → promotion gate
- **Risk:** Critical
- **Why risky:** this seam decides whether a candidate is promotable
- **Common failure modes:**
  - legal-but-nonequivalent candidate gets promoted
  - physical-only action skips its required equivalence proof
  - topology-changing recipe emits malformed or incomplete certificate
  - promotion gate trusts recipe claims instead of validated evidence
- **Review trigger:** separate review required

### 5. Checkpoint manager ↔ filesystem ↔ both warm tools
- **Risk:** Critical
- **Why risky:** the contest validates the last written output file, and both tools must agree on the current design
- **Common failure modes:**
  - promoted scratch not reloaded in one engine
  - rejected scratch left in memory
  - `official_output.dcp` not updated immediately
  - scratch created from stale source
- **Review trigger:** separate review required

### 6. Policy/action presets ↔ config files
- **Risk:** High
- **Why risky:** action admission, thresholds, LLM guards, and benchmark overrides must remain reproducible and loggable
- **Common failure modes:**
  - threshold hidden in code
  - action preset names drift from recipe or policy enum names
  - benchmark-specific override silently changes general behavior
- **Review trigger:** review recommended when changing action IDs, threshold keys, or override semantics

### P4 seam 4 deterministic action selection boundary
- **Risk:** High
- **Current surface:** `policy/action_catalog.py` builds a deterministic catalog from the scaffold-only P4 validation no-op plus `configs/action_presets.yaml` and known `ActionId` metadata. `policy/rules.py` maps `FeatureSnapshot` plus `PolicyThresholds` to admission decisions. `policy/action_ranker.py` ranks admissions deterministically without side effects. P5 seam 1 adds `ImplementationStatus.IMPLEMENTED` for future real recipe seams while reserving `P4_SCAFFOLD` for scaffold-only entries.
- **P4 executable scope:** only `p4.validation_noop` can be executable, and it is marked `scaffold_only=true` with `required_equivalence_mode=EXACT_LOGICAL_HASH`. It is not added to `ActionId` or `configs/action_presets.yaml`.
- **Action scope:** the four P5 physical-only recipe action IDs are `IMPLEMENTED` after P5 seam 4, the two P6 clustered-replication action IDs are `IMPLEMENTED` after P6 seam 6, and the two P7 detour movement action IDs are `IMPLEMENTED` after P7 seam 7 with exact-hash equivalence. P8/P9/P10 recipe action IDs remain visible but `implementation_status=NOT_IMPLEMENTED` by default; they are non-executable even when their feature predicates match. A real action using `P4_SCAFFOLD` instead of `IMPLEMENTED` is blocked with `p4_scaffold_status_reserved`. `clockopt.once` has a distinct `clockopt_blocked_until_p10` reason before P10.
- **Config contract:** seam 4 adds no new thresholds. Rules and ranker consume the existing typed `PolicyThresholds`; action presets remain declarative metadata only.
- **Explicitly absent from policy admission/ranking:** recipe execution mechanics, promotion decisions, policy request/response schemas, LLM calls, bandit/history learning, and benchmark-specific policy branches. Controller loop integration consumes policy results but remains owned by `controller.py`.
- **Common failure modes:** treating blocked future actions as executable, admitting `clockopt.once` before P10, marking real recipes as `P4_SCAFFOLD`, adding hidden thresholds to ranker code, or letting compact history become P8 stop-rule behavior.

### P5 seam 1 recipe base boundary
- **Risk:** Medium
- **Current surface:** `recipes/base.py` defines internal request/result/provenance dataclasses and stable scope digests for P5 physical-only recipe attempts.
- **Equivalence scope:** P5 base objects require `RECIPE_CERTIFICATE` via `P5_PHYSICAL_ONLY_EQUIVALENCE`; topology-changing certificate shape remains P6-owned.
- **P5 seam 2 extension:** `schemas/recipe_provenance.schema.json` and `CandidateStore.write_recipe_provenance(...)` now validate/write physical-only recipe provenance artifacts before promotion-gate evaluation and return the exact append-only artifact path retained by the controller.
- **P5 seam 3 extension:** `recipes/selective_reroute.py` creates provenance-ready route scope data and stable scope digests from structured Vivado contest paths.
- **P5 seam 4 extension:** `SelectiveRerouteRecipe.execute(...)` runs the bounded Vivado route helper, saves a candidate, writes schema-backed provenance through the controller, and hands the saved Vivado-current candidate to the promotion gate through the P5.5 lifecycle path.
- **Explicitly absent at seam 1:** Java edit behavior, topology-changing certificates, and P8 history/bandit behavior. Current P5 selective-reroute Java route-damage behavior is documented in the hybrid reroute boundary below.
- **Common failure modes:** hiding large scope evidence in candidate params, accepting non-physical equivalence in P5 recipe results, or treating scope digest as proof of equivalence.

### P5 seam 2 physopt recipe and Tcl boundary
- **Risk:** High
- **Current surface:** `recipes/physopt_portfolio.py`, `VivadoSession.run_physopt_preset(...)`, and `tcl/physopt_presets.tcl` execute only `physopt.runtime` and `physopt.explore`. P5 hardening now exposes only contest-path-group scoped `phys_opt_design -routing_opt -path_groups <contest_group>` and `phys_opt_design -placement_opt -routing_opt -path_groups <contest_group>`; legacy broad directive modes are not part of the active optimizer.
- **Catalog scope:** the two physopt entries are `IMPLEMENTED` in the default catalog. Seam 4 also marks the two selective-reroute entries implemented; P6 seam 6 marks the clustered small/medium entries implemented; P7 seam 7 marks detour movement entries implemented for phase-7 runs. Later-phase actions remain non-executable in phase-5 controller runs.
- **Checkpoint coupling:** path-based physopt/fallback still opens and saves scratch through checked `VivadoSession.open_checkpoint(...)` / `save_checkpoint(...)` wrappers. The P5.5 optimized controller path loads `working_best_0.dcp` once, marks Vivado dirty, runs physopt on the current loaded design with `open_checkpoint_before_execution=False`, saves the current design to `scratch_<iteration>.dcp`, records the saved candidate in `CheckpointLifecycle`, and keeps `run_promotion_gate(...)` as the only promotion/rejection decision point.
- **Vivado checkpoint command contract:** `open_checkpoint` and `write_checkpoint -force` run inside bounded Tcl `catch` wrappers and require explicit `FPL26_CHECKPOINT` success records, preventing marker-only transport success from hiding tool command failure. `VivadoSession.open_checkpoint(...)` first checks `current_design` and closes any existing design through a checked `close_design` step before opening the explicit path. Checkpoint and EDIF status record values are encoded by Tcl helper code rather than interpolating raw paths/messages inside double-quoted `puts` strings, and Tcl command words reject braces/newlines instead of generating malformed Tcl.
- **Pre-gate cleanup:** if recipe provenance writing or request setup fails after a lifecycle-managed physopt mutation, the controller marks the candidate rejected, restores only dirty/stale engines, and attempts scratch discard before re-raising. For Vivado-only physopt this reloads Vivado from working best and does not reload RW when RW is still clean best. Once `run_promotion_gate(...)` is called, the gate owns cleanup.
- **Selector scope:** normal P5 selection dispatches implemented physopt and selective-reroute entries. Unsupported executable entries such as `p4.validation_noop` are ignored by selection and guarded by a fail-closed unsupported-action check.
- **Timeout/provenance coupling:** normalized physopt params include explicit `timeout_sec` from `configs/action_presets.yaml` estimated runtimes, including `physopt.explore=420`, plus `physopt_mode` and `path_group`, so the wrapper does not silently inherit the 300-second session default and provenance records the exact scoped option set.
- **Common failure modes:** adding arbitrary Tcl options, admitting specialist clock/retime/replication behavior, writing official output outside `CheckpointManager`, skipping P5 physical-only certificate validation, or retrying the same failed action/scope key.

### P5 single-run resource plan and Vivado thread-budget boundary
- **Risk:** High
- **Current surface:** `configs/default.yaml` exposes `resources.logical_cores`, `resources.reserve_cores`, and `vivado.max_threads`; `src/fpl26_agent/resources.py` resolves them into one deterministic `ResourcePlan`; `VivadoSession.start()` applies `set_param general.maxThreads <N>` once after the ready marker and records Vivado's accepted value.
- **Explicitly absent:** multi-job benchmark execution, candidate parallelism, OS process affinity, RapidWright compute-thread pools, and per-physopt command thread options.
- **Common failure modes:** treating `auto` as a Vivado-side default instead of optimizer-side resolution, failing to log Vivado's actual accepted thread count, silently oversubscribing explicit thread counts beyond visible cores, or widening the seam into scheduler/parallel-run behavior.
- **Review trigger:** review recommended when changing config keys, startup Tcl, or benchmark resource artifact shape.

### P5 hybrid selective reroute planning, RW damage, Vivado repair boundary
- **Risk:** High
- **Current surface:** `recipes/selective_reroute.py`, `RWWorkerClient.localize_and_unroute_selective_reroute(...)`, Java `EditService.selectiveRerouteLocalizeUnroute(...)`, `VivadoSession.run_route_repair(...)`, `tcl/route_repair.tcl`, and `controller.run_control_loop(...)` implement the hybrid reroute path: Vivado timing evidence ranks a bounded branch candidate pool, RapidWright validates candidates against the actual routed DCP and selects the final route scope, RapidWright locally damages the physical route tree and writes the candidate DCP, Vivado reloads that candidate and performs bounded repair, then the existing fast gate, contest-clock Fmax, P5 recipe certificate, and promotion gate decide acceptance. `run_phase5_control_loop(...)` remains only a compatibility delegate.
- **Identity gates:** lifecycle passes the proven source checkpoint identity to RW; Java validates loaded path, byte count, and SHA-256 before any branch resolution or route mutation. Python accepts only the requested scratch candidate path and validates returned candidate byte identity before Vivado opens it.
- **Catalog scope:** reroute entries are `IMPLEMENTED` at phase 5 after seam 4. P6 clustered replication entries are implemented in seam 6. P7 detour movement entries are implemented in seam 7 but remain blocked in phase-5 controller runs by their implementation phase; P10 recipe families remain blocked by implementation phase/status.
- **Scope source:** planning consumes structured `ContestCriticalPath` objects with aligned branch nets and source/sink pins, path/branch indexes, slack/delay fields, path group, and available checkpoint identity. It does not parse free-form timing reports or use RapidWright timing as signoff truth.
- **Scope bounds:** `reroute.hot_branch` is bounded by `max_branches`; `reroute.shared_subpath` is bounded by `max_branches` and `max_subpaths`. Python planning emits evidence only, not executable Vivado net/pin mutation scope. The candidate pool is also capped by `max_candidate_branches`; RapidWright rejects invalid/site-local/control/duplicate candidates and reports `candidate_scope` counts before selecting up to `max_branches`. Empty, unresolved, clock/static, site-local-only, and weak-hold-margin scopes fail before mutation; RW localization returns stable no-scope reasons for unresolved, ambiguous, fixed-route, site-local, control-fanout, clock/static, and route-localization failures.
- **Shared-subpath semantics:** repeated net name alone is no longer a shared-subpath trigger. The planner requires repeated physical evidence such as repeated selected sink pins; high-fanout distinct-sink evidence is logged as a later P6 replication candidate and skipped in P5.
- **Provenance schema:** `schemas/recipe_provenance.schema.json` conditionally requires selective-reroute evidence for reroute action IDs, including damage/repair mode, timeout, selected branch evidence, timing-evidence net/sink names, route signatures, source checkpoint identity, reason tags, RW localization/damage details, and RW `candidate_scope` evidence for mutated candidates. The same provenance artifact is the P5 physical-only certificate payload.
- **Tcl repair command contract:** `tcl/route_repair.tcl` exposes only named net repair modes (`targeted_nets_delay`, `targeted_nets_auto_delay`). Normal `repair_mode:auto` defaults to one-net-at-a-time `targeted_nets_delay`; explicit `targeted_nets_auto_delay` remains an opt-in bounded net-set mode. Tcl resolves supplied names by glob-escaped candidate lookup plus exact `get_property NAME` filtering, runs only repair route commands on the RW-damaged candidate, immediately checks whole-design route cleanliness, emits `FPL26_ROUTE_REPAIR` or `FPL26_ROUTE_REPAIR_ERROR`, and exposes no unroute, pin repair, global reroute, preserve fallback, arbitrary Tcl, or directive.
- **Lifecycle/promotion coupling:** reroute mutates both engines. RW becomes current on the DCP it writes, Vivado must explicitly open that candidate before repair/signoff, and RW is stale after Vivado repair until rejected/restored or promoted/reloaded. The controller uses the hybrid lifecycle contract, records the repaired Vivado-current candidate, restores dirty/stale engines on rejection, and all acceptance decisions remain in `run_promotion_gate(...)` with P5 recipe-certificate equivalence.
- **No-repeat coupling:** same-run suppression uses `(action_id, normalized_params, scope_digest)`, so one failed bounded scope for a reroute action does not block a different scope for the same action ID.
- **Common failure modes:** reverting to Vivado pin-string unroute as the mutation primitive, broadening a selected branch into global reroute, treating timing evidence as physical route proof without RW localization, classifying unresolved physical scope as `reroute_tool_failed`, treating scope digest as legality/equivalence proof, hiding RW route damage only in free-form logs, suppressing future P6 candidates because P5 reroute failed, or continuing after cleanup/reload failure.

### P6 clustered replication planning and worker DTO boundary
- **Risk:** High
- **Current surface:** `recipes/clustered_replication.py`, `RWWorkerClient.plan_clustered_replication(...)`, `RWWorkerClient.apply_clustered_replication(...)`, Java `EditService.clusteredReplicationPlan(...)`, Java `EditService.clusteredReplicationApply(...)`, and `configs/action_presets.yaml` define the P6 plan/apply contract. Seam 6 adds `ClusteredReplicationRecipe.execute_planned(...)` so the controller can preplan a scope, compute same-run no-repeat keys before mutation, apply that exact plan through the worker, and leave lifecycle/promotion cleanup to the general loop. Real client-side apply validation failures preserve stable evidence: candidate checkpoint path/identity/byte-count/SHA failures use `candidate_checkpoint_identity_mismatch`, while malformed success/certificate responses use `rw_replication_apply_response_invalid`.
- **Identity gates:** source checkpoint identity is required before Python sends a request, Python apply compares the embedded plan source/action/params/caps to the top-level request, and Java validates both the embedded plan contract and the resident RW design path, byte count, and SHA-256 before apply mutation. Identity mismatch returns `rapidwright_checkpoint_identity_mismatch`; embedded plan/request mismatches return `replication_plan_contract_mismatch`.
- **Timing-estimate ranking/pruning surface:** Java `TimingEstimateService` and `TimingEstimateModels` provide a shared no-mutation driver-split estimate API backed by RapidWright `TimingModel`. FF/LUT/short-cone/equivalent-driver candidates first enter the shared cross-tactic envelope ranker with tactic-local geometry/admission evidence; the global TimingModel budget is then allocated by `diversity_global_tactic_source_fill_v1`: preserve top global candidates, satisfy per-tactic quota with source/scope deduplication, and fill any remaining budget by rank. Allocation evidence records requested candidates per tactic, skipped duplicate source/scope count, selected pre-timing ranks, and detailed selected rank rows. Timing estimates still record `geometry_rank`, `rw_timing_rank`, `final_selected_rank`, `rw_timing_candidate_ordering_score`, and `rw_timing_*` evidence in `planner_score_components`, and the timing ordering score is used only when `timing_estimate_use_for_ranking` is true. The shared cross-tactic ranker and FF tactic-local ranker use effective timing value before completeness: useful `rw_timing_candidate_ordering_score` wins when available, incomplete/unavailable evidence falls back to planner score with the configured confidence penalty, and completeness is confidence/tie-break evidence rather than the primary sort key. `TimingEstimatePruning` may hard-prune only complete estimates according to `timing_estimate_pruning_mode`: default `strong_only` prunes strongly unfavorable estimates, `boundary_hard` also hard-prunes boundary/no-marginal TimingModel concerns, and `score_only` emits rank penalties without pruning. Boundary-cost and no-marginal-benefit concerns now emit `rw_timing_rank_penalty_reason`/`rw_timing_rank_penalty_score` under default policy, and hard-pruned candidates still emit explicit `rw_timing_estimate_*` rejection reasons, thresholds, unresolved counts, and approximate/not-signoff messages. Device-level `TimingModel` instances are built and cached by part/device identity, design-level `TimingManager`/`TimingGraph` state is not cached, candidate replica/boundary timing pins are synthesized only on detached timing-only `SiteInst`s instead of design-owned placement state, incomplete estimates are not pruned by timing alone, and no FF/LUT geometry score, promotion, certificate, equivalence, Vivado Fmax/WNS, hold, or pulse behavior consumes these estimates.
- **Timing-estimate config surface:** clustered replication action params include explicit timing-estimate knobs for enablement, candidate bounds, ranking/pruning use, unfavorable margin, boundary/output ratio, pruning mode, and pre-apply baseline evidence. The fields are normalized through Python, validated by Python worker-client request/plan checks and Java `ReplicationActionParams`, and emitted in `normalized_action_params` and `selected_planner_caps`. Current small/medium presets enable bounded comparative timing ranking and default `strong_only` TimingModel pruning; small requests 4 TimingModel candidates and medium requests 12.
- **Cross-tactic selection surface:** FF, LUT, short-cone, and equivalent-driver generation remain separate, but accepted candidates are now wrapped in `ReplicationCandidateEnvelope` before final selection. Mixed clustered replication ranks selectable envelopes together by effective timing/planner value, tactic planner score, critical-sink movement, TimingModel completeness as a tie-break, changed-cell/net cost, and deterministic tactic/source tie-breakers, so selection is no longer fixed priority FF -> equivalent-driver -> short-cone -> LUT. Forced tactic calls still work because the allowed-type list yields a one-tactic envelope pool, and equivalent-driver is represented explicitly as a neutral zero-change `VIVADO_ELIGIBLE` envelope instead of silently bypassing the ranker. A cross-tactic rank score below the diagnostic floor records `cross_tactic_rank_score_below_selection_floor` evidence but does not hard-prune otherwise structurally legal FF/LUT/short-cone candidates; explicit hard safety gates, configured strong TimingModel pruning, certificates, and Vivado route/hold/pulse/equivalence/Fmax remain the real rejection gates. Equivalent-driver has an extra rank-confidence gate when `equivalent_driver_post_rewire_sandbox_enabled` is true: if an equivalent-driver envelope is the rank leader, post-rewire sandbox timing must be `complete` before it can keep that rank. Complete sandbox regression prunes all equivalent-driver candidates, and incomplete/unavailable sandbox evidence prunes equivalent-driver for the current planning pass with `equivalent_driver_post_rewire_sandbox_confidence_incomplete` so remaining FF/LUT/short-cone candidates can be reranked.
- **Structured boundary-proof surface:** FF, LUT, and short-cone planners now convert bounded boundary evidence into shared `BoundaryProof` rows before scoring. The proof separates functional reconnect legality from timing confidence: route class, external repairability, site-local reproducibility, BEL pin compatibility, site-wire requirements/conflicts, confidence, soft flags, and exact rejection reason are emitted in plan/candidate summaries. Passing this proof only means the clone boundary can be wired by the selected tactic; TimingModel, certificate generation, Vivado repair, route, hold, pulse, and equivalence gates remain mandatory. Fixed/static/clock/reset/control, ambiguous ownership, incompatible BEL mapping, and unrepairable site-wire cases still fail closed.
- **Strict load-relief path-impact surface:** FF, LUT, and short-cone scoring share `LoadReliefPathImpact.LoadReliefProof` for the critical-sink-retained case. Critical-sink movement remains the clean path-impact proof. If the critical sink stays on the original branch, the candidate reaches `MODEL_ELIGIBLE` only when branch-level evidence proves source fanout drops, the retained critical branch is measurably relieved, the route/span proxy clears the configured threshold, the moved branch is a far/outlier branch, boundary proof is clean, and existing object/sink caps are still met. The proof emits original/retained/moved fanout, fanout drop, original/retained span, span reduction, outlier score, thresholds, boundary status, soft flags, and exact rejection reasons; it is functional planner evidence only and cannot replace TimingModel ranking, certificates, Vivado route/hold/pulse, equivalence, or final Fmax validation.
- **FF admission-tier surface:** `FfDriverFanoutReplication` keeps exact sink recovery, FF primitive support, placement usability, and FF D/C/control/reset boundary proof as hard gates. Exact recovered fanout below 2 remains hard, but fanout below the configured green threshold now becomes `low_fanout_model_eligible` soft evidence. `FfReplicationScoring` records `ff_path_impact_proof` from either critical-sink movement or strict geometric original-net load relief; large-fanout benefit concerns become `ff_soft_scoring_flags` and legacy soft-reason evidence under the default `ff_large_fanout_benefit_gate_mode=timing_prune_only`, while missing path-impact proof, including failed strict load-relief proof, stays a hard rejection.
- **LUT admission-tier surface:** `LutReplicationScoring` keeps hard LUT clone rejection for proof/safety failures only: no moved sinks, no legal placement, unresolved/control/fixed/unsafe boundaries, nonzero control-like input risk, or missing path-impact proof. Critical-sink-retained LUT moves must pass the shared strict load-relief proof before TimingModel eligibility. Former benefit hard rejects (`selected_moved_group_too_small_to_matter`, `input_boundary_cost_dominates_output_savings`, `clone_count_overhead_too_high`, and borderline geometry) now become bounded `soft_scoring_flags` plus legacy soft-reason evidence on otherwise legal candidates. A candidate with soft flags is `planner_admission_tier=MODEL_ELIGIBLE`, can receive pre-apply TimingModel evidence, and may still be attempted by Vivado under the usual candidate budget; one moved critical sink on a two-sink LUT net is therefore no longer rejected solely because the moved group is small.
- **Short-cone admission-tier surface:** `ShortConeReplicationScoring` keeps source/control classification, incomplete cone discovery, illegal cone placement, unresolved/fixed/control/site-local/unsafe boundary evidence, changed-object caps, and missing path-impact proof as hard rejections. Critical-sink-retained short-cone moves must pass the shared strict load-relief proof before TimingModel eligibility. Former benefit hard rejects (`short_cone_boundary_cost_unfavorable`, `short_cone_internal_cost_dominates_output_savings`, and `short_cone_clone_count_no_marginal_benefit`) now become `short_cone_soft_scoring_flags` plus legacy soft-reason evidence on otherwise legal candidates under `short_cone_benefit_gate_mode=timing_prune_only`. Short-cone path impact is proven by critical-sink movement or strict geometric original-net load relief, and one-cell cones are allowed to compete instead of being suppressed solely because LUT replication is enabled.
- **Short-cone discovery index surface:** Java `LogicalNetIndex` is now the shared read-only design scan for short-cone topology discovery. It may record driver/sink/pin-map/ambiguity evidence for planner diagnostics, but it is not a certificate substitute. Hot cone input lookups must use indexed `driverForNet(...)`; ambiguous driver evidence must fail closed, while a single unsupported upstream primitive remains a boundary input subject to the existing unsafe-boundary-net rejection rules.
- **Short-cone pre-apply admission surface:** Java short-cone planning now runs `ShortConeSourceClassifier` and `ShortConeBoundaryPlanner` before admitting a selected plan. Source classification rejects control/protocol/state/reset-like and unknown-control-risk cones before mutation. Boundary admission records every boundary input net with logical/physical driver, site-pin/PIP, `NetSafety`, safe-repair, route-class, and TimingModel hook evidence, then rejects unresolved, fixed, broad-control, site-local/unrouted, unsafe-repair, or hard/unextendable inputs before plan emission. TimingModel fields in this surface are planner evidence only, explicitly `not_signoff_truth`, and cannot substitute for certificate topology proof or Vivado signoff.
- **Short-cone sink partition and placement surface:** Short-cone planning now uses shared `SinkPartitioning.SinkPartitionPlan.candidatePartitions(...)`, inheriting the recovered atomic site-wire split guard from FF/LUT planning. A selected short-cone plan sets `selected_replica_count` to the number of moved cone copies and must provide `selected_replica_count * cone_cell_count` placement targets. Each short-cone placement target is copy-aware (`replica_id`, matching `cone_copy_id`, `cone_cell_id`, `source_cell`, `site`, `bel`) and Java/Python/client plan validation requires every listed cone cell in every selected `replica_i` copy. Placement score evidence separates target-local BEL quality (`target_placement_quality_score`, `placement_quality_score_scope=bel_local_target`) from candidate-level blended geometry/BEL quality (`combined_placement_quality_score`, `placement_quality_score_scope=geometry_bel_blended_candidate`) so downstream rank/debug consumers do not mix units. Placement search also emits machine-readable legality buckets and aggregate counts for empty-site legal, occupied-site/free-BEL legal, occupied-BEL, site-wire, control-set, clock-region, boundary-cost, RapidWright-legality, and unknown failures; this evidence explains ranking/rejection but does not bypass hard placement, boundary, certificate, or Vivado gates.
- **Mutation status:** Java planning can now emit bounded FF/LUT/equivalent-driver/short-cone plans using a shared `timing_region_balanced_v1` sink partitioner, or fail before mutation with `replication_planning_no_supported_replication_candidate`. Java apply writes explicit candidate DCPs and certificate-shaped responses for supported FF fanout, LUT clone, equivalent-driver rewire, and bounded short-cone clone, but only after recomputing the supplied plan digest, enforcing that equivalent-driver rewire has `selected_replica_count == 0`, enforcing positive clone replica counts and short-cone cone fields/caps, proving the requested driver pin drives the selected source net, deriving the complete pre-mutation source-net sink set from the actual `Design`, requiring the plan partition to match that set, rejecting broad/control-like sources from actual net and sink-pin evidence, and bounding changed objects/repair scope to source, replica, internal, boundary, or alternative nets. FF-driver fanout is now gated to supported FF primitives with complete logical sink recovery, meaningful fanout, site evidence, non-control source/sink evidence, and safe data-boundary routing; after `FanOutOptimization.cutFanOutOfRoutedNet(...)`, Java runs RapidWright `PartialRouter` only on the unrouted pins created by the cut and exposes before/after pin counts in the apply artifact. LUT/equivalent/short-cone ECOTools paths first prove the EDIF netlist has no shared non-leaf definitions or fail with `ecotools_topology_precondition_failed`; apply reuses that proof through an apply-scoped `EcotoolsPreconditionCache` only for the same loaded `Design` before mutation and invalidates the cache after mutation. LUT clone preserves INIT, actual physical-to-logical pin mapping, boundary input nets, placement evidence, and distinct response semantics for replica cells versus replica output nets in `replica_map`, changed objects, and repair scope. Equivalent-driver rewire rejects same/source, static/static-like, clock/clock-like, control-like, and fixed-route alternative nets before reconnect, then must prove exact same LUT type/INIT/full connected input-net map and structural no-state-divergence before reconnecting selected sinks. Short-cone discovery walks backward through supported LUTs from the selected root, proves an acyclic bounded topology, rejects static-like, clock-like, fixed-route, or control-like boundary nets before recording boundary proof, records internal edges, per-copy clone/internal-net/root-output maps, per-cell property/pin-map preservation, planned/actual cone-copy placement proof, grouped sink proof, topology score components, touched boundary nets in changed/repair scope, and selected sink reassignment. Apply repeats the boundary-net safety check before `ECOTools.connectNet(...)` so stale/tampered plan evidence cannot bypass discovery. One-cell short-cone candidates can now compete when LUT replication is also enabled instead of being hidden by tactic preference; a deterministic planner behavior seam still proves default allowed types can return a `short_cone_replication_v1` production plan JSON from clean cone facts. Python and worker-client DTO validation require short-cone placement targets to cover `selected_replica_count * cone_cell_count` and one target per listed `cone_cells` source for every selected replica. Seam 6 marks clustered small/medium catalog entries implemented at phase 6 and routes them through the lifecycle controller.
- **Scope/digest coupling:** normalized params are explicit cap profiles over one planner. `replication-plan-sha256` covers the selected plan and is recomputed by Python and Java from the semantic plan payload excluding `plan_digest` and `scope_digest`; `replication-scope-sha256` covers selected object, replication type, partition evidence, clusters/placement, selected caps, reason tags, and source identity. The controller uses `(action_id, normalized_params, scope_digest)` for same-run no-repeat suppression, so a failed replication scope does not block a different scope for the same action.
- **Direct-harness cleanup coupling:** after any RW apply call that may have reached the worker and later rejects, including structured non-OK apply responses and `RwWorkerClientError` validation failures after worker-side candidate writes, `ClusteredReplicationRecipe.execute_direct(...)` restores RW from the literal source checkpoint path. Once Vivado may have opened or modified the candidate, it also reopens the literal source checkpoint path in Vivado and verifies the source file identity. Worker reload identity is checked when returned. Cleanup failure or identity mismatch raises `ClusteredReplicationCleanupError` instead of returning a normal rejected result.
- **Common failure modes:** treating the plan/scope digest as equivalence proof, letting medium become a separate algorithm, sending stale RW current state, accepting worker success without a schema-valid and post-mutation-derived certificate-shaped response, swapping LUT clone replica-cell and replica-net response fields, allowing LUT clone without INIT/actual pin-mapping/boundary proof, allowing changed logical/physical object drift to hide physical-only changed nets or cells from selected changed-object counts/caps, allowing short-cone clone without acyclic boundary/property/clone-mapping/internal-connectivity/input-coverage proof, allowing a short-cone internal edge to be driven by an input or boundary pin instead of an output logical pin, accepting an internal source-pin output without matching preserved source/replica logical-pin mapping proof, accepting identity-only short-cone pin mappings as physical-to-logical proof, allowing short-cone internal replica nets to alias root/other replica output nets or original cone/source/boundary nets, allowing short-cone `replica_map` or selected-sink reassignment to use a mid-cone clone instead of the cloned root driver, under-provisioning multi-copy short-cone placement targets, accepting old one-copy-only `clone_mapping`/`internal_net_mapping` as sufficient production proof, allowing unsafe boundary nets into short-cone proof or `ECOTools.connectNet(...)`, omitting clone cells from changed logical/physical cells, omitting per-copy placement proof, omitting boundary/internal replica nets from changed and repair scope, allowing equivalent-driver rewiring from heuristic similarity, subset input matching, positive replica counts, or unsafe alternative nets instead of structural equivalence, using ECOTools on a folded/shared EDIF netlist, leaving a partially mutated resident RW or Vivado design after failure, accepting stale/tampered plan content with an unchanged digest, bypassing lifecycle restore/promotion for controller execution, or passing the durable official-output path as the P6 certificate source when the worker actually mutated the lifecycle working-best path.

### P7 seam 1 detour movement contract boundary
- **Risk:** High
- **Historical surface:** seam 1 introduced `recipes/detour_local_move.py`, `schemas/movement_proof.schema.json`, `configs/action_presets.yaml`, and `CandidateStore.write_movement_proof(...)` as a contract-only surface. Current seam 7 state supersedes the old placeholder: both P7 movement actions are `IMPLEMENTED` at phase 7, remain `EXACT_LOGICAL_HASH`, and are admitted only by detour-feature-gated policy/catalog rules.
- **Scope/digest coupling:** `detour-move-plan-sha256` covers the semantic movement plan payload excluding digest fields; `detour-move-scope-sha256` covers action id, normalized params, source checkpoint identity, moved cells, target placements, impacted nets, and repair scope. These digests are future no-repeat/audit keys and are not equivalence proof.
- **Artifact coupling:** movement proof artifacts use `detour_physical_move_v1` and `detour-move-proof-sha256`. They record physical movement evidence, affirmative logical-immutability claims/proofs, bounded repair scope, and final signoff authority, but remain audit evidence under exact-hash equivalence rather than P5/P6 recipe-certificate proof.
- **Common failure modes:** marking P7 movement actions implemented before worker/recipe/controller support exists, using a movement proof as a `RECIPE_CERTIFICATE`, accepting contradictory logical-immutability proof fields, reusing the P6 replication certificate schema for movement, permitting occupied-site movement before a later proof seam, widening repair beyond declared impacted nets, or adding worker mutation endpoints in the contract-only seam.

### P6 seam 6 general lifecycle controller integration
- **Risk:** Critical
- **Current surface:** `controller.run_control_loop(..., current_phase=<explicit phase>)` is the general lifecycle-backed control loop for implemented P5 and P6 actions and deliberately has no phase default. The old `run_phase5_control_loop(...)` and `run_phase6_control_loop(...)` functions are thin compatibility delegates kept at the bottom of `controller.py`.
- **Replication execution:** the loop preplans `replicate.clustered.small` and `replicate.clustered.medium` through `RWWorkerClient.plan_clustered_replication(...)`, computes the no-repeat scope key before mutation, applies the exact plan through `ClusteredReplicationRecipe.execute_planned(...)`, writes the append-only replication certificate through `CandidateStore`, and passes that artifact path into `run_promotion_gate(...)`.
- **Planning-failure evidence:** a clustered-replication planning failure is recorded as a rejected candidate and compact regression record before scratch creation or lifecycle dirty marking. Worker non-OK responses keep their stable rejection reason, planning exceptions use `clustered_replication_planning_failed`, no promotion gate runs, clean engines are not reloaded, and the same planning-failure attempt key is suppressed without blocking different actions/scopes.
- **Post-plan failure evidence:** if `ClusteredReplicationRecipe.execute_planned(..., cleanup_on_failure=False)` returns a non-mutated failure after lifecycle dirty marking, the controller restores dirty/stale engines first and then records a rejected candidate plus compact regression row using the scratch checkpoint path, the recipe failure reason, no equivalence artifact, and the restored rollback source. Cleanup failure still raises.
- **Lifecycle coupling:** clustered replication mutates RW first and Vivado after opening/repairing/saving the candidate. The loop marks the hybrid contract dirty, records the Vivado-current saved candidate, lets rejection restore dirty/stale engines through lifecycle, and lets promotion copy the saved candidate to `official_output.dcp` through lifecycle promotion. For P6 certificates, the promotion-gate before checkpoint is the lifecycle source checkpoint path (`working_best_*.dcp`) because that is the byte identity proven in the certificate; durable official persistence still goes only through lifecycle/checkpoint manager.
- **Common failure modes:** reintroducing phase-specific controller wrappers as the active implementation, defaulting the generic loop to a future phase, planning after mutation so no-repeat keys are unavailable, hiding worker/protocol planning failures as `no_executable_action`, collapsing apply-response schema/identity validation into generic apply failure, cleaning up post-plan failures without an attempt record, retrying the same failed replication scope in one run, allowing future P8/P9/P10 actions into the general loop before their catalog status is implemented, writing certificate artifacts outside `CandidateStore`, or letting the direct recipe harness perform cleanup when the lifecycle controller owns dirty/stale restore.

### P7 seam 2 controller skeleton
- **Risk:** Critical
- **Historical surface:** seam 2 introduced `controller.run_phase7_control_loop(...)` as an explicit `current_phase=7` delegate and reserved `PlannedControlAction.movement_plan`. Seam 7 supersedes the old placeholder planning-unavailable path with real preplanning and lifecycle execution; see the seam 7 boundary below for current behavior.
- **Compatibility coupling:** P5 physopt/reroute and P6 clustered-replication selection and execution stay on their existing support gates. Named future P8/P9/P10 actions remain unsupported by `_control_loop_supports_action(...)`.
- **Common failure modes:** removing the explicit `current_phase` requirement from the generic loop, treating a movement proof as a P6-style recipe certificate, or letting P8/P9/P10 action IDs pass through controller support just because phase 7 support exists.

### P7 seam 3 worker plan API shell
- **Risk:** High
- **Current surface:** `RWWorkerClient.detour_move_plan(...)`, Java `RwWorkerServer` method `detour_move_plan`, `EditService.detourMovePlan(...)`, and `DetourMoveService.plan(...)` define the first P7 Python-to-Java worker boundary. The request carries P7 action params, source checkpoint identity, Vivado contest critical paths, required schema-backed `FeatureSnapshot` evidence, and optional suppressed scope digests.
- **Read-only contract:** Python and Java both reject P7 detour params above the recipe hard caps. Python validates `feature_snapshot` against `schemas/feature_snapshot.schema.json`; Java rejects malformed direct-caller snapshots, missing scoring fields, malformed nested contest data, invalid block-endpoint mix keys/ranges, and fractional integer counts with `detour_move_feature_snapshot_invalid`, validates snapshot freshness when identity fields are declared, validates the loaded checkpoint identity with `DcpStore.requireCurrentForIdentity(...)` before planning, and includes snapshot-derived evidence in plan scoring only after the contract passes. Seam 4 may inspect contest critical paths and RapidWright design state, call `PlacementSearch` for empty legal targets, compute score/fence evidence, reject unsafe impacted nets before candidate creation, and compute P7 digests; it still does not write candidate DCPs or mutate the loaded `Design`.
- **DTO coupling:** Python validates success payloads against the seam-1 movement plan shape and recomputes the `detour-move-plan-sha256:` digest locally. Accepted movement plans must carry non-empty `feature_snapshot_evidence` with finite detour-pressure score; Java apply independently requires the same evidence before accepting a preplanned payload. Java seam 4 can now return a deterministic `movement_plan` from read-only conservative planning, or a structured no-candidate/filter rejection with `planner_contract`, rejection counts, summaries, and placement bucket evidence.
- **Common failure modes:** importing recipe modules into `rw_worker_client.py` and creating circular imports, accepting malformed or over-cap P7 action params across the worker boundary, accepting missing/empty/stale/partial feature snapshots, associating a branch net with a non-incident moved cell, planning over static/clock/fixed-route/control-like impacted nets, returning a successful movement plan without recomputable P7 digests, touching RapidWright mutation APIs in the plan endpoint, writing a candidate checkpoint from the plan endpoint, or widening the plan endpoint into mutation.

### P7 seam 5 detour movement apply primitive
- **Risk:** High
- **Current surface:** `RWWorkerClient.detour_move_apply(...)`, Java `RwWorkerServer` method `detour_move_apply`, `EditService.detourMoveApply(...)`, and `DetourMoveService.apply(...)` define the bounded apply boundary for preplanned P7 movement. The request carries the scratch DCP path, source checkpoint identity, action params, plan digest, movement plan, and candidate proof identity fields.
- **Apply contract:** Python rejects over-cap action params before sending, rejects candidate paths equal to the source checkpoint path or named `official_output.dcp`, and rejects successful plan/apply payloads with non-empty `repair_scope.pin_names`. Java repeats hard-cap validation, rejects unsafe candidate paths with `detour_move_candidate_path_unsafe` before loaded-DCP mutation, recomputes the movement plan/scope digests, validates plan/request/source/action/params agreement, requires plan `feature_snapshot_evidence`, rejects non-empty `repair_scope.pin_names` before source mutation, requires original placement to match the loaded DCP, replays strong `PlacementSearch` legality evidence for the target, requires the branch net and every impacted net to be incident to the moved cell, rejects static/clock/fixed-route/control-like impacted nets, unroutes only the exact declared impacted set, moves one existing cell, writes the requested candidate DCP, and attempts source reload recovery after mutation failure.
- **Common failure modes:** treating an empty BEL as sufficient target legality, accepting declared impacted nets that are not incident to the moved cell, letting reset/enable/valid/ready-style nets or non-empty pin scopes into P7 repair scope, accepting apply candidate paths that overwrite source or official checkpoints, silently clamping worker params instead of rejecting bad callers, widening repair beyond impacted nets, or treating movement proof as promotion/equivalence evidence without exact logical hash and Vivado signoff.

### P7 seam 6 detour movement recipe boundary
- **Risk:** High
- **Current surface:** `DetourLocalMoveRecipe.execute_direct(...)` and `execute_planned(...)` orchestrate pre-controller P7 movement attempts. They normalize params, validate source checkpoint identity, optionally call read-only worker planning, apply a preplanned movement through the worker to the lifecycle-provided scratch path, open the candidate in Vivado, run `targeted_nets_delay` on declared repair nets only, save the candidate, finalize the movement proof, and write it through `CandidateStore.write_movement_proof(...)`.
- **Equivalence/lifecycle contract:** the recipe result is exact-logical-hash only and movement proof remains audit evidence, not a recipe certificate. Direct recipe cleanup reloads RapidWright and requires path/current_path plus byte_count plus sha256 identity proof, and reloads Vivado after a candidate was opened, when a post-apply failure occurs. A failed Vivado repair still restores engines even if failed-stage movement-proof writing also fails. Under seam 7 controller execution, lifecycle dirty marking, before-mutation exact-hash cache ownership, failed movement-scope suppression, no-repeat keys, promotion-gate invocation, catalog implementation status, and official-output mutation are controller responsibilities.
- **Common failure modes:** allowing `repair_scope.pin_names`, repairing nets outside the worker-declared scope, saving or proof-writing before Vivado repair status is known, treating a failed proof write as a promoted candidate, letting direct recipe cleanup replace controller lifecycle cleanup, or passing movement proof as `RECIPE_CERTIFICATE` evidence.

### P7 seam 7 lifecycle controller movement boundary
- **Risk:** High
- **Current surface:** the explicit-phase lifecycle controller now executes P7 movement actions. `run_phase7_control_loop(...)` selects implemented detour movement catalog entries, preplans through `detour_move_plan`, records planner rejections without scratch/mutation, executes accepted `movement_plan` payloads through `DetourLocalMoveRecipe.execute_planned(..., cleanup_on_failure=False)`, records movement proof artifact paths, and sends mutated candidates to the existing promotion gate.
- **Scope/digest coupling:** the controller uses `(action_id, normalized_params, detour-move-scope-sha256:<...>)` as the same-run no-repeat key and sends failed movement scope digests back to the planner as `suppressed_scope_digests`, mirroring the P6 replication suppression shape without reusing P6 digest names or certificate semantics.
- **Equivalence/lifecycle contract:** P7 movement uses `RecipeEngineContract.rapidwright_damage_vivado_repair_candidate()`, prebuilds the exact logical fingerprint cache before mutation, records the saved Vivado-current candidate after recipe repair/save, and calls `run_promotion_gate(...)` with `EquivalenceMode.EXACT_LOGICAL_HASH` and `certificate_path=None`. Controller cleanup protection starts immediately after lifecycle dirty marking so unexpected recipe exceptions restore every dirty/stale required engine before surfacing. Movement proof artifacts are audit/provenance evidence only.
- **Common failure modes:** retrying the same failed movement scope, treating movement proof as an equivalence certificate, allowing direct recipe cleanup to run under controller lifecycle ownership, creating scratch for planner rejections, omitting movement proof paths for mutated attempts, or letting P8/P9/P10 actions through because phase 7 support exists.

### P7 seam 8 full-run movement benchmark boundary
- **Risk:** High
- **Current surface:** `tools/phase7/run_recipe_portfolio_benchmark.py` now runs the real Phase 7 controller loop for forced `move.detour_guided`, forced `move.detour_guided_fence_aware`, and a movement-only `policy` scenario. The CLI keeps smoke filters (`--filter`, `--max-dcps`, `--scenarios`, `--strict-policy`) and no longer exposes clustered-replication algorithm selection.
- **Artifact coupling:** the harness writes Phase 7 records/summaries under `tools/phase7/outputs`, per-scenario timelines, wrapped Vivado/RW/candidate-store events, movement proof write events, and `rw_detour_move_plan_*.json` / `rw_detour_move_apply_*.json` worker result artifacts when plan/apply stages execute. It preserves failed candidate DCPs for movement apply, Vivado repair, route/hold/pulse/exact-hash/promotion failures.
- **Safety/evidence contract:** classification expects P7 movement actions, exact logical hash equivalence, audit-only `detour_physical_move_v1` movement proofs when mutated attempts reach proof writing, input DCP immutability, lifecycle-managed `official_output.dcp`, and no surviving non-lifecycle scratch DCPs. It does not accept movement proof as a replacement for exact hash or Vivado signoff.
- **Current benchmark evidence:** outside-sandbox smoke runs for forced guided, forced fence-aware, and policy scenarios reached the full controller loop on `ispd16_example2_2025.1`. Forced movement scenarios wrote `rw_detour_move_plan_0001.json` and safely rejected before mutation with `detour_move_planning_no_supported_candidate`; policy mode completed with `no_executable_action` under normal thresholds. No apply/proof artifacts were expected because no movement candidate passed planning.
- **Common failure modes:** reintroducing Phase 6 replication-certificate classification, counting movement proof as equivalence proof, requiring movement proof for pre-mutation planner rejections, losing plan/apply result artifacts, allowing policy mode to hide P7 movement behind older implemented actions, failing to preserve failed post-apply candidate DCPs, or treating a sandboxed Vivado startup blocker as P7 movement correctness evidence.

### P7 seam 9 benchmark-driven planner quality boundary
- **Risk:** High
- **Historical surface:** Seam 9 tuned the existing P7 detour movement planner using full-run benchmark artifacts, without enabling occupied-site movement, broad placement/routing, certificate promotion, or policy/LLM behavior. The seam-9 presets lowered detour thresholds enough to reach real local target analysis on small detour-heavy designs and reduced both impacted-net and route-repair-net caps to 4; seam 10 supersedes the current caps.
- **Placement legality coupling:** P7 shares `PlacementSearch` with P6. The LUT output-site-pin check now rejects a target unless the target BEL output pin exposes a connected site pin before checking site-wire occupancy. This applies to empty sites too, because an empty BEL/site by itself did not prove Vivado could route the moved LUT output.
- **Benchmark evidence contract:** Current seam-9 evidence is smoke-level. `vexriscv_re-place_2025.1` first exposed an unacceptable Vivado route-repair pin-mapping failure, which was fixed by the output-site-pin guard and rerun to a clean no-legal-target rejection. `logicnets_jscl_2025.1` exposed an unacceptable seven-net repair failure, which was fixed by the 4-net cap and rerun to clean guided/fence-aware no-candidate rejections. `amd_mini-isp_2025.1`, `rosetta_3d-rendering_2025.1`, and medium `rosetta_optical-flow_2025.1` then rejected before mutation with concrete branch-incidence, control/unsafe-net, unsupported-cell, route-span, and placement-bucket evidence. No P7 promoted gain has been demonstrated.
- **Common failure modes:** treating no-candidate rejection without bucket evidence as success, widening repair scope to chase a benchmark gain, accepting empty LUT targets without output-site-pin proof, enabling occupied-site/free-BEL movement before a dedicated proof seam, or using RapidWright/feature evidence as final signoff instead of Vivado plus exact logical hash.

### P7 seam 10 policy and benchmark classification boundary
- **Risk:** High
- **Current surface:** Seam 10 makes P7 movement policy admission use each action preset `min_detour_ratio` plus feature-snapshot gates for nonnegative hold margin, positive local CLB headroom, route-fragility evidence, and broad hard-block/clock-region exclusions. P7 movement ranking now distinguishes conservative local moves from fence-aware spread/fragility cases without invoking P8/P9 history or LLM behavior.
- **Benchmark contract:** `tools/phase7/run_recipe_portfolio_benchmark.py` preserves planner rejection diagnostics from worker `planner_contract` payloads, fails thin `detour_move_planning_no_supported_candidate` outcomes without rejected-count or placement-search evidence, and prints rejection evidence in scenario markdown. Current P7 movement presets cap both impacted nets and route-repair nets at 2 so policy-mode benchmark outcomes stay in the promotion-or-evidence-backed-rejection envelope.
- **Worker safety:** `NetSafety.clockLike(...)` treats tokenized `CLK` as clock-like so raw nets named `clk` cannot enter P7 impacted/repair scope from plan or apply paths.
- **Benchmark evidence:** outside-sandbox seam-10 smoke covered small `vexriscv_re-place_2025.1` and `logicnets_jscl_2025.1` plus medium `rosetta_optical-flow_2025.1`; all final-code outcomes were clean pre-mutation, evidence-backed planner rejections with no apply, no Vivado repair, no official/input mutation, and no P7 promoted gain.

### 7. Runtime LLM policy ↔ OpenRouter ↔ policy schemas
- **Risk:** Critical
- **Why risky:** must remain bounded, schema-validated, and contest-compliant
- **Common failure modes:**
  - out-of-catalog model output affects state
  - LLM called when deterministic policy is clear
  - cost or time guards omitted
  - model asked to generate unrestricted transforms or Tcl
- **Review trigger:** separate review required

### P4 seam 5 controller placeholder loop boundary
- **Risk:** Critical
- **Current surface:** `controller.run_phase4_control_loop(...)` wires baseline feature extraction, deterministic P4 admission/ranking, scratch creation, promotion-gate validation, promotion/rollback reloads, and durable candidate/regression records.
- **Executable scope:** the controller executes only `p4.validation_noop`. A non-noop executable selection raises `unsupported_executable_action` before scratch creation, so misconfigured P5+ catalog entries cannot reach recipe or gate execution in P4.
- **Checkpoint coupling:** scratch checkpoints are created only via `CheckpointManager.create_scratch(...)`; all accept/reject decisions are delegated to `run_promotion_gate(...)`, which owns rollback and promotion reload semantics.
- **Equivalence-cache coupling:** the controller owns a run-local `OfficialLogicalFingerprintCache` and passes it into promotion gate calls so repeated physical-only candidates avoid re-exporting unchanged official EDIF while preserving exact logical-hash proof against each scratch. The P5.5 loaded-current path prebuilds/reuses this current-best fingerprint before lifecycle `mark_recipe_started(...)` and physopt mutation, because path-based before export after mutation would reopen official and invalidate current-candidate proof.
- **History coupling:** failed placeholder attempts are passed back to seam 4 admission only as compact failed action IDs, allowing clean `no_executable_action` termination without introducing P8 stop rules.
- **Artifacts:** controller-created `CandidateStore` and `RegressionLog` handles write under the P4 artifact convention; equivalence evidence is written only when the promotion gate reaches the equivalence step.
- **Explicitly absent:** real recipe execution, Java edit expansion, new Tcl promotion helper, policy schemas, LLM calls, bandit behavior, benchmark qualification, and CLI contract changes.
- **Common failure modes:** controller executing future recipe IDs, creating scratch from stale official output, bypassing promotion gate, leaving engines on rejected scratch, or letting history become a stop-rule system.

## Important secondary seams
### Features → deterministic policy
- **Risk:** High
- **Key contract:** policy consumes compact state, not raw timing reports
- **Failure mode:** later policy begins depending on ad hoc unnormalized tool output

### Features ↔ geometry data / device heuristics
- **Risk:** High
- **Key contract:** geometry heuristics may guide ranking and movement but do not replace Vivado/RapidWright coordinates or legality checks
- **Failure mode:** heuristic geometry treated as authoritative placement truth

### Metrics ↔ timing math
- **Risk:** Medium
- **Key contract:** Fmax is derived from contest-clock period and WNS only
- **Failure mode:** generic WNS or non-contest path leaks into the calculation

### History ↔ bandit/ranker
- **Risk:** Medium
- **Key contract:** history informs ranking and stop rules but does not become a second uncontrolled policy system
- **Failure mode:** learned-lite heuristics hide thresholds or drift away from config/logged behavior

### Benchmark qualification ↔ tests/benchmarks
- **Risk:** High
- **Key contract:** qualification proves representative end-to-end behavior without redefining architecture
- **Failure mode:** benchmark-specific hacks leak back into generic policy logic

## Dependency rules by subsystem
### Controller depends on
- config
- shared types
- Vivado session
- RW worker client
- metrics
- features
- policy
- recipes
- validation
- history
- utils/logging

### Validation depends on
- shared types
- metrics
- checkpoint manager
- equivalence
- Vivado authoritative results

Validation must not depend on:
- runtime LLM
- ad hoc Java internals
- benchmark-specific special cases hard-coded in logic

### Recipes depend on
- shared types
- features/policy outputs
- RW worker client
- Vivado repair path
- validation/equivalence declarations

Recipes must not depend on:
- direct mutation of `official_output.dcp`
- direct promotion decisions
- unrestricted raw model output

### Features depend on
- shared types
- RW worker feature services
- authoritative contest metrics where needed

Features must not depend on:
- online LLM output
- promotion logic
- unlogged hidden thresholds

## Files that should trigger review quickly
When these files first appear or later change, treat them as review-first:

- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/sessions/vivado_session.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `src/fpl26_agent/validation/checkpoint_manager.py`
- `src/fpl26_agent/validation/equivalence.py`
- `src/fpl26_agent/validation/promotion_gate.py`
- `src/fpl26_agent/types.py`
- `schemas/*.json`
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- `tcl/*.tcl`
- `configs/default.yaml`
- `configs/public_benchmarks.yaml`
- `configs/action_presets.yaml`

## Approved split seams
If a patch needs to be split, prefer splitting along one of these seams:

- Python control-plane scaffolding
- Python↔Java worker boundary
- Python↔Tcl/Vivado boundary
- dataclass/schema/DTO synchronization
- one recipe family at a time
- one validation gate at a time
- history/ranker logic as its own seam
- runtime LLM layer as its own seam

## Update rules
Refresh this file when:
- a new cross-language or cross-process seam appears,
- a boundary contract is redefined,
- a new review-trigger area appears,
- rollback/equivalence/promotion coupling changes,
- a previously separate seam becomes tightly coupled enough to merit a warning here.
