package com.fpl26.rw;

import com.xilinx.rapidwright.design.Design;

public final class CandidateGroupFeatureService {
    private final DcpStore store;
    private final CandidateGroupInputParser parser;
    private final CandidateGroupEnrichmentEngine engine;
    private final CandidateGroupJsonWriter writer;

    public CandidateGroupFeatureService(DcpStore store) {
        this.store = store;
        this.parser = new CandidateGroupInputParser();
        this.engine = new CandidateGroupEnrichmentEngine();
        this.writer = new CandidateGroupJsonWriter();
    }

    public String enrichCandidatePathGroups(String paramsJson) {
        CandidateGroupRequest request = parser.parse(paramsJson);
        Design design = store.requireCurrentForIdentity(
            request.checkpointPath,
            request.expectedByteCount,
            request.expectedSha256
        );
        CandidateGroupResult result = engine.enrich(design, request);
        String mappingReportFields = writer.buildMappingReportFields(request, result);
        if (request.mappingOnly) {
            return mappingReportFields;
        }
        return writer.buildEnrichmentFields(request, result, mappingReportFields);
    }
}
