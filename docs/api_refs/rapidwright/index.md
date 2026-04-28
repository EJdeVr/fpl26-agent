# RapidWright Index

## Topical pages
- [`checkpoint_io.md`](./checkpoint_io.md): DCP load/write/update, rollback patterns, version/encryption caveats.
- [`device_model.md`](./device_model.md): device, tile, site, BEL, wire, node, PIP traversal.
- [`design_netlist.md`](./design_netlist.md): physical design state, cells, nets, site instances, tracked edits.
- [`edif_logical_netlist.md`](./edif_logical_netlist.md): logical hierarchy traversal and EDIF-side ECO prerequisites.
- [`placement.md`](./placement.md): compatibility, occupancy, move safety, nearby-site search patterns.
- [`routing.md`](./routing.md): intra-site/inter-site routing inspection and selective damage control.
- [`timing_model.md`](./timing_model.md): approximate timing, critical-path extraction, ranking caveats.
- [`eco_edits.md`](./eco_edits.md): connect/disconnect/remove/create flows and fanout replication helpers.
- [`partial_routing_rwroute.md`](./partial_routing_rwroute.md): partial repair and pre-screen routing.
- [`examples.md`](./examples.md): official examples and tutorials worth mining.

## High-value classes
- `com.xilinx.rapidwright.design.Design`
- `com.xilinx.rapidwright.design.Cell`
- `com.xilinx.rapidwright.design.Net`
- `com.xilinx.rapidwright.design.SiteInst`
- `com.xilinx.rapidwright.design.SitePinInst`
- `com.xilinx.rapidwright.device.Device`
- `com.xilinx.rapidwright.device.Site`
- `com.xilinx.rapidwright.device.Tile`
- `com.xilinx.rapidwright.device.Node`
- `com.xilinx.rapidwright.device.PIP`
- `com.xilinx.rapidwright.edif.EDIFNetlist`
- `com.xilinx.rapidwright.edif.EDIFTools`
- `com.xilinx.rapidwright.eco.ECOTools`
- `com.xilinx.rapidwright.eco.FanOutOptimization`
- `com.xilinx.rapidwright.timing.TimingManager`
- `com.xilinx.rapidwright.timing.TimingGraph`
- `com.xilinx.rapidwright.timing.TimingModel`
- `com.xilinx.rapidwright.rwroute.RWRoute`
- `com.xilinx.rapidwright.rwroute.PartialRouter`
- `com.xilinx.rapidwright.rwroute.RWRouteConfig`

## Best first searches
- `rg "readCheckpoint|writeCheckpoint|updateDesignWithCheckpointPlaceAndRoute" docs/api_refs/rapidwright`
- `rg "TimingManager|TimingModel|calcDelay" docs/api_refs/rapidwright`
- `rg "ECOTools|FanOutOptimization|connectNet|disconnectNet" docs/api_refs/rapidwright`
- `rg "PartialRouter|softPreserve|getUnroutedPins" docs/api_refs/rapidwright`
