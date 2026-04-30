package com.fpl26.rw;

import com.fpl26.rw.dto.PlacementCandidate;

public final class GeometryService {
    public PlacementCandidate describeShell(String site) {
        return new PlacementCandidate(site, null, null, "Geometry ranking is owned by Phase 3");
    }
}
