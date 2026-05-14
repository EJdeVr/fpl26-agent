package com.fpl26.rw.edit.shortcone;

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

import static com.fpl26.rw.edit.NetSafety.clockLike;
import static com.fpl26.rw.edit.NetSafety.controlLike;
import static com.fpl26.rw.edit.NetSafety.routeFixed;
import static com.fpl26.rw.edit.NetSafety.staticLike;
import static com.fpl26.rw.edit.ff.FfSourceClassifier.isControlLogicalSinkPin;
import static com.fpl26.rw.edit.lut.LutCellReplication.isSupportedLutCell;

public final class ShortConeSourceClassifier {
    private ShortConeSourceClassifier() {
    }

    public static ShortConeSourceClassEvidence shortConeSourceClassEvidence(
        Net sourceNet,
        Cell sourceCell,
        ShortConeModel cone,
        RecoveredSinkSet recoveredOriginalSinks
    ) {
        return sourceClassEvidence(sourceNet, sourceCell, cone, recoveredOriginalSinks, true);
    }

    public static ShortConeSourceClassEvidence preConeSourceClassEvidence(
        Net sourceNet,
        Cell sourceCell,
        RecoveredSinkSet recoveredOriginalSinks
    ) {
        return sourceClassEvidence(sourceNet, sourceCell, null, recoveredOriginalSinks, false);
    }

    private static ShortConeSourceClassEvidence sourceClassEvidence(
        Net sourceNet,
        Cell sourceCell,
        ShortConeModel cone,
        RecoveredSinkSet recoveredOriginalSinks,
        boolean requireConeEvidence
    ) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        String sourceNetName = sourceNet == null ? "" : safeString(sourceNet.getName());
        String sourceCellName = sourceCell == null ? "" : safeString(sourceCell.getName());
        String primitiveType = sourceCell == null ? "" : safeString(sourceCell.getType());
        String coneNameText = requireConeEvidence ? coneNames(cone) : "";
        String combinedName = sourceCellName + " " + sourceNetName + " " + coneNameText;
        Set<String> tokens = nameTokens(combinedName);
        List<String> nameHits = sourceClassNameHits(combinedName, tokens);
        List<String> tokenSample = new ArrayList<>(tokens);

