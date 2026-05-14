# open_issues_ledger.md

## Purpose
This file tracks unresolved design questions and decision points that are known before implementation begins. These are not blockers unless marked as such. They are the questions Codex and the human operator should not silently answer by accident during coding.

## Status vocabulary
- **open** — unresolved and still relevant
- **needs human choice** — should not be settled implicitly by implementation convenience
- **phase-owned** — later phase owns the detailed resolution
- **blocked** — implementation should not proceed past the relevant seam without a decision
- **resolved** — keep only briefly until the next cleanup pass or move the result elsewhere

## Issues
| ID | Status | Phase owner | Issue | Why it matters | Desired resolution artifact |
|---|---|---:|---|---|---|
| O01 | phase-owned | P8/P10 | P3 baseline snapshot wiring still derives `benchmark_id` as `Path(input_dcp).stem`, but prompt-approved P3 override plumbing now supports `configs/public_benchmarks.yaml` keyed by that ID for policy and feature-extraction thresholds. Richer contest benchmark identity and run-directory behavior remains deferred. | Benchmark identity still affects run directories, logs, contest integration, and future benchmark-specific override naming. | `interface_inventory.md`, `README.md`, later benchmark override docs |
| O02 | resolved | P2 | Exact local transport between Python and the Java RapidWright worker is fixed for P2 seam 1 as line-delimited JSON over stdin/stdout of a persistent local Java subprocess. | This affects client/server lifecycle, error handling, and tests. | `interface_inventory.md` |
| O03 | resolved | P2 | Checkpoint reload identity is fixed as `{path, byte_count, sha256}` over the checkpoint file, with RW responses checked against the disk identity. | Rollback/promotion correctness depends on verifying both engines reloaded the same state. | `interface_inventory.md`, tests |
| O04 | resolved | P4 | Exact logical-netlist fingerprint extraction is fixed as Vivado `write_edif -force -security_mode all` from explicit before/after DCP paths plus Python EDIF-token canonicalization and `logical-edif-sha256:<sha256>` comparison. | Physical-only equivalence now has a stable exact-hash method with raw/canonical EDIF evidence artifacts and a negative mismatch test. | `interface_inventory.md`, `validation/equivalence.py`, `VivadoSession.write_logical_edif`, `tests/unit/test_equivalence.py` |
| O05 | resolved | P6 | Exact recipe-certificate format for clustered replication and future topology-changing actions is not fixed. | P6 seam 1 fixes the clustered-replication certificate schema and validation/equivalence dispatch path before replication action execution. Future non-replication topology-changing actions may add their own certificate shapes instead of reusing this one blindly. | `schemas/replication_certificate.schema.json`, `interface_inventory.md`, `validation/recipe_certificates.py` |
| O06 | resolved | P0 | Benchmark input/output/artifact directory convention is fixed for Phase 0: original public DCPs live under `C:\THESIS\fpl26-benchmarks\Input\`; mutable outputs belong under `C:\THESIS\fpl26-benchmarks\Output\`; scratch checkpoints belong under `C:\THESIS\fpl26-benchmarks\Scratch\`. | Prevents accidental mutation of original benchmarks and affects smoke/setup documentation. | `AGENTS.md`, `docs/setup/phase0_windows.md`, `benchmarks/public/manifest.yaml` |
| O07 | open | P0 | Handoff file naming convention is not fixed. Phase briefs are human-authored and must not be created or filled by Codex. | Prevents agents from inventing scope docs or inconsistent handoff names during implementation. | repo-memory convention note later |
| O08 | resolved | P4 | P4 seam 1 fixes generated candidate and equivalence artifact destinations as `artifacts/runs/<benchmark_id>/<run_id>/` and `artifacts/equivalence/<benchmark_id>/<run_id>/`; compact regression records use `regressions.jsonl` in the run directory. | Gate and controller seams can now depend on stable generated-evidence locations without committing generated records. | `interface_inventory.md`, `candidate_store.py`, `regression_log.py` |
| O09 | resolved | P3 | Exact design-scale bucketing policy is config-governed in P3: defaults preserve `small < 50k`, `medium < 200k`, `large < 750k`, and `huge >= 750k` using `lut_count + ff_count`, with thresholds exposed under `feature_extraction.design_scale`. | Action admission and conservatism depend on scale. | `features/baseline.py`, `config.py`, `interface_inventory.md` |
| O10 | phase-owned | P5/P10 | P5 hardening uses scoped physopt modes (`scoped_routing_opt`, `scoped_placement_routing_opt`) and hybrid selective reroute (`branch_subtree` RW damage plus bounded net-scoped Vivado repair). Normal reroute repair maps `repair_mode:auto` to one-net-at-a-time `targeted_nets_delay` with immediate route-clean validation; explicit `targeted_nets_auto_delay` remains available only as an opt-in bounded net-set mode. RapidWright owns final reroute candidate-scope validation from a bounded candidate pool. P5 promotion uses physical-only recipe certificates for the four P5 recipes. Legacy `RuntimeOptimized`/`Explore`, Vivado-only pin-string unroute, `targeted_pins_auto_delay`, preserve-route repair fallback, specialist-wrapper preset naming, and any future non-default route directive remain outside the active P5 optimizer surface. | Action IDs, config presets, Tcl wrappers, RW worker surface, certificate validation, and tests must align. | `configs/action_presets.yaml`, `interface_inventory.md` |
| O11 | resolved | P0/P1 | Phase 0 support tooling scope now includes git hygiene, benchmark manifest/provenance, setup notes, source caveats, and lightweight PowerShell checks. | Could affect whether environment smoke scripts or setup notes are added next. | `tools/phase0/`, `docs/setup/phase0_windows.md` |
| O12 | open | P8/P9 | Exact deterministic-confidence metric used to decide whether the LLM may arbitrate is not yet fixed. | LLM restraint depends on a concrete and testable gate. | config + policy docs |
| O13 | phase-owned | P10 | Exact qualification bar for the final public benchmark suite is not yet written down in repo-native artifacts. | Needed before calling the system competition-ready. | README or benchmark qualification doc |
| O14 | resolved | P2 | P2 worker path normalization is fixed as Python absolute POSIX-style strings consumed by Java `Path.of(...).toAbsolutePath().normalize()`. | Prevents Windows quoting/path drift across the stdio JSON boundary. | `interface_inventory.md`, `rw_worker_client.py`, Java checkpoint tests |
| O15 | resolved | P2 | P2 worker-side service shells exist now for feature, edit, and geometry surfaces, but only as explicit placeholders. | Prevents later phases from redesigning the Java surface while avoiding Phase 3/recipe leakage. | `interface_inventory.md`, Java service shell tests |
| O16 | resolved | P3 | P3 seam 1 fixed `FeatureSnapshot.block_endpoint_mix` as a compact numeric JSON object and made `hold_margin_min_ns` nullable until a later P3 seam wires an authoritative cheap source. | Prevents schema consumers from treating unavailable hold margin as signoff evidence or inventing endpoint-mix shapes. | `interface_inventory.md`, `schemas/feature_snapshot.schema.json` |
| O17 | resolved | P3 | P3 seam 2 fixed `FeatureResponse` as a worker-side subset rather than a full `FeatureSnapshot` mirror. | Keeps authoritative Vivado contest timing and Python snapshot assembly out of the Java worker while proving real feature transport. | `interface_inventory.md`, worker feature tests |
| O18 | resolved | P3 | P3 QA hardening replaced whole-design synthetic worker feature proxies with Vivado contest critical-path identity, aligned explicit per-net branch pins, RapidWright critical-object evidence, official contest-style node-chain branch detour, critical-geometry, endpoint-only resource mix, and fabric/site support evidence. | P3 feature semantics require contest-clock path populations to come from Vivado and support data to come from real extractors while keeping Vivado as signoff truth. Detour must not use global pin-list order, compacted/shifted branch fields, whole routing-tree PIP count, shortest hop count, corridor fallback, or an arbitrary sink, and endpoint mix must not count interior path cells. | `contest_clock.tcl`, `TimingGraphService.java`, `GeometryService.java`, `interface_inventory.md`, worker feature tests, live Vivado smoke |
| O19 | resolved | P4 | P4 validation-only placeholder action is represented as scaffold-only action ID `p4.validation_noop`, not as an `ActionId` enum member, action preset, public recipe family, LLM action, or benchmark tactic. | Controller seam 5 can drive the validation loop without admitting unimplemented P5+ recipes or polluting the public action catalog. | `policy/action_catalog.py`, `interface_inventory.md`, policy action tests |
| O20 | resolved | P4 | P4 seam 4 adds no new policy thresholds; deterministic action admission/ranking uses existing typed `PolicyThresholds` plus catalog metadata. | Avoids hidden threshold drift and keeps config/default parsing unchanged for the deterministic policy scaffold. | `policy/rules.py`, `policy/action_ranker.py`, `interface_inventory.md`, policy action tests |
| O21 | phase-owned | P6/P7 | Equivalent-driver rewire remains outside the current scoring-revamp fix scope. Mixed-mode seven-DCP benchmarking found `rosetta_digit-recognition_2025.1` can select an equivalent-driver plan whose apply path rejects with `replication_change_scope_invalid` because the selected sink count exceeds `max_candidate_sinks`; `rosetta_3d-rendering_2025.1` can select a certificate-clean equivalent-driver rewire that later rejects for generic `no_contest_fmax_gain`. | The current task owner explicitly deferred equivalent-driver logic. These are evidence-backed outcomes for the benchmark seam, but later equivalent-driver work should add planner-side cap/ranking diagnostics and no-gain diagnosis without weakening certificate or Vivado gates. | later equivalent-driver handoff, `ClusteredReplicationService.java`, `promotion_gate.py`, equivalent-driver tests |

## Blockers to avoid settling implicitly
The following should not be “decided” by whichever implementation happens first:

- the Python↔Java transport mechanism
- the checkpoint fingerprint method
- topology-changing certificate formats outside clustered replication remain phase-owned by their future action families
- benchmark directory conventions are resolved for Phase 0; revisit only if contest integration requires a different runtime entry shape
- handoff naming conventions

If work touches one of those seams, stop and record the decision explicitly in the appropriate repo-memory artifact.

## What is intentionally absent right now
Phase briefs are human-authored scope controls. This ledger does not contain handoff notes, because those are created during actual work.

## Update rules
Update this ledger when:
- a new unresolved design issue appears,
- a human-approved decision resolves an issue,
- an issue becomes a blocker for the next phase,
- an issue proves to be a false concern and can be retired.
