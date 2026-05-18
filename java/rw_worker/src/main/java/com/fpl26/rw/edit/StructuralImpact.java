package com.fpl26.rw.edit;

import java.util.LinkedHashMap;
import java.util.Map;

public final class StructuralImpact {
    private final StructuralImpactClass impactClass;
    private final int criticalPathRank;
    private final int movedCriticalSinkCount;
    private final int sourceFanoutDrop;
    private final int sourceSpanDrop;
    private final int destinationFanoutBefore;
    private final int destinationFanoutAfter;
    private final int destinationFanoutGrowth;
    private final int destinationSpanBefore;
    private final int destinationSpanAfter;
    private final int destinationSpanGrowth;
    private final int destinationCriticalTouchCount;
    private final int movedOutsideDestinationFootprintCount;
    private final int placementQualityClass;
    private final int boundaryRepairClass;

    private StructuralImpact(Builder builder) {
        this.impactClass = builder.impactClass;
        this.criticalPathRank = nonNegative(builder.criticalPathRank);
        this.movedCriticalSinkCount = nonNegative(builder.movedCriticalSinkCount);
        this.sourceFanoutDrop = nonNegative(builder.sourceFanoutDrop);
        this.sourceSpanDrop = nonNegative(builder.sourceSpanDrop);
        this.destinationFanoutBefore = nonNegative(builder.destinationFanoutBefore);
        this.destinationFanoutAfter = nonNegative(builder.destinationFanoutAfter);
        this.destinationFanoutGrowth = nonNegative(builder.destinationFanoutGrowth);
        this.destinationSpanBefore = nonNegative(builder.destinationSpanBefore);
        this.destinationSpanAfter = nonNegative(builder.destinationSpanAfter);
        this.destinationSpanGrowth = nonNegative(builder.destinationSpanGrowth);
        this.destinationCriticalTouchCount = nonNegative(builder.destinationCriticalTouchCount);
        this.movedOutsideDestinationFootprintCount =
            nonNegative(builder.movedOutsideDestinationFootprintCount);
        this.placementQualityClass = nonNegative(builder.placementQualityClass);
        this.boundaryRepairClass = nonNegative(builder.boundaryRepairClass);
    }

    public static Builder builder(StructuralImpactClass impactClass) {
        if (impactClass == null) {
            throw new IllegalArgumentException("structural impact class is required");
        }
        return new Builder(impactClass);
    }

    public StructuralImpactClass impactClass() {
        return impactClass;
    }

    public int criticalPathRank() {
        return criticalPathRank;
    }

    public int movedCriticalSinkCount() {
        return movedCriticalSinkCount;
    }

    public int sourceFanoutDrop() {
        return sourceFanoutDrop;
    }

    public int sourceSpanDrop() {
        return sourceSpanDrop;
    }

    public int destinationFanoutBefore() {
        return destinationFanoutBefore;
    }

    public int destinationFanoutAfter() {
        return destinationFanoutAfter;
    }

    public int destinationFanoutGrowth() {
        return destinationFanoutGrowth;
    }

    public int destinationSpanBefore() {
        return destinationSpanBefore;
    }

    public int destinationSpanAfter() {
        return destinationSpanAfter;
    }

    public int destinationSpanGrowth() {
        return destinationSpanGrowth;
    }

    public int destinationCriticalTouchCount() {
        return destinationCriticalTouchCount;
    }

    public int movedOutsideDestinationFootprintCount() {
        return movedOutsideDestinationFootprintCount;
    }

    public int placementQualityClass() {
        return placementQualityClass;
    }

    public int boundaryRepairClass() {
        return boundaryRepairClass;
    }

    public Map<String, Object> toMap() {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("structural_impact_class", impactClass.evidenceValue());
        values.put("critical_path_rank", criticalPathRank);
        values.put("moved_critical_sink_count", movedCriticalSinkCount);
        values.put("source_fanout_drop", sourceFanoutDrop);
        values.put("source_span_drop", sourceSpanDrop);
        values.put("destination_fanout_before", destinationFanoutBefore);
        values.put("destination_fanout_after", destinationFanoutAfter);
        values.put("destination_fanout_growth", destinationFanoutGrowth);
        values.put("destination_span_before", destinationSpanBefore);
        values.put("destination_span_after", destinationSpanAfter);
        values.put("destination_span_growth", destinationSpanGrowth);
        values.put("destination_critical_touch_count", destinationCriticalTouchCount);
        values.put(
            "moved_outside_destination_footprint_count",
            movedOutsideDestinationFootprintCount
        );
        values.put("placement_quality_class", placementQualityClass);
        values.put("boundary_repair_class", boundaryRepairClass);
        return values;
    }

    private static int nonNegative(int value) {
        return Math.max(0, value);
    }

    public static final class Builder {
        private final StructuralImpactClass impactClass;
        private int criticalPathRank;
        private int movedCriticalSinkCount;
        private int sourceFanoutDrop;
        private int sourceSpanDrop;
        private int destinationFanoutBefore;
        private int destinationFanoutAfter;
        private int destinationFanoutGrowth;
        private int destinationSpanBefore;
        private int destinationSpanAfter;
        private int destinationSpanGrowth;
        private int destinationCriticalTouchCount;
        private int movedOutsideDestinationFootprintCount;
        private int placementQualityClass;
        private int boundaryRepairClass;

        private Builder(StructuralImpactClass impactClass) {
            this.impactClass = impactClass;
        }

        public Builder criticalPathRank(int criticalPathRank) {
            this.criticalPathRank = criticalPathRank;
            return this;
        }

        public Builder movedCriticalSinkCount(int movedCriticalSinkCount) {
            this.movedCriticalSinkCount = movedCriticalSinkCount;
            return this;
        }

        public Builder sourceFanoutDrop(int sourceFanoutDrop) {
            this.sourceFanoutDrop = sourceFanoutDrop;
            return this;
        }

        public Builder sourceSpanDrop(int sourceSpanDrop) {
            this.sourceSpanDrop = sourceSpanDrop;
            return this;
        }

        public Builder destinationFanout(int before, int after) {
            this.destinationFanoutBefore = before;
            this.destinationFanoutAfter = after;
            this.destinationFanoutGrowth = Math.max(0, after - before);
            return this;
        }

        public Builder destinationFanoutGrowth(int destinationFanoutGrowth) {
            this.destinationFanoutGrowth = destinationFanoutGrowth;
            return this;
        }

        public Builder destinationSpan(int before, int after) {
            this.destinationSpanBefore = before;
            this.destinationSpanAfter = after;
            this.destinationSpanGrowth = Math.max(0, after - before);
            return this;
        }

        public Builder destinationSpanGrowth(int destinationSpanGrowth) {
            this.destinationSpanGrowth = destinationSpanGrowth;
            return this;
        }

        public Builder destinationCriticalTouchCount(int destinationCriticalTouchCount) {
            this.destinationCriticalTouchCount = destinationCriticalTouchCount;
            return this;
        }

        public Builder movedOutsideDestinationFootprintCount(
            int movedOutsideDestinationFootprintCount
        ) {
            this.movedOutsideDestinationFootprintCount =
                movedOutsideDestinationFootprintCount;
            return this;
        }

        public Builder placementQualityClass(int placementQualityClass) {
            this.placementQualityClass = placementQualityClass;
            return this;
        }

        public Builder boundaryRepairClass(int boundaryRepairClass) {
            this.boundaryRepairClass = boundaryRepairClass;
            return this;
        }

        public StructuralImpact build() {
            return new StructuralImpact(this);
        }
    }
}
