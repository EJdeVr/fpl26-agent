# Physical Optimization

## Purpose
Use Vivado's built-in optimization passes as a cheap post-route improvement or repair layer before final signoff.

## Verified command family
- `phys_opt_design`
- `write_iphys_opt_tcl`

## Verified options or submodes noted in official docs
- `phys_opt_design -directive <directive>`
- `phys_opt_design -hold_fix`
- `phys_opt_design -aggressive_hold_fix`
- `phys_opt_design -rewire`
- `phys_opt_design -critical_cell_opt`
- `phys_opt_design -critical_pin_opt`
- `phys_opt_design -placement_opt`
- `phys_opt_design -routing_opt`
- `phys_opt_design -path_groups <path_group>`
- `phys_opt_design -fanout_opt`
- `phys_opt_design -force_replication_on_nets`
- `phys_opt_design -retime`

## Project use
- Favor cheap post-route passes first.
- Runtime recipes whitelist global and path-group-scoped physical-only passes. A pass may omit `-path_groups`, use generated candidate groups, or use existing Vivado path group names:
  - `phys_opt_design -routing_opt`
  - `phys_opt_design -routing_opt -path_groups {<path_group> ...}`
  - `phys_opt_design -hold_fix -path_groups {<path_group> ...}`
- Use targeted options only when the design state justifies them:
  - `-fanout_opt` for fanout-driven paths
  - `-critical_cell_opt` or `-critical_pin_opt` for localized logic/routing hotspots
  - `-placement_opt` when local cell movement is acceptable
  - `-routing_opt` when routing is the bottleneck
- Any clock-related or retiming-style pass must be gated by strong hold and pulse-width checks.

## Post-place vs post-route
- UG904 distinguishes post-place and post-route physical optimization behavior.
- For this project, default assumption is that the input DCP is already routed, so document and script the post-route behavior first.
- Some options exist in multiple implementation phases; always confirm that the active design state matches the option's intended use.

## Useful extra
- `write_iphys_opt_tcl` can emit a Tcl script capturing physical optimization directives or suggestions worth replaying or mining later.

## Caveats
- Post-route setup wins can cost hold margin.
- Replication and retiming-like transforms can contaminate more of the design than desired for a local optimizer.
- `-retime`, `-force_replication_on_nets`, and aggressive clock-related optimization should be opt-in and signoff-gated.
- `RuntimeOptimized` and `Explore` are documented Vivado directive presets, but they are not exposed by the active P5 optimizer because the scoped path-group options are faster to evaluate and easier to keep physical-only.
- The P5 scoped presets remain physical-only candidates and now require validated P5 physical-only recipe certificates before promotion. Exact semantic EDIF hashing remains available for actions or audits that explicitly request `EXACT_LOGICAL_HASH`.

## Sources
- AMD UG835, `phys_opt_design`, `write_iphys_opt_tcl`
- AMD UG904, physical optimization directives and implementation-phase distinctions
- AMD UG906, QoR and timing closure guidance
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/phys_opt_design
