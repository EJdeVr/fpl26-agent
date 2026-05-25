Revised Plan

0. Create Production Contracts
Add the real schema/contracts first.

Production contract names and artifact names are locked here so every later prompt writes production concepts, not phase/stage/slice concepts:

schema_contracts.json
vivado_critical_paths.json
candidate_path_group_snapshot.json
selector_validation.json
vivado_path_group_validation.json
global_context.json
rapidwright_mapping_report.json
rapidwright_enrichment.json
final_feature_extraction.json
No synthetic timing paths, fake candidate groups, fake RapidWright data, or mock feature values.

1. Create Feature Extraction Benchmark Shell
Add tools/feature_extraction/feature_extraction_benchmark.py.

The benchmark should launch Vivado/RapidWright using repo session methods, use the production contracts from Prompt 0, and write the artifact names above. It starts minimal and grows with the implementation.

By default, benchmark-created DCPs such as official_output.dcp and scratch/temp DCPs are deleted after evidence is recorded. Add an optional flag to retain the output DCP for debugging. No synthetic tests, no fake path scaffold.

2. Replace Vivado Critical-Path Export
Add tcl/feature_extraction.tcl with production Tcl procs, not benchmark-specific procs.

Python entry point:

features/vivado_timing.py
Responsibilities:

top-M setup paths for target clock
path timing fields
ordered pins/cells/nets
first data source pin
capture data pin
original Vivado group
Benchmark immediately runs this and writes vivado_critical_paths.json.

3. Add Candidate Selector + Group Builder
Add:

features/contracts.py
features/candidate_groups.py
Responsibilities:

canonical selector JSON
stable pg_ hash IDs
exact source-to-endpoint grouping
top-K ranking
current_most_critical_group_id
Benchmark now writes a real timing-only candidate_path_group_snapshot.json.

4. Add Vivado Selector Validation
Extend features/vivado_timing.py and tcl/feature_extraction.tcl.

Responsibilities:

capped setup query per selector
hold query per selector
local timing aggregates
truncated_by_cap
Benchmark writes selector_validation.json and updates the snapshot with validated timing.

5. Add Vivado group_path Validation
Add production helper:

features/vivado_path_groups.py
Responsibilities:

generate exact group_path Tcl
create temporary generated groups
verify with report_timing -group
reset or reopen checkpoint to avoid accumulation
Benchmark writes vivado_path_group_validation.json.

6. Add Minimal Global Context
Add:

features/global_context.py
Responsibilities:

baseline timing from Vivado
critical sample distribution
basic utilization if available
blockers
previous_attempts
Congestion can initially be explicit:
collected: false, reason: "not_run".

7. Add RapidWright Mapping Bridge
Add worker method:

Python: RwWorkerClient.enrich_candidate_path_groups(...)
Java: CandidateGroupFeatureService
First output is only mapping:

resolved/unresolved pins
resolved/unresolved cells
resolved/unresolved nets
route object availability
Benchmark writes rapidwright_mapping_report.json. This is the integration gate.

8. Add RapidWright Placement Geometry
Extend the same production RW enrichment method.

Add:

launch/capture coordinates
capture centroid/spread
cell bbox
interior logic centroid
logic placement balance
clock region span
CLB headroom
endpoint mix
Benchmark writes updated rapidwright_enrichment.json and full snapshot.

9. Add RapidWright Route Branches
Reuse/refactor TimingGraphService logic, but emit per-candidate evidence instead of flat aggregate scores.

Add:

routed length
direct distance
detour ratio
route tile count
route PIP count
fanout
clock-like flag
No full PIP dumps in the final LLM snapshot.

10. Add Fanout + Blockers
Add group-level:

hot nets
max fanout
load bbox
driver-to-load centroid distance
DONT_TOUCH / MARK_DEBUG / LOCK_PINS / LOC / BEL counts

11. Add Congestion and Route Pressure Separately
Add Vivado congestion parser only when reliable.
Keep separate:

vivado_congestion_summary
rapidwright_routing_pressure_summary
per-group congestion_and_pressure_overlap
Delete old congestion_score semantics instead of adapting them.

12. Add Branch Splitting
Add through-anchor selection after route/fanout evidence exists.
The group builder can replace broad parent groups with validated through_branch_split groups when needed. Selectors remain canonical and hash-stable.

13. Add Cross-Group Context
Add:
features/cross_group.py
Only compare current_most_critical_group_id against each other emitted group. No all-vs-all matrix.

14. Add Derived Evidence Flags
Add:
features/evidence_flags.py
Optional, traceable, non-prescriptive flags only. No root cause, no action score, no recommendation.

15. Replace Runtime Feature Seam
Update runtime/measurement.py so the old path becomes:
Vivado timing export -> candidate groups -> validation -> RW enrichment -> global context + snapshot.

Keep the external name feature_snapshot if that avoids churn, but the object becomes the new evidence-first snapshot.

16. Remove Legacy Feature Code
Remove or replace:
old flat FeatureSnapshot
old FeatureResponse
features/pathology_classifier.py
old schemas/feature_snapshot.schema.json
old Java dto/FeatureResponse.java
old FeatureService.getFeatureSnapshot
flat fields like congestion_score, route_fragility_score, pathology_guess

17. Update Physopt Integration
Update physopt_portfolio.py so physopt uses generated candidate path groups:
create selected group_path objects
run explicit phys_opt_design ... -path_groups {pg...}
report local group timing
report global timing
record previous attempts by stable candidate group ID
