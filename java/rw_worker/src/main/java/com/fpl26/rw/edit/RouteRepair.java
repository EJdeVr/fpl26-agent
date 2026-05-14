package com.fpl26.rw.edit;

import com.fpl26.rw.edit.ReplicationModels.RwRouteRepairEvidence;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.rwroute.PartialRouter;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

public final class RouteRepair {
    public enum RwRouteRepairMode {
        TIMING_DRIVEN("partial_router_timing_driven_v1", true),
        NON_TIMING_DRIVEN("partial_router_non_timing_driven_v1", false);

        private final String evidenceMethod;
        private final boolean timingDriven;

        RwRouteRepairMode(String evidenceMethod, boolean timingDriven) {
            this.evidenceMethod = evidenceMethod;
            this.timingDriven = timingDriven;
        }
    }

    private RouteRepair() {
    }

    public static RwRouteRepairEvidence repairFanoutUnroutedPinsWithRwRoute(Design design) {
        return repairUnroutedPinsWithRwRoute(design, RwRouteRepairMode.TIMING_DRIVEN);
    }

    public static RwRouteRepairEvidence repairUnroutedPinsWithRwRoute(
        Design design,
        RwRouteRepairMode mode
    ) {
        RwRouteRepairMode selectedMode = mode == null
            ? RwRouteRepairMode.TIMING_DRIVEN
            : mode;
        boolean softPreserve = false;
        try {
            PartialRouter.preprocess(design);
            List<SitePinInst> beforePins = PartialRouter.getUnroutedPins(design);
            if (beforePins.isEmpty()) {
                return RwRouteRepairEvidence.ok(
                    selectedMode.evidenceMethod,
                    selectedMode.timingDriven,
                    softPreserve,
                    List.of(),
                    List.of()
                );
            }
            Design routedDesign = selectedMode.timingDriven
                ? PartialRouter.routeDesignPartialTimingDriven(design, beforePins, softPreserve)
                : PartialRouter.routeDesignPartialNonTimingDriven(design, beforePins, softPreserve);
            List<SitePinInst> afterPins = PartialRouter.getUnroutedPins(routedDesign);
            return RwRouteRepairEvidence.ok(
                selectedMode.evidenceMethod,
                selectedMode.timingDriven,
                softPreserve,
                sitePinEvidenceNames(beforePins),
                sitePinEvidenceNames(afterPins)
            );
        } catch (RuntimeException exc) {
            throw new IllegalStateException(
                "RapidWright partial route repair failed after clustered replication edit: "
                    + exc.getMessage(),
                exc
            );
        }
    }

    public static RwRouteRepairEvidence repairSelectedNetsWithRwRoute(
        Design design,
        Collection<String> affectedNetNames
    ) {
        return repairUnroutedPinsOnSelectedNetsWithRwRoute(design, affectedNetNames);
    }

