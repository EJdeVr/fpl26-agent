# Fanout replication and sink repartitioning

## Purpose
Replicate a routed driver and repartition sinks to reduce fanout burden and route length.

## Project use
Directly relevant to post-route high-fanout optimization and sink-cluster-based repair on `xcvu3p`.

## Relevant RapidWright classes / methods / packages
- `com.xilinx.rapidwright.eco.FanOutOptimization`
- `FanOutOptimization.cutFanOutOfRoutedNet(Design, Net, int splitByCount)`
- `FanOutOptimization.cutFanOutOfRoutedNet(Design, Net, int splitByCount, boolean onlyUseEmptySites)`
- `Net.getSinkPins()`

## Contract
### Inputs
| Field | Java type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `design` | `com.xilinx.rapidwright.design.Design` | yes | verified | Fully placed and routed input design. |
| `net` | `com.xilinx.rapidwright.design.Net` | yes | verified | Official helper is scoped to routed FF-driven nets. |
| `split_by_count` | `int` | yes | verified | Desired split count. |
| `only_use_empty_sites` | `boolean` | no | verified | Restricts replicated drivers to empty sites. |

### Outputs
| Field | Java type | Status | Notes |
| --- | --- | --- | --- |
| `mutated_design` | `Design` state | verified | Replicated driver(s), sink repartitioning, changed routing/connectivity. |
| `sink_pins` | collection of `SitePinInst` | verified | Existing sinks from `Net.getSinkPins()` for pre/post metadata. |

### Primitive contracts
| API | Signature | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `FanOutOptimization.cutFanOutOfRoutedNet` | `cutFanOutOfRoutedNet(Design, Net, int)` | mutated design state | verified | `mutates_netlist`, `mutates_placement`, `mutates_routing` |
| `FanOutOptimization.cutFanOutOfRoutedNet` | `cutFanOutOfRoutedNet(Design, Net, int, boolean)` | mutated design state | verified | `mutates_netlist`, `mutates_placement`, `mutates_routing` |
| `Net.getSinkPins` | `getSinkPins()` | collection of `SitePinInst` | verified | `read_only` |

## Input objects
- Fully placed and routed `Design`
- High-fanout `Net`
- Desired split count

## Output objects
- Mutated design with replicated flip-flop driver(s) and repartitioned sinks

## Side effects
- Mutates netlist, placement, and routing around the replicated fanout structure.

## Failure modes
- Net is not driven by a flip-flop in the supported pattern.
- Empty-site restriction leaves no feasible replication location.
- Replication improves route length but fails Vivado timing/legality/hold.

## Caveats
- Official Javadoc scopes this helper to nets driven by a flip-flop.
- General cone replication is broader than this helper.
- Still requires legality/timing validation in Vivado.
- Clustering details are internal to the helper; general-purpose sink clustering API was not verified.

## Example pattern
```java
FanOutOptimization.cutFanOutOfRoutedNet(design, net, 3, true);
```

## Sources
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/eco/FanOutOptimization.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Net.html
