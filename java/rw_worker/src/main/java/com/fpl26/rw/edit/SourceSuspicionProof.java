package com.fpl26.rw.edit;

import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Net;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Separates source-name suspicion from structural control proof.
 *
 * <p>This proof is deliberately bounded: it only uses classifier evidence,
 * source net facts already available to the planner, and the boundary proof
 * result. It does not walk arbitrary fanout or infer protocols recursively.
 */
public final class SourceSuspicionProof {
    public static final String FLAG_NAME_ONLY_CONTROL = "name_only_control_suspicion";
    public static final String FLAG_NAME_ONLY_STATE = "name_only_state_suspicion";
    public static final String FLAG_NAME_ONLY_VALID_READY = "name_only_valid_ready_suspicion";
    public static final String FLAG_NAME_ONLY_PROTOCOL = "name_only_protocol_suspicion";

    private SourceSuspicionProof() {
    }

    public static Proof prove(
        String tactic,
        Net sourceNet,
        Cell sourceCell,
        Map<String, Object> classifierEvidence,
        boolean boundaryProofClean,
        boolean sourceTypeSupported
    ) {
        Map<String, Object> evidence = classifierEvidence == null
            ? Map.of()
            : classifierEvidence;
        String classification = stringValue(
            evidence.getOrDefault("source_classification", "")
        );
        String originalReason = firstNonEmpty(
            stringValue(evidence.get("ff_source_rejection_reason")),
            stringValue(evidence.get("lut_source_rejection_reason")),
            stringValue(evidence.get("short_cone_source_rejection_reason")),
            stringValue(evidence.get("short_cone_pre_cone_rejection_reason"))
        );
        String sourceNetName = firstNonEmpty(
            stringValue(evidence.get("source_net_name")),
            sourceNet == null ? "" : safeString(sourceNet.getName())
        );
        String sourceCellName = firstNonEmpty(
            stringValue(evidence.get("source_cell_name")),
            sourceCell == null ? "" : safeString(sourceCell.getName())
        );
        String sourcePin = firstNonEmpty(
            stringValue(evidence.get("source_pin")),
            stringValue(evidence.get("driver_pin"))
        );
        boolean nameOnly = booleanValue(
            evidence.get("source_classification_name_only_suspicion")
        );
        boolean structuralHardReject = booleanValue(
            evidence.get("source_classification_structural_hard_reject")
        );
        boolean sourceNetIsClock = booleanValue(evidence.get("source_net_clock_like"))
            || (sourceNet != null && sourceNet.isClockNet());
        boolean sourceNetIsStatic = booleanValue(evidence.get("source_net_static_like"))
            || (sourceNet != null && sourceNet.isStaticNet());
        boolean sourceNetIsReset = resetOrClockEvidence(evidence, originalReason, classification)
            && !sourceNetIsClock;
        boolean sourceNetIsControlByStructure = booleanValue(
            evidence.get("source_net_control_like")
        );
        int sinkCount = intValue(evidence.get("sink_count"));
        int dataSinkCount = Math.max(
            intValue(evidence.get("data_sink_count")),
            intValue(evidence.get("ff_data_sink_count"))
        );
        int lutInputSinkCount = intValue(evidence.get("lut_input_sink_count"));
        int controlPinSinkCount = Math.max(
            intValue(evidence.get("control_sink_count")),
            intValue(evidence.get("ff_control_sink_count"))
        );
        int stateSinkNameCount = intValue(evidence.get("state_sink_name_count"));
        int protocolSinkNameCount = intValue(evidence.get("protocol_sink_name_count"));
        int enableSinkNameCount = intValue(evidence.get("enable_sink_name_count"));
        int resetClockSinkNameCount = intValue(evidence.get("reset_clock_sink_name_count"));
        boolean structuralDataSinkProof = booleanValue(
            evidence.get("source_classification_structural_data_sink_proof")
        );
        boolean allSinksAreDataPins =
            sinkCount > 0 && dataSinkCount + lutInputSinkCount == sinkCount;
        boolean broadControlDominance =
            sinkCount > 0 && controlPinSinkCount > 0 && controlPinSinkCount * 2 >= sinkCount;
        boolean protocolBundleDetected = booleanValue(
            evidence.get("source_protocol_bundle_detected")
        ) || booleanValue(evidence.get("protocol_bundle_detected"));
        boolean protocolBundleSplit = booleanValue(
            evidence.get("source_protocol_bundle_split")
        ) || booleanValue(evidence.get("protocol_bundle_split"));
        String suspicionKind = suspicionKind(
            classification,
            evidence,
            nameOnly,
            sourceNetIsClock || sourceNetIsReset || sourceNetIsStatic,
            sourceNetIsControlByStructure
        );
        List<String> sinkPinClasses = sinkPinClasses(
            dataSinkCount,
            lutInputSinkCount,
            controlPinSinkCount,
            stateSinkNameCount,
            protocolSinkNameCount,
            enableSinkNameCount,
            resetClockSinkNameCount
        );

        String hardReason = "";
        if (!sourceTypeSupported || classification.startsWith("unsupported_")) {
            hardReason = "source_suspicion_unsupported_source_type";
        } else if (sourceNetIsClock || sourceNetIsReset || sourceNetIsStatic) {
            hardReason = "source_suspicion_clock_reset_static";
        } else if (sourceNetIsControlByStructure) {
            hardReason = "source_suspicion_structural_control";
        } else if (controlPinSinkCount > 0) {
            hardReason = "source_suspicion_control_pin_sink";
        } else if (broadControlDominance) {
            hardReason = "source_suspicion_broad_control_dominance";
        } else if (protocolBundleSplit) {
            hardReason = "source_suspicion_protocol_bundle_split";
        } else if (structuralHardReject && !nameOnly) {
            hardReason = firstNonEmpty(originalReason, "source_suspicion_structural_control");
        }

        boolean canDowngradeToSoft =
            hardReason.isEmpty()
                && nameOnly
                && !sourceNetIsClock
                && !sourceNetIsReset
                && !sourceNetIsStatic
                && !sourceNetIsControlByStructure
                && (allSinksAreDataPins || structuralDataSinkProof)
                && controlPinSinkCount == 0
                && boundaryProofClean
                && !broadControlDominance
                && !protocolBundleSplit
                && sourceTypeSupported;

        List<String> softFlags = canDowngradeToSoft
            ? softFlagsForSuspicion(suspicionKind)
            : List.of();
        String structuralStatus = structuralStatus(
            hardReason,
            nameOnly,
            canDowngradeToSoft,
            boundaryProofClean,
            allSinksAreDataPins,
            protocolBundleDetected,
            protocolBundleSplit
        );
        String completeness = evidence.isEmpty()
            ? "missing_classifier_evidence"
            : "bounded_classifier_boundary_evidence";
        return new Proof(
            tactic,
            sourceNetName,
            sourceCellName,
            sourcePin,
            originalReason,
            suspicionKind,
            sourceNetIsClock,
            sourceNetIsReset,
            sourceNetIsStatic,
            sourceNetIsControlByStructure,
            sinkPinClasses,
            allSinksAreDataPins,
            controlPinSinkCount,
            boundaryProofClean,
            broadControlDominance,
            protocolBundleDetected,
            protocolBundleSplit,
            canDowngradeToSoft,
            softFlags,
            hardReason,
            structuralStatus,
            completeness
        );
    }

