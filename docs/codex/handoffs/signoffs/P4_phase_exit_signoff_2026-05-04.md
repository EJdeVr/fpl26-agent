# P4 phase exit signoff

Updated: 2026-05-08

Post-P5 note: this P4 signoff remains accurate for Phase 4 behavior. Its P5 handoff note about physical-only recipes using `EXACT_LOGICAL_HASH` was later superseded by P5 physical-only recipe certificates and semantic EDIF exact-hash fallback.

## Current Phase 4 State
- Phase 4 now has the first complete deterministic candidate loop through `controller.run_phase4_control_loop(...)`.
- The only executable Phase 4 action is the scaffold-only `p4.validation_noop`; real recipe action IDs remain visible for deterministic reasoning but non-executable.
- Candidate attempts are schema-backed through expanded `CandidateResult` rows with scratch/official paths, before/after contest-clock metrics, deltas, fast-gate evidence, equivalence summary fields, promotion state, and rollback provenance.
- `EquivalenceResult` is concrete and schema-backed. `EXACT_LOGICAL_HASH` compares Vivado-exported logical EDIF fingerprints, not DCP bytes or timing/route metadata.
- `RECIPE_CERTIFICATE` is represented for later topology-changing recipes, but fails closed in Phase 4 for missing, malformed, or otherwise unsupported evidence.
- The promotion gate owns final acceptance: scratch open, current-scratch fast gate, contest-clock Fmax gain, declared equivalence, promotion through `CheckpointManager.promote(...)`, and synchronized Vivado/RapidWright reload.
- Candidate and regression artifacts are written under the run artifact convention; generated Phase 4 benchmark outputs are now ignored and should not be committed.

## Important Phase Decisions
- `p4.validation_noop` is intentionally not an `ActionId`, action preset, public recipe, LLM action, or benchmark tactic.
- No `tcl/promotion_gate.tcl` was added. Python composes the existing bounded Vivado session methods and checkpoint manager instead.
- No new policy thresholds were added in Phase 4; admission and ranking use existing typed `PolicyThresholds`.
- Promotion metrics use authoritative Vivado contest-clock `ContestClockMetrics`; no overall-WNS optimization path was added.
- No-gain candidates reject before equivalence, so expected P4 no-op candidate records usually have `equivalence_required=true`, `equivalence_mode=EXACT_LOGICAL_HASH`, and `equivalence_outcome=NOT_RUN`.
- Rejected scratch checkpoints are deleted after successful rollback/reload. If rollback/reload cleanup fails, `RejectionCleanupError` is raised and no normal rejected result is persisted with a claimed rollback source.
- `CheckpointManager.promote(...)` restores the previous official checkpoint if promotion reload fails and reports restore reload failure through `PromotionReloadError.restore_error`.
- The official logical fingerprint cache is a runtime optimization only. Checkpoint identity guards stale cache reuse; exact equivalence remains before/after logical EDIF hash comparison.
- Optional supplied `PromotionGateRequest.fast_gate_evidence` is reject-only in P4. Failing evidence can reject early after scratch open; clean evidence does not bypass a fresh current-scratch Vivado fast gate.

## Differences From Initial P4 Plan
- The optional Tcl promotion helper was not needed.
- Exact logical fingerprinting settled on `vivado_write_edif_normalized_v1`: Vivado `write_edif -force -security_mode all`, EDIF token canonicalization, writer `status` metadata removal, and `logical-edif-sha256:<sha256>` evidence.
- The loop preserves the initial `FeatureSnapshot` during P4 placeholder iterations. Later real-recipe phases should deliberately refresh feature state after promotions if multi-iteration policy needs updated design features.
- A P4-safe official logical fingerprint cache was added after the core seams to reduce repeated official EDIF exports without weakening equivalence.
- Generated benchmark evidence under `tools/phase4/outputs/` was removed from tracking and ignored after signoff cleanup.

## Validation And Rollback State
- `CheckpointManager` remains the only owner of `official_output.dcp` initialization, scratch clone creation, promotion, rollback, and synchronized engine reload.
- `official_output.dcp` is the authoritative best checkpoint. `scratch_<iteration>.dcp` is the editable candidate checkpoint.
- Every rejection after scratch validation begins goes through rollback cleanup and reloads both Vivado and RapidWright from `official_output.dcp`.
- Promotion overwrites `official_output.dcp` only through `CheckpointManager.promote(...)`, then reloads both engines from the promoted checkpoint.
- RapidWright reload responses are checked against path, byte count, and SHA-256; mismatches fail closed.

## Policy State
- `policy/action_catalog.py` builds the deterministic catalog from the P4 scaffold plus known action IDs/presets.
- `policy/rules.py` consumes `FeatureSnapshot`, typed policy thresholds, current phase, and compact failed-action IDs.
- `policy/action_ranker.py` is deterministic and side-effect-free. It does not parse raw tool output, execute actions, use randomness, or call an LLM.
- `clockopt.once` remains explicitly blocked before P10.
- Future recipe phases must add a real non-scaffold executable status deliberately. Do not mark real P5 recipes as `P4_SCAFFOLD`.

## Acceptance Evidence
- Seam-level P4 handoffs record passing unit, golden, and integration suites for result contracts, equivalence, promotion gates, policy, controller integration, QA hardening, and runtime-safety optimizations.
- Targeted signoff QA rerun passed 85 tests across policy, equivalence, fast gate, promotion gate, candidate/history serialization, schema/golden checks, controller fake integration, and promotion fake integration.
- Full P4 handoff evidence includes repeated unit/golden/integration discovery runs after the QA cleanup pass.
- Real Phase 4 benchmark output on 12 public DCPs showed expected `p4.validation_noop` rejection with `no_contest_fmax_gain`, clean scratch cleanup, unchanged official hashes, and passing equivalence smoke where requested.
- Opt-in real Vivado EDIF determinism smoke exists through `FPL26_REAL_DCP`; it is environment-dependent and skipped when no real DCP is configured.

## Boundaries Held
- No online LLM calls, LLM schemas, LLM client, bandit policy, learned stop rules, or persistent history policy were added.
- No real recipes, Java edit expansion, physopt wrapper, route preset wrapper, replication, detour move, block-register, pblock, tightened-clock, or clock-opt behavior was added.
- No P5+ action is executable through the P4 controller; misconfigured non-noop executable catalog entries are refused before scratch creation.
- Vivado remains the authority for timing, route legality, hold, and pulse width. RapidWright timing is not used as signoff truth.
- History artifacts record decisions; they do not make policy decisions beyond the local P4 failed-placeholder suppression.

## Remaining Risks And Handoff Notes
- Real Vivado EDIF export determinism remains opt-in evidence rather than always-on CI because Vivado availability is environment-dependent.
- Candidate schema could be tightened later to require an equivalence artifact whenever `equivalence_required=true` and `equivalence_ok=true`, including rejected post-equivalence rows. This is a bounded hardening opportunity, not a Phase 4 merge blocker.
- P5 must preserve the P4 placeholder path while adding real recipe execution. P5 should refresh feature state after promoted real candidates and should avoid suppressing future failed attempts by action ID alone.
- Historical P5 handoff note: at P4 exit, P5 was expected to use `EXACT_LOGICAL_HASH` for physical-only recipes. Current P5 instead validates physical-only `RECIPE_CERTIFICATE` payloads for its four implemented recipes; P6 still owns topology-changing certificate semantics.

## Remaining Checkpoint
- Phase 4 is safe to treat as signed off for transition into Phase 5, subject to normal human review of this signoff and the committed cleanup that keeps generated Phase 4 outputs out of git.
