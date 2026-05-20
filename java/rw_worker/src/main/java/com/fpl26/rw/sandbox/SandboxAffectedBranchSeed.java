package com.fpl26.rw.sandbox;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.LinkedHashMap;
import java.util.Map;

public record SandboxAffectedBranchSeed(
    SandboxAffectedBranchKind kind,
    String seedKey,
    String sourcePinRole,
    String sourcePinName,
    String sinkPinName,
    String netName,
    String noopCounterpartPinName,
    String noopCounterpartNetName,
    String contributorCandidateId,
    String tacticFamily,
    String priorityClass
) {
    private static final char[] HEX = "0123456789abcdef".toCharArray();

    public SandboxAffectedBranchSeed {
        kind = kind == null ? SandboxAffectedBranchKind.REPAIR_SCOPE_BRANCH : kind;
        seedKey = safeString(seedKey);
        sourcePinRole = safeString(sourcePinRole);
        sourcePinName = safeString(sourcePinName);
        sinkPinName = safeString(sinkPinName);
        netName = safeString(netName);
        noopCounterpartPinName = safeString(noopCounterpartPinName);
        noopCounterpartNetName = safeString(noopCounterpartNetName);
        contributorCandidateId = safeString(contributorCandidateId);
        tacticFamily = safeString(tacticFamily);
        priorityClass = safeString(priorityClass);
    }

    public static SandboxAffectedBranchSeed of(
        SandboxAffectedBranchKind kind,
        String sourcePinRole,
        String sourcePinName,
        String sinkPinName,
        String netName,
        String contributorCandidateId,
        String tacticFamily,
        String priorityClass
    ) {
        return new SandboxAffectedBranchSeed(
            kind,
            "",
            sourcePinRole,
            sourcePinName,
            sinkPinName,
            netName,
            "",
            "",
            contributorCandidateId,
            tacticFamily,
            priorityClass
        );
    }

    public String stableKey() {
        String semanticKey = seedKey.isEmpty() ? "" : seedKey;
        return String.join(
            "|",
            "affected_branch_seed_v1",
            kind.jsonValue(),
            semanticKey,
            sourcePinRole,
            sourcePinName,
            sinkPinName,
            netName,
            noopCounterpartPinName,
            noopCounterpartNetName,
            contributorCandidateId,
            tacticFamily,
            priorityClass
        );
    }

    public String stableDigest() {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] bytes = digest.digest(stableKey().getBytes(StandardCharsets.UTF_8));
            StringBuilder hex = new StringBuilder(bytes.length * 2);
            for (byte value : bytes) {
                hex.append(HEX[(value >>> 4) & 0xf]);
                hex.append(HEX[value & 0xf]);
            }
            return "sha256:" + hex;
        } catch (NoSuchAlgorithmException exc) {
            throw new IllegalStateException("SHA-256 digest unavailable", exc);
        }
    }

    public Map<String, Object> toMap() {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("kind", kind.jsonValue());
        values.put("seed_key", seedKey);
        values.put("source_pin_role", sourcePinRole);
        values.put("source_pin_name", sourcePinName);
        values.put("sink_pin_name", sinkPinName);
        values.put("net_name", netName);
        values.put("noop_counterpart_pin_name", noopCounterpartPinName);
        values.put("noop_counterpart_net_name", noopCounterpartNetName);
        values.put("contributor_candidate_id", contributorCandidateId);
        values.put("tactic_family", tacticFamily);
        values.put("priority_class", priorityClass);
        values.put("stable_key", stableKey());
        values.put("stable_digest", stableDigest());
        return values;
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
