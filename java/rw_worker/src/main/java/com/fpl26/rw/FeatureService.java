package com.fpl26.rw;

import com.fpl26.rw.dto.FeatureRequest;
import com.fpl26.rw.dto.FeatureResponse;

public final class FeatureService {
    public FeatureResponse describeShell(FeatureRequest request) {
        return new FeatureResponse(request.requestId, false, "Feature extraction is owned by Phase 3");
    }
}