    public static Proof fromComponents(
        String tactic,
        Net sourceNet,
        Cell sourceCell,
        Map<String, Object> components,
        boolean boundaryProofClean,
        boolean sourceTypeSupported
    ) {
        return prove(
            tactic,
            sourceNet,
            sourceCell,
            components,
            boundaryProofClean,
            sourceTypeSupported
        );
    }

    public static void putProofEvidence(
        Map<String, Object> components,
        Proof proof
    ) {
        if (components == null || proof == null) {
            return;
        }
        Map<String, Object> evidence = proof.toMap();
        components.put("source_suspicion_proof", evidence);
        components.put("source_suspicion_original_reason", proof.originalReason);
        components.put("source_suspicion_kind", proof.suspicionKind);
        components.put("source_suspicion_structural_status", proof.structuralStatus);
        components.put("source_suspicion_can_downgrade_to_soft", proof.canDowngradeToSoft);
        components.put("source_suspicion_soft_flags", proof.softScoringFlags);
        components.put("source_suspicion_hard_rejection_reason", proof.hardRejectionReason);
        components.put("source_sink_pin_classes", proof.sinkPinClasses);
        components.put("source_control_pin_sink_count", proof.controlPinSinkCount);
        components.put("source_boundary_proof_clean", proof.boundaryProofClean);
        components.put("source_broad_control_dominance", proof.broadControlDominance);
        components.put("source_protocol_bundle_detected", proof.protocolBundleDetected);
        components.put("source_protocol_bundle_split", proof.protocolBundleSplit);
    }

