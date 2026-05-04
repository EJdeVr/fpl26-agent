# test_inventory.md

## Purpose
This file records the planned test obligations by phase and boundary. It is a pre-implementation inventory, not a record of executed tests. Use it to know what evidence each phase is expected to produce and what kinds of regressions must be caught.

## Test taxonomy
- **Unit tests** — pure logic, config, math, schemas, small helper behavior
- **Integration tests** — real boundary behavior across Python/Java/Tcl/Vivado/RapidWright seams
- **Golden tests** — stable serialized outputs, schemas, fingerprints, and representative artifacts
- **Negative tests** — malformed input, invalid schema, bad certificate, rollback on failure
- **Benchmark tests** — representative public-benchmark or benchmark-like end-to-end qualification

## Global test rules
- No phase is complete without evidence appropriate to its touched boundary.
- Cross-language, schema, checkpoint, equivalence, and runtime-LLM seams need more than unit tests.
- Do not claim signoff correctness from RapidWright or mock-only tests.
- Every phase should add the minimum coverage needed for the new behavior it introduces; do not defer boundary tests indefinitely.
- Benchmark-facing tests should remain representative and bounded until final qualification phases.

## Phase-by-phase inventory
| Phase | Main implementation goal | Unit tests | Integration tests | Golden / negative tests | Benchmark-facing tests |
|---|---|---|---|---|---|
| P1 | baseline harness, contest-clock metrics, legality checks, checkpoint semantics, initial equivalence contract fields | config parsing, timing math, result-schema serialization, checkpoint-path generation | Vivado startup, DCP open, contest-clock query, official-output promotion, rollback returns both file and in-memory state to prior best | negative legality failures for route/hold/pulse; candidate schema carries equivalence fields | none required yet |
| P2 | persistent RapidWright worker and synchronized checkpoint ownership | client-side request/response helpers, checkpoint fingerprint helpers | Python↔Java worker startup/health, load→write→reload roundtrip, synchronized rollback reload in both engines | negative stale-state / mismatch detection, DTO shape sanity | none required yet |
| P3 | compact feature extraction and config-backed thresholds | feature calculators, threshold parsing, pathology-classifier helper logic | repeated FeatureSnapshot extraction on same checkpoint; stable serialization; threshold values loaded from config | golden snapshot examples and classification cases; negative hidden-threshold detection where practical | at least small representative repeated-run checks on two public designs |
| P4 | deterministic loop, promotion gating, concrete equivalence subsystem | deterministic admission/ranking logic, equivalence-mode dispatch, candidate-store/regression-log helpers | placeholder/no-op iteration from ranking through validation and rollback; promotion gate rejects legal-but-nonequivalent candidate | golden CandidateResult and EquivalenceResult schemas; negative logical-fingerprint mismatch causes rejection | optional single representative end-to-end smoke |
| P5 | cheap recipes: physopt portfolio and selective reroute | recipe wrapper helpers, preset parsing | end-to-end physopt preset path, bounded selective reroute path, repair through Vivado, correct promote/rollback | exact logical-hash unchanged for physical-only cheap recipes; negative illegal reroute fails fast gate | representative smoke on a design where cheap recipe is admissible |
| P6 | clustered replication and certificate-based equivalence | cluster formation, sink partition, certificate assembly/validation helpers | end-to-end clustered replication on synthetic or benchmark-like high-fanout case | negative malformed/missing certificate blocks promotion; regression reload after failed replication | at least one fanout-heavy public or synthetic representative case |
| P7 | detour-guided local movement and fence-aware geometry | site-ranking and candidate-scoring functions | bounded local movement + limited unrouting + repair; unchanged logical fingerprint | regression proving claimed bounded scope preserves unaffected routes when expected | representative detour-heavy case |
| P8 | history, stop rules, contextual bandit/lightweight ranker, public-benchmark overrides | reward updates, stop-rule evaluation, override parsing | repeated low-gain branch triggers switch/stop; deterministic ranker result under fixed state/seed | negative repetitive-action suppression cases; golden logged override examples if used | small representative multi-iteration runs |
| P9 | bounded runtime LLM policy layer | request/response validation, gating logic, budget/time guard helpers | end-to-end safe policy call path with deterministic bypass when ambiguity absent | malformed/out-of-catalog model output blocked; invalid JSON blocked; call-limit enforcement | representative ambiguous-case smoke only |
| P10 | specialist recipes, hardening, and end-to-end qualification | specialist wrapper predicates and restoration helpers | isolated specialist-recipe integration tests; full-system integration across stable boundaries | regression for restored original clock after bootstrap; negative gating for premature specialist admission | public-benchmark qualification under runtime/model-budget constraints |

