package com.fpl26.rw.sandbox;

public enum SandboxAffectedBranchKind {
    VIVADO_CRITICAL_PATH("vivado_critical_path"),
    VIVADO_SIBLING_CRITICAL_PATH("vivado_sibling_critical_path"),
    EDIT_FAMILY_SIBLING_PATH("edit_family_sibling_path"),
    FF_CLONE_Q_MOVED_SINK("ff_clone_q_moved_sink"),
    FF_ORIGINAL_Q_RETAINED_SINK("ff_original_q_retained_sink"),
    FF_ORIGINAL_Q_MOVED_SINK_NOOP_COUNTERPART("ff_original_q_moved_sink_noop_counterpart"),
    FF_BOUNDARY_INPUT_TO_CLONE("ff_boundary_input_to_clone"),
    LUT_CLONE_O_MOVED_SINK("lut_clone_o_moved_sink"),
    LUT_ORIGINAL_O_RETAINED_SINK("lut_original_o_retained_sink"),
    LUT_ORIGINAL_O_MOVED_SINK_NOOP_COUNTERPART("lut_original_o_moved_sink_noop_counterpart"),
    LUT_BOUNDARY_INPUT_TO_CLONE("lut_boundary_input_to_clone"),
    SHORTCONE_OLD_OUTPUT_RETAINED_SINK("shortcone_old_output_retained_sink"),
    SHORTCONE_OLD_OUTPUT_MOVED_SINK_NOOP_COUNTERPART("shortcone_old_output_moved_sink_noop_counterpart"),
    SHORTCONE_NEW_OUTPUT_MOVED_SINK("shortcone_new_output_moved_sink"),
    SHORTCONE_BOUNDARY_INPUT("shortcone_boundary_input"),
    ED_SOURCE_RETAINED_SINK("ed_source_retained_sink"),
    ED_DESTINATION_EXISTING_SINK("ed_destination_existing_sink"),
    ED_DESTINATION_MOVED_SINK("ed_destination_moved_sink"),
    ED_SOURCE_MOVED_SINK_NOOP_COUNTERPART("ed_source_moved_sink_noop_counterpart"),
    REPAIR_SCOPE_BRANCH("repair_scope_branch");

    private final String jsonValue;

    SandboxAffectedBranchKind(String jsonValue) {
        this.jsonValue = jsonValue;
    }

    public String jsonValue() {
        return jsonValue;
    }

    public static SandboxAffectedBranchKind fromJsonValue(String value) {
        String safeValue = value == null ? "" : value;
        for (SandboxAffectedBranchKind kind : values()) {
            if (kind.jsonValue.equals(safeValue) || kind.name().equals(safeValue)) {
                return kind;
            }
        }
        throw new IllegalArgumentException("unknown sandbox affected branch kind: " + safeValue);
    }

    @Override
    public String toString() {
        return jsonValue;
    }
}
