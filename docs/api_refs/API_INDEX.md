# API Index

Capability index for the local Vivado and RapidWright reference set.

## Contract Layer

- Shared contract conventions: [`CONTRACTS.md`](./CONTRACTS.md)
- Method cards now include explicit input types, output types, primitive command/API contracts, side effects, and failure modes.
- The machine-readable index includes `contract_conventions_path` and `method_card_map` fields so agents can jump from a capability ID to exact operation cards.

## Vivado

| Capability ID | Capability | Primary page | Key commands / properties | Status | Tags |
| --- | --- | --- | --- | --- | --- |
| `vivado_session_checkpoint_loop` | Persistent session, DCP open/reload/write, rollback-safe Tcl loop | [`vivado/session_and_checkpointing.md`](./vivado/session_and_checkpointing.md) | `open_checkpoint`, `write_checkpoint`, `write_edif`, `read_xdc`, `write_xdc`, `close_design`, `current_design` | verified | vivado, dcp, session, rollback |
| `vivado_logical_edif_export` | Export logical netlist evidence from an explicit DCP path or lifecycle-proven current design | [`vivado/session_and_checkpointing.md`](./vivado/session_and_checkpointing.md) | `open_checkpoint`, `write_edif -force -security_mode all`, `close_design`, `current_design` | verified | vivado, edif, logical-netlist, equivalence |
| `vivado_contest_clock_metrics` | Contest-clock period, slack, Fmax, top-path extraction | [`vivado/contest_clock_timing.md`](./vivado/contest_clock_timing.md) | `get_clocks`, `get_property PERIOD`, `get_timing_paths`, `report_timing_summary`, `report_timing` | verified | contest-clock, timing, fmax, slack |
| `vivado_timing_path_queries` | Path object queries, path groups, delay-component extraction, machine-readable timing export | [`vivado/timing_reports.md`](./vivado/timing_reports.md) | `get_timing_paths`, `report_timing`, `get_property SLACK`, `DATAPATH_DELAY`, `LOGIC_LEVELS`, `GROUP` | partial | timing-path, parse, path-group, export |
| `vivado_route_legality_gate` | Fully routed checks, route-error checks, DRC pass/fail gates | [`vivado/route_status_and_legality.md`](./vivado/route_status_and_legality.md) | `report_route_status`, `report_drc`, `get_drc_violations` | verified | legality, routed, drc, route-status |
| `vivado_hold_and_pulse_width_gate` | Hold-clean and pulse-width-clean checks | [`vivado/hold_and_pulse_width.md`](./vivado/hold_and_pulse_width.md) | `report_timing_summary -hold`, `report_timing -delay_type min`, `report_pulse_width` | partial | hold, pulse-width, min-delay |
| `vivado_incremental_route_repair` | Local reroute, preserved-routing repair, incremental reuse reporting | [`vivado/incremental_routing.md`](./vivado/incremental_routing.md) | `route_design`, `route_design -unroute`, `route_design -nets`, `route_design -pins`, `route_design -preserve`, `read_checkpoint -incremental`, `report_incremental_reuse` | partial | reroute, incremental, preserve-routing |
| `vivado_post_route_physopt` | Built-in post-route physical optimization and directives | [`vivado/physopt.md`](./vivado/physopt.md) | `phys_opt_design`, `phys_opt_design -directive`, `-hold_fix`, `-rewire`, `-critical_cell_opt`, `-force_replication_on_nets` | verified | physopt, post-route, setup, hold |
| `vivado_local_placement_repair` | Small placement repairs, legalization, fixed-state control | [`vivado/eco_placement_and_legalization.md`](./vivado/eco_placement_and_legalization.md) | `place_cell`, `unplace_cell`, `place_design -incremental`, `lock_design`, `IS_LOC_FIXED`, `IS_BEL_FIXED` | partial | placement, legalization, eco |
| `vivado_pblock_regioning` | Temporary pblocks and bounded repair regions | [`vivado/pblocks_and_constraints.md`](./vivado/pblocks_and_constraints.md) | `create_pblock`, `resize_pblock`, `add_cells_to_pblock`, `delete_pblock`, `CONTAIN_ROUTING` | verified | pblock, region, floorplan |
| `vivado_clock_constraint_tightening` | Temporary contest-clock tightening and restore flow | [`vivado/clock_constraints_and_clock_opt.md`](./vivado/clock_constraints_and_clock_opt.md) | `get_clocks`, `get_property PERIOD`, `set_property PERIOD`, `report_clocks`, `report_clock_interaction` | partial | clock, constraints, tighten, restore |
| `vivado_clock_network_optimization` | Clock-sensitive optimization and risk management | [`vivado/clock_constraints_and_clock_opt.md`](./vivado/clock_constraints_and_clock_opt.md) | `phys_opt_design`, `report_clock_networks`, `report_clock_interaction`, `report_pulse_width` | partial | clock-opt, skew, pulse-width |
| `vivado_congestion_qor_diagnostics` | Congestion, complexity, QoR suggestions, route-dominated path diagnosis | [`vivado/congestion_and_qor.md`](./vivado/congestion_and_qor.md) | `report_design_analysis`, `report_qor_suggestions`, `report_qor_assessment`, `report_route_status` | verified | congestion, qor, diagnostics |
| `vivado_signoff_and_promotion` | Candidate validation, rejection logging, best-DCP promotion | [`vivado/dcp_promotion_signoff.md`](./vivado/dcp_promotion_signoff.md) | `report_timing_summary`, `report_route_status`, `report_drc`, `report_pulse_width`, `write_checkpoint` | verified | signoff, promotion, oracle |
| `vivado_direct_eco_netlist_editing` | Small Vivado-side ECO edits and local reconnect patterns | [`vivado/eco_placement_and_legalization.md`](./vivado/eco_placement_and_legalization.md) | `create_cell`, `create_net`, `connect_net`, `disconnect_net`, `remove_cell`, `remove_net` | partial | eco, reconnect, netlist |
| `vivado_machine_readable_reports` | Prefer object/property queries; use stable text only where necessary | [`vivado/timing_reports.md`](./vivado/timing_reports.md) | `get_property`, `get_timing_paths`, Tcl-generated CSV/JSON-like rows | partial | machine-readable, parsing |
| `vivado_rapidwright_sync` | Scratch DCP intake, repair, validate, promote, reload | [`vivado/session_and_checkpointing.md`](./vivado/session_and_checkpointing.md) | `open_checkpoint`, `write_checkpoint`, `close_design`, `route_design`, `phys_opt_design` | partial | rapidwright, scratch-dcp, sync |
| `vivado_examples_and_extras` | Official examples, useful flows, extra commands to mine later | [`vivado/examples.md`](./vivado/examples.md) | `write_iphys_opt_tcl`, `report_incremental_reuse`, `report_clock_networks` | verified | examples, extras |