## Boundary-specific coverage requirements
### Python↔Tcl/Vivado
Must prove:
- contest-clock query correctness
- route/hold/pulse checks work on the intended checkpoint
- correct checkpoint is opened for repair/validation
- Tcl output remains parseable and stable enough for callers

### Python↔Java/RapidWright
Must prove:
- worker stays warm across multiple operations
- DTOs serialize/deserialize coherently
- both sides agree on checkpoint identity after reload
- edit results carry enough scope information for logging and later validation

### Checkpoint ownership and rollback
Must prove:
- scratch is created from current best
- rejected scratch does not contaminate either engine
- promoted scratch overwrites official output and becomes the new loaded state
- rollback is deterministic

### Equivalence
Must prove:
- physical-only actions preserve exact logical-netlist fingerprint
- topology-changing actions emit a complete and valid recipe certificate
- promotion gate rejects nonequivalent candidates even if timing improved

### Runtime LLM
Must prove:
- LLM is bypassed when deterministic policy is clear
- request/response shapes are schema-valid
- out-of-catalog or malformed output cannot alter state
- time and budget guards are enforced

## What is intentionally not required yet
At the pre-implementation baseline:
- no phase-brief-specific test manifests are written yet
- no executed test logs are tracked here
- no benchmark pass/fail record exists yet
- no final qualification bar is asserted beyond what the architecture documents already require

