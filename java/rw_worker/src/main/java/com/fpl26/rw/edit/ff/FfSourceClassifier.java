package com.fpl26.rw.edit.ff;

import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Net;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

public final class FfSourceClassifier {
    private static final Set<String> CONTROL_REPLICATION_SINK_PIN_NAMES = Set.of(
        "CE",
        "R",
        "S",
        "CLR",
        "PRE",
        "SR",
        "SET",
        "RESET",
        "RST",
        "EN",
        "ENABLE",
        "WE",
        "WEA",
        "WEB"
    );

    private FfSourceClassifier() {
    }

    public static FfSourceClassEvidence ffSourceClassEvidence(
        Net sourceNet,
        Cell sourceCell,
        RecoveredSinkSet recoveredOriginalSinks
    ) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        String sourceNetName = sourceNet == null ? "" : safeString(sourceNet.getName());
        String sourceCellName = sourceCell == null ? "" : safeString(sourceCell.getName());
        String combinedName = sourceCellName + " " + sourceNetName;
        Set<String> tokens = nameTokens(combinedName);
        List<String> sourceNameHits = sourceClassNameHits(combinedName, tokens);
        int totalSinks = recoveredOriginalSinks == null ? 0 : recoveredOriginalSinks.logicalPins.size();
        int dataSinkCount = 0;
        int controlSinkCount = 0;
        int stateSinkNameCount = 0;
        int protocolSinkNameCount = 0;
        int enableSinkNameCount = 0;
        int resetClockSinkNameCount = 0;
        if (recoveredOriginalSinks != null) {
            for (String logicalPin : recoveredOriginalSinks.logicalPins) {
                String pinName = logicalPinName(logicalPin);
                if (pinName != null && pinName.equalsIgnoreCase("D")) {
                    dataSinkCount++;
                }
                if (isControlLogicalSinkPin(logicalPin)) {
                    controlSinkCount++;
                }
                String sinkName = logicalPin == null ? "" : logicalPin;
                Set<String> sinkTokens = nameTokens(sinkName);
                if (stateOrFsmName(sinkName, sinkTokens)) {
                    stateSinkNameCount++;
                }
                if (validReadyProtocolName(sinkName, sinkTokens)) {
                    protocolSinkNameCount++;
                }
                if (enableControlName(sinkName, sinkTokens)) {
                    enableSinkNameCount++;
                }
                if (resetOrClockName(sinkName, sinkTokens)) {
                    resetClockSinkNameCount++;
                }
            }
        }
        String classification = "data_ff_driver";
        String rejectionReason = "";
        String message = "";
        boolean nameOnlySuspicion = false;
        boolean cleanDataSinkNameEvidence = noStructuralControlOrProtocolSinkEvidence(
            controlSinkCount,
            stateSinkNameCount,
            protocolSinkNameCount,
            enableSinkNameCount,
            resetClockSinkNameCount
        );
        if (sourceNet != null && (sourceNet.isClockNet() || sourceNet.isStaticNet())) {
            classification = "reset_or_clock_like_driver";
            rejectionReason = "pre_apply_reset_or_clock_like_source";
            message = "FF-driver source net is clock/static-like and outside data fanout replication: "
                + sourceNetName;
        } else if (resetOrClockName(combinedName, tokens)) {
            classification = "reset_or_clock_like_driver";
            rejectionReason = "pre_apply_reset_or_clock_like_source";
            message = "FF-driver source name is reset/clock-like and outside data fanout replication: "
                + sourceNetName;
        } else if (stateOrFsmName(combinedName, tokens)
            || dominantNamedSinkClass(stateSinkNameCount, totalSinks)) {
            classification = "state_or_fsm_driver";
            rejectionReason = "pre_apply_state_or_fsm_source";
            message = "FF-driver source appears to drive FSM/state fanout, not payload data: "
                + sourceNetName;
            nameOnlySuspicion = cleanDataSinkNameEvidence;
        } else if (validReadyProtocolName(combinedName, tokens)
            || dominantNamedSinkClass(protocolSinkNameCount, totalSinks)) {
            classification = "valid_ready_protocol_driver";
            rejectionReason = "pre_apply_valid_protocol_source";
            message = "FF-driver source appears to drive valid/ready/protocol fanout, not payload data: "
                + sourceNetName;
            nameOnlySuspicion = cleanDataSinkNameEvidence;
        } else if (enableControlName(combinedName, tokens)
            || dominantNamedSinkClass(enableSinkNameCount, totalSinks)
            || dominantControlSinkMix(controlSinkCount, totalSinks)) {
            classification = "enable_or_control_driver";
            rejectionReason = "pre_apply_control_enable_source";
            message = "FF-driver source appears to drive enable/control fanout, not payload data: "
                + sourceNetName;
            nameOnlySuspicion = !dominantControlSinkMix(controlSinkCount, totalSinks)
                && cleanDataSinkNameEvidence;
        } else if (totalSinks > 0 && dataSinkCount == 0 && controlSinkCount > 0) {
            classification = "unknown_control_risk";
            rejectionReason = "pre_apply_unknown_control_risk";
            message = "FF-driver source has no recovered payload D sinks and has control-pin sink risk: "
                + sourceNetName;
        }
        evidence.put("ff_source_classification", classification);
        evidence.put("source_classification", classification);
        evidence.put("ff_source_rejection_reason", rejectionReason);
        evidence.put("source_classification_name_hits", sourceNameHits);
        evidence.put("source_cell_name", sourceCellName);
        evidence.put("source_net_name", sourceNetName);
        evidence.put("sink_count", totalSinks);
        evidence.put("data_sink_count", dataSinkCount);
        evidence.put("control_sink_count", controlSinkCount);
        evidence.put("state_sink_name_count", stateSinkNameCount);
        evidence.put("protocol_sink_name_count", protocolSinkNameCount);
        evidence.put("enable_sink_name_count", enableSinkNameCount);
        evidence.put("reset_clock_sink_name_count", resetClockSinkNameCount);
        evidence.put("source_classification_name_only_suspicion", nameOnlySuspicion);
        evidence.put("source_classification_structural_hard_reject",
            !classification.equals("data_ff_driver") && !nameOnlySuspicion);
        evidence.put(
            "source_classification_clean_data_sink_name_evidence",
            cleanDataSinkNameEvidence
        );
        evidence.put(
            "source_classification_structural_data_sink_proof",
            totalSinks > 0 && cleanDataSinkNameEvidence
        );
        evidence.put(
            "ff_driver_planner_decision",
            classification.equals("data_ff_driver")
                ? "data_ff_driver"
                : classification
        );
        return new FfSourceClassEvidence(
            classification,
            rejectionReason,
            message,
            nameOnlySuspicion,
            evidence
        );
    }

    public static void mergeFfSourceClassEvidence(
        Map<String, Object> target,
        FfSourceClassEvidence sourceClass
    ) {
        if (target == null || sourceClass == null) {
            return;
        }
        Map<String, Object> evidence = sourceClass.toMap();
        evidence.remove("ff_driver_planner_decision");
        target.putAll(evidence);
    }

    public static boolean isControlLogicalSinkPin(String logicalPin) {
        String pinName = logicalPinName(logicalPin);
        return pinName != null
            && CONTROL_REPLICATION_SINK_PIN_NAMES.contains(
                pinName.toUpperCase(Locale.ROOT)
            );
    }

    private static boolean dominantNamedSinkClass(int classCount, int totalSinks) {
        return totalSinks > 0 && classCount > 0 && classCount * 2 >= totalSinks;
    }

    private static boolean dominantControlSinkMix(int controlSinkCount, int totalSinks) {
        return totalSinks > 0 && controlSinkCount > 0 && controlSinkCount * 2 >= totalSinks;
    }

    private static boolean noStructuralControlOrProtocolSinkEvidence(
        int controlSinkCount,
        int stateSinkNameCount,
        int protocolSinkNameCount,
        int enableSinkNameCount,
        int resetClockSinkNameCount
    ) {
        return controlSinkCount == 0
            && stateSinkNameCount == 0
            && protocolSinkNameCount == 0
            && enableSinkNameCount == 0
            && resetClockSinkNameCount == 0;
    }

    private static List<String> sourceClassNameHits(String text, Set<String> tokens) {
        List<String> hits = new ArrayList<>();
        if (stateOrFsmName(text, tokens)) {
            hits.add("state_or_fsm_name");
        }
        if (validReadyProtocolName(text, tokens)) {
            hits.add("valid_ready_protocol_name");
        }
        if (enableControlName(text, tokens)) {
            hits.add("enable_control_name");
        }
        if (resetOrClockName(text, tokens)) {
            hits.add("reset_clock_name");
        }
        return hits;
    }

    private static boolean stateOrFsmName(String text, Set<String> tokens) {
        String upper = safeString(text).toUpperCase(Locale.ROOT);
        return upper.contains("AP_CS_FSM")
            || upper.contains("AP_NS_FSM")
            || upper.contains("FSM")
            || tokenOrPrefix(tokens, "STATE")
            || tokenOrPrefix(tokens, "NSTATE")
            || tokenOrPrefix(tokens, "NEXTSTATE");
    }

    private static boolean validReadyProtocolName(String text, Set<String> tokens) {
        String upper = safeString(text).toUpperCase(Locale.ROOT);
        return upper.contains("TVALID")
            || upper.contains("TREADY")
            || upper.contains("TLAST")
            || upper.contains("TUSER")
            || upper.contains("TKEEP")
            || upper.contains("TSTRB")
            || tokenOrPrefix(tokens, "VALID")
            || tokenOrPrefix(tokens, "READY");
    }

    private static boolean enableControlName(String text, Set<String> tokens) {
        String upper = safeString(text).toUpperCase(Locale.ROOT);
        return upper.contains("AP_ENABLE")
            || tokenOrPrefix(tokens, "ENABLE")
            || tokens.contains("EN")
            || tokens.contains("CE")
            || tokenOrPrefix(tokens, "CTRL")
            || tokenOrPrefix(tokens, "CONTROL")
            || tokens.contains("WE")
            || tokenOrPrefix(tokens, "WEN")
            || tokenOrPrefix(tokens, "REN")
            || tokenOrPrefix(tokens, "START")
            || tokenOrPrefix(tokens, "DONE")
            || tokenOrPrefix(tokens, "IDLE");
    }

    private static boolean resetOrClockName(String text, Set<String> tokens) {
        String upper = safeString(text).toUpperCase(Locale.ROOT);
        return upper.contains("CLOCK")
            || tokenOrPrefix(tokens, "CLK")
            || tokenOrPrefix(tokens, "RESET")
            || tokenOrPrefix(tokens, "RST");
    }

    private static Set<String> nameTokens(String text) {
        Set<String> tokens = new LinkedHashSet<>();
        String upper = safeString(text).toUpperCase(Locale.ROOT);
        for (String token : upper.split("[^A-Z0-9]+")) {
            if (!token.isEmpty()) {
                tokens.add(token);
            }
        }
        return tokens;
    }

    private static boolean tokenOrPrefix(Set<String> tokens, String tokenPrefix) {
        if (tokens == null || tokenPrefix == null || tokenPrefix.isEmpty()) {
            return false;
        }
        for (String token : tokens) {
            if (token.equals(tokenPrefix) || token.startsWith(tokenPrefix)) {
                return true;
            }
        }
        return false;
    }

    private static String logicalPinName(String pinName) {
        int slash = pinName == null ? -1 : pinName.lastIndexOf('/');
        return slash < 0 || slash == pinName.length() - 1 ? null : pinName.substring(slash + 1);
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }

    public static final class FfSourceClassEvidence {
        public final String classification;
        public final String rejectionReason;
        public final String message;
        public final boolean nameOnlySuspicion;
        private final Map<String, Object> evidence;

        private FfSourceClassEvidence(
            String classification,
            String rejectionReason,
            String message,
            boolean nameOnlySuspicion,
            Map<String, Object> evidence
        ) {
            this.classification = classification;
            this.rejectionReason = rejectionReason;
            this.message = message;
            this.nameOnlySuspicion = nameOnlySuspicion;
            this.evidence = new LinkedHashMap<>(evidence);
        }

        public boolean isDataDriver() {
            return "data_ff_driver".equals(classification);
        }

        public boolean isNameOnlySuspicion() {
            return nameOnlySuspicion;
        }

        public boolean isStructuralHardReject() {
            return !isDataDriver() && !nameOnlySuspicion;
        }

        public boolean structurallyAdmissibleDataPath() {
            return isDataDriver() || nameOnlySuspicion;
        }

        public Map<String, Object> toMap() {
            return new LinkedHashMap<>(evidence);
        }
    }
}
