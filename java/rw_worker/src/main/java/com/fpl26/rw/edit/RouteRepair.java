package com.fpl26.rw.edit;

import com.fpl26.rw.edit.ReplicationModels.RwRouteRepairEvidence;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.rwroute.PartialRouter;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

public final class RouteRepair {
    private RouteRepair() {
    }

    public static RwRouteRepairEvidence repairFanoutUnroutedPinsWithRwRoute(Design design) {
        try {
            PartialRouter.preprocess(design);
            List<SitePinInst> beforePins = PartialRouter.getUnroutedPins(design);
            if (beforePins.isEmpty()) {
                return RwRouteRepairEvidence.ok("partial_router_unrouted_pins_v1", List.of(), List.of());
            }
            Design routedDesign = PartialRouter.routeDesignPartialNonTimingDriven(
                design,
                beforePins,
                false
            );
            List<SitePinInst> afterPins = PartialRouter.getUnroutedPins(routedDesign);
            return RwRouteRepairEvidence.ok(
                "partial_router_unrouted_pins_v1",
                sitePinEvidenceNames(beforePins),
                sitePinEvidenceNames(afterPins)
            );
        } catch (RuntimeException exc) {
            throw new IllegalStateException(
                "RapidWright partial route repair failed after FF fanout split: "
                    + exc.getMessage(),
                exc
            );
        }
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
