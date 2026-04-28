# EDIF hierarchy and pins

## Purpose
Resolve logical instances, logical nets, and hierarchical pins needed for safe structural ECO work.

## Project use
Required when reconnecting selected sinks, cloning logic logically, or attaching equivalence metadata to topology-changing edits.

## Relevant RapidWright classes / methods / packages
- `com.xilinx.rapidwright.edif`
- `EDIFNetlist.getHierCellInstFromName(String)`
- `EDIFNetlist.getHierNetFromName(String)`
- `EDIFNetlist.getHierPortInstFromName(String)`
- `EDIFNetlist.getPhysicalPins(...)`
- `EDIFNetlist.getSinksFromNet(EDIFHierNet)`
- `EDIFNetlist.getAllLeafHierCellInstances()`
- `EDIFTools.uniqueifyNetlist(Design)`
- `EDIFTools.connectPortInstsThruHier(...)`
- `EDIFTools.createFlatNetlist(...)`

## Contract
### Inputs
| Field | Java type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `design` | `com.xilinx.rapidwright.design.Design` | yes | verified | Source for `design.getNetlist()`. |
| `hier_cell_name` | `String` | no | verified | Hierarchical logical cell instance name. |
| `hier_net_name` | `String` | no | verified | Hierarchical logical net name. |
| `hier_port_inst_name` | `String` | no | verified | Hierarchical logical port instance name. |

### Outputs
| Field | Java type | Status | Notes |
| --- | --- | --- | --- |
| `netlist` | `com.xilinx.rapidwright.edif.EDIFNetlist` | verified | Logical netlist object. |
| `hier_cell` | `EDIFHierCellInst` | verified | Logical cell instance. |
| `hier_net` | `EDIFHierNet` | verified | Logical net. |
| `hier_port_inst` | `EDIFHierPortInst` | verified | Logical pin/port instance. |
| `physical_pins` | collection of physical pins | verified | Bridge from EDIF to physical pins. |

### Primitive contracts
| API | Signature | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `Design.getNetlist` | `getNetlist()` | `EDIFNetlist` | verified | `read_only` |
| `EDIFNetlist.getHierCellInstFromName` | `getHierCellInstFromName(String)` | `EDIFHierCellInst` | verified | `read_only` |
| `EDIFNetlist.getHierNetFromName` | `getHierNetFromName(String)` | `EDIFHierNet` | verified | `read_only` |
| `EDIFNetlist.getHierPortInstFromName` | `getHierPortInstFromName(String)` | `EDIFHierPortInst` | verified | `read_only` |
| `EDIFNetlist.getSinksFromNet` | `getSinksFromNet(EDIFHierNet)` | list of `EDIFHierPortInst` | verified | `read_only` |
| `EDIFTools.uniqueifyNetlist` | `uniqueifyNetlist(Design)` | uniqueified netlist/design state | verified | `mutates_netlist` |
| `EDIFTools.connectPortInstsThruHier` | `connectPortInstsThruHier(...)` | connectivity mutation | verified | `mutates_netlist` |

## Input objects
- `Design.getNetlist()`
- Hierarchical names or previously discovered logical objects.

## Output objects
- `EDIFHierCellInst`
- `EDIFHierNet`
- `EDIFHierPortInst`

## Side effects
- Lookup APIs are `read_only`.
- `EDIFTools` transformation/connect APIs can mutate logical netlist structure.

## Failure modes
- Hierarchical name does not resolve.
- Folded/shared netlist makes a local-looking edit affect multiple instances.
- Logical edit is not mirrored into physical connectivity.

## Caveats
- `ECOTools` expects the EDIF netlist to be unfolded/uniqueified.
- Shared cell definitions in a folded netlist can make a local edit non-local.
- Logical correctness still needs independent validation.

## Example pattern
```java
EDIFNetlist nl = design.getNetlist();
EDIFHierNet hNet = nl.getHierNetFromName("top/u0/some_net");
List<EDIFHierPortInst> sinks = nl.getSinksFromNet(hNet);
```

## Sources
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/edif/EDIFNetlist.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/edif/EDIFTools.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/eco/ECOTools.html