    public static List<String> appendSoftFlags(
        Map<String, Object> components,
        String flagKey,
        String flagCountKey,
        Proof proof
    ) {
        List<String> flags = stringListComponent(components, flagKey);
        if (proof != null && proof.canDowngradeToSoft) {
            for (String flag : proof.softScoringFlags) {
                if (!flags.contains(flag)) {
                    flags.add(flag);
                }
            }
        }
        if (components != null) {
            components.put(flagKey, flags);
            components.put(flagCountKey, flags.size());
        }
        return flags;
    }

    public static void putProofEvidenceAndAppendSoftFlags(
        Map<String, Object> components,
        Proof proof,
        String flagKey,
        String flagCountKey
    ) {
        putProofEvidence(components, proof);
        appendSoftFlags(components, flagKey, flagCountKey, proof);
    }

    private static String suspicionKind(
        String classification,
        Map<String, Object> evidence,
        boolean nameOnly,
        boolean clockResetStatic,
        boolean structuralControl
    ) {
        String value = safeString(classification);
        if (clockResetStatic) {
            return "clock_reset_static";
        }
        if (structuralControl) {
            return "structural_control";
        }
        if (!nameOnly && value.contains("valid_ready_protocol")) {
            return "protocol_bundle_risk";
        }
        if (!nameOnly && value.contains("unknown_control")) {
            return "unknown_control_risk";
        }
        if (!nameOnly && (value.contains("state_or_fsm")
            || value.contains("control")
            || value.contains("enable"))) {
            return "structural_control";
        }
        if (value.contains("state_or_fsm")) {
            return "name_only_state";
        }
        if (value.contains("valid_ready_protocol")) {
            return "name_only_valid_ready";
        }
        if (value.contains("control")
            || value.contains("enable")
            || value.contains("unknown_control")) {
            return "name_only_control";
        }
        List<String> hits = stringList(evidence.get("source_classification_name_hits"));
        if (hits.contains("state_or_fsm_name")) {
            return "name_only_state";
        }
        if (hits.contains("valid_ready_protocol_name")) {
            return "name_only_valid_ready";
        }
        if (hits.contains("enable_control_name")) {
            return "name_only_control";
        }
        if (hits.contains("reset_clock_name")) {
            return "clock_reset_static";
        }
        return "none";
    }

    private static List<String> softFlagsForSuspicion(String suspicionKind) {
        List<String> flags = new ArrayList<>();
        if ("name_only_state".equals(suspicionKind)) {
            flags.add(FLAG_NAME_ONLY_STATE);
            flags.add(FLAG_NAME_ONLY_CONTROL);
        } else if ("name_only_valid_ready".equals(suspicionKind)) {
            flags.add(FLAG_NAME_ONLY_VALID_READY);
            flags.add(FLAG_NAME_ONLY_PROTOCOL);
            flags.add(FLAG_NAME_ONLY_CONTROL);
        } else if ("name_only_control".equals(suspicionKind)) {
            flags.add(FLAG_NAME_ONLY_CONTROL);
        } else {
            flags.add(FLAG_NAME_ONLY_CONTROL);
        }
        return flags;
    }