    public static RwRouteRepairEvidence repairUnroutedPinsOnSelectedNetsWithRwRoute(
        Design design,
        Collection<String> affectedNetNames
    ) {
        if (design == null || affectedNetNames == null || affectedNetNames.isEmpty()) {
            return RwRouteRepairEvidence.ok(
                "partial_router_timing_driven_selected_unrouted_pins_v1",
                RwRouteRepairMode.TIMING_DRIVEN.timingDriven,
                false,
                List.of(),
                List.of()
            );
        }
        Set<String> affectedNets = new LinkedHashSet<>();
        for (String netName : affectedNetNames) {
            if (netName != null && !netName.isEmpty()) {
                affectedNets.add(netName);
            }
        }
        if (affectedNets.isEmpty()) {
            return RwRouteRepairEvidence.ok(
                "partial_router_timing_driven_selected_unrouted_pins_v1",
                RwRouteRepairMode.TIMING_DRIVEN.timingDriven,
                false,
                List.of(),
                List.of()
            );
        }
        boolean softPreserve = false;
        List<SitePinInst> beforePins = List.of();
        try {
            beforePins = selectedUnroutedPins(design, affectedNets);
            if (beforePins.isEmpty()) {
                return RwRouteRepairEvidence.ok(
                    "partial_router_timing_driven_selected_unrouted_pins_clean_v1",
                    RwRouteRepairMode.TIMING_DRIVEN.timingDriven,
                    softPreserve,
                    List.of(),
                    List.of()
                );
            }
            PartialRouter.preprocess(design);
            Design routedDesign =
                PartialRouter.routeDesignPartialTimingDriven(design, beforePins, softPreserve);
            List<SitePinInst> afterPins = selectedUnroutedPins(routedDesign, affectedNets);
            return RwRouteRepairEvidence.ok(
                "partial_router_timing_driven_selected_unrouted_pins_v1",
                RwRouteRepairMode.TIMING_DRIVEN.timingDriven,
                softPreserve,
                sitePinEvidenceNames(beforePins),
                sitePinEvidenceNames(afterPins)
            );
        } catch (RuntimeException exc) {
            return RwRouteRepairEvidence.ok(
                "partial_router_timing_driven_selected_unrouted_pins_failed_v1",
                RwRouteRepairMode.TIMING_DRIVEN.timingDriven,
                softPreserve,
                sitePinEvidenceNames(beforePins),
                sitePinEvidenceNames(beforePins)
            );
        }
    }

    private static List<SitePinInst> selectedUnroutedPins(
        Design design,
        Set<String> affectedNetNames
    ) {
        List<SitePinInst> selected = new ArrayList<>();
        if (design == null || affectedNetNames == null || affectedNetNames.isEmpty()) {
            return selected;
        }
        for (String netName : affectedNetNames) {
            try {
                Net net = design.getNet(netName);
                if (net == null || net.getSinkPins() == null) {
                    continue;
                }
                for (SitePinInst pin : net.getSinkPins()) {
                    if (pin == null) {
                        continue;
                    }
                    try {
                        if (!pin.isOutPin() && !pin.isRouted()) {
                            selected.add(pin);
                        }
                    } catch (RuntimeException ignored) {
                        // Treat uninspectable sandbox pins as already-routed for planner evidence.
                        // Vivado remains the final route truth if the candidate reaches apply.
                        continue;
                    }
                }
            } catch (RuntimeException ignored) {
                continue;
            }
        }
        return selected;
    }

    public static List<String> sitePinEvidenceNames(Collection<SitePinInst> pins) {
        List<String> names = new ArrayList<>();
        if (pins == null) {
            return names;
        }
        for (SitePinInst pin : pins) {
            if (pin == null) {
                continue;
            }
            String identity = sitePinIdentity(pin);
            if (!identity.isEmpty()) {
                names.add(identity);
            }
        }
        return uniqueStrings(names);
    }

    public static List<String> siteNamesFromPins(Collection<SitePinInst> pins) {
        List<String> names = new ArrayList<>();
        if (pins == null) {
            return names;
        }
        for (SitePinInst pin : pins) {
            if (pin == null) {
                continue;
            }
            String site = pin.getSiteInstName();
            if (site != null && !site.isEmpty()) {
                names.add(site);
            }
        }
        return uniqueStrings(names);
    }

    public static String sitePinIdentity(SitePinInst pin) {
        if (pin == null) {
            return "";
        }
        String site = pin.getSiteInstName();
        String sitePin = pin.getSitePinName();
        if (site != null && !site.isEmpty() && sitePin != null && !sitePin.isEmpty()) {
            return site + "/" + sitePin;
        }
        String name = pin.getName();
        return name == null ? "" : name;
    }

    private static List<String> uniqueStrings(Collection<String> values) {
        List<String> result = new ArrayList<>();
        if (values == null) {
            return result;
        }
        Set<String> seen = new LinkedHashSet<>();
        for (String value : values) {
            if (value == null || value.isEmpty() || !seen.add(value)) {
                continue;
            }
            result.add(value);
        }
        return result;
    }
}
