# invariants_checklist.md

## Purpose
This file is the auditable list of non-negotiable rules. It is the first checklist to consult during implementation, review, regression triage, and phase-completion audits.

If a candidate implementation conflicts with this file, the implementation is wrong unless a human has explicitly approved a change and both `AGENTS.md` and this file were updated together.

## How to use this checklist
- Treat every unchecked invariant as a blocker at review time.
- When a seam changes a durable rule, update this file in the same patch.
- During review, check the touched files against the relevant section only; do not skim past the high-risk invariants.

---

## A. Contest-semantic invariants
- [ ] The optimizer targets the contest clock explicitly, not generic overall WNS.
- [ ] Contest-clock Fmax is derived from the contest-clock period and WNS only.
- [ ] The output must remain fully routed, hold-clean, pulse-width-clean, and functionally equivalent.
- [ ] The best legal candidate is mirrored to the official output path immediately after promotion.
- [ ] The implementation never assumes “timing met” is enough unless that explicitly means the contest-clock objective plus signoff gates.

## B. Warm-session and checkpoint invariants
- [ ] Vivado and RapidWright are designed to stay warm during the run.
- [ ] Cold restarts are fallback paths, not the normal control path.
- [ ] `official_output.dcp` is the durable authoritative best legal checkpoint on disk.
- [ ] Tool sessions may remain loaded on a byte-proven working best or saved candidate for the current best generation; they do not have to be loaded from the `official_output.dcp` path when lifecycle provenance proves the state.
- [ ] Low-level `VivadoSession.open_checkpoint(...)` and `RWWorkerClient.reload_from(...)` remain literal explicit-load methods; any load skipping belongs only in the higher-level lifecycle coordinator.
- [ ] Feature extraction and action selection require every engine used by the selected contract to be on clean best for the current generation.
- [ ] Candidates are saved to explicit candidate/scratch DCP paths before promotion or evidence persistence.
- [ ] Rejection reloads every dirty or stale required engine before another action can be selected.
- [ ] Promotion overwrites `official_output.dcp` immediately, verifies the promoted file identity, and reloads only engines that missed the promoted mutation or are stale.
- [ ] When lifecycle proof is supplied but stale or incomplete, the path-based fallback must reconcile lifecycle to the explicit official reload/promotion or mark lifecycle unknown before any next action.
- [ ] No engine is allowed to continue from a rejected scratch checkpoint.

## C. Measurement and signoff invariants
- [ ] Vivado is the only signoff and legality oracle.
- [ ] RapidWright timing or RWRoute outputs may be used for ranking/localization only.
- [ ] Contest-clock queries are explicit and authoritative.
- [ ] Fast-gate logic and promotion-gate logic remain separate.
- [ ] Every promoted candidate has authoritative legality, hold, pulse-width, and contest-clock evidence.

## D. Equivalence invariants
- [ ] Equivalence is a promotion gate, not a comment.
- [ ] Every recipe declares its equivalence class before entering the action catalog.
- [ ] Physical-only actions require exact logical-netlist preservation checks.
- [ ] Topology-changing actions require a validated recipe-local equivalence certificate.
- [ ] Improvement without equivalence is still failure.
- [ ] Candidate results carry the fields needed to explain equivalence requirements, verdict, and artifact path.

## E. Schema and boundary invariants
- [ ] Cross-language boundaries are schema-backed and versioned.
- [ ] Dataclass, schema, and DTO changes are synchronized in the same phase/seam.
- [ ] A boundary contract is not allowed to drift implicitly.
- [ ] Tcl helpers expose bounded, parseable contracts rather than ad hoc textual behavior.
- [ ] Runtime LLM request/response shapes are schema-validated before use.

## F. Config-governance invariants
- [ ] Every heuristic threshold lives in config.
- [ ] Benchmark-specific overrides live in `configs/public_benchmarks.yaml`.
- [ ] Terms such as *moderate*, *strong*, *weak*, and *near zero* are backed by named config keys.
- [ ] Active threshold values are logged in the run record.
- [ ] Action IDs/preset names/config references remain aligned across policy, recipes, and schemas.

## G. Runtime LLM invariants
- [ ] There is no online LLM usage before Phase 9.
- [ ] After Phase 9, the LLM only chooses among schema-listed actions and presets.
- [ ] The LLM is called only when deterministic policy cannot clearly decide or when an approved bounded call point applies.
- [ ] Invalid model output cannot change optimizer state.
- [ ] The model never emits unrestricted Tcl, arbitrary ECOs, or an unbounded action space.
- [ ] Runtime remote access remains limited to OpenRouter.

## H. Stop-rule and search-discipline invariants
- [ ] The optimizer does not spend the hour on repeated near-identical failed heavy actions.
- [ ] Broad search branches have explicit abandonment criteria.
- [ ] Large/huge designs are treated conservatively.
- [ ] Heavy actions with repeated no-gain outcomes are deprioritized or abandoned rather than retried by habit.
- [ ] Cheap deterministic policy and history-based controls are used before paying model cost.

## I. Recipe-specific invariants
- [ ] Cheap physical-only recipes preserve logical topology.
- [ ] Clustered replication is not shipped before the certificate path exists.
- [ ] `clockopt.once` is not admitted before Phase 10 even if the enum exists earlier.
- [ ] Tightened-clock bootstrap restores the original constraint state before any final promotion.
- [ ] Geometry heuristics guide ranking and movement but do not replace tool legality or authoritative coordinates.

## J. Repo-process invariants
- [ ] Work remains phase-oriented.
- [ ] Later-phase runtime behavior is not pulled forward casually.
- [ ] One mutable implementation thread/worktree is used by default per phase.
- [ ] High-risk seams receive separate review.
- [ ] Repo-memory files are updated when durable repo truth changes.
- [ ] A handoff note exists after a bounded seam or review that materially changes repo state.
- [ ] Phase briefs define phase boundaries; code changes do not silently redefine them.

---

## Review focus by touched area
### If a patch touches `controller.py`
Check:
- checkpoint ownership
- stop conditions
- promotion timing
- correct use of features/policy/validation boundaries
- no phase leakage

### If a patch touches `vivado_session.py` or `tcl/*.tcl`
Check:
- authoritative contest-clock semantics
- parseable Tcl output
- correct checkpoint target
- no accidental policy logic in Tcl

### If a patch touches `rw_worker_client.py`, Java worker files, or DTOs
Check:
- DTO/schema synchronization
- reload semantics
- scratch ownership
- no signoff logic leaking into Java

### If a patch touches `equivalence.py`, `promotion_gate.py`, or recipe certificate logic
Check:
- the declared equivalence mode matches the recipe/action contract
- artifact path and verdict logging
- rejection on missing or malformed proof
- P5 physical-only certificates validate only whitelisted mutation surfaces and do not bless topology changes
- no legal-but-nonequivalent promotion path

### If a patch touches policy, config, or action presets
Check:
- thresholds are named and logged
- action IDs match schemas and presets
- `clockopt.once` gating remains correct
- no hidden benchmark hacks

## Update rules
Update this checklist when:
- a durable invariant is added, clarified, split, or retired,
- a previously ambiguous hard rule becomes explicit,
- review finds that two invariants should be separated for auditing.
