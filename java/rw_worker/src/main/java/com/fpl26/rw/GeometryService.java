package com.fpl26.rw;

import com.xilinx.rapidwright.design.Design;
import com.fpl26.rw.dto.PlacementCandidate;

public final class GeometryService {
    public int countSiteInsts(Design design) {
        return design.getSiteInsts().size();
    }

    public PlacementCandidate describeShell(String site) {
        return new PlacementCandidate(site, null, null, "Geometry ranking is owned by Phase 3");
    }
}