## RapidWright

| Capability ID | Capability | Primary page | Key classes / methods | Status | Tags |
| --- | --- | --- | --- | --- | --- |
| `persistent_dcp_access` | Persistent DCP access, resident design state, scratch DCP writeback, rollback/reload | [`rapidwright/checkpoint_io.md`](./rapidwright/checkpoint_io.md) | `Design.readCheckpoint()`, `Design.writeCheckpoint()`, `Design.updateDesignWithCheckpointPlaceAndRoute()` | verified | dcp, checkpoint, rollback, resident-design |
| `device_hierarchy_navigation` | Device, clock region, tile, site, BEL, wire, node, PIP navigation | [`rapidwright/device_model.md`](./rapidwright/device_model.md) | `Device`, `Tile`, `Site`, `BEL`, `Wire`, `Node`, `PIP` | verified | device, hierarchy, tile, site, bel, node, pip |
| `logical_physical_netlist_inspection` | Logical/physical cells, nets, drivers, sinks, placement and route state | [`rapidwright/design_netlist.md`](./rapidwright/design_netlist.md) | `Design`, `Cell`, `Net`, `SiteInst`, `SitePinInst` | verified | design, cell, net, driver, sink |
| `placement_state_inspection` | Current placement, occupancy, fixed/locked state, compatibility checks | [`rapidwright/placement.md`](./rapidwright/placement.md) | `Cell.fixCell()`, `Cell.setLocked()`, `Cell.getCompatiblePlacements()`, `Design.getCompatiblePlacements()`, `Site.isCompatibleSiteType()` | verified | placement, occupancy, fixed, locked |
| `available_site_search` | Nearby compatible empty-site search and placement filtering | [`rapidwright/placement.md`](./rapidwright/placement.md) | `Site.getNeighborSite()`, `Site.getClockRegion()`, `Site.getInstanceX()`, `Site.getInstanceY()` | partial | search, empty-site, centroid, clock-region |
| `geometry_path_spread` | Coordinates, distance, spread, region span, hard-block awareness | [`rapidwright/device_model.md`](./rapidwright/device_model.md) | `Site.getInstanceX()`, `Site.getInstanceY()`, `Tile.getManhattanDistance()`, `Site.getClockRegion()` | partial | geometry, distance, bbox, spread |
| `detour_analysis` | Routed resource extraction and detour heuristics | [`rapidwright/routing.md`](./rapidwright/routing.md) | `Node.getAllWiresInNode()`, `Wire.getForwardPIPs()`, `Wire.getBackwardPIPs()`, `PIP`, `Net` | partial | detour, route-length, pips, nodes |
| `fanout_sink_clustering` | High-fanout inspection, sink geography, replication region choice | [`rapidwright/eco_edits.md`](./rapidwright/eco_edits.md) | `Net.getSinkPins()`, `FanOutOptimization.cutFanOutOfRoutedNet()` | partial | fanout, replication, clustering |
| `local_cell_movement` | Unplace/move selected logic and emit changed-net scopes | [`rapidwright/placement.md`](./rapidwright/placement.md) | `Cell.unplace()`, `Design.placeCell()`, `SiteInst.place()` | partial | move, unplace, eco, local-move |
| `selective_unroute_reroute_prep` | Unroute affected routing while preserving unrelated routing | [`rapidwright/routing.md`](./rapidwright/routing.md) | `Design.unrouteDesign()`, `Design.unrouteSites()`, `SiteInst.routeIntraSiteNet()`, `SiteInst.routeSite()` | partial | unroute, reroute, preserve-routing |
| `approximate_timing_candidate_ranking` | Approximate net/path delay diagnostics and sandbox critical-path proxy | [`rapidwright/timing_model.md`](./rapidwright/timing_model.md) | `TimingManager`, `TimingGraph`, `TimingModel.calcDelay()` | verified | timing, estimate, sandbox |
| `partial_routing_rwroute_prescreen` | Local partial routing and RWRoute-based pre-screening | [`rapidwright/partial_routing_rwroute.md`](./rapidwright/partial_routing_rwroute.md) | `PartialRouter`, `RWRoute`, `RWRouteConfig`, `RouterHelper` | verified | partial-routing, rwroute, soft-preserve |
| `replication_reconnect_editing` | Clone/replicate driver logic and reconnect selected sinks | [`rapidwright/eco_edits.md`](./rapidwright/eco_edits.md) | `FanOutOptimization`, `ECOTools.connectNet()`, `ECOTools.disconnectNet()` | partial | replicate, reconnect, eco |
| `local_logic_insertion_removal` | Insert/remove simple helper logic and restore connectivity | [`rapidwright/eco_edits.md`](./rapidwright/eco_edits.md) | `ECOTools.createCell()`, `ECOTools.removeCell()`, `ECOTools.createAndPlaceInlineCellOnInputPin()` | verified | insertion, removal, helper-logic |
| `site_local_routing_inspection` | Inspect site wires, site PIPs, intra-site connectivity | [`rapidwright/routing.md`](./rapidwright/routing.md) | `Site.getSitePIPs()`, `Site.getBELPins()`, `SiteInst.getUsedSitePIPs()` | verified | site-routing, sitepip, intra-site |
| `feature_snapshot_generation` | Generate optimizer features from counts, spread, detour, fanout, region span | [`rapidwright/capability_inventory.md`](./rapidwright/capability_inventory.md) | Derived from `Design`, `Device`, `TimingManager`, `Net`, `Site`, `Tile` | partial | features, metrics, snapshot |
| `candidate_batching` | Batch small ECOs, keep metadata, scratch DCP per candidate, rollback | [`rapidwright/checkpoint_io.md`](./rapidwright/checkpoint_io.md) | `Design.writeCheckpoint()`, `Design.getModifiedNets()`, `Design.getModifiedSiteInsts()` | partial | batching, metadata, rollback |
| `useful_examples_extras` | Official examples, tutorials, debug/ECO flows, papers | [`rapidwright/examples.md`](./rapidwright/examples.md) | `ReportTimingExample`, `PartialRouter`, `ModuleInst`, `ECOTools` | verified | examples, tutorials, papers |

## Status legend
- `verified`: directly confirmed from official docs reviewed for this database.
- `partial`: the main command family is verified, but some workflow details or exact option spellings still need installed-version confirmation.

## Fast search patterns
- `rg "vivado_contest_clock_metrics|vivado_signoff_and_promotion" docs/api_refs`
- `rg "report_route_status|report_drc|get_drc_violations" docs/api_refs/vivado`
- `rg "phys_opt_design|route_design -nets|report_incremental_reuse" docs/api_refs/vivado`
- `rg "PartialRouter|ECOTools|TimingManager" docs/api_refs/rapidwright`
