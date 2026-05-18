package com.fpl26.rw.sandbox;

import java.util.List;

public record RouteRepairScopeSpec(List<String> affectedNetNames, boolean repairUnroutedPins) {
    public RouteRepairScopeSpec {
        affectedNetNames = affectedNetNames == null ? List.of() : List.copyOf(affectedNetNames);
    }

    public static RouteRepairScopeSpec none() {
        return new RouteRepairScopeSpec(List.of(), false);
    }
}
