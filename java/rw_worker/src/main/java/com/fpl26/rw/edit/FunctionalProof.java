package com.fpl26.rw.edit;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

public final class FunctionalProof {
    private final boolean safe;
    private final String rejectionReason;
    private final Map<String, Object> sourceProof;
    private final Map<String, Object> boundaryProof;
    private final Map<String, Object> placementProof;
    private final Map<String, Object> routeRepairScope;
    private final Map<String, Object> certificateIntent;

    private FunctionalProof(
        boolean safe,
        String rejectionReason,
        Map<String, Object> sourceProof,
        Map<String, Object> boundaryProof,
        Map<String, Object> placementProof,
        Map<String, Object> routeRepairScope,
        Map<String, Object> certificateIntent
    ) {
        this.safe = safe;
        this.rejectionReason = stringOrEmpty(rejectionReason);
        this.sourceProof = immutableCopy(sourceProof);
        this.boundaryProof = immutableCopy(boundaryProof);
        this.placementProof = immutableCopy(placementProof);
        this.routeRepairScope = immutableCopy(routeRepairScope);
        this.certificateIntent = immutableCopy(certificateIntent);
    }

    public static FunctionalProof safe(
        Map<String, Object> sourceProof,
        Map<String, Object> boundaryProof,
        Map<String, Object> placementProof,
        Map<String, Object> routeRepairScope,
        Map<String, Object> certificateIntent
    ) {
        return new FunctionalProof(
            true,
            "",
            sourceProof,
            boundaryProof,
            placementProof,
            routeRepairScope,
            certificateIntent
        );
    }

    public static FunctionalProof safe() {
        return safe(null, null, null, null, null);
    }

    public static FunctionalProof unsafe(String rejectionReason) {
        return new FunctionalProof(
            false,
            rejectionReason == null || rejectionReason.isEmpty()
                ? "functional_proof_rejected"
                : rejectionReason,
            null,
            null,
            null,
            null,
            null
        );
    }

    public boolean safeForRanking() {
        return safe;
    }

    public String rejectionReason() {
        return rejectionReason;
    }

    public Map<String, Object> sourceProof() {
        return sourceProof;
    }

    public Map<String, Object> boundaryProof() {
        return boundaryProof;
    }

    public Map<String, Object> placementProof() {
        return placementProof;
    }

    public Map<String, Object> routeRepairScope() {
        return routeRepairScope;
    }

    public Map<String, Object> certificateIntent() {
        return certificateIntent;
    }

    public Map<String, Object> toMap() {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("safe", safe);
        values.put("rejection_reason", rejectionReason);
        values.put("source_proof", sourceProof);
        values.put("boundary_proof", boundaryProof);
        values.put("placement_proof", placementProof);
        values.put("route_repair_scope", routeRepairScope);
        values.put("certificate_intent", certificateIntent);
        return values;
    }

    private static Map<String, Object> immutableCopy(Map<String, Object> values) {
        if (values == null || values.isEmpty()) {
            return Collections.emptyMap();
        }
        return Collections.unmodifiableMap(new LinkedHashMap<>(values));
    }

    private static String stringOrEmpty(String value) {
        return value == null ? "" : value;
    }
}
