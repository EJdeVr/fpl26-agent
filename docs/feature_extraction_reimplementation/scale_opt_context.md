1. High: User-facing caps have no hard maximum.
extraction.py (line 58), feature_extraction_benchmark.py (line 233), and config.py (line 208) only require positive values for path counts, top-K groups, and validation limits. Large config values can multiply Vivado timing queries and RapidWright enrichment cost. Fix: add production maximums for max_paths, nworst, top_k_candidate_groups, validation counts, and runtime critical_path_count, with explicit errors or clamping diagnostics.

2. High: Vivado timing export materializes full ordered pins/cells/nets per path.
feature_extraction.tcl (line 574) collects get_pins/get_cells for every timing path and emits full ordered object lists at feature_extraction.tcl (line 595). Deep logic or long paths can produce very large Tcl output and Python objects. Fix: cap ordered pins/cells/nets and branch records per path, record truncation counts, and only preserve fields needed by candidate grouping/enrichment.

3. High: Branch extraction scans every adjacent pin pair and may query segmented nets repeatedly.
feature_extraction.tcl (line 502) walks adjacent pins, while feature_extraction.tcl (line 427) uses get_nets -segments. Long paths and large routed nets can make this path expensive. Fix: add a branch-pair budget, skip segment fallback after a small budget, and prefer bounded selector anchors over full-path adjacency scans.

4. High: RapidWright mapping sends uncapped ordered path payloads into Java.
rapidwright_mapping.py (line 161) aggregates ordered pins/cells/nets and branch observations from all matching paths per group, while rapidwright_mapping.py (line 1350) validates but does not cap list length. Fix: enforce per-group caps for representative paths, ordered objects, and branch observations before calling Java, with deterministic truncation diagnostics.

5. High: Java computes route-branch evidence for all candidates before applying the emit cap.
CandidateGroupFeatureService.java (line 796) builds all branch candidates and computes evidence, but only limits to MAX_ROUTE_BRANCHES_PER_GROUP at CandidateGroupFeatureService.java (line 851). Fix: cheaply rank candidates first, then run expensive route traversal only for a bounded candidate window.

6. High: Route geometry can build full graphs for high-fanout nets.
CandidateGroupFeatureService.java (line 3689) builds a routed-net graph from every PIP in a net, and CandidateGroupFeatureService.java (line 1441) walks upstream nodes until source. High-fanout control nets can dominate extraction time. Fix: add max_net_pips_for_branch_geometry and max_branch_walk_pips; degrade oversized nets to bounded bbox/direct-distance evidence with explicit status.

7. Medium-High: Hot-net fanout evidence scans every sink before emission caps apply.
CandidateGroupFeatureService.java (line 639) iterates all sink pins for each hot net, but only emits the top hot nets later at CandidateGroupFeatureService.java (line 555). Fix: cap sink scans, expose sampled/exact status, and skip or summarize extremely large fanout nets deterministically.

8. Medium-High: Whole-design route-pressure scans every net/PIP each extraction.
CandidateGroupFeatureService.java (line 1033) loops all design nets and PIPs. extraction.py (line 338) can trigger a second enrichment pass after branch splitting, recomputing unchanged global pressure. Fix: cache route pressure per checkpoint identity or compute a bounded candidate-window proxy; avoid recomputation when the DCP is unchanged.