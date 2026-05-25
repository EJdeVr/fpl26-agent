# Feature Extractor

This document describes the current Phase 3 `FeatureSnapshot` vector, how each
field is computed, and how reviewers should interpret the values. It is meant to
be read alongside the implementation, not as a replacement for tests.

The live implementation is intentionally more specific than the original source
docs in several places. The source architecture described a compact policy
vector; the implemented extractor now enforces Vivado contest-path provenance,
adds several policy-facing severity/feasibility fields, and documents bounded
proxy semantics more tightly.

## Source Basis

Primary source materials:

- `docs/sources/2_full_concrete_architecture.pdf`
  - Defines the Python control plane, persistent Java RapidWright worker,
    Vivado-as-truth split, Phase 3 compact feature vector, and policy-layer
    schema.
  - Appendix A contains the original `FeatureSnapshot` shape. The current live
    vector extends that shape with five later-added fields.
- `docs/sources/1_fpga_timing_overview.json`
  - Defines timing concepts used by the extractor: setup/hold slack, data path
    delay, net delay versus logic delay, routing detours, fanout geography,
    clock-region span, hard-block effects, shared path objects, endpoint
    resources, and action-relevant pathology patterns.
- `docs/sources/1_Physical_layout.JSON`
  - Defines the strict physical model for UltraScale+ `xcvu3p`: nonuniform
    column-based fabric, clock regions, CLB/SLICE/DSP/BRAM/URAM resources,
    tiles, sites, wires, PIPs, nodes, and clock network hierarchy.
- `docs/sources/1_NL_Physical_layout_explanation.pdf`
  - Explains the mental model behind the implementation: a routed DCP is a
    physical program over BELs, sites, tiles, wires, nodes, and PIPs; Vivado is
    the signoff timing/legality authority; RapidWright supplies deterministic
    physical support data.

Important implementation files:

- `src/fpl26_agent/types.py`
  - Python dataclasses for `FeatureResponse` and `FeatureSnapshot`.
- `schemas/feature_snapshot.schema.json`
  - Public JSON schema for the final snapshot.
- `src/fpl26_agent/features/snapshot.py`
  - Final Python assembly, worker-response validation, schema validation, and
    pathology-classifier invocation.
- `src/fpl26_agent/features/pathology_classifier.py`
  - Converts the feature vector into `pathology_guess` and
    `pathology_confidence`.
- `src/fpl26_agent/sessions/rw_worker_client.py`
  - Validates Java worker feature responses before Python assembly.
