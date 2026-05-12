package com.fpl26.rw.edit.shortcone;

import java.util.LinkedHashMap;
import java.util.Map;

public final class ShortConeEdge {
    public final String sourceCellName;
    public final String sourcePinName;
    public final String netName;
    public final String sinkCellName;
    public final String sinkPinName;

    public ShortConeEdge(
        String sourceCellName,
        String sourcePinName,
        String netName,
        String sinkCellName,
        String sinkPinName
    ) {
        this.sourceCellName = sourceCellName;
        this.sourcePinName = sourcePinName;
        this.netName = netName;
        this.sinkCellName = sinkCellName;
        this.sinkPinName = sinkPinName;
    }

    public Map<String, Object> toMap() {
        Map<String, Object> value = new LinkedHashMap<>();
        value.put("source_cell", sourceCellName);
        value.put("source_pin", sourceCellName + "/" + sourcePinName);
        value.put("net", netName);
        value.put("sink_cell", sinkCellName);
        value.put("sink_pin", sinkCellName + "/" + sinkPinName);
        return value;
    }
}
