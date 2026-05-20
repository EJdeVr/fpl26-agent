package com.fpl26.rw.sandbox;

import com.fpl26.rw.context.WorkerCriticalPath;
import com.fpl26.rw.sandbox.SandboxPhysicalDiff.PinConnectivityChange;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeSet;

/**
 * Canonical sandbox timing probe. The stable key intentionally excludes
 * contributor candidate ids so every option can be measured over the same
 * logical union without candidate-specific scoring identity.
 */
public record SandboxProbeSpec(
    String kind,
    String stableKey,
    String sourcePin,
    String sinkPin,
    String seedPin,
    String endpointPin,
    String netName,
    String cellName,
    List<String> pathPins,
    boolean editOnly,
    List<String> contributorCandidateIds
) {
    public static final String VIVADO_CRITICAL_PATH = "vivado_critical_path";
    public static final String CHANGED_NET_BRANCH = "changed_net_branch";
    public static final String REROUTE_ONLY_BRANCH = "reroute_only_branch";
    public static final String MOVED_SINK_DOWNSTREAM = "moved_sink_downstream";
    public static final String RETAINED_SOURCE_DOWNSTREAM = "retained_source_downstream";
    public static final String CREATED_DRIVER_PATH = "created_driver_path";
    public static final String BOUNDARY_BURDEN = "boundary_burden";
    public static final String DESTINATION_EXISTING_BURDEN = "destination_existing_burden";
    public static final String SITE_MOVE_INPUT_OUTPUT = "site_move_input_output";

    public SandboxProbeSpec {
        kind = safeString(kind);
        sourcePin = safeString(sourcePin);
        sinkPin = safeString(sinkPin);
        seedPin = safeString(seedPin);
        endpointPin = safeString(endpointPin);
        netName = safeString(netName);
        cellName = safeString(cellName);
        pathPins = immutableStrings(pathPins);
        stableKey = safeString(stableKey);
        if (stableKey.isEmpty()) {
            stableKey = stableKey(
                kind,
                sourcePin,
                sinkPin,
                seedPin,
                endpointPin,
                netName,
                cellName,
                pathPins,
                editOnly
            );
        }
        contributorCandidateIds = immutableSortedStrings(contributorCandidateIds);
    }

    public static SandboxProbeSpec vivadoCriticalPath(WorkerCriticalPath path) {
        WorkerCriticalPath safe = path == null
            ? new WorkerCriticalPath(
                0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0,
                "",
                "",
                "",
                List.of(),
                List.of(),
                List.of(),
                ""
            )
            : path;
        String stableKey = VIVADO_CRITICAL_PATH
            + "|path_index="
            + safe.pathIndex()
            + "|start="
            + safe.startpointPin()
            + "|end="
            + safe.endpointPin();
        return new SandboxProbeSpec(
            VIVADO_CRITICAL_PATH,
            stableKey,
            safe.startpointPin(),
            safe.endpointPin(),
            "",
            safe.endpointPin(),
            "",
            "",
            safe.pinNames(),
            false,
            List.of()
        );
    }

    public static SandboxProbeSpec changedNetBranch(String netName, String contributorCandidateId) {
        return netProbe(CHANGED_NET_BRANCH, netName, false, contributorCandidateId);
    }

    public static SandboxProbeSpec rerouteOnlyBranch(String netName, String contributorCandidateId) {
        return netProbe(REROUTE_ONLY_BRANCH, netName, false, contributorCandidateId);
    }

    public static SandboxProbeSpec retainedSourceDownstream(String netName, String contributorCandidateId) {
        return netProbe(RETAINED_SOURCE_DOWNSTREAM, netName, false, contributorCandidateId);
    }

    public static SandboxProbeSpec createdDriverPath(String netName, String contributorCandidateId) {
        return netProbe(CREATED_DRIVER_PATH, netName, true, contributorCandidateId);
    }

    public static SandboxProbeSpec boundaryBurden(String netName, String contributorCandidateId) {
        return netProbe(BOUNDARY_BURDEN, netName, false, contributorCandidateId);
    }

    public static SandboxProbeSpec destinationExistingBurden(String netName, String contributorCandidateId) {
        return netProbe(DESTINATION_EXISTING_BURDEN, netName, false, contributorCandidateId);
    }

    public static SandboxProbeSpec movedSinkDownstream(
        PinConnectivityChange change,
        String contributorCandidateId
    ) {
        PinConnectivityChange safe = change == null
            ? new PinConnectivityChange("", "", "")
            : change;
        return new SandboxProbeSpec(
            MOVED_SINK_DOWNSTREAM,
            "",
            "",
            safe.pinName(),
            safe.pinName(),
            "",
            safe.afterNetName(),
            cellNameFromPin(safe.pinName()),
            List.of(safe.pinName()),
            false,
            contributorList(contributorCandidateId)
        );
    }

    public static SandboxProbeSpec siteMoveInputOutput(String cellName, String contributorCandidateId) {
        return new SandboxProbeSpec(
            SITE_MOVE_INPUT_OUTPUT,
            "",
            "",
            "",
            "",
            "",
            "",
            cellName,
            List.of(),
            false,
            contributorList(contributorCandidateId)
        );
    }

    public SandboxProbeSpec mergeContributorIds(Collection<String> contributorIds) {
        List<String> merged = new ArrayList<>(contributorCandidateIds);
        if (contributorIds != null) {
            merged.addAll(contributorIds);
        }
        return new SandboxProbeSpec(
            kind,
            stableKey,
            sourcePin,
            sinkPin,
            seedPin,
            endpointPin,
            netName,
            cellName,
            pathPins,
            editOnly,
            merged
        );
    }

    public String roundRobinGroupKey() {
        if (!netName.isEmpty()) {
            return kind + "|net=" + netName;
        }
        if (!seedPin.isEmpty()) {
            return kind + "|seed=" + seedPin;
        }
        if (!cellName.isEmpty()) {
            return kind + "|cell=" + cellName;
        }
        return kind + "|probe=" + stableKey;
    }

    public Map<String, Object> toMap() {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("kind", kind);
        values.put("stable_key", stableKey);
        values.put("source_pin", sourcePin);
        values.put("sink_pin", sinkPin);
        values.put("seed_pin", seedPin);
        values.put("endpoint_pin", endpointPin);
        values.put("net", netName);
        values.put("cell", cellName);
        values.put("path_pins", pathPins);
        values.put("edit_only", editOnly);
        values.put("contributor_candidate_ids", contributorCandidateIds);
        return values;
    }

    private static SandboxProbeSpec netProbe(
        String kind,
        String netName,
        boolean editOnly,
        String contributorCandidateId
    ) {
        return new SandboxProbeSpec(
            kind,
            "",
            "",
            "",
            "",
            "",
            netName,
            "",
            List.of(),
            editOnly,
            contributorList(contributorCandidateId)
        );
    }

    private static String stableKey(
        String kind,
        String sourcePin,
        String sinkPin,
        String seedPin,
        String endpointPin,
        String netName,
        String cellName,
        List<String> pathPins,
        boolean editOnly
    ) {
        return String.join(
            "|",
            List.of(
                "kind=" + safeString(kind),
                "source=" + safeString(sourcePin),
                "sink=" + safeString(sinkPin),
                "seed=" + safeString(seedPin),
                "endpoint=" + safeString(endpointPin),
                "net=" + safeString(netName),
                "cell=" + safeString(cellName),
                "path=" + String.join(">", immutableStrings(pathPins)),
                "edit_only=" + editOnly
            )
        );
    }

    private static String cellNameFromPin(String pinName) {
        String safe = safeString(pinName);
        int slash = safe.lastIndexOf('/');
        return slash <= 0 ? "" : safe.substring(0, slash);
    }

    private static List<String> contributorList(String contributorCandidateId) {
        String safe = safeString(contributorCandidateId);
        return safe.isEmpty() ? List.of() : List.of(safe);
    }

    private static List<String> immutableStrings(Collection<String> values) {
        if (values == null || values.isEmpty()) {
            return List.of();
        }
        List<String> copy = new ArrayList<>();
        for (String value : values) {
            copy.add(safeString(value));
        }
        return List.copyOf(copy);
    }

    private static List<String> immutableSortedStrings(Collection<String> values) {
        if (values == null || values.isEmpty()) {
            return List.of();
        }
        TreeSet<String> sorted = new TreeSet<>();
        for (String value : values) {
            if (!safeString(value).isEmpty()) {
                sorted.add(value);
            }
        }
        return Collections.unmodifiableList(new ArrayList<>(sorted));
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
