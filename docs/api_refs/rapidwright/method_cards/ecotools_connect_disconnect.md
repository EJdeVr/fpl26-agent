# ECOTools connect, disconnect, create, and remove

## Purpose
Perform logical + physical ECO edits that mimic Vivado-style connect/disconnect/remove/create operations.

## Project use
Best fit for selective sink reassignment, helper-cell insertion, speculative reconnects, and cleanup after failed edits.

## Relevant RapidWright classes / methods / packages
- `com.xilinx.rapidwright.eco.ECOTools`
- `ECOTools.disconnectNet(...)`
- `ECOTools.disconnectNetPath(...)`
- `ECOTools.connectNet(...)`
- `ECOTools.createExitSitePinInst(...)`
- `ECOTools.createCell(...)`
- `ECOTools.createNet(...)`
- `ECOTools.removeCell(...)`
- `ECOTools.removeCellPath(...)`
- `ECOTools.refactorCell(...)`
- `ECOTools.createAndPlaceInlineCellOnInputPin(...)`

## Contract
### Inputs
| Field | Java type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `design` | `com.xilinx.rapidwright.design.Design` | yes | verified | EDIF should be unfolded/uniqueified for ECOTools. |
| `pins_to_move` | collection/map of EDIF or physical pin objects | as needed | partial | Exact accepted forms depend on overload. |
| `net_to_pins_map` | map of net to pins | as needed | partial | Use overload-specific Javadoc before coding. |
| `deferred_removals` | `Map<Net, Set<SitePinInst>>` | no | verified | Useful batching/bookkeeping pattern. |

### Outputs
| Field | Java type | Status | Notes |
| --- | --- | --- | --- |
| `mutated_design` | `Design` state | verified | Logical and physical state may both change. |
| `deferred_removals` | `Map<Net, Set<SitePinInst>>` | verified | Updated when batching disconnect/connect work. |
| `changed_nets` | collection of `Net` | project-derived | Feed Vivado or PartialRouter repair scope. |

### Primitive contracts
| API | Signature | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `ECOTools.disconnectNet` | `disconnectNet(...)` | mutated design/deferred removals | verified | `mutates_netlist`, `mutates_routing` |
| `ECOTools.disconnectNetPath` | `disconnectNetPath(...)` | mutated design | verified | `mutates_netlist`, `mutates_routing` |
| `ECOTools.connectNet` | `connectNet(...)` | mutated design | verified | `mutates_netlist`, `mutates_routing` |
| `ECOTools.createCell` | `createCell(...)` | created cell/design state | verified | `mutates_netlist` |
| `ECOTools.createNet` | `createNet(...)` | created net/design state | verified | `mutates_netlist` |
| `ECOTools.removeCell` | `removeCell(...)` | mutated design | verified | `mutates_netlist`, `mutates_placement`, `mutates_routing` |
| `ECOTools.createAndPlaceInlineCellOnInputPin` | `createAndPlaceInlineCellOnInputPin(...)` | created and placed cell/design state | verified | `mutates_netlist`, `mutates_placement`, `mutates_routing` |

## Input objects
- `Design`
- EDIF hierarchical nets/pins or path strings
- Optional `deferredRemovals` map for batching

## Output objects
- Mutated logical and physical design state
- Optional reusable deferred removal bookkeeping

## Side effects
- Mutates logical netlist, physical connectivity, and often local routing.
- Any emitted candidate must go through Vivado repair/signoff before promotion.

## Failure modes
- EDIF netlist is not uniqueified/unfolded.
- Logical and physical views diverge.
- Runtime exception leaves a partially mutated resident design.

## Caveats
- Official Javadoc requires the EDIF netlist to be unfolded/uniqueified.
- Physical/logical mismatches can trigger runtime exceptions.
- Topology-changing ECOs need extra correctness discipline and Vivado validation.

## Example pattern
```java
Map<Net, Set<SitePinInst>> deferred = new HashMap<>();
ECOTools.disconnectNet(design, pinsToMove, deferred);
ECOTools.connectNet(design, netToPinsMap, deferred);
```

## Sources
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/eco/ECOTools.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/edif/EDIFTools.html
