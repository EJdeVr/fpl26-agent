# Capability Inventory

Mapping from requested optimizer capabilities to verified RapidWright support.

| # | Requested capability | RapidWright support | Where to start |
| --- | --- | --- | --- |
| 1 | Persistent DCP access | Strong: `Design.readCheckpoint()`, `writeCheckpoint()`, `updateDesignWithCheckpointPlaceAndRoute()` | [`checkpoint_io.md`](./checkpoint_io.md) |
| 2 | Device hierarchy navigation | Strong: `Device`, `Tile`, `Site`, `BEL`, `Wire`, `Node`, `PIP` | [`device_model.md`](./device_model.md) |
| 3 | Logical and physical netlist inspection | Strong on both sides, with EDIF/physical split | [`design_netlist.md`](./design_netlist.md), [`edif_logical_netlist.md`](./edif_logical_netlist.md) |
| 4 | Placement state inspection | Strong for compatibility and state flags; legality still nuanced | [`placement.md`](./placement.md) |
| 5 | Available-site search | Partial: core geometry APIs exist, but search/ranking is mostly user code | [`placement.md`](./placement.md) |
| 6 | Geometry and path-spread analysis | Partial: coordinates/distances are easy; path bbox helpers were not directly verified | [`device_model.md`](./device_model.md) |
| 7 | Detour analysis | Partial: routed resources are visible; detour metrics are user-derived | [`routing.md`](./routing.md) |
| 8 | Fanout and sink clustering | Partial: sinks are accessible and `FanOutOptimization` exists; general clustering API not verified | [`eco_edits.md`](./eco_edits.md) |
| 9 | Local cell movement | Partial: primitive move support exists, but safe post-route movement requires manual routing hygiene | [`placement.md`](./placement.md) |
| 10 | Selective unroute / reroute preparation | Partial: full unroute APIs are clear; branch-selective unroute API was not directly verified in docs reviewed | [`routing.md`](./routing.md) |
| 11 | Approximate timing / candidate ranking | Strong for approximate ranking, not signoff | [`timing_model.md`](./timing_model.md) |
| 12 | Partial routing / RWRoute pre-screening | Strong: `PartialRouter` and `RWRoute` are directly relevant | [`partial_routing_rwroute.md`](./partial_routing_rwroute.md) |
| 13 | Replication and reconnect editing | Partial: `FanOutOptimization` and `ECOTools` help, but equivalence bookkeeping is external | [`eco_edits.md`](./eco_edits.md) |
| 14 | Local logic insertion/removal | Strong for primitive-level ECO insertion/removal | [`eco_edits.md`](./eco_edits.md) |
| 15 | Site-local routing inspection | Strong | [`routing.md`](./routing.md) |
| 16 | Feature snapshot generation | Partial: mostly composed from basic APIs rather than a packaged feature API | this file |
| 17 | Candidate batching | Partial: design mutation tracking exists, but reversible edit lists are still user-managed | [`checkpoint_io.md`](./checkpoint_io.md) |
| 18 | Useful extras | Strong set of official tutorials and examples | [`examples.md`](./examples.md) |

## Feature ideas backed by verified APIs
- Resource counts: `Design.getCells()`, cell type inspection.
- Design scale class: counts plus part/device metadata.
- Sink/fanout metrics: `Net.getSinkPins()`.
- Clock-region span: `Site.getClockRegion()`.
- Cell geometry: `Site.getInstanceX()`, `Site.getInstanceY()`.
- Approximate net delay: `TimingModel.calcDelay(...)`.
- Critical path proxy: `TimingManager` and `TimingGraph`.

## Feature ideas requiring custom derivation
- Net bounding boxes and path bounding boxes.
- Hard-block crossing score.
- Detour ratio.
- Sink-cluster separability.
- Route fragility proxy.
- Candidate-site availability score combining distance, occupancy, and compatibility.

## Main gaps to expect
- Hold and pulse-width analysis are outside RapidWright timing model scope.
- Full legality after topology-changing ECOs still needs Vivado.
- Fine-grained selective branch rip-up may require source-level exploration or custom net editing.

## Sources
- RapidWright docs index: https://www.rapidwright.io/docs/index.html
- RapidWright Javadocs: https://www.rapidwright.io/javadoc/
- RapidWright publications list: https://www.rapidwright.io/docs/Papers.html