## P1 seam notes
- Seam 1 introduced unit coverage under `tests/unit/` for default/custom config parsing, path normalization, and CLI startup validation. Remaining P1 timing, Vivado/Tcl, checkpoint, result-schema, and equivalence coverage obligations are unchanged.
- Seam 2 introduced unit coverage for contest Fmax math, contest-clock parser validation, fast-gate parser negatives for route/hold/pulse failures, and Vivado-session helper construction. Integration coverage includes a fake persistent Tcl process by default and an opt-in read-only real Vivado smoke controlled by `FPL26_REAL_DCP`.
- Seam 3 introduced unit coverage for checkpoint initialization, scratch-path generation, promotion, rollback, and input/output path separation. Integration coverage verifies the controller initializes official output and opens that checkpoint through a fake Vivado session.
- Seam 4 introduced unit coverage for baseline `CandidateResult` serialization and equivalence placeholder taxonomy. Golden/schema coverage validates the serialized baseline result against `schemas/candidate_result.schema.json` and proves equivalence/rollback fields are required.
- Phase 1 exit hardening added unit coverage for resolving `vivado` through Python path lookup and for overwriting an existing read-only official output checkpoint.
- P2 seam 1 introduced unit coverage for worker-launch command construction, config parsing for `rw_worker.*`, classpath normalization, and malformed/mismatched worker responses. Integration coverage compiles `RwWorkerServer.java` with `javac` into ignored test scratch space, starts it through `RWWorkerClient`, proves health-check response shape, confirms the process remains warm until shutdown, and verifies startup failure surfaces cleanly.
- P2 seam 2 introduced unit coverage for Python checkpoint method dispatch/path normalization and integration coverage for a warm Java worker `load_current` -> `write_current` -> `reload_from` -> `clone_to_scratch` roundtrip using real RapidWright `Design.readCheckpoint` / `writeCheckpoint` on the small `vexriscv` public DCP. Negative integration coverage verifies `write_current` fails cleanly when no checkpoint is loaded.
- P2 seam 3 introduced unit coverage for checkpoint SHA-256 identity generation, synchronized Vivado/RW promote and rollback reloads, and negative RW identity mismatch rejection. Integration coverage verifies the baseline controller can load both fake engines from the initialized official checkpoint.
- P2 seam 4 introduced unit coverage for Python DTO shell serialization, Java DTO mirror field/schema sanity, and malformed RW identity response rejection.
- P3 seam 1 introduced unit coverage for typed threshold parsing, missing threshold rejection, and `FeatureSnapshot` serialization. Golden/schema coverage validates a serialized `FeatureSnapshot` against `schemas/feature_snapshot.schema.json` and rejects an invalid pathology enum value.
- P3 seam 2 introduced unit coverage for malformed/incomplete worker feature response rejection and updated Python/Java DTO mirror sanity for the worker-side `FeatureResponse` subset. Integration coverage compiles the real Java worker, loads public `vexriscv_re-place_2025.1.dcp` and `amd_mini-isp_2025.1.dcp`, calls `RWWorkerClient.get_feature_snapshot(...)` through the persistent Python↔Java boundary twice for each loaded checkpoint, and verifies stable repeated full `FeatureSnapshot` assembly.
- P3 seam 3 introduced unit coverage for all Python feature calculators, design-scale bucketing, and deterministic pathology classification including shared-fanout, detour-dominated, and mixed cases.
- P3 seam 4 introduced unit coverage for declarative action preset shape/action-ID alignment and CLI active-threshold logging. Golden coverage verifies repeatable serialized high-fanout and detour-heavy classified `FeatureSnapshot` examples.
- P3 QA hardening added `features/snapshot.py` unit coverage proving final snapshots use Vivado `ContestClockMetrics` instead of worker timing-like fields, schema validation of assembled snapshots, two benchmark-like fixture snapshots with distinct scale buckets, malformed worker support-response rejection, config-backed feature-extraction threshold parsing/missing-key rejection, Java source regression coverage against the old proxy constants/formulas, and repeated full `FeatureSnapshot` assembly from real worker responses on two public DCPs. Controller integration coverage now asserts the baseline harness returns a classified `FeatureSnapshot`; worker integration coverage includes a regression that fails if detour ratios revert to the old `1 + net_delay_fraction` proxy.
- P3 contest-path corrective hardening added parser coverage for `FPL26_CONTEST_PATH`, including escaped `|`, spaces, backslashes, escaped explicit startpoint/endpoint pins, per-net `net_source_pins` / `net_sink_pins`, delay fields, multiple paths, and rejection of compacted/shifted branch lists where branch counts do not match `nets`. It also added worker-client and final-snapshot rejection of any `critical_path_source` other than `vivado_contest_paths`, Java source coverage that missing contest path evidence is not converted to empty paths, worker negative coverage for empty critical-path evidence, and real-worker repeated extraction on `vexriscv_re-place_2025.1.dcp` plus `amd_mini-isp_2025.1.dcp` using captured Vivado path rows parsed by the production parser.
- P3 detour/endpoint corrective tests now fail if routed detour regresses to whole-routing-tree PIP count, shortest PIP-hop count, corridor PIP fallback, implicit `pins[2*i]` global-order pairing, or an arbitrary first sink, and fail if `block_endpoint_mix` counts interior path cells instead of endpoint cells. Source regression coverage requires explicit branch pin fields, the official contest-style downstream-node to upstream-node map, sink-to-source walk, and tile-to-tile Manhattan accumulation. Current real-worker assertions include deterministic repeated snapshots on both public DCPs, populated path-family/geometry/detour/congestion/fragility families, exact detour values for both public DCPs, a scrambled global `pins` list regression for `amd_mini-isp`, and endpoint-only `block_endpoint_mix` where interior LUT cells do not dilute a BRAM endpoint classification.
- P3 fanout-cluster corrective tests now fail if `fanout_cluster_score` regresses to hottest-net top-path frequency or average pairwise sink dispersion. Source/formula coverage requires worker-side sink tile collection, farthest-apart two-cluster seeding, centroid separation, balance penalty, compactness penalty, normalization to `[0, 1]`, high score for two tight separated groups, lower score for smooth smear, and zero for degenerate cases. Worker-client, final-snapshot, and schema coverage reject out-of-range scores.
- P3 endpoint/hard-block corrective tests now cover CLB/DSP/BRAM/URAM endpoint mix categories, schema rejection of non-category endpoint keys, DTO mirror use of `blockEndpointMixClb`, and Java source regressions where FF/LUT endpoints are omitted or IO columns masquerade as hard-block crossings. Real-worker integration now expects mixed CLB/BRAM endpoint evidence on `amd_mini-isp`.
- P3 spread corrective tests now fail if worker spread regresses to max sequential cell-to-cell distance. Source coverage requires `TimingGraphService` to emit `bbox.span()` and `GeometryService` to aggregate `path.pathSpreadTiles`; Python module coverage includes a large-footprint path plus deterministic zero spread for missing/unplaced evidence.
- P3 selected-branch semantic correction tests now fail if multisink whole-net PIPs can inflate spread, if clock-region span regresses to unique clock-region count instead of coordinate span, if endpoint hard-block involvement contributes to `hard_block_crossing_score`, if congestion becomes site-density-only, if route fragility becomes only a detour-ratio fraction, or if the `FeatureSnapshot` public field/schema names drift. Real-worker repeated extraction on both public DCPs now asserts deterministic branch-local detour values after stricter selected-branch walks.
- P3 review pressure-correction tests now fail if zero-PIP/site-local branches become fragile solely from `alternateRoutingRichness == 0.0`, if zero-PIP/direct branches contribute route pressure, if congestion can only respond to site density or branch overlap/reuse, or if hard-block crossing misses selected-branch DSP/BRAM/URAM interface-route tiles while still rejecting endpoint-only hard-block involvement, IO-only columns, and whole-net unrelated branch evidence.
- P3 config-governance corrective tests now cover default/custom `feature_extraction` design-scale thresholds, default/custom `route_fragility_detour_ratio_min`, worker request payload propagation, Java source rejection of invalid route-fragility cutoff values, and rejection of NaN/Infinity policy and feature-extraction numeric thresholds. Existing active-threshold logging includes the expanded `feature_extraction.to_dict()`.
- P3 benchmark-override tests cover default loading with no override, matched benchmark override merge for policy and feature-extraction thresholds, unknown benchmark fallback to defaults, invalid override key rejection, invalid override type rejection, and CLI logging of `benchmark_override_applied`.
- P3 DTO-boundary clarification tests assert Java/Python `FeatureResponse` is a worker support subset and that full `FeatureSnapshot` fields such as benchmark ID, Vivado contest metrics, hold margin, and pathology remain Python/schema-owned.
- P1/P3 fast-gate corrective coverage now includes Tcl mock tests for a clean routed/hold/pulse pass, explicit route failures from `PLACED_FULLY`/`ROUTED_FULLY`/`PARTIALLY_ROUTED`/`ERRORS_IN_ROUTES`, infrastructure-error records for route-command errors, missing hold paths, and unparseable pulse-width reports, plus parser coverage that `FPL26_FAST_GATE_ERROR` raises instead of becoming a normal failed candidate. The Phase 3 benchmark serializer now preserves the raw successful fast-gate line for later diagnostics.
- Optional live Vivado smoke remains opt-in through `FPL26_REAL_DCP`; on 2026-05-02 it was run against both `vexriscv_re-place_2025.1.dcp` and `amd_mini-isp_2025.1.dcp` and passed outside the sandbox after an initial sandboxed Vivado user-app startup failure. The smoke now asserts every live path has `len(net_source_pins) == len(nets)`, `len(net_sink_pins) == len(nets)`, and non-empty branch pin names. CI-stable proof does not rely solely on live Vivado because sandbox/CI environments may skip it.
- P3 contest-path branch-net alignment tests now fail if `contest_clock.tcl` reintroduces an independent path-level `get_nets -of_objects $path` list, if branch nets are not resolved from the same adjacent source/sink pin pair as `net_source_pins[i]` / `net_sink_pins[i]`, if hierarchical branch resolution stops using `get_nets -segments`, if ambiguous branch-net resolution is not surfaced as a Tcl error, or if `TimingGraphService.resolveContestNet` stops honoring an explicitly exported zero-PIP branch net before trying SitePinInst-derived alternate nets.
- P3 benchmark timeout corrective tests now fail if `contest_clock.tcl` performs segment lookup before checking matching immediate branch nets, if per-query branch net-name caching disappears, or if the standalone Phase 3 benchmark stops issuing its benchmark-only `close_design -quiet` cleanup before opening the next unrelated DCP. Live outside-sandbox benchmark evidence on 2026-05-03 covered bounded `vtr_mcml_2025.1.dcp`, bounded `amd_mini-isp_2025.1.dcp`, and the full 13-DCP benchmark with default Vivado command timeout.
- P3 pathology calibration tests now fail if confidence regresses to raw saturated threshold score, if near-tied pathologies are not reported as `mixed` with confidence reflecting the strength of the near-tie evidence, if repeated critical nets alone imply `shared_fanout` without graded hot-fanout or sink-cluster evidence, if one hot net alone saturates shared fanout, if peak detour without mean detour support dominates classification, if extreme spread/clock-region-span evidence loses to generic routing saturation, if near-threshold spread plus clock-region support becomes overconfidently single-cause instead of ambiguous, if non-mixed confidence stops reflecting margin over the runner-up score, if `block_endpoint` is driven by route-column crossing instead of `block_endpoint_mix`, or if the Phase 3 benchmark tool includes generated Output/Scratch DCPs by default instead of requiring `--include-output-dcps`.
- P3 feature-vector shape delta tests now cover the five added policy-facing fields (`critical_region_clb_site_headroom`, `max_hot_net_fanout`, `max_shared_net_path_count`, `max_shared_cell_path_count`, `fanout_cluster_score_max`) across Python dataclass serialization, JSON schema, Python worker-response validation, Java DTO mirror/source strings, final snapshot assembly fixtures, golden snapshots, controller fixtures, and real repeated worker extraction. Negative coverage rejects out-of-range `congestion_score`, `hard_block_crossing_score`, `route_fragility_score`, `critical_region_clb_site_headroom`, `fanout_cluster_score`, and `fanout_cluster_score_max`; config coverage includes `feature_extraction.site_headroom_margin_tiles`; classifier coverage now fails if near-zero WNS with `hold_margin_min_ns=None` is classified as `clock_sensitive`.
- P3 timeout corrective tests now cover typed `rw_worker.checkpoint_timeout_sec` and `rw_worker.feature_timeout_sec` config loading plus client dispatch that uses the checkpoint timeout for DCP load/write/reload/clone calls and the feature timeout for `get_feature_snapshot`, while preserving the short general request timeout for cheap worker RPCs.
- P4 seam 1 introduced unit coverage for expanded `CandidateResult`, concrete `EquivalenceResult`, append-only candidate-store paths, and compact regression JSONL records. Golden/schema coverage validates baseline, rejected, and promoted candidate results plus passing/failing exact-hash equivalence examples.
- P4 seam 2 introduced unit coverage for EDIF-token canonicalization, EDIF writer `status` metadata stripping, exact logical-hash match/mismatch dispatch through a fake Vivado EDIF exporter, fail-closed missing fingerprint inputs, stale raw/canonical EDIF cleanup when export fails or writes nothing, cleanup of stale after-artifacts when before export fails, checked `VivadoSession.write_logical_edif(...)` success/error records, rejection of echoed success text, and fail-closed recipe-certificate behavior for missing, malformed, and parseable-but-unimplemented certificates. The equivalence tests use repo-local `tests/unit/work/` directories because Python `TemporaryDirectory` creates inaccessible folders in the current Windows sandbox.
- P4 seam 3 introduced unit coverage for fast-gate reason mapping, fast-gate tool-error fail-closed behavior, contest-clock promotion delta math, no-gain rejection, contest-clock name mismatch rejection, promotion-gate fast-failure rollback, no-gain rollback before equivalence, logical-hash mismatch rejection, missing equivalence artifact rejection, and successful promotion through `CheckpointManager.promote(...)`. Fake-engine integration coverage now proves gain-but-nonequivalent candidates roll back and write artifacts, while legal/gain/equivalent candidates promote and reload both Vivado and RW worker from `official_output.dcp`.
- P4 seam 4 introduced unit coverage for scaffold-only `p4.validation_noop` catalog metadata, phase-gated admission, non-executable P5+ action entries, `clockopt.once` blocking before P10, future action relevance without executability, deterministic rank ordering, and the valid "no executable action" result when compact history suppresses a repeated placeholder attempt.
- P4 seam 5 introduced fake-engine controller integration coverage for a full placeholder/no-op iteration that rejects no-gain and rolls back both engines while writing candidate/regression artifacts, a legal/gain/equivalent placeholder that promotes through `CheckpointManager.promote(...)` and reloads both engines, clean second-iteration `no_executable_action` termination after compact failed-placeholder history, and a controller guard that refuses a misconfigured non-noop executable catalog entry before scratch creation.

## Update rules
Update this file when:
- a phase introduces a new test class or removes one,
- a new risky seam appears,
- a new failure mode deserves a dedicated negative test,
- benchmark qualification scope changes materially.
