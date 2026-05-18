package com.fpl26.rw.edit;

import java.util.LinkedHashMap;
import java.util.Map;

public final class EditSize {
    private static final EditSize NONE = new EditSize(0, 0, 0, 0);

    private final int changedCellCount;
    private final int changedNetCount;
    private final int changedSinkCount;
    private final int changedPinCount;

    private EditSize(
        int changedCellCount,
        int changedNetCount,
        int changedSinkCount,
        int changedPinCount
    ) {
        this.changedCellCount = Math.max(0, changedCellCount);
        this.changedNetCount = Math.max(0, changedNetCount);
        this.changedSinkCount = Math.max(0, changedSinkCount);
        this.changedPinCount = Math.max(0, changedPinCount);
    }

    public static EditSize none() {
        return NONE;
    }

    public static EditSize of(
        int changedCellCount,
        int changedNetCount,
        int changedSinkCount,
        int changedPinCount
    ) {
        if (changedCellCount == 0
            && changedNetCount == 0
            && changedSinkCount == 0
            && changedPinCount == 0) {
            return NONE;
        }
        return new EditSize(changedCellCount, changedNetCount, changedSinkCount, changedPinCount);
    }

    public int changedCellCount() {
        return changedCellCount;
    }

    public int changedNetCount() {
        return changedNetCount;
    }

    public int changedSinkCount() {
        return changedSinkCount;
    }

    public int changedPinCount() {
        return changedPinCount;
    }

    public int totalChangedObjects() {
        return changedCellCount + changedNetCount + changedSinkCount + changedPinCount;
    }

    public Map<String, Object> toMap() {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("changed_cell_count", changedCellCount);
        values.put("changed_net_count", changedNetCount);
        values.put("changed_sink_count", changedSinkCount);
        values.put("changed_pin_count", changedPinCount);
        values.put("total_changed_object_count", totalChangedObjects());
        return values;
    }
}
