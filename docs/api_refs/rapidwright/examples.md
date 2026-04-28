# Examples

## Official examples worth mining

### Report timing
- `ReportTimingExample`
- Use for critical-path extraction and timing API shape.
- Source/tutorial: https://www.rapidwright.io/docs/ReportTimingExample.html

### Partial routing
- `PartialRouter` / `RWRoute` tutorials
- Use for preserving most routing while repairing unrouted nets.
- Source/tutorial: https://www.rapidwright.io/docs/RWRoute_partial_routing.html

### Full routing
- Timing-driven and wirelength-driven `RWRoute` tutorials
- Useful for understanding config knobs and router outputs.
- Sources:
  - https://www.rapidwright.io/docs/RWRoute_timing_driven_routing.html
  - https://www.rapidwright.io/docs/RWRoute_wirelength_driven_routing.html

### ECO insertion and routing
- Official tutorial: "Inserting and Routing a Debug Core As An ECO"
- Especially relevant for:
  - reading multiple DCPs
  - `Module` / `ModuleInst` merge and relocation
  - `ECOTools.connectNet(...)`
  - `PartialRouter.routeDesignPartialNonTimingDriven(...)`
- Tutorial: https://www.rapidwright.io/docs/ECO_Insert_Route_Debug.html

### Module relocation
- The same ECO tutorial demonstrates relocating a debug module closer to a design using `device.getSite(...)` and `ModuleInst.place(...)`.

### Timing-aware routing example material
- `PipelineGeneratorWithRouting` is useful background for how RapidWright timing data may be consumed in routing-oriented code.
- Tutorial: https://www.rapidwright.io/docs/PipelineGeneratorExampleWithRouting.html

## Useful official papers
- RapidWright overview/publications page: https://www.rapidwright.io/docs/Papers.html
- FCCM 2018 RapidWright paper.
- FPT 2019 lightweight timing model paper.
- FPT 2021 RWRoute paper.

## Non-authoritative but useful
- The official ECO tutorial points to a separate GitHub repository for the demo code:
  - `eddieh-xlnx/eco_insert_route_debug`
- Treat that repo as tutorial support material, not primary API authority.

## Search tags
`ReportTimingExample` `ECO_Insert_Route_Debug` `PartialRouter` `ModuleInst` `RWRoute`
