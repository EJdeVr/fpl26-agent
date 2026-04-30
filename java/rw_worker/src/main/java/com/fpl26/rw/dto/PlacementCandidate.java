package com.fpl26.rw.dto;

public final class PlacementCandidate {
    public static final int SCHEMA_VERSION = 1;

    public final int schemaVersion;
    public final String site;
    public final String bel;
    public final Double score;
    public final String reason;

    public PlacementCandidate(String site, String bel, Double score, String reason) {
        this.schemaVersion = SCHEMA_VERSION;
        this.site = site;
        this.bel = bel;
        this.score = score;
        this.reason = reason;
    }
}