    private static String structuralStatus(
        String hardReason,
        boolean nameOnly,
        boolean canDowngradeToSoft,
        boolean boundaryProofClean,
        boolean allSinksAreDataPins,
        boolean protocolBundleDetected,
        boolean protocolBundleSplit
    ) {
        if (hardReason != null && !hardReason.isEmpty()) {
            return hardReason;
        }
        if (canDowngradeToSoft) {
            return "clean_data_path_name_only_suspicion";
        }
        if (!nameOnly) {
            return "ordinary_data_or_no_name_suspicion";
        }
        if (!boundaryProofClean) {
            return "name_only_boundary_not_clean";
        }
        if (!allSinksAreDataPins) {
            return "name_only_non_data_sink_evidence";
        }
        if (protocolBundleSplit) {
            return "protocol_bundle_split";
        }
        if (protocolBundleDetected) {
            return "protocol_bundle_detected_no_split";
        }
        return "name_only_evidence_incomplete";
    }

    private static boolean resetOrClockEvidence(
        Map<String, Object> evidence,
        String originalReason,
        String classification
    ) {
        if (intValue(evidence.get("reset_clock_sink_name_count")) > 0) {
            return true;
        }
        List<String> hits = stringList(evidence.get("source_classification_name_hits"));
        return hits.contains("reset_clock_name")
            || safeString(originalReason).contains("reset_or_clock")
            || safeString(classification).contains("reset_or_clock");
    }

    private static List<String> sinkPinClasses(
        int dataSinkCount,
        int lutInputSinkCount,
        int controlPinSinkCount,
        int stateSinkNameCount,
        int protocolSinkNameCount,
        int enableSinkNameCount,
        int resetClockSinkNameCount
    ) {
        List<String> classes = new ArrayList<>();
        if (dataSinkCount > 0) {
            classes.add("ff_data");
        }
        if (lutInputSinkCount > 0) {
            classes.add("lut_input");
        }
        if (controlPinSinkCount > 0) {
            classes.add("control_pin");
        }
        if (stateSinkNameCount > 0) {
            classes.add("state_name");
        }
        if (protocolSinkNameCount > 0) {
            classes.add("protocol_name");
        }
        if (enableSinkNameCount > 0) {
            classes.add("enable_name");
        }
        if (resetClockSinkNameCount > 0) {
            classes.add("reset_clock_name");
        }
        return classes;
    }

    private static List<String> stringListComponent(
        Map<String, Object> components,
        String key
    ) {
        if (components == null || key == null || key.isEmpty()) {
            return new ArrayList<>();
        }
        return stringList(components.get(key));
    }

    private static List<String> stringList(Object value) {
        List<String> strings = new ArrayList<>();
        if (value instanceof List<?>) {
            for (Object item : (List<?>) value) {
                if (item != null) {
                    strings.add(String.valueOf(item));
                }
            }
        } else if (value instanceof String && !((String) value).isEmpty()) {
            strings.add((String) value);
        }
        return strings;
    }

    private static boolean booleanValue(Object value) {
        if (value instanceof Boolean) {
            return (Boolean) value;
        }
        if (value instanceof String) {
            return Boolean.parseBoolean((String) value);
        }
        return false;
    }

    private static int intValue(Object value) {
        if (value instanceof Number) {
            return ((Number) value).intValue();
        }
        if (value instanceof String) {
            try {
                return Integer.parseInt((String) value);
            } catch (NumberFormatException ignored) {
                return 0;
            }
        }
        return 0;
    }

    private static String stringValue(Object value) {
        return value == null ? "" : String.valueOf(value);
    }

    private static String firstNonEmpty(String... values) {
        if (values == null) {
            return "";
        }
        for (String value : values) {
            if (value != null && !value.isEmpty()) {
                return value;
            }
        }
        return "";
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }

    public static final class Proof {
        public final String tactic;
        public final String sourceNet;
        public final String sourceCell;
        public final String sourcePin;
        public final String originalReason;
        public final String suspicionKind;
        public final boolean sourceNetIsClock;
        public final boolean sourceNetIsReset;
        public final boolean sourceNetIsStatic;
        public final boolean sourceNetIsControlByStructure;
        public final List<String> sinkPinClasses;
        public final boolean allSinksAreDataPins;
        public final int controlPinSinkCount;
        public final boolean boundaryProofClean;
        public final boolean broadControlDominance;
        public final boolean protocolBundleDetected;
        public final boolean protocolBundleSplit;
        public final boolean canDowngradeToSoft;
        public final List<String> softScoringFlags;
        public final String hardRejectionReason;
        public final String structuralStatus;
        public final String evidenceCompleteness;

        private Proof(
            String tactic,
            String sourceNet,
            String sourceCell,
            String sourcePin,
            String originalReason,
            String suspicionKind,
            boolean sourceNetIsClock,
            boolean sourceNetIsReset,
            boolean sourceNetIsStatic,
            boolean sourceNetIsControlByStructure,
            List<String> sinkPinClasses,
            boolean allSinksAreDataPins,
            int controlPinSinkCount,
            boolean boundaryProofClean,
            boolean broadControlDominance,
            boolean protocolBundleDetected,
            boolean protocolBundleSplit,
            boolean canDowngradeToSoft,
            List<String> softScoringFlags,
            String hardRejectionReason,
            String structuralStatus,
            String evidenceCompleteness
        ) {
            this.tactic = safeString(tactic);
            this.sourceNet = safeString(sourceNet);
            this.sourceCell = safeString(sourceCell);
            this.sourcePin = safeString(sourcePin);
            this.originalReason = safeString(originalReason);
            this.suspicionKind = safeString(suspicionKind);
            this.sourceNetIsClock = sourceNetIsClock;
            this.sourceNetIsReset = sourceNetIsReset;
            this.sourceNetIsStatic = sourceNetIsStatic;
            this.sourceNetIsControlByStructure = sourceNetIsControlByStructure;
            this.sinkPinClasses = List.copyOf(sinkPinClasses);
            this.allSinksAreDataPins = allSinksAreDataPins;
            this.controlPinSinkCount = controlPinSinkCount;
            this.boundaryProofClean = boundaryProofClean;
            this.broadControlDominance = broadControlDominance;
            this.protocolBundleDetected = protocolBundleDetected;
            this.protocolBundleSplit = protocolBundleSplit;
            this.canDowngradeToSoft = canDowngradeToSoft;
            this.softScoringFlags = List.copyOf(softScoringFlags);
            this.hardRejectionReason = safeString(hardRejectionReason);
            this.structuralStatus = safeString(structuralStatus);
            this.evidenceCompleteness = safeString(evidenceCompleteness);
        }

        public Map<String, Object> toMap() {
            Map<String, Object> evidence = new LinkedHashMap<>();
            evidence.put("tactic", tactic);
            evidence.put("source_net", sourceNet);
            evidence.put("source_cell", sourceCell);
            evidence.put("source_pin", sourcePin);
            evidence.put("original_classifier_reason", originalReason);
            evidence.put("suspicion_kind", suspicionKind);
            evidence.put("source_net_is_clock", sourceNetIsClock);
            evidence.put("source_net_is_reset", sourceNetIsReset);
            evidence.put("source_net_is_static", sourceNetIsStatic);
            evidence.put("source_net_is_control_by_structure", sourceNetIsControlByStructure);
            evidence.put("sink_pin_classes", sinkPinClasses);
            evidence.put("all_sinks_are_data_pins", allSinksAreDataPins);
            evidence.put("control_pin_sink_count", controlPinSinkCount);
            evidence.put("boundary_proof_clean", boundaryProofClean);
            evidence.put("broad_control_dominance", broadControlDominance);
            evidence.put("protocol_bundle_detected", protocolBundleDetected);
            evidence.put("protocol_bundle_split", protocolBundleSplit);
            evidence.put("can_downgrade_to_soft", canDowngradeToSoft);
            evidence.put("soft_scoring_flags", softScoringFlags);
            evidence.put("hard_rejection_reason", hardRejectionReason);
            evidence.put("structural_status", structuralStatus);
            evidence.put("evidence_completeness", evidenceCompleteness);
            return evidence;
        }
    }
}