- `java/rw_worker/src/main/java/com/fpl26/rw/FeatureService.java`
  - Orchestrates Java-side extraction from the loaded DCP.
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`
  - Computes contest-path delay fractions, repeated-object counts, detour
    evidence, high-fanout evidence, endpoint mix, and per-branch route support.
- `java/rw_worker/src/main/java/com/fpl26/rw/GeometryService.java`
  - Computes physical spread, clock-region span, CLB headroom, hard-block route
    crossing, congestion proxy, and route-fragility proxy.
- `java/rw_worker/src/main/java/com/fpl26/rw/dto/FeatureResponse.java`
  - Java DTO and JSON serialization contract for worker features.
- `configs/default.yaml`
  - Default extraction knobs and policy thresholds.
- `tools/phase3/run_feature_extractor_benchmark.py`
  - Benchmark/reporting tool that serializes the vector for Phase 3 review.

## Extraction Pipeline

1. Vivado opens the DCP and reports contest-clock timing for
   `clk_fpl26contest`.
2. Vivado exports selected critical path records. These include path identity,
   startpoint/endpoint pins, ordered cells, ordered nets, per-net source pins,
   per-net sink pins, and Vivado delay split.
3. The persistent RapidWright worker loads the same DCP and computes physical
   support evidence only for those Vivado-selected contest paths.
4. Python assembles the final `FeatureSnapshot` from:
   - Vivado contest metrics.
   - Vivado fast-gate hold/route/pulse evidence.
   - Java worker physical features.
   - Python deterministic pathology classification.
5. The final snapshot is validated against `schemas/feature_snapshot.schema.json`.

The current extractor rejects worker evidence unless
`critical_path_source == "vivado_contest_paths"` and `critical_path_count > 0`.
This is important: RapidWright is not treated as an independent timing oracle.
It supplies geometry and route evidence around Vivado's contest-critical paths.

## Shape Differences From The Original Architecture PDF

The original `2_full_concrete_architecture.pdf` policy schema already contained
most of the current fields. The live vector differs in these intentional ways:

- Added `critical_region_clb_site_headroom`.
- Added `max_hot_net_fanout`.
- Added `max_shared_net_path_count`.
- Added `max_shared_cell_path_count`.
- Added `fanout_cluster_score_max`.
- `block_endpoint_mix` uses lowercase keys: `clb`, `dsp`, `bram`, `uram`. The
  architecture PDF showed uppercase keys.
- `block_endpoint_mix` is endpoint-only. It uses Vivado path startpoint and
  endpoint cells, not every interior path cell.
- `hard_block_crossing_score` is route-crossing-only. It measures selected
  branch route traversal through hard-block columns and is separate from
  endpoint hard-block involvement.
- Bounded proxy fields are now contractually `[0, 1]` in schema, Python worker
  validation, Python snapshot assembly, and Java DTO validation.
- `mean_detour_ratio_top10` means top detour branches/nets, not top timing
  paths.
- `shared_*_top20` counts distinct repeated objects across selected top paths.
  The later-added `max_shared_*_path_count` fields capture dominance/frequency.

## Common Support Concepts

### Selected Critical Paths

The default extraction count is `feature_extraction.critical_path_count`, which
is `20` in `configs/default.yaml`. Field names that contain `top20` refer to up
to that configured selected-path set. They may be fewer than 20 if Vivado reports
fewer valid contest paths.

### Selected Branches

For each Vivado contest path, the worker pairs each ordered net with its explicit
Vivado-exported source pin and sink pin. The worker then resolves the physical
RapidWright net and walks the routed branch from selected sink node back to
selected source node through the net's PIPs. This follows the contest-style
detour calculation instead of using whole-net PIP count or arbitrary sinks.

### Bounded Scores

The following final fields are normalized and validated in `[0, 1]`:

- `net_delay_fraction_top20_mean`
- `logic_delay_fraction_top20_mean`
- `critical_region_clb_site_headroom`
- `fanout_cluster_score`
- `fanout_cluster_score_max`
- `congestion_score`
- `hard_block_crossing_score`
- `block_endpoint_mix.*`
- `route_fragility_score`
- `pathology_confidence`

These scores are not all calibrated to the same empirical distribution. A value
of `0.4` in `route_fragility_score` may be relatively high for this extractor,
while `0.4` in `fanout_cluster_score` has a different meaning. Consumers should
use field-specific thresholds and definitions.

## Feature Reference

### `schema_version`

- Added later: No
- Purpose / meaning: Integer version of the `FeatureSnapshot` schema emitted by
  the agent.
- Calculation method: Stored in `FeatureSnapshot` in `src/fpl26_agent/types.py`
  with default value `1`; serialized by `FeatureSnapshot.to_dict()`.
- Timing interpretation: No direct timing meaning. A changed value would signal
  a compatibility boundary for policy consumers and benchmark artifacts.
- Practical use: Allows downstream policy/request code and tests to detect
  incompatible vector layouts.
- Additional relevant fields: `schemas/feature_snapshot.schema.json` currently
  requires `schema_version` with constant value `1`.

### `benchmark_id`

- Added later: No
- Purpose / meaning: Stable identifier for the benchmark/checkpoint being
  summarized.
- Calculation method: Passed into `build_feature_snapshot()` by the controller
  or benchmark tool. Python validates it as a non-empty string in schema.
- Timing interpretation: No direct timing meaning. It provides context for
  comparing feature distributions across designs.
- Practical use: Lets logs, benchmark JSONL, and policy history connect feature
  values back to a DCP.
- Additional relevant fields: Worker support metadata may include checkpoint
  path, byte count, and SHA-256, but those are not part of the final snapshot.

### `design_scale`

- Added later: No
- Purpose / meaning: Coarse size bucket: `small`, `medium`, `large`, or `huge`.
- Calculation method: `src/fpl26_agent/features/baseline.py` sums `lut_count`
  and `ff_count`, then compares against
  `feature_extraction.design_scale.{small_max,medium_max,large_max}` from
  `configs/default.yaml`.
- Timing interpretation: Large designs usually have less safe room for broad
  repacking, pblocks, or exploratory edits. Small designs can tolerate more
  local movement and repeated trials.
- Practical use: Deterministic policy can gate heavy or risky recipes based on
  scale, especially when pathology evidence is weak.
- Additional relevant fields: `lut_count`, `ff_count`, `dsp_count`,
  `bram_count`, and `uram_count`.

### `lut_count`

- Added later: No
- Purpose / meaning: Number of LUT-like cells in the loaded DCP.
- Calculation method: Java `FeatureService` counts cell/resource types through
  RapidWright design objects and returns the count in `FeatureResponse`.
  Python passes it through baseline feature assembly.
- Timing interpretation: High LUT count can indicate logic-heavy design regions
  and higher placement/routing pressure. Low count means LUT logic is unlikely
  to dominate global resource pressure.
- Practical use: Used with `ff_count` for `design_scale`; useful context when
  interpreting logic delay and CLB headroom.
- Additional relevant fields: `logic_delay_fraction_top20_mean`,
  `critical_region_clb_site_headroom`, `ff_count`.

### `ff_count`

- Added later: No
- Purpose / meaning: Number of flip-flop/register cells in the loaded DCP.
- Calculation method: Java worker resource counting, passed through Python
  baseline assembly.
- Timing interpretation: High FF count often means many launch/capture
  endpoints and more placement constraints, but does not by itself indicate
  failing timing.
- Practical use: Used with LUT count for scale and for understanding whether
  timing problems are occurring in a dense sequential fabric.
- Additional relevant fields: `lut_count`, `design_scale`,
  `path_spread_tiles_mean`.

### `dsp_count`

- Added later: No
- Purpose / meaning: Number of DSP resources/cells used by the loaded design.
- Calculation method: Java worker resource counting from RapidWright cell/type
  information.
- Timing interpretation: High DSP use means more fixed-column resources. Timing
  failures involving DSP endpoints often relate to vertical cascade structure,
  hard-block adjacency, or long routes between columns and CLB logic.
- Practical use: Context for deciding whether `block_endpoint_mix.dsp` is a
  local endpoint issue or part of broader DSP-heavy design structure.
- Additional relevant fields: `block_endpoint_mix.dsp`,
  `hard_block_crossing_score`, `path_spread_tiles_mean`.

### `bram_count`

- Added later: No
- Purpose / meaning: Number of BRAM resources/cells used by the loaded design.
- Calculation method: Java worker resource counting from RapidWright cell/type
  information.
- Timing interpretation: BRAMs live in hard-block columns and have different
  route/placement behavior than CLB logic. High use can make local placement
  around columns more constrained.
- Practical use: Helps interpret BRAM endpoint problems and hard-block route
  crossings.
- Additional relevant fields: `block_endpoint_mix.bram`,
  `hard_block_crossing_score`, `critical_region_clb_site_headroom`.

### `uram_count`

- Added later: No
- Purpose / meaning: Number of URAM resources/cells used by the loaded design.
- Calculation method: Java worker resource counting from RapidWright cell/type
  information.
- Timing interpretation: URAM is an UltraScale+ hard-block column resource with
  dedicated vertical structure. URAM endpoints and crossings can create very
  different physical constraints from CLB-only paths.
- Practical use: Helps distinguish URAM-heavy endpoint timing from ordinary
  routing-dominated CLB timing.
- Additional relevant fields: `block_endpoint_mix.uram`,
  `hard_block_crossing_score`.

### `contest`

- Added later: No
- Purpose / meaning: Authoritative Vivado timing summary for the contest clock.
- Calculation method: Built from `ContestClockMetrics` returned by the Vivado
  contest-clock timing query, then embedded unchanged in `FeatureSnapshot`.
- Timing interpretation: Provides the setup-timing baseline that all physical
  support features explain. The physical features should be interpreted as
  evidence around this Vivado timing context, not around an independent
  RapidWright timing estimate.
- Practical use: Used by policy, benchmark reports, and promotion logic to
  understand current contest-clock severity and improvement.
- Additional relevant fields: `contest.clock_name`, `contest.period_ns`,
  `contest.wns_ns`, `contest.fmax_mhz`, `contest.path_group`.

### `contest.clock_name`

- Added later: No
- Purpose / meaning: Clock analyzed for the contest score.
- Calculation method: Produced by Vivado contest-clock timing query and stored
  in `ContestClockMetrics`.
- Timing interpretation: All critical-path timing features are scoped to this
  clock, currently expected to be `clk_fpl26contest`.
- Practical use: Prevents policy logic from accidentally using timing evidence
  from an unrelated clock group.
- Additional relevant fields: `contest.path_group`, `contest.period_ns`,
  `contest.wns_ns`.

### `contest.period_ns`

- Added later: No
- Purpose / meaning: Contest clock period in nanoseconds.
- Calculation method: Vivado timing query reads the period for
  `clk_fpl26contest`.
- Timing interpretation: Shorter period means less setup slack budget. The same
  physical delay is more severe at a shorter period.
- Practical use: Used with WNS to compute Fmax and contextualize whether timing
  failure is small or severe.
- Additional relevant fields: `contest.wns_ns`, `contest.fmax_mhz`.

### `contest.wns_ns`

- Added later: No
- Purpose / meaning: Worst negative setup slack for the contest clock.
- Calculation method: Vivado authoritative timing query reports WNS for the
  contest path group.
- Timing interpretation: Negative value means setup timing is failing. Zero or
  positive means setup is met for the queried context. Near-zero negative WNS can
  be clock-sensitive or a small physical cleanup problem.
- Practical use: Main severity signal for optimization priority and promotion
  decisions. Also feeds `clock_sensitive` pathology scoring through
  `pathology_classifier.py`.
- Additional relevant fields: `hold_margin_min_ns`, `contest.fmax_mhz`,
  policy threshold `near_zero_wns_abs_ns_max`.

### `contest.fmax_mhz`

- Added later: No
- Purpose / meaning: Contest-clock frequency estimate derived from period and
  WNS.
- Calculation method: Vivado timing query path computes the reported Fmax for
  the contest clock. The intended relationship is effectively
  `1000 / (period_ns - wns_ns)` when WNS is negative.
- Timing interpretation: Higher is better. Large Fmax loss relative to nominal
  period indicates severe setup failure.
- Practical use: Used for benchmark reporting, best-checkpoint promotion, and
  measuring action gain.
- Additional relevant fields: `contest.period_ns`, `contest.wns_ns`,
  history fields outside `FeatureSnapshot` such as `delta_fmax_mhz`.

### `contest.path_group`

- Added later: No
- Purpose / meaning: Vivado path group associated with the contest timing
  report.
- Calculation method: Captured from Vivado contest timing query. Schema allows a
  string or null.
- Timing interpretation: Should normally match the contest clock group. A null
  or unexpected value means reviewers should verify the timing query context.
- Practical use: Guards against mixing setup evidence from another path group
  with contest-clock physical features.
- Additional relevant fields: `contest.clock_name`.

### `net_delay_fraction_top20_mean`

- Added later: No
- Purpose / meaning: Mean fraction of selected critical-path data delay that
  Vivado attributes to net/interconnect delay.
- Calculation method: In `TimingGraphService`, for each selected Vivado contest
  path:
  `net_fraction = net_delay_ns / (net_delay_ns + logic_delay_ns)`, bounded to
  `[0, 1]`. The feature is the mean across selected paths.
- Timing interpretation: High values mean setup failure is routing/interconnect
  dominated. Low values mean logic delay dominates or the Vivado delay split is
  unavailable/zero.
- Practical use: High net fraction supports selective reroute, detour analysis,
  placement movement, fanout work, and congestion investigation. It should not
  be used alone to pick a recipe; combine it with spread, detour, fanout, and
  hard-block evidence.
- Additional relevant fields: `logic_delay_fraction_top20_mean`,
  `max_detour_ratio`, `path_spread_tiles_mean`, `congestion_score`.

### `logic_delay_fraction_top20_mean`

- Added later: No
- Purpose / meaning: Mean fraction of selected critical-path data delay that
  Vivado attributes to logic/cell delay.
- Calculation method: In `TimingGraphService`, for each selected Vivado contest
  path:
  `logic_fraction = logic_delay_ns / (net_delay_ns + logic_delay_ns)`, bounded
  to `[0, 1]`. The feature is the mean across selected paths.
- Timing interpretation: High values indicate logic depth, cell type, packing,
  or hard-block pipeline choices may matter more than routing. Low values paired
  with high net delay points away from logic rewriting and toward physical
  routing/placement fixes.
- Practical use: Helps avoid overusing reroute/move recipes when the failure is
  actually logic dominated. In this project, major RTL rewrites are outside the
  immediate post-route optimization scope, so this mostly informs caution.
- Additional relevant fields: `net_delay_fraction_top20_mean`,
  `block_endpoint_mix`, `lut_count`.

### `shared_net_count_top20`

- Added later: No
- Purpose / meaning: Number of distinct nets that appear in more than one
  selected critical path.
- Calculation method: `TimingGraphService` builds `Map<String, Set<Integer>>`
  from net name to selected path indices, then counts entries with more than one
  path id.
- Timing interpretation: High values mean the failing path family reuses many
  net objects. Zero means no repeated net was observed in the selected path set.
  It does not say whether one net dominates many paths.
- Practical use: Supports identifying shared-subpath or shared-fanout families
  that may respond to targeted reroute or replication.
- Additional relevant fields: `max_shared_net_path_count`,
  `fanout_hot_net_count`, `fanout_cluster_score`.

### `shared_cell_count_top20`

- Added later: No
- Purpose / meaning: Number of distinct cells that appear in more than one
  selected critical path.
- Calculation method: `TimingGraphService` builds `Map<String, Set<Integer>>`
  from cell name to selected path indices, then counts entries with more than
  one path id.
- Timing interpretation: High values mean many repeated cells participate in
  the selected failing path family. Zero means no repeated cell was observed.
  Like `shared_net_count_top20`, it counts distinct repeated objects, not total
  repetitions.
- Practical use: Helps identify a repeated cone, endpoint root, or shared
  critical structure.
- Additional relevant fields: `max_shared_cell_path_count`,
  `block_endpoint_mix`, `pathology_guess`.

### `max_shared_net_path_count`

- Added later: Yes
- Why added later: The original vector counted distinct repeated nets but did
  not expose whether one net appeared on nearly every selected path.
- Gap addressed: Distinguishes broad mild repetition from one dominant shared
  bottleneck.
- Improvement: Gives policy and reviewers a direct dominance/frequency severity
  signal for shared-net pathologies.
- Purpose / meaning: Maximum number of selected critical paths containing the
  same net.
- Calculation method: `TimingGraphService.maxPathCount(netPathIds)` takes the
  maximum set size in the net-to-path-id map. With selected paths present, this
  may be `1` even when `shared_net_count_top20` is `0`; `0` only means no path
  evidence was available.
- Timing interpretation: High values mean a single net is repeatedly critical.
  A value equal to selected path count means one net appears in every selected
  critical path.
- Practical use: Strong evidence for shared-subpath reroute, localized fanout
  repair, or source/root investigation.
- Additional relevant fields: `shared_net_count_top20`,
  `fanout_hot_net_count`, `max_hot_net_fanout`.

### `max_shared_cell_path_count`

- Added later: Yes
- Why added later: The original vector counted distinct repeated cells but did
  not expose whether one cell dominated the selected critical paths.
- Gap addressed: Reveals a single repeated endpoint/root/cell cone instead of
  only counting repeated cells.
- Improvement: Helps distinguish one dominant shared cell from many weakly
  repeated cells.
- Purpose / meaning: Maximum number of selected critical paths containing the
  same cell.
- Calculation method: `TimingGraphService.maxPathCount(cellPathIds)` takes the
  maximum set size in the cell-to-path-id map.
- Timing interpretation: High values mean one cell participates in many failing
  paths. This can indicate a shared cone, heavily reused endpoint, or root cause
  near a specific physical cell.
- Practical use: Guides focused inspection before broad physical actions.
- Additional relevant fields: `shared_cell_count_top20`,
  `block_endpoint_mix`, `path_spread_tiles_mean`.

### `max_detour_ratio`

- Added later: No
- Purpose / meaning: Worst selected critical net/branch route detour ratio.
- Calculation method: For each selected branch, `TimingGraphService` walks the
  routed PIP/node chain from selected sink node to selected source node and sums
  tile-to-tile Manhattan distances along that actual route. It divides by the
  direct source-to-sink tile Manhattan distance, using at least `1` for the
  denominator, and clamps the ratio lower bound to `1.0`. The feature is the
  maximum across unique critical nets, keeping the highest detour evidence when
  a net appears multiple times.
- Timing interpretation: `1.0` means no detour beyond direct tile distance by
  this proxy. Large values mean at least one critical branch takes a routed path
  much longer than direct geometry suggests.
- Practical use: High value supports detour-guided local movement or selective
  reroute, especially when the mean detour also shows support.
- Additional relevant fields: `mean_detour_ratio_top10`,
  `path_spread_tiles_mean`, `route_fragility_score`.

### `mean_detour_ratio_top10`

- Added later: No
- Purpose / meaning: Mean detour ratio among the strongest detour-evidence
  critical nets/branches.
- Calculation method: `TimingGraphService` sorts unique critical net evidence
  by detour ratio descending and averages up to `feature_extraction.detour_top_n`
  entries. Default `detour_top_n` is `10`.
- Timing interpretation: High value means detour evidence is broad, not just one
  outlier. A low value with high `max_detour_ratio` means the worst branch may
  be isolated.
- Practical use: The pathology classifier uses both max and mean support so a
  single extreme route does not over-dominate recipe choice.
- Additional relevant fields: `max_detour_ratio`,
  `feature_extraction.detour_top_n`, `route_fragility_score`.

### `path_spread_tiles_mean`

- Added later: No
- Purpose / meaning: Mean physical footprint of selected contest critical
  paths, measured in tile-coordinate span.
- Calculation method: For each selected path, `TimingGraphService` builds a
  bounding box containing timing-path cell tiles and selected branch route tiles.
  Per-path spread is `(max_col - min_col) + (max_row - min_row)`.
  `GeometryService` averages those per-path values.
- Timing interpretation: High values mean critical paths are physically spread
  out across the device. Low values mean critical evidence is compact. Zero is
  abnormal for real selected paths unless all tiles collapse to one coordinate.
- Practical use: Helps distinguish local routing problems from broad placement
  spread. Moderate spread with high net delay can favor reroute; extreme spread
  can favor placement/floorplan analysis.
- Additional relevant fields: `path_spread_tiles_max`,
  `clock_region_span_mean`, policy threshold `moderate_spread_tiles_mean_max`.

### `path_spread_tiles_max`

- Added later: No
- Purpose / meaning: Largest tile-coordinate footprint among selected critical
  paths.
- Calculation method: Same per-path bounding box as
  `path_spread_tiles_mean`; `GeometryService` takes the maximum.
- Timing interpretation: High max with modest mean indicates one physically
  extreme path. High max and high mean indicate broad spread across the failing
  family.
- Practical use: Helps reviewers avoid overreacting to a mean that hides a
  single extreme outlier, or underreacting when both mean and max are large.
- Additional relevant fields: `path_spread_tiles_mean`,
  `clock_region_span_mean`, `max_detour_ratio`.

### `critical_region_clb_site_headroom`

- Added later: Yes
- Why added later: The source docs call for nearby legal-site availability, but
  the initial vector had no feature telling policy whether local CLB movement or
  repacking looked feasible.
- Gap addressed: Diagnosis could identify detour/spread problems without
  knowing whether there is nearby placement freedom.
- Improvement: Adds a compact feasibility proxy for CLB-local move/repack
  actions without pretending to prove full Vivado placement legality.
- Purpose / meaning: Fraction of SLICE-like sites available in the expanded
  critical region.
- Calculation method: `GeometryService` builds a critical region bounding box
  covering all selected contest critical path cell tiles and selected branch
  route tiles. It expands that region by
  `feature_extraction.site_headroom_margin_tiles` from config. It then counts
  available SLICE-like sites and occupied SLICE-like `SiteInst`s in the expanded
  region:
  `(available_clb_sites - occupied_clb_sites) / available_clb_sites`, bounded to
  `[0, 1]`. If no SLICE-like sites are found, it returns `0.0`.
- Timing interpretation: High values mean nearby CLB placement headroom exists
  by this coarse proxy. Low values mean the critical region is tight or lacks
  nearby SLICE resources. It does not measure BEL-level capacity inside partially
  occupied sites and does not include DSP/BRAM/URAM legal moves.
- Practical use: Helps decide whether local movement, pblock repack, or
  detour-guided CLB moves are plausible. Low headroom should make policy more
  conservative with local placement actions.
- Additional relevant fields: `feature_extraction.site_headroom_margin_tiles`,
  `lut_count`, `ff_count`, `path_spread_tiles_mean`, `congestion_score`.

### `fanout_hot_net_count`

- Added later: No
- Purpose / meaning: Count of critical non-clock nets whose fanout meets the
  configured high-fanout threshold.
- Calculation method: `TimingGraphService` collects unique critical net evidence
  and filters nets with `fanout >= feature_extraction.high_fanout_min` and not
  clock-like. Default `high_fanout_min` is `100`.
- Timing interpretation: High count means multiple critical nets have large
  sink sets. Zero means no selected critical non-clock net met the threshold.
- Practical use: Supports shared-fanout and replication decisions, especially
  when paired with sink clustering and shared-object evidence.
- Additional relevant fields: `max_hot_net_fanout`,
  `fanout_cluster_score`, `fanout_cluster_score_max`.

### `max_hot_net_fanout`

- Added later: Yes
- Why added later: `fanout_hot_net_count` showed how many hot nets existed but
  not how severe the worst critical hot net was.
- Gap addressed: A count of `3` could mean three barely-over-threshold nets or
  one extremely high-fanout critical net plus smaller cases.
- Improvement: Provides direct severity for the worst critical hot non-clock
  net. This differs from any global worker support fanout value, which can refer
  to a non-critical net.
- Purpose / meaning: Maximum fanout among selected critical hot non-clock nets.
- Calculation method: After hot-net filtering in `TimingGraphService`, the
  worker takes the maximum `NetEvidence.fanout`; returns `0` if no hot nets
  exist.
- Timing interpretation: High values mean one critical driver feeds many loads,
  increasing routing delay and making sink geography important. Zero means no
  critical hot net met the threshold.
- Practical use: Helps judge replication, buffering, or fanout-specific route
  repair opportunities.
- Additional relevant fields: `fanout_hot_net_count`,
  `fanout_cluster_score_max`, `shared_net_count_top20`.

### `fanout_cluster_score`

- Added later: No
- Purpose / meaning: Mean sink-cluster separability across critical hot
  non-clock nets.
- Calculation method: For each hot net, `TimingGraphService.sinkClusterScore()`
  gathers placed sink tile coordinates, seeds two clusters using the farthest
  pair, assigns sinks to nearest seed, and combines separation, balance, and
  compactness penalties into a bounded `[0, 1]` score. The feature is the mean
  across hot nets; if there are no hot nets, it is `0.0`.
- Timing interpretation: High value means hot-net sinks tend to separate into
  spatial clusters, which may make replication beneficial. Low value means sinks
  are not cleanly separable, or there are no hot nets.
- Practical use: Supports clustered replication decisions. It is a broad-family
  mean, so it can hide one excellent replication candidate.
- Additional relevant fields: `fanout_cluster_score_max`,
  `fanout_hot_net_count`, `max_hot_net_fanout`.

### `fanout_cluster_score_max`

- Added later: Yes
- Why added later: The mean cluster score can hide one highly actionable
  clustered fanout net.
- Gap addressed: The initial vector answered whether clustered fanout was broad,
  but not whether one hot net was a strong replication candidate.
- Improvement: Adds candidate-level signal without exposing a large per-net
  report.
- Purpose / meaning: Best sink-cluster separability score among critical hot
  non-clock nets.
- Calculation method: After hot-net filtering, `TimingGraphService` takes the
  maximum `sinkClusterScore` across hot nets, bounded to `[0, 1]`; returns `0.0`
  if no hot nets exist.
- Timing interpretation: High value means at least one critical hot net has
  spatially separable sink clusters. Low value means no strong clustered
  replication candidate was found.
- Practical use: Helps policy consider a targeted replication recipe even when
  the mean cluster score is modest.
- Additional relevant fields: `fanout_cluster_score`,
  `max_hot_net_fanout`, `shared_net_count_top20`.

### `congestion_score`

- Added later: No
- Purpose / meaning: Bounded selected-critical-branch route-pressure proxy.
  Despite the name, it is not a global Vivado congestion report.
- Calculation method: `GeometryService` computes:
  - Mean selected-branch tile reuse.
  - Mean selected-branch PIP reuse.
  - Maximum selected-branch tile sharing.
  - Mean and max branch-local pressure.
  - Mean hard-block route crossing.
  - A small occupancy-density term in the unexpanded critical region.

  The weighted formula is:

  `0.25 * mean_tile_reuse`
  `+ 0.20 * mean_pip_reuse`
  `+ 0.15 * max_tile_sharing`
  `+ 0.20 * mean_branch_local_pressure`
  `+ 0.10 * max_branch_local_pressure`
  `+ 0.05 * mean_hard_block_crossing`
  `+ 0.05 * occupancy_density`

  The result is bounded to `[0, 1]`.
- Timing interpretation: High values indicate selected critical branches share
  routing resources, have local route pressure, cross hard-block columns, or sit
  in dense local fabric. Low values mean the selected critical branches do not
  show much pressure by these proxies.
- Practical use: Helps decide whether rerouting critical branches is risky or
  whether congestion-relief actions may be more appropriate. Because this is a
  proxy, compare it against benchmark distributions and related fields rather
  than interpreting it as Vivado congestion.
- Additional relevant fields: `route_fragility_score`,
  `hard_block_crossing_score`, `critical_region_clb_site_headroom`,
  `path_spread_tiles_mean`.

### `clock_region_span_mean`

- Added later: No
- Purpose / meaning: Mean selected-path span in clock-region coordinate space.
- Calculation method: For each selected path, `TimingGraphService` includes path
  cell tiles and selected branch route tiles, records their clock regions, and
  computes `(max_cr_x - min_cr_x) + (max_cr_y - min_cr_y)`.
  `GeometryService` averages the per-path spans.
- Timing interpretation: `0` means selected evidence stays within one clock
  region per path. Higher values mean paths cross more clock-region distance.
  Fractional final values are means across paths.
- Practical use: Identifies timing risk from broad physical spread, clock skew
  sensitivity, and cross-region placement. Also contributes to route-fragility
  and branch-local pressure heuristics.
- Additional relevant fields: `path_spread_tiles_mean`,
  `path_spread_tiles_max`, `contest.wns_ns`.

### `hard_block_crossing_score`

- Added later: No
- Purpose / meaning: Mean selected-branch route traversal through hard-block
  columns.
- Calculation method: For each selected routed branch, `TimingGraphService`
  classifies branch PIP tiles as hard-block column/interface tiles when their
  tile type or name indicates DSP, BRAM/RAMB, or URAM hard-block routing. IO-only
  and generic INT tiles are excluded. Per-branch severity is the fraction of
  hard-block-column tile classes among route columns. `GeometryService` averages
  this across selected branches and bounds it to `[0, 1]`.
- Timing interpretation: High values mean critical routes traverse
  hard-block-column discontinuities. Zero means selected branch routes did not
  show those crossings.
- Practical use: Helps distinguish route-column discontinuity from endpoint
  hard-block timing. It can support reroute/move caution but should not be used
  to infer DSP/BRAM/URAM endpoint involvement.
- Additional relevant fields: `block_endpoint_mix`,
  `congestion_score`, `route_fragility_score`.

### `block_endpoint_mix`

- Added later: No
- Purpose / meaning: Endpoint resource mix for selected contest critical paths,
  split across `clb`, `dsp`, `bram`, and `uram`.
- Calculation method: `TimingGraphService` extracts only the Vivado startpoint
  and endpoint cells for each selected contest path. It classifies those cells
  by RapidWright cell type into CLB-like, DSP, BRAM/RAMB, URAM, or other. The
  final map contains normalized fractions over recognized endpoint categories.
  The current live keys are lowercase.
- Timing interpretation: High `dsp`, `bram`, or `uram` means critical paths are
  often starting or ending at hard blocks. High `clb` means endpoint involvement
  is mostly ordinary CLB fabric. All zero or a sum below 1 should prompt review
  for unrecognized endpoint types or unavailable endpoint evidence.
- Practical use: Drives `block_endpoint` pathology. It separates hard-block
  endpoint timing from `hard_block_crossing_score`, which is about route columns.
- Additional relevant fields: `dsp_count`, `bram_count`, `uram_count`,
  `hard_block_crossing_score`.

### `block_endpoint_mix.clb`

- Added later: No
- Purpose / meaning: Fraction of recognized selected path endpoints classified
  as CLB-like.
- Calculation method: Derived from endpoint cell classification; CLB-like cell
  types include LUT, FF, carry, and related CLB fabric types.
- Timing interpretation: High value means endpoint timing mostly involves CLB
  fabric rather than hard blocks.
- Practical use: Helps avoid block-register style actions when endpoints are not
  block-heavy.
- Additional relevant fields: `critical_region_clb_site_headroom`,
  `logic_delay_fraction_top20_mean`.

### `block_endpoint_mix.dsp`

- Added later: No
- Purpose / meaning: Fraction of recognized selected path endpoints classified
  as DSP.
- Calculation method: Derived from endpoint cell classification for DSP-like
  cell types.
- Timing interpretation: High value points to DSP endpoint timing, possible
  cascade/column effects, or suboptimal register placement around DSP blocks.
- Practical use: Supports DSP block-register or DSP-aware placement actions.
- Additional relevant fields: `dsp_count`, `hard_block_crossing_score`.

### `block_endpoint_mix.bram`

- Added later: No
- Purpose / meaning: Fraction of recognized selected path endpoints classified
  as BRAM/RAMB.
- Calculation method: Derived from endpoint cell classification for BRAM/RAMB
  cell types.
- Timing interpretation: High value points to BRAM endpoint timing and possible
  column-adjacent routing/placement issues.
- Practical use: Supports BRAM block-register or BRAM-aware repair actions.
- Additional relevant fields: `bram_count`, `hard_block_crossing_score`.

### `block_endpoint_mix.uram`

- Added later: No
- Purpose / meaning: Fraction of recognized selected path endpoints classified
  as URAM.
- Calculation method: Derived from endpoint cell classification for URAM cell
  types.
- Timing interpretation: High value points to URAM endpoint timing and possible
  UltraRAM column/cascade effects.
- Practical use: Supports URAM-aware block-register or placement actions.
- Additional relevant fields: `uram_count`, `hard_block_crossing_score`.

### `hold_margin_min_ns`

- Added later: No
- Purpose / meaning: Minimum hold slack from the fast gate for the current DCP.
- Calculation method: Vivado fast-gate Tcl reports hold WNS. Python stores it as
  `fast_gate.hold_pulse.hold_wns_ns` during snapshot assembly. It can be null if
  unavailable in a future context.
- Timing interpretation: Positive means hold is currently met by that margin.
  Negative means hold is failing. Near-zero positive hold means setup-improving
  clock or route changes may be risky. Missing hold is treated conservatively by
  the clock-sensitive classifier.
- Practical use: Prevents setup-only optimization from blindly causing hold
  regressions. The current classifier gives no positive clock-sensitive evidence
  when hold margin is missing.
- Additional relevant fields: `contest.wns_ns`, fast-gate fields outside the
  final snapshot: `route_ok`, `hold_ok`, `pulse_width_ok`.

### `route_fragility_score`

- Added later: No
- Purpose / meaning: Bounded proxy for how risky/touchy the selected critical
  routes look.
- Calculation method: `GeometryService` scores each selected branch using:
  - Detour component from `(detour_ratio - 1)` normalized by
    `feature_extraction.route_fragility_detour_ratio_min`.
  - Route-pressure component from selected tile/PIP reuse, branch-local
    pressure, and hard-block crossing.
  - Low alternate-routing component as `1 - alternate_routing_richness`.
  - Hard-block crossing severity.
  - Clock-region span normalized by `4`.
  - Fanout/shared-critical pressure from log fanout and repeated branch use.

  Per-branch weights are:

  `0.25 detour`
  `+ 0.25 route pressure`
  `+ 0.20 low alternate routing`
  `+ 0.10 hard block`
  `+ 0.10 clock span`
  `+ 0.10 fanout/shared pressure`

  Final score is `0.75 * mean_branch_score + 0.25 * max_branch_score`, bounded
  to `[0, 1]`.
- Timing interpretation: High values mean touching these routes may be risky:
  they may already be detoured, resource-shared, low-alternative, cross columns,
  span clock regions, or serve fanout/shared pressure. Low values mean selected
  routes look less fragile by these proxies.
- Practical use: Helps policy avoid aggressive edits to brittle critical routes
  and select lower-risk repairs. It overlaps intentionally with several
  primitive features, so use it as a summary, not as causal proof.
- Additional relevant fields: `congestion_score`, `max_detour_ratio`,
  `hard_block_crossing_score`, `clock_region_span_mean`,
  `fanout_hot_net_count`.

### `pathology_guess`

- Added later: No
- Purpose / meaning: Deterministic coarse classification of the dominant timing
  pathology.
- Calculation method: `src/fpl26_agent/features/pathology_classifier.py` scores
  candidate pathologies:
  - `shared_fanout` from repeated nets, hot-net count, and cluster score.
  - `routing_dominated` from net-delay fraction.
  - `detour_dominated` from max detour with mean-detour support.
  - `spread_dominated` from tile spread with clock-region boost.
  - `block_endpoint` from max hard-block endpoint fraction.
  - `clock_sensitive` from near-zero WNS and available hold margin.

  It then ranks scores with deterministic priority and returns `mixed` when
  evidence is weak or close.
- Timing interpretation: Names the most likely first-order cause, not a formal
  proof. `mixed` means the snapshot does not support one clear dominant cause or
  multiple causes are close.
- Practical use: Gives deterministic policy and later LLM arbitration a compact
  summary of the vector.
- Additional relevant fields: `pathology_confidence`, all primitive evidence
  fields used by the classifier.

### `pathology_confidence`

- Added later: No
- Purpose / meaning: Confidence associated with `pathology_guess`.
- Calculation method: Computed by `pathology_classifier.py` from the strength
  and margin of pathology scores. For `mixed`, the value reflects confidence in
  ambiguity rather than confidence in one action.
- Timing interpretation: High non-mixed confidence means one pathology clearly
  dominates by classifier rules. Low confidence means weak or ambiguous
  evidence. High mixed confidence means ambiguity is clear.
- Practical use: Helps decide whether deterministic policy can proceed or later
  policy layers should arbitrate among close candidate actions.
- Additional relevant fields: `pathology_guess`, policy threshold
  `weak_pathology_confidence_max`.

## Worker Support Fields Not In The Final Snapshot

The Java worker response contains support metadata that Python validates or uses
internally but does not expose in the final policy-facing `FeatureSnapshot`:

- `critical_path_count`: number of selected Vivado contest paths used. Python
  requires this to be positive.
- `critical_path_source`: must be `vivado_contest_paths`.
- `cell_count`, `net_count`, `site_inst_count`, `clock_net_count`: design
  support counts useful for QA and debugging.
- `max_net_fanout`, `mean_net_fanout`: global design fanout metadata. These are
  intentionally not policy-facing because they may refer to non-critical nets.
- Checkpoint metadata such as path, byte count, and SHA-256 may be logged outside
  the snapshot.

## Config Values That Affect Calculations

- `feature_extraction.critical_path_count`
  - Number of Vivado contest paths requested for the selected-path family.
- `feature_extraction.detour_top_n`
  - Number of unique critical detour branches/nets averaged by
    `mean_detour_ratio_top10`.
- `feature_extraction.high_fanout_min`
  - Minimum fanout for critical non-clock nets to be considered hot.
- `feature_extraction.route_fragility_detour_ratio_min`
  - Detour reference threshold used by route-fragility scoring.
- `feature_extraction.site_headroom_margin_tiles`
  - Tile expansion around the selected critical region for
    `critical_region_clb_site_headroom`.
- `feature_extraction.design_scale.*`
  - LUT+FF thresholds used to compute `design_scale`.

Policy thresholds in `configs/default.yaml` do not change raw feature
calculation, but they do affect `pathology_guess` and `pathology_confidence`.

## Review Notes

- The vector is compact by design. It does not expose full per-path or per-net
  evidence to policy consumers.
- `critical_region_clb_site_headroom` is a CLB/Slice availability proxy, not a
  Vivado placement-legality proof.
- `congestion_score` and `route_fragility_score` are selected-critical-branch
  proxies. They are useful for ranking and caution, but they are not Vivado
  signoff congestion metrics.
- `shared_net_count_top20` and `shared_cell_count_top20` count distinct repeated
  objects. Use the later-added `max_shared_*_path_count` fields to understand
  dominance.
- `fanout_cluster_score` is a mean over hot nets. Use
  `fanout_cluster_score_max` to detect one strong replication candidate.
- `hard_block_crossing_score` and `block_endpoint_mix` intentionally answer
  different questions: route crossing versus endpoint resource mix.
