# Site-local routing

## Purpose
Inspect and repair routing that stays inside a site, including site wires and site PIPs.

## Project use
Critical after primitive moves, BEL changes, and inline ECO insertion where intra-site connectivity changes but most external routing should be preserved.

## Relevant RapidWright classes / methods / packages
- `SiteInst.routeIntraSiteNet()`
- `SiteInst.routeSite()`
- `SiteInst.addSitePIP(...)`
- `SiteInst.getUsedSitePIPs()`
- `Site.getSitePIPs()`
- `Site.getBELPins(int)` / `Site.getBELPins(String)`
- `Site.getSiteWireNames()`
- `Cell.unrouteLogicalPinInSite(String)`

## Contract
### Inputs
| Field | Java type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `site_inst` | `com.xilinx.rapidwright.design.SiteInst` | yes | verified | Site instance containing edited cells/pins. |
| `cell` | `com.xilinx.rapidwright.design.Cell` | no | verified | For logical-pin unrouting inside the site. |
| `logical_pin_name` | `String` | no | verified | Used with `Cell.unrouteLogicalPinInSite(String)`. |
| `site_pip` | `com.xilinx.rapidwright.device.SitePIP` | no | verified | Used when adding explicit site PIPs. |

### Outputs
| Field | Java type | Status | Notes |
| --- | --- | --- | --- |
| `used_site_pips` | collection of `SitePIP` | verified | Inspect with `SiteInst.getUsedSitePIPs()`. |
| `site_wire_names` | collection/array of `String` | verified | From `Site.getSiteWireNames()`. |
| `updated_site_routing` | `SiteInst` state | verified | Must still be Vivado-validated. |

### Primitive contracts
| API | Signature | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `SiteInst.routeIntraSiteNet` | `routeIntraSiteNet(...)` | updated site routing | verified | `mutates_routing` |
| `SiteInst.routeSite` | `routeSite()` | updated site routing | verified | `mutates_routing` |
| `SiteInst.addSitePIP` | `addSitePIP(...)` | updated site routing | verified | `mutates_routing` |
| `SiteInst.getUsedSitePIPs` | `getUsedSitePIPs()` | site PIP collection | verified | `read_only` |
| `Site.getSitePIPs` | `getSitePIPs()` | site PIP collection | verified | `read_only` |
| `Site.getBELPins` | `getBELPins(int/String)` | BEL pin collection | verified | `read_only` |
| `Cell.unrouteLogicalPinInSite` | `unrouteLogicalPinInSite(String)` | updated site/cell route state | verified | `mutates_routing` |

## Input objects
- `SiteInst`
- Possibly specific `BELPin`, logical pin names, or edited `Cell`s inside that site.

## Output objects
- Updated site routing state.
- Used `SitePIP` set for inspection.

## Side effects
- Site route APIs mutate intra-site routing only.
- External net routing may still be stale or unrouted.

## Failure modes
- Intra-site repair succeeds while external route remains broken.
- Pin names do not match the placed primitive/BEL context.
- Site PIP usage creates conflicts only caught later by Vivado.

## Caveats
- Intra-site routing alone is not enough after larger moves; external nets may still need repair.
- Preserving valid site-local routing is helpful but not a signoff guarantee.

## Example pattern
```java
// After a local edit inside one site:
siteInst.routeSite();
for (SitePIP sp : siteInst.getUsedSitePIPs()) {
    // inspect final intra-site programmable arcs
}
```

## Sources
- https://www.rapidwright.io/docs/Implementation_Basics.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Cell.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/SiteInst.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Site.html
