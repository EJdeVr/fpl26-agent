# Physical cells and nets

## Purpose
Inspect and mutate the physical implementation graph: cells, nets, site instances, and site pins.

## Project use
Used to identify moved cells, impacted nets, routed vs damaged regions, and per-candidate metadata.

## Relevant RapidWright classes / methods / packages
- `com.xilinx.rapidwright.design`
- `Design.getCells()`, `Design.getNets()`, `Design.getSiteInsts()`
- `Design.getCell(String)`, `Design.getNet(String)`, `Design.getSiteInstFromSite(...)`
- `Design.getModifiedNets()`, `Design.getModifiedSiteInsts()`
- `Cell.getEDIFCellInst()`, `Cell.getEDIFHierCellInst()`, `Cell.unplace()`
- `Cell.getPinMappingsP2L()`, `Cell.getPinMappingsL2P()`, `Cell.getCorrespondingSitePinName(...)`
- `Net.getSinkPins()`
- `SiteInst.getCell(BEL)` and `SiteInst.getCell(String)` (confirmed by Javadoc index)
- `SiteInst.getNetFromSiteWire(String)`, `SiteInst.getSitePinInst(String)`
- `SiteInst.getUsedSitePIPs()`
- `SitePinInst.getSiteInst()`, `SitePinInst.getNet()`, `SitePinInst.isOutPin()`

## Contract
### Inputs
| Field | Java type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `design` | `com.xilinx.rapidwright.design.Design` | yes | verified | Loaded DCP design. |
| `cell_name` | `String` | no | verified | For direct lookup. |
| `net_name` | `String` | no | verified | For direct lookup. |
| `site`/`bel` | device object | no | verified | For site-local occupancy lookup. |

### Outputs
| Field | Java type | Status | Notes |
| --- | --- | --- | --- |
| `cells` | collection of `Cell` | verified | Physical cell objects. |
| `nets` | collection of `Net` | verified | Physical net objects. |
| `site_insts` | collection of `SiteInst` | verified | Site placement/routing state. |
| `sink_pins` | collection of `SitePinInst` | verified | From `Net.getSinkPins()`. |
| `modified_nets` | collection of `Net` | verified | Candidate metadata when tracking is enabled/available. |

### Primitive contracts
| API | Signature | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `Design.getCells` | `getCells()` | collection of `Cell` | verified | `read_only` |
| `Design.getNets` | `getNets()` | collection of `Net` | verified | `read_only` |
| `Design.getCell` | `getCell(String)` | `Cell` | verified | `read_only` |
| `Design.getNet` | `getNet(String)` | `Net` | verified | `read_only` |
| `Design.getModifiedNets` | `getModifiedNets()` | modified net collection | verified | `read_only` |
| `Net.getSinkPins` | `getSinkPins()` | collection of `SitePinInst` | verified | `read_only` |
| `Cell.getPinMappingsP2L` | `getPinMappingsP2L()` | physical-to-logical pin map | verified | `read_only` |
| `Cell.getPinMappingsL2P` | `getPinMappingsL2P()` | logical-to-physical pin map | verified | `read_only` |
| `Cell.getCorrespondingSitePinName` | `getCorrespondingSitePinName(String)` | physical site-pin name for a logical pin | verified | `read_only` |
| `SiteInst.getNetFromSiteWire` | `getNetFromSiteWire(String)` | `Net` currently occupying a site wire, or null | verified | `read_only` |
| `SiteInst.getSitePinInst` | `getSitePinInst(String)` | `SitePinInst` currently present at a site pin, or null | verified | `read_only` |
| `Cell.unplace` | `unplace()` | mutated cell placement | verified | `mutates_placement` |
| `SiteInst.getUsedSitePIPs` | `getUsedSitePIPs()` | site PIP collection | verified | `read_only` |

## Input objects
- `Design`
- Optional names or physical objects already discovered during analysis.

## Output objects
- `Cell`, `Net`, `SiteInst`, `SitePinInst`
- Changed-object sets for candidate metadata.

## Side effects
- Inspection APIs are `read_only`.
- `Cell.unplace()` mutates placement and may require local route/site repair.

## Failure modes
- Name lookup returns null or an unexpected hierarchical object.
- Modified-object tracking is not enabled or not sufficient for reversible edits.
- Physical edits diverge from EDIF/logical connectivity.

## Caveats
- Some route-state details on `Net` were not fully re-verified in the reviewed material; check `Net` Javadoc/source when coding exact routed/unrouted predicates.
- Physical edits that change topology should be coordinated with EDIF-side edits.

## Example pattern
```java
for (Cell c : design.getCells()) {
    // inspect placement/type
}

Net n = design.getNet("some/net");
for (SitePinInst sink : n.getSinkPins()) {
    // collect sink geography
}
```

## Sources
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Design.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Cell.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Net.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/SiteInst.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/SitePinInst.html
- https://www.rapidwright.io/javadoc/index-all.html
