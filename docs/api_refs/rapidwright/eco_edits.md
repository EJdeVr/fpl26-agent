# ECO Edits

## Scope
Logical/physical ECO editing, connect/disconnect/remove flows, inline insertion, and fanout replication helpers.

## Verified classes and methods

### ECOTools
- `ECOTools.connectNet(Design, Cell, String logPin, Net)`
- `ECOTools.connectNet(Design, List<String> netPinList)`
- `ECOTools.connectNet(Design, Map<EDIFHierNet, List<EDIFHierPortInst>>, Map<Net, Set<SitePinInst>> deferredRemovals)`
- `ECOTools.disconnectNet(Design, EDIFHierPortInst...)`
- `ECOTools.disconnectNet(Design, List<EDIFHierPortInst>)`
- `ECOTools.disconnectNetPath(...)`
- `ECOTools.createExitSitePinInst(Design, EDIFHierPortInst, Net)`
- `ECOTools.createCell(Design, EDIFCell reference, List<String> paths)`
- `ECOTools.createNet(Design, List<String> paths)`
- `ECOTools.removeCell(Design, List<EDIFHierCellInst>, Map<Net, Set<SitePinInst>> deferredRemovals)`
- `ECOTools.removeCellPath(...)`
- `ECOTools.refactorCell(Design, EDIFHierCellInst cell, EDIFHierCellInst newParent)`
- `ECOTools.createAndPlaceInlineCellOnInputPin(...)`

### FanOutOptimization
- `FanOutOptimization.cutFanOutOfRoutedNet(Design, Net, int splitByCount)`
- `FanOutOptimization.cutFanOutOfRoutedNet(Design, Net, int splitByCount, boolean onlyUseEmptySites)`

## Strong official warning
- `ECOTools` assumes the EDIF netlist is unfolded/uniqueified.
- The Javadoc explains why modifying shared cell definitions in a folded netlist can cause unintended changes elsewhere.

## Project-relevant uses

### Reconnect editing
- Disconnect selected sinks logically and physically with `ECOTools.disconnectNet(...)`.
- Reconnect them to a new or replicated source with `ECOTools.connectNet(...)`.
- Carry a persistent `deferredRemovals` map if doing many ECO operations in one batch.

### Local logic insertion
- Use `createCell(...)` / `createNet(...)` for explicit ECO creation.
- Use `createAndPlaceInlineCellOnInputPin(...)` for simple inline primitive insertion when appropriate.

### Replication
- `FanOutOptimization` is the strongest official example that RapidWright can replicate a routed driver and repartition sinks.
- This is highly relevant to sink-cluster-based post-route fanout improvement.

## Caveats
- Topology-changing ECOs still need external equivalence discipline.
- Final legal repair and signoff should still go through Vivado.
- `FanOutOptimization` is specialized for a routed net driven by a flip-flop; general cone cloning beyond that requires more custom work.
- Helper logic insertion beyond primitive-level edits should be treated conservatively.

## Search tags
`ECOTools` `disconnectNet` `connectNet` `createCell` `removeCell` `FanOutOptimization`

## Sources
- `ECOTools` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/eco/ECOTools.html
- `FanOutOptimization` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/eco/FanOutOptimization.html
- Javadoc index: https://www.rapidwright.io/javadoc/index-all.html
- EDIF tools: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/edif/EDIFTools.html
