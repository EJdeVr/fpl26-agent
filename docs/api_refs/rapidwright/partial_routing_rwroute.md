# Partial Routing and RWRoute

## Scope
Using RapidWright routing as a fast local repair and pre-screen layer before Vivado.

## Verified classes and methods

### RWRoute
- `RWRoute(Design, RWRouteConfig)`
- `RWRoute.preprocess(Design)`
- `RWRoute.route()`
- `RWRoute.routeDesignFullTimingDriven(Design)`
- `RWRoute.routeDesignFullNonTimingDriven(Design)`
- `RWRoute.routeDesignWithUserDefinedArguments(Design, String[] args)`

### PartialRouter
- `PartialRouter(Design, RWRouteConfig, Collection<SitePinInst> pinsToRoute)`
- `PartialRouter(Design, RWRouteConfig, Collection<SitePinInst> pinsToRoute, boolean softPreserve)`
- `PartialRouter.preprocess(Design)`
- `PartialRouter.getUnroutedPins(Design)`
- `PartialRouter.routeDesignPartialNonTimingDriven(Design, Collection<SitePinInst>)`
- `PartialRouter.routeDesignPartialNonTimingDriven(Design, Collection<SitePinInst>, boolean softPreserve)`
- `PartialRouter.routeDesignPartialTimingDriven(Design, Collection<SitePinInst>, boolean softPreserve)`
- `PartialRouter.routeDesignWithUserDefinedArguments(...)`

### RouterHelper
- `RouterHelper.projectOutputPinToINTNode(SitePinInst output)`
- `RouterHelper` also exposes input-side INT projection helpers near the same Javadoc section; verify exact method names before coding beyond `projectOutputPinToINTNode(...)`.

## Official behavior summary
- Partial routing preserves already routed nets and tackles only unrouted connections.
- `softPreserve` allows preserved routing to be ripped up and rerouted if needed for routability.
- Official docs describe `--partialRouting` and experimental `--softPreserve`.

## Good uses in this project
- Repair only the locally damaged subset after a move or reconnect.
- Pre-screen candidates quickly before Vivado.
- Compare several nearby ECO options with approximate routing cost and post-repair routability.

## When to prefer RWRoute
- Candidate ranking needs more signal than geometry alone.
- A local ECO leaves a manageable set of unrouted sinks.
- You want to preserve most existing routing.

## When Vivado still must take over
- Final legality and full-route signoff.
- Hold clean / pulse-width clean closure.
- Clocking-sensitive and hard-block-sensitive signoff cases.
- Any candidate that changes topology enough to need comprehensive optimization and repair.

## Known official limitations
- RWRoute currently supports UltraScale+ devices, which matches `xcvu3p`.
- Official docs explicitly state no hold-time estimation.
- Timing-driven accuracy for some clocking and hard blocks can require extra pre-analysis files.

## Search tags
`RWRoute` `PartialRouter` `softPreserve` `partialRouting` `RWRouteConfig`

## Sources
- Implementation Basics: https://www.rapidwright.io/docs/Implementation_Basics.html
- RWRoute partial routing tutorial: https://www.rapidwright.io/docs/RWRoute_partial_routing.html
- RWRoute timing-driven tutorial: https://www.rapidwright.io/docs/RWRoute_timing_driven_routing.html
- RWRoute wirelength-driven tutorial: https://www.rapidwright.io/docs/RWRoute_wirelength_driven_routing.html
- `RWRoute` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/rwroute/RWRoute.html
- `PartialRouter` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/rwroute/PartialRouter.html
- `RWRouteConfig` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/rwroute/RWRouteConfig.html
- `RouterHelper` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/rwroute/RouterHelper.html
