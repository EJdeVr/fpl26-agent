# P6 controlled FF-clone boundary hardening - 2026-05-11

## Context

`ff_driver_fanout_replication_v1` is now certificate-driven and route-viable, but `FanOutOptimization.cutFanOutOfRoutedNet(...)` is no longer treated as the final Fmax path. Official RapidWright docs warn that reliable automatic BEL placement is tricky, and the 2026-05-11 artifacts showed why: `rosetta_digit-recognition_2025.1` had a legal/certificate-valid fallback mutation whose actual replica placement ignored the planner's sink-cluster intent and lost Fmax.

## Implementation

- Added preferred Java worker method evidence `controlled_ff_clone_v1` for FF-driver fanout apply.
- Controlled FF clone is limited to `FDRE`, `FDSE`, `FDCE`, and `FDPE`.
- The controlled path creates the replica FF at the planned site/BEL, preserves `INIT`, connects D/C/CE/reset-or-set boundary pins, creates a sibling replica Q net, moves exactly the selected logical sinks through ECOTools, and runs the existing RW partial repair plus Vivado targeted repair/signoff path.
- Legal-site checks are intentionally narrow: resolved SLICE site/BEL, FF BEL compatibility, empty/free target, source primitive compatibility, and same-clock-region evidence for the selected sink cluster.
- Boundary checks are hard preconditions. D must be non-static and physically evidenced as a routable net with source/sink evidence; C must be clock-like; CE/SR/reset/set pins must preserve the original boundary net or static equivalence.
- Planning now treats controlled-clone legality as candidate-level evidence. Medium FF-only search enumerates bounded source/partition/site topologies, rejects only the specific failed topology when D/C/CE/SR or placement proof is missing, and continues searching before returning a final no-candidate result.
- FF planner score now includes full-topology evidence, not just Q-side sink clustering: selected sink partition, replica site/BEL, D boundary cost, control boundary cost, and a small-replica penalty are recorded in `planner_score_components`.
- `FanOutOptimization` remains as a fallback/baseline when controlled-clone preconditions fail in a way that is still safe and only evidentially incomplete. Once boundary probing proves a D net is site-local/unrouted, the fallback is suppressed so a no-gain or large-loss generic split is not misreported as the final FF-driver result.
- Boundary probing now records per-pin D/C/CE/SR evidence in `planner_score_components.boundary_pin_evidence`: logical/physical net names, physical source/sink/PIP evidence, source site wires, driver cell evidence when recoverable, target site/BEL, classification, repair-scope safety, and route-cost proxy.
- Ambiguous sink recovery now records `sink_recovery_ambiguity` reports with the physical site pin, candidate logical pins, evidence sources checked, and per-candidate BEL/pin/site-wire/EDIF evidence. It still accepts only a unique sink identity.
- Certificate/schema validation now accepts `controlled_ff_clone_v1` as a valid FF-driver worker method while preserving `fanout_optimization_cut_fanout_v1`.

## Benchmark outcomes

- `rosetta_digit-recognition_2025.1`, final run `20260511T163545098425Z`: no mutation was applied. Controlled search considered 12 source objects and rejected 32 controlled FF-clone topologies for the only recoverable data FDRE fanout with `site_local_or_unrouted_d_boundary`. D net `global_training_set_q0[83]` is now classified more precisely than "unproven": `0` physical source pins, `0` physical sink pins, `0` PIPs, source site wire `FFMUXF2_OUT2`, `site_local_only: true`, and no inter-site route evidence. Fallback was suppressed for this proven site-local/unrouted D-boundary condition, avoiding the earlier `FanOutOptimization` no-gain/large-loss mutation path.
- `amd_mini-isp_2025.1`, run `20260511T163709182984Z`: unchanged correct no-mutation rejection. Candidate object pool 8; rejection counts were `unsafe_replication_source_net: 80`, `unrecoverable_source_net_sinks: 24`, and `unsupported_replication_driver: 20`. The obvious FF candidate `isp_int/skidbuffer2_inst/skid_tvalid_reg` drives `skid_tvalid`, is classified control/valid-like, and is rejected before sink recovery. No unsafe valid/control replication was introduced.
- `rosetta_3d-rendering_2025.1`, run `20260511T163755331008Z`: unchanged no-mutation outcome, now with richer ambiguity evidence. Candidate object pool 11; rejection counts were `unrecoverable_source_net_sinks: 200` and `unsupported_replication_driver: 20`. The attractive data-like FDRE fanout remains blocked at site pin `A6`; both candidate logical pins have plausible physical/EDIF/site-wire evidence, so exact sink ownership is still ambiguous and no mutation was attempted.

## Verification

