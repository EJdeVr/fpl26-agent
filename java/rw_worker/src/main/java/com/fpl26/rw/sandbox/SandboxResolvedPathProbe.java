package com.fpl26.rw.sandbox;

import com.fpl26.rw.context.WorkerCriticalPath;
import com.fpl26.rw.context.WorkerCriticalPathSegment;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public record SandboxResolvedPathProbe(
    SandboxAffectedBranchKind kind,
    String stableKey,
    String seedStableDigest,
    String seedKey,
    String contributorCandidateId,
    WorkerCriticalPath path,
    int crossingSegmentIndex,
    WorkerCriticalPathSegment crossingSegment,
    String resolutionKind
) {
    public SandboxResolvedPathProbe {
        kind = kind == null ? SandboxAffectedBranchKind.VIVADO_CRITICAL_PATH : kind;
        stableKey = safeString(stableKey);
        seedStableDigest = safeString(seedStableDigest);
        seedKey = safeString(seedKey);
        contributorCandidateId = safeString(contributorCandidateId);
        crossingSegmentIndex = Math.max(-1, crossingSegmentIndex);
        crossingSegment = crossingSegment == null
            ? new WorkerCriticalPathSegment("", "", "")
            : crossingSegment;
        resolutionKind = safeString(resolutionKind);
    }

    public static SandboxResolvedPathProbe vivadoCriticalPath(WorkerCriticalPath path) {
        WorkerCriticalPathSegment firstSegment =
            path == null || path.segments().isEmpty()
                ? new WorkerCriticalPathSegment("", "", "")
                : path.segments().get(0);
        return new SandboxResolvedPathProbe(
            SandboxAffectedBranchKind.VIVADO_CRITICAL_PATH,
            "vivado_critical_path|" + pathKey(path),
            "",
            "",
            "",
            path,
            path == null || path.segments().isEmpty() ? -1 : 0,
            firstSegment,
            "vivado_critical_skeleton"
        );
    }

    public static SandboxResolvedPathProbe affectedBranch(
        SandboxAffectedBranchSeed seed,
        WorkerCriticalPath path,
        int crossingSegmentIndex,
        WorkerCriticalPathSegment crossingSegment
    ) {
        SandboxAffectedBranchKind seedKind = seed == null
            ? SandboxAffectedBranchKind.REPAIR_SCOPE_BRANCH
            : seed.kind();
        String seedDigest = seed == null ? "" : seed.stableDigest();
        return new SandboxResolvedPathProbe(
            seedKind,
            "affected_path|"
                + seedKind.jsonValue()
                + "|"
                + seedDigest
                + "|"
                + pathKey(path)
                + "|segment="
                + Math.max(-1, crossingSegmentIndex),
            seedDigest,
            seed == null ? "" : seed.seedKey(),
            seed == null ? "" : seed.contributorCandidateId(),
            path,
            crossingSegmentIndex,
            crossingSegment,
            "critical_skeleton_crosses_affected_branch"
        );
    }

    public static SandboxResolvedPathProbe siblingPath(
        SandboxAffectedBranchKind kind,
        String familyKey,
        String endpointPin,
        WorkerCriticalPath path,
        int crossingSegmentIndex,
        WorkerCriticalPathSegment crossingSegment,
        String resolutionKind
    ) {
        SandboxAffectedBranchKind safeKind =
            kind == SandboxAffectedBranchKind.EDIT_FAMILY_SIBLING_PATH
                ? kind
                : SandboxAffectedBranchKind.VIVADO_SIBLING_CRITICAL_PATH;
        String safeFamilyKey = safeString(familyKey);
        String safeEndpointPin = safeString(endpointPin);
        return new SandboxResolvedPathProbe(
            safeKind,
            "sibling_path|"
                + safeKind.jsonValue()
                + "|family="
                + safeFamilyKey
                + "|endpoint="
                + safeEndpointPin
                + "|"
                + pathKey(path),
            "",
            safeFamilyKey,
            "",
            path,
            crossingSegmentIndex,
            crossingSegment,
            safeString(resolutionKind)
        );
    }

    public List<String> pinNames() {
        return path == null ? List.of() : path.pinNames();
    }

    public Map<String, Object> toMap() {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("kind", kind.jsonValue());
        values.put("stable_key", stableKey);
        values.put("seed_stable_digest", seedStableDigest);
        values.put("seed_key", seedKey);
        values.put("contributor_candidate_id", contributorCandidateId);
        values.put("path_index", path == null ? -1 : path.pathIndex());
        values.put("startpoint_pin", path == null ? "" : path.startpointPin());
        values.put("endpoint_pin", path == null ? "" : path.endpointPin());
        values.put("crossing_segment_index", crossingSegmentIndex);
        values.put("crossing_net_name", crossingSegment.netName());
        values.put("crossing_source_pin_name", crossingSegment.sourcePinName());
        values.put("crossing_sink_pin_name", crossingSegment.sinkPinName());
        values.put("resolution_kind", resolutionKind);
        return values;
    }

    static String pathKey(WorkerCriticalPath path) {
        if (path == null) {
            return "";
        }
        StringBuilder builder = new StringBuilder();
        builder.append(path.pathIndex())
            .append('|')
            .append(path.startpointPin())
            .append('|')
            .append(path.endpointPin());
        for (WorkerCriticalPathSegment segment : path.segments()) {
            builder.append('|')
                .append(segment.netName())
                .append(':')
                .append(segment.sourcePinName())
                .append("->")
                .append(segment.sinkPinName());
        }
        return builder.toString();
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