        int totalSinks = recoveredOriginalSinks == null ? 0 : recoveredOriginalSinks.logicalPins.size();
        int ffDataSinkCount = 0;
        int ffControlSinkCount = 0;
        int lutInputSinkCount = 0;
        int stateSinkNameCount = 0;
        int protocolSinkNameCount = 0;
        int enableSinkNameCount = 0;
        int resetClockSinkNameCount = 0;
        if (recoveredOriginalSinks != null) {
            for (String logicalPin : recoveredOriginalSinks.logicalPins) {
                String pinName = logicalPinName(logicalPin);
                if (pinName != null && pinName.equalsIgnoreCase("D")) {
                    ffDataSinkCount++;
                }
                if (pinName != null && pinName.toUpperCase(Locale.ROOT).matches("I[0-9]+|[A-F][0-9]*")) {
                    lutInputSinkCount++;
                }
                if (isControlLogicalSinkPin(logicalPin)) {
                    ffControlSinkCount++;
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

        int coneCellCount = cone == null ? 0 : cone.cellCount();
        int coneDepth = cone == null ? 0 : cone.depth;
        boolean netStaticLike = sourceNet != null && (sourceNet.isStaticNet() || staticLike(sourceNetName));
        boolean netClockLike = sourceNet != null && (sourceNet.isClockNet() || clockLike(sourceNetName));
        boolean netControlLike = controlLike(sourceNetName);
        boolean fixedRoute = sourceNet != null && routeFixed(sourceNet);
        String classification = "data_short_cone_driver";
        String rejectionReason = "";
        String message = "";
        boolean nameOnlySuspicion = false;
        if (
            sourceCell == null
                || !isSupportedLutCell(sourceCell)
                || (requireConeEvidence && (cone == null || cone.evidenceError != null))
        ) {
            classification = "unsupported_short_cone_source";
            rejectionReason = "pre_apply_unsupported_short_cone_source";
            message = "short-cone source is unsupported or discovery evidence is incomplete: "
                + primitiveType;
        } else if (
            netStaticLike
                || netClockLike
                || (!requireConeEvidence && fixedRoute)
                || resetOrClockName(combinedName, tokens)
        ) {
            classification = "reset_or_clock_like_short_cone_driver";
            rejectionReason = "pre_apply_short_cone_reset_or_clock_like_source";
            message = "short-cone source is reset/clock/static-like and outside data optimization: "
                + sourceNetName;
        } else if (stateOrFsmName(combinedName, tokens)
            || dominantNamedSinkClass(stateSinkNameCount, totalSinks)) {
            classification = "state_or_fsm_short_cone_driver";
            rejectionReason = "pre_apply_short_cone_state_or_fsm_source";
            message = "short-cone source appears to drive FSM/state fanout, not payload data: "
                + sourceNetName;
            nameOnlySuspicion = noStructuralControlEvidence(
                ffControlSinkCount,
                resetClockSinkNameCount,
                netControlLike
            );
        } else if (validReadyProtocolName(combinedName, tokens)
            || dominantNamedSinkClass(protocolSinkNameCount, totalSinks)) {
            classification = "valid_ready_protocol_short_cone_driver";
            rejectionReason = "pre_apply_short_cone_valid_protocol_source";
            message = "short-cone source appears to drive valid/ready/protocol fanout, not payload data: "
                + sourceNetName;
            nameOnlySuspicion = noStructuralControlEvidence(
                ffControlSinkCount,
                resetClockSinkNameCount,
                netControlLike
            );
        } else if (netControlLike
            || enableControlName(combinedName, tokens)
            || dominantNamedSinkClass(enableSinkNameCount, totalSinks)
            || dominantControlSinkMix(ffControlSinkCount, totalSinks)) {
            classification = "control_short_cone_driver";
            rejectionReason = "pre_apply_short_cone_control_source";
            message = "short-cone source appears to drive enable/control fanout, not payload data: "
                + sourceNetName;
            nameOnlySuspicion = !netControlLike
                && !dominantControlSinkMix(ffControlSinkCount, totalSinks)
                && noStructuralControlEvidence(
                    ffControlSinkCount,
                    resetClockSinkNameCount,
                    netControlLike
                );
        } else if (
            requireConeEvidence
                && totalSinks > 0
                && ffDataSinkCount == 0
                && ffControlSinkCount > 0
        ) {
            classification = "unknown_control_risk";
            rejectionReason = "pre_apply_short_cone_unknown_control_risk";
            message = "short-cone source has control-pin sink risk and no recovered FF D sink evidence: "
                + sourceNetName;
        }

        if (!requireConeEvidence) {
            evidence.put("short_cone_pre_cone_classification", classification);
            evidence.put("short_cone_pre_cone_rejection_reason", rejectionReason);
            evidence.put(
                "short_cone_pre_cone_decision",
                classification.equals("data_short_cone_driver")
                    ? "pre_cone_deferred_to_full_classifier"
                    : "pre_cone_rejected_definite_non_data_source"
            );
            evidence.put(
                "short_cone_pre_cone_evidence_scope",
                "target_and_cone_independent_source_facts"
            );
        }

        evidence.put("short_cone_source_classification", classification);
        evidence.put("source_classification", classification);
        evidence.put("short_cone_source_rejection_reason", rejectionReason);
        evidence.put("source_classification_name_hits", nameHits);
        evidence.put("source_name_tokens", sampleStrings(tokenSample, 16));
        evidence.put("source_cell_name", sourceCellName);
        evidence.put("source_net_name", sourceNetName);
        evidence.put("primitive_type", primitiveType);
        evidence.put("cone_root", requireConeEvidence && cone != null ? cone.rootCellName : "");
        evidence.put("cone_cell_count", requireConeEvidence ? coneCellCount : 0);
        evidence.put("cone_depth", requireConeEvidence ? coneDepth : 0);
        evidence.put(
            "cone_cells",
            requireConeEvidence && cone != null ? cone.topologicalCellNames() : List.of()
        );
        evidence.put("source_net_static_like", netStaticLike);
        evidence.put("source_net_clock_like", netClockLike);
        evidence.put("source_net_control_like", netControlLike);
        evidence.put("source_net_fixed_route", fixedRoute);
        evidence.put("sink_count", totalSinks);
        evidence.put("ff_data_sink_count", ffDataSinkCount);
        evidence.put("ff_control_sink_count", ffControlSinkCount);
        evidence.put("lut_input_sink_count", lutInputSinkCount);
        evidence.put("state_sink_name_count", stateSinkNameCount);
        evidence.put("protocol_sink_name_count", protocolSinkNameCount);
        evidence.put("enable_sink_name_count", enableSinkNameCount);
        evidence.put("reset_clock_sink_name_count", resetClockSinkNameCount);
        evidence.put("source_classification_name_only_suspicion", nameOnlySuspicion);
        evidence.put("source_classification_structural_hard_reject",
            !classification.equals("data_short_cone_driver") && !nameOnlySuspicion);
        evidence.put(
            "source_classification_structural_data_sink_proof",
            totalSinks > 0 && ffControlSinkCount == 0
        );
        evidence.put(
            "short_cone_source_planner_decision",
            classification.equals("data_short_cone_driver")
                ? (
                    requireConeEvidence
                        ? "data_short_cone_clone_pre_apply_allowed"
                        : "pre_cone_deferred_to_full_classifier"
                )
                : classification
        );
        evidence.put("data_source_planner_decision", evidence.get("short_cone_source_planner_decision"));
        return new ShortConeSourceClassEvidence(
            classification,
            rejectionReason,
            message,
            nameOnlySuspicion,
            evidence
        );
    }

    private static String coneNames(ShortConeModel cone) {
        if (cone == null) {
            return "";
        }
        List<String> names = new ArrayList<>(cone.topologicalCellNames());
        names.addAll(cone.boundaryInputNetByPin.values());
        names.addAll(cone.boundaryInputNetByPin.keySet());
        return String.join(" ", names);
    }

    private static boolean dominantNamedSinkClass(int classCount, int totalSinks) {
        return totalSinks > 0 && classCount > 0 && classCount * 2 >= totalSinks;
    }

    private static boolean dominantControlSinkMix(int controlSinkCount, int totalSinks) {
        return totalSinks > 0 && controlSinkCount > 0 && controlSinkCount * 2 >= totalSinks;
    }

    private static boolean noStructuralControlEvidence(
        int controlSinkCount,
        int resetClockSinkNameCount,
        boolean netControlLike
    ) {
        return controlSinkCount == 0 && resetClockSinkNameCount == 0 && !netControlLike;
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

    private static List<String> sampleStrings(List<String> values, int maxItems) {
        List<String> sample = new ArrayList<>();
        for (String value : values) {
            if (value == null || value.isEmpty()) {
                continue;
            }
            sample.add(value);
            if (sample.size() >= maxItems) {
                break;
            }
        }
        return sample;
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }

    public static final class ShortConeSourceClassEvidence {
        public final String classification;
        public final String rejectionReason;
        public final String message;
        public final boolean nameOnlySuspicion;
        private final Map<String, Object> evidence;

        private ShortConeSourceClassEvidence(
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
            return "data_short_cone_driver".equals(classification);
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