- Java worker compile: `compile_worker(Path('tests/integration/work/p6_controlled_ff_clone_compile'))`
- Python/source/schema tests: `python -m pytest -p no:cacheprovider tests/unit/test_worker_feature_source.py tests/unit/test_replication_certificates.py tests/golden/test_replication_certificate_schema.py -q`
- Client/recipe/contract tests: `python -m pytest -p no:cacheprovider tests/unit/test_rw_worker_client.py tests/unit/test_clustered_replication.py tests/integration/test_rw_worker_clustered_replication_contract.py -q`
- Latest focused validation:
  - `javac -cp <rapidwright-2025.2.1-standalone-win64.jar> -d tools/phase6/_work/rw_worker_classes <rw worker sources>` passed.
  - `python -m pytest -p no:cacheprovider tests/unit/test_worker_feature_source.py tests/unit/test_rw_worker_client.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/golden/test_replication_certificate_schema.py -q` -> `135 passed, 63 subtests passed`.
  - `python -m pytest -p no:cacheprovider tests/integration/test_rw_worker_clustered_replication_contract.py -q` -> `11 passed, 1 skipped, 13 subtests passed`.
- Medium FF-only benchmarks were run only on `rosetta_digit-recognition`, `amd_mini-isp`, and `rosetta_3d-rendering`.
- Generated scratch DCP/EDF cleanup was performed for run IDs `20260511T155150123296Z`, `20260511T155204918982Z`, `20260511T155335616955Z`, `20260511T155423929400Z`, `20260511T160159153910Z`, `20260511T160454544160Z`, `20260511T160539571629Z`, `20260511T163116856307Z`, `20260511T163545098425Z`, `20260511T163709182984Z`, and `20260511T163755331008Z`; the remaining evidence is JSON/Markdown plus official baseline DCPs in the run output directories.

## Follow-up

- Improve only provable sink recovery for ambiguous site pins such as `A6`; do not infer logical sinks from site-pin names alone.
- Improve D-boundary physical evidence recovery only if it can prove the actual source/sink topology of nets such as `global_training_set_q0[83]`.
- Do not classify `no_contest_fmax_gain` alone as the root rejection for FF fanout; it must be tied to placement, sink partition, boundary net, route/hold/pulse, or signoff evidence.

## Addendum - D-source classification and five-DCP FF-only evidence

- The sink resolver now cross-checks physical site pin, exact site wire, BEL pin occupancy, RapidWright physical-to-logical pin mapping, and EDIF net membership before treating a physical sink as one logical sink. This fixed the earlier over-counting pattern where a remapped physical pin name such as `A6` could be mistaken for proof even when the candidate's actual site wire was `B6`.
- Planning artifacts now include `ff_search_summary` even on no-plan rejection. It reports FF sources searched, sink partitions evaluated, legal site/BEL choices evaluated, controlled-candidate counts, decision counts, fallback status, and cap/ambiguity/boundary rejection totals.
- D-boundary evidence now includes `data_source_topology_evidence` and a planner decision. The classifier is intentionally local: it uses physical source evidence plus same-site/source-site cell, BEL-pin, site-wire, and used-site-PIP evidence. It does not scan the whole design and does not guess beyond exposed RapidWright topology.
- `rosetta_digit-recognition_2025.1`, run `20260511T180311341215Z`: no mutation. The only useful FF data fanout still rejects all 160 controlled topologies on D net `global_training_set_q0[83]`, now classified as `local_mux_source` at site wire `FFMUXF2_OUT2` through site PIP `FFMUXF2:BYP` from `F_I`. Planner decision: `compound_ff_clone_required`; lone remote FF clone is not the right topology.
- `amd_mini-isp_2025.1`, run `20260511T172932269165Z`: no mutation. The dominant FF opportunity remains `skid_tvalid`, classified as `control_or_valid_source_out_of_scope`.
- `rosetta_3d-rendering_2025.1`, run `20260511T173139652037Z`: no mutation. The stricter resolver gets past the previous `A6` over-counting ambiguity, recovers 174 logical sinks for the attractive FDRE fanout, then rejects before mutation with `ff_candidate_sink_count_exceeds_cap` because medium FF-only caps `max_candidate_sinks` at 96.
- `ispd16_example2_2025.1`, run `20260511T180422350400Z`: no mutation. The real FDRE fanout `inst_672/Q -> net_519` evaluates 320 controlled topologies; all reject on D net `net_450386`, classified as `local_lut_source` driven by same-site `LUT6` `inst_447899` through site wire `FFMUXD1_OUT1`. Planner decision: `compound_ff_clone_required`; lone FF clone is incomplete.
- `vtr_mcml_2025.1`, run `20260511T175259651253Z`: no mutation. The top FDRE-like source remains blocked by exact sink ownership, now after the stricter site-wire/BEL/EDIF cross-check: physical site pin `F5` still has two surviving logical candidates, so the planner reports `sink_ownership_unproven` rather than guessing.
- A transient `ispd16_example2` run `20260511T173303359280Z` timed out in planning because the first D-source classifier scanned all design cells per topology. The classifier was corrected to inspect only physical source and same-site/source-site evidence; the final `20260511T180422350400Z` run completed in 305s.
