# Vivado Capability Inventory

Capability-driven map for the future post-route optimizer.

| Capability area | Primary commands / reports | Main page | Notes |
| --- | --- | --- | --- |
| Session loop and rollback | `open_checkpoint`, `write_checkpoint`, `write_edif`, `close_design`, `current_design` | [`session_and_checkpointing.md`](./session_and_checkpointing.md) | Keep one resident Vivado session and reopen clean checkpoints after rejected candidates; export logical EDIF evidence from explicit DCPs for P4 equivalence. |
| Contest-clock scoring | `get_clocks`, `get_property PERIOD`, `get_timing_paths`, `report_timing_summary` | [`contest_clock_timing.md`](./contest_clock_timing.md) | Optimize for the configured contest clock only. |
| Timing-path export | `get_timing_paths`, `get_property`, `report_timing -path_type full_clock_expanded` | [`timing_reports.md`](./timing_reports.md) | Prefer objects over parsing text; text is fallback for per-segment net/logic split. |
| Fast legality gate | `report_route_status`, `report_drc`, `get_drc_violations` | [`route_status_and_legality.md`](./route_status_and_legality.md) | Good pre-promotion gate after each repaired candidate. |
| Hold and pulse-width gate | `report_timing_summary -hold`, `report_timing -delay_type min`, `report_pulse_width` | [`hold_and_pulse_width.md`](./hold_and_pulse_width.md) | Must be clean before promotion. |
| Local reroute repair | `route_design -nets`, `route_design -preserve`, `read_checkpoint -incremental`, `report_incremental_reuse` | [`incremental_routing.md`](./incremental_routing.md) | Repair only damaged areas when possible. |
| Cheap built-in improvement | `phys_opt_design` and directives | [`physopt.md`](./physopt.md) | Use post-route passes conservatively and recheck hold/pulse-width. |
| Placement repair | `place_cell`, `unplace_cell`, `place_design -incremental`, `lock_design` | [`eco_placement_and_legalization.md`](./eco_placement_and_legalization.md) | Small ECO placement is feasible, but Vivado should legalize and validate. |
| Bounded repair region | `create_pblock`, `resize_pblock`, `add_cells_to_pblock`, `delete_pblock` | [`pblocks_and_constraints.md`](./pblocks_and_constraints.md) | Temporary pblocks can bound replanning or repair. |
| Temporary tighter clock | `get_property PERIOD`, `set_property PERIOD`, `report_clocks` | [`clock_constraints_and_clock_opt.md`](./clock_constraints_and_clock_opt.md) | Save original period and restore it before final scoring. |
| Clock-network risk checks | `report_clock_networks`, `report_clock_interaction`, `report_pulse_width`, timing-path clock-delay properties | [`clock_constraints_and_clock_opt.md`](./clock_constraints_and_clock_opt.md) | Reject changes that perturb too much of the design or hurt hold/pulse-width. |
| Congestion and QoR diagnosis | `report_design_analysis`, `report_qor_suggestions`, `report_qor_assessment` | [`congestion_and_qor.md`](./congestion_and_qor.md) | Useful for deciding whether to try routing or placement style moves. |
| Promotion signoff | `report_timing_summary`, `report_route_status`, `report_drc`, `report_pulse_width`, `write_checkpoint` | [`dcp_promotion_signoff.md`](./dcp_promotion_signoff.md) | This is the final acceptance oracle for a candidate. |
| Vivado-side ECO edits | `create_cell`, `create_net`, `connect_net`, `disconnect_net`, `remove_cell`, `remove_net` | [`eco_placement_and_legalization.md`](./eco_placement_and_legalization.md) | Keep edits tiny; use RapidWright for broader structural experimentation. |
| Machine-readable outputs | `get_property`, `get_timing_paths`, text reports only as fallback | [`timing_reports.md`](./timing_reports.md) | Future Python wrapper should emit its own JSON or CSV from Tcl. |
| RapidWright synchronization | `open_checkpoint`, `route_design`, `phys_opt_design`, `write_checkpoint` | [`session_and_checkpointing.md`](./session_and_checkpointing.md) | Vivado repairs and validates scratch DCPs produced elsewhere. |
