# PartialRouter partial repair

## Purpose
Repair only unrouted or selected sinks while preserving most existing routing.

## Project use
Strong candidate pre-screening layer after local ECOs, before sending promising candidates to Vivado.

## Relevant RapidWright classes / methods / packages
- `com.xilinx.rapidwright.rwroute.PartialRouter`
- `PartialRouter.getUnroutedPins(Design)`
- `PartialRouter.preprocess(Design)`
- `PartialRouter.routeDesignPartialNonTimingDriven(...)`
- `PartialRouter.routeDesignPartialTimingDriven(...)`
- `PartialRouter.routeDesignWithUserDefinedArguments(...)`
- `RWRoute.preprocess(Design)`
- `RWRouteConfig`
- `RouterHelper.projectOutputPinToINTNode(SitePinInst)`

## Contract
### Inputs
| Field | Java type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `design` | `com.xilinx.rapidwright.design.Design` | yes | verified | Placed design with some unrouted or selected sinks. |
| `pins_to_route` | `Collection<SitePinInst>` | no | verified | Use `getUnroutedPins` or project-selected sinks. |
| `soft_preserve` | `boolean`/config flag | no | partial | Official docs describe this as experimental. |
| `rwroute_config` | `RWRouteConfig` | no | verified | For advanced/user-defined route arguments. |

### Outputs
| Field | Java type | Status | Notes |
| --- | --- | --- | --- |
| `unrouted_pins` | list/collection of `SitePinInst` | verified | From `PartialRouter.getUnroutedPins(Design)`. |
| `repaired_design` | `Design` | verified | Design with updated routing state. |
| `routed_sinks` | collection of `SitePinInst` | project-derived | Track for Vivado repair/signoff scope. |

### Primitive contracts
| API | Signature | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `PartialRouter.getUnroutedPins` | `getUnroutedPins(Design)` | list/collection of `SitePinInst` | verified | `read_only` |
| `PartialRouter.preprocess` | `preprocess(Design)` | preprocessed design state | verified | may mutate routing prep state |
| `PartialRouter.routeDesignPartialNonTimingDriven` | `routeDesignPartialNonTimingDriven(...)` | `Design` | verified | `mutates_routing` |
| `PartialRouter.routeDesignPartialTimingDriven` | `routeDesignPartialTimingDriven(...)` | `Design` | verified | `mutates_routing` |
| `RWRoute.preprocess` | `preprocess(Design)` | preprocessed design state | verified | may mutate routing prep state |
| `RouterHelper.projectOutputPinToINTNode` | `projectOutputPinToINTNode(SitePinInst)` | `Node` | verified | `read_only` |

## Input objects
- `Design`
- Optional target `Collection<SitePinInst>` to route
- Optional `softPreserve` policy

## Output objects
- Repaired `Design`
- Updated routing on previously unrouted or selected sinks

## Side effects
- Mutates routing in the resident design.
- Does not replace Vivado route legality, hold, pulse-width, or timing signoff.

## Failure modes
- Selected pins cannot be projected to routeable INT nodes.
- Partial routing cannot preserve enough existing routing.
- `softPreserve` behavior differs across RapidWright versions.

## Caveats
- Not final signoff.
- `softPreserve` is explicitly described as experimental in official docs.
- Hold clean and pulse-width clean still require Vivado.

## Example pattern
```java
PartialRouter.preprocess(design);
List<SitePinInst> unrouted = PartialRouter.getUnroutedPins(design);
Design repaired = PartialRouter.routeDesignPartialNonTimingDriven(design, unrouted, false);
```

## Sources
- https://www.rapidwright.io/docs/RWRoute_partial_routing.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/rwroute/PartialRouter.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/rwroute/RWRoute.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/rwroute/RWRouteConfig.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/rwroute/RouterHelper.html
