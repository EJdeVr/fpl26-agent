package com.fpl26.rw.sandbox;

import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.PIP;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class SandboxRepairScopeAudit {
    private static final int MAX_CHANGED_BRANCH_SEEDS_PER_NET = 64;
    private static final int MAX_EVIDENCE_ITEMS = 16;
    private static final char[] HEX = "0123456789abcdef".toCharArray();

    private final String status;
    private final String failureReason;
    private final List<String> repairScopeNetNames;
    private final List<NetAudit> netAudits;
    private final List<SandboxAffectedBranchSeed> changedBranchSeeds;
    private final List<NonDataBranchEvidence> nonDataChangedBranches;
    private final List<String> unroutedPinsBefore;
    private final List<String> unroutedPinsAfter;

    private SandboxRepairScopeAudit(
        String status,
        String failureReason,
        List<String> repairScopeNetNames,
        List<NetAudit> netAudits,
        List<SandboxAffectedBranchSeed> changedBranchSeeds,
        List<NonDataBranchEvidence> nonDataChangedBranches,
        List<String> unroutedPinsBefore,
        List<String> unroutedPinsAfter
    ) {
        this.status = safeString(status);
        this.failureReason = safeString(failureReason);
        this.repairScopeNetNames = repairScopeNetNames == null
            ? List.of()
            : List.copyOf(repairScopeNetNames);
        this.netAudits = netAudits == null ? List.of() : List.copyOf(netAudits);
        this.changedBranchSeeds = changedBranchSeeds == null
            ? List.of()
            : List.copyOf(changedBranchSeeds);
        this.nonDataChangedBranches = nonDataChangedBranches == null
            ? List.of()
            : List.copyOf(nonDataChangedBranches);
        this.unroutedPinsBefore = unroutedPinsBefore == null
            ? List.of()
            : List.copyOf(unroutedPinsBefore);
        this.unroutedPinsAfter = unroutedPinsAfter == null
            ? List.of()
            : List.copyOf(unroutedPinsAfter);
    }

    public static ScopeSnapshot capture(Design design, SandboxEditPlan plan) {
        List<String> scopeNetNames = repairScopeNetNames(plan);
        if (scopeNetNames.isEmpty()) {
            return new ScopeSnapshot(List.of(), Map.of(), "not_run", "");
        }
        try {
            Map<String, NetFingerprint> fingerprints = new LinkedHashMap<>();
            for (String netName : scopeNetNames) {
                fingerprints.put(netName, fingerprint(design, netName));
            }
            return new ScopeSnapshot(scopeNetNames, fingerprints, "ok", "");
        } catch (RuntimeException exc) {
            return new ScopeSnapshot(
                scopeNetNames,
                Map.of(),
                "failed",
                exc.getClass().getName() + ": " + (exc.getMessage() == null ? "" : exc.getMessage())
            );
        }
    }

    public static SandboxRepairScopeAudit auditAfterRepair(
        Design design,
        SandboxEditPlan plan,
        ScopeSnapshot before,
        Map<String, Object> routeRepairEvidence
    ) {
        List<String> scopeNetNames = repairScopeNetNames(plan);
        if (scopeNetNames.isEmpty()) {
            return notRun();
        }
        ScopeSnapshot safeBefore = before == null ? capture(design, plan) : before;
        ScopeSnapshot after = capture(design, plan);
        return compareSnapshots(
            plan == null ? "" : plan.candidateId(),
            tacticFamily(plan),
            safeBefore,
            after,
            evidenceStringList(routeRepairEvidence, "unrouted_pins_before"),
            evidenceStringList(routeRepairEvidence, "unrouted_pins_after")
        );
    }

    static SandboxRepairScopeAudit compareSnapshots(
        String candidateId,
        String tacticFamily,
        ScopeSnapshot before,
        ScopeSnapshot after,
        List<String> unroutedPinsBefore,
        List<String> unroutedPinsAfter
    ) {
        ScopeSnapshot safeBefore = before == null
            ? new ScopeSnapshot(List.of(), Map.of(), "failed", "missing_before_snapshot")
            : before;
        ScopeSnapshot safeAfter = after == null
            ? new ScopeSnapshot(List.of(), Map.of(), "failed", "missing_after_snapshot")
            : after;
        List<String> scope = !safeBefore.scopeNetNames().isEmpty()
            ? safeBefore.scopeNetNames()
            : safeAfter.scopeNetNames();
        if (scope.isEmpty()) {
            return notRun();
        }
        String failureReason = firstNonEmpty(safeBefore.failureReason(), safeAfter.failureReason());
        String status = "ok";
        if (!"ok".equals(safeBefore.status()) || !"ok".equals(safeAfter.status())) {
            status = "failed";
            if (failureReason.isEmpty()) {
                failureReason = "repair_scope_snapshot_failed";
            }
        }
        boolean snapshotsUsable = "ok".equals(status);
        List<NetAudit> audits = new ArrayList<>();
        List<SandboxAffectedBranchSeed> seeds = new ArrayList<>();
        List<NonDataBranchEvidence> nonDataBranches = new ArrayList<>();
        Set<String> seedKeys = new LinkedHashSet<>();
        for (String netName : scope) {
            NetFingerprint left = safeBefore.nets().get(netName);
            NetFingerprint right = safeAfter.nets().get(netName);
            NetAudit audit = NetAudit.compare(netName, left, right);
            audits.add(audit);
            if (snapshotsUsable && audit.changed()) {
                addChangedBranchSeeds(
                    seeds,
                    nonDataBranches,
                    seedKeys,
                    safeString(candidateId),
                    safeString(tacticFamily),
                    audit
                );
            }
        }
        return new SandboxRepairScopeAudit(
            status,
            failureReason,
            scope,
            audits,
            seeds,
            nonDataBranches,
            unroutedPinsBefore,
            unroutedPinsAfter
        );
    }

    public static SandboxRepairScopeAudit notRun() {
        return new SandboxRepairScopeAudit(
            "not_run",
            "",
            List.of(),
            List.of(),
            List.of(),
            List.of(),
            List.of(),
            List.of()
        );
    }

    public List<SandboxAffectedBranchSeed> changedBranchSeeds() {
        return changedBranchSeeds;
    }

    public Map<String, Object> toMap() {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("status", status);
        values.put("failure_reason", failureReason);
        values.put("repair_scope_net_names", repairScopeNetNames);
        values.put("scanned_net_count", repairScopeNetNames.size());
        values.put("net_audit_count", netAudits.size());
        values.put("changed_net_count", changedNetCount());
        values.put("missing_net_count", missingNetCount());
        values.put("source_changed_count", sourceChangedCount());
        values.put("sink_set_changed_count", sinkSetChangedCount());
        values.put("pip_changed_count", pipChangedCount());
        values.put("unrouted_pins_before", unroutedPinsBefore);
        values.put("unrouted_pins_after", unroutedPinsAfter);
        values.put("unrouted_pin_count_before", unroutedPinsBefore.size());
        values.put("unrouted_pin_count_after", unroutedPinsAfter.size());
        values.put("changed_branch_seed_count", changedBranchSeeds.size());
        values.put("changed_branch_seed_sample", seedSample(changedBranchSeeds, MAX_EVIDENCE_ITEMS));
        values.put("non_data_changed_branch_count", nonDataChangedBranches.size());
        values.put(
            "non_data_changed_branch_sample",
            nonDataBranchSample(nonDataChangedBranches, MAX_EVIDENCE_ITEMS)
        );
        values.put("max_changed_branch_seeds_per_net", MAX_CHANGED_BRANCH_SEEDS_PER_NET);
        values.put("net_audits", netAuditMaps());
        return values;
    }

    private int changedNetCount() {
        int count = 0;
        for (NetAudit audit : netAudits) {
            if (audit.changed()) {
                count++;
            }
        }
        return count;
    }

    private int missingNetCount() {
        int count = 0;
        for (NetAudit audit : netAudits) {
            if (audit.missingBefore() || audit.missingAfter()) {
                count++;
            }
        }
        return count;
    }

    private int sourceChangedCount() {
        int count = 0;
        for (NetAudit audit : netAudits) {
            if (audit.sourceChanged()) {
                count++;
            }
        }
        return count;
    }

    private int sinkSetChangedCount() {
        int count = 0;
        for (NetAudit audit : netAudits) {
            if (audit.sinkSetChanged()) {
                count++;
            }
        }
        return count;
    }

    private int pipChangedCount() {
        int count = 0;
        for (NetAudit audit : netAudits) {
            if (audit.pipChanged()) {
                count++;
            }
        }
        return count;
    }

    private List<Map<String, Object>> netAuditMaps() {
        List<Map<String, Object>> values = new ArrayList<>();
        for (NetAudit audit : netAudits) {
            values.add(audit.toMap());
        }
        return values;
    }

    private static void addChangedBranchSeeds(
        List<SandboxAffectedBranchSeed> seeds,
        List<NonDataBranchEvidence> nonDataBranches,
        Set<String> seedKeys,
        String candidateId,
        String tacticFamily,
        NetAudit audit
    ) {
        if (audit == null || !audit.changed()) {
            return;
        }
        String sourcePin = firstNonEmpty(audit.sourcePinAfter(), audit.sourcePinBefore());
        List<String> sinkPins = audit.changedSinkPins();
        int emitted = 0;
        int inspected = 0;
        for (String sinkPin : sinkPins) {
            if (inspected >= MAX_CHANGED_BRANCH_SEEDS_PER_NET) {
                break;
            }
            inspected++;
            String nonDataReason = audit.nonDataReasonForBranch(sinkPin);
            if (!nonDataReason.isEmpty()) {
                nonDataBranches.add(new NonDataBranchEvidence(
                    audit.netName(),
                    sinkPin,
                    audit.changeReason(),
                    nonDataReason
                ));
                continue;
            }
            SandboxAffectedBranchSeed seed = new SandboxAffectedBranchSeed(
                SandboxAffectedBranchKind.REPAIR_SCOPE_BRANCH,
                "repair_scope_audit|" + audit.netName() + "|" + sinkPin + "|" + audit.changeReason(),
                "repair_scope_net_source",
                sourcePin,
                sinkPin,
                audit.netName(),
                "",
                "",
                candidateId,
                tacticFamily.isEmpty() ? "repair_scope" : tacticFamily,
                audit.seedPriorityClass(emitted, sinkPins.size())
            );
            if (seedKeys.add(seed.stableKey())) {
                seeds.add(seed);
                emitted++;
            }
        }
    }

    private static NetFingerprint fingerprint(Design design, String netName) {
        if (design == null || netName == null || netName.isEmpty()) {
            return NetFingerprint.missing(safeString(netName));
        }
        Net net = design.getNet(netName);
        if (net == null) {
            return NetFingerprint.missing(netName);
        }
        return new NetFingerprint(
            netName,
            true,
            safeClockNet(net),
            safeStaticNet(net),
            sitePinIdentity(net.getSource()),
            sitePinIdentities(net.getSinkPins()),
            pipKeys(net.getPIPs())
        );
    }

    private static List<String> repairScopeNetNames(SandboxEditPlan plan) {
        RouteRepairScopeSpec scope = plan == null ? null : plan.repairScope();
        if (scope == null || scope.affectedNetNames() == null || scope.affectedNetNames().isEmpty()) {
            return List.of();
        }
        return uniqueStrings(scope.affectedNetNames());
    }

    private static String tacticFamily(SandboxEditPlan plan) {
        if (plan == null || plan.affectedBranchSeeds() == null) {
            return "";
        }
        for (SandboxAffectedBranchSeed seed : plan.affectedBranchSeeds()) {
            if (seed != null && !seed.tacticFamily().isEmpty()) {
                return seed.tacticFamily();
            }
        }
        return "";
    }

    @SuppressWarnings("unchecked")
    private static List<String> evidenceStringList(Map<String, Object> evidence, String key) {
        if (evidence == null || key == null || key.isEmpty()) {
            return List.of();
        }
        Object value = evidence.get(key);
        if (!(value instanceof List<?> list)) {
            return List.of();
        }
        List<String> values = new ArrayList<>();
        for (Object item : list) {
            if (item != null) {
                values.add(String.valueOf(item));
            }
        }
        return List.copyOf(values);
    }

    private static List<Map<String, Object>> seedSample(
        List<SandboxAffectedBranchSeed> seeds,
        int limit
    ) {
        List<Map<String, Object>> values = new ArrayList<>();
        if (seeds == null || limit <= 0) {
            return values;
        }
        for (SandboxAffectedBranchSeed seed : seeds) {
            if (seed == null || values.size() >= limit) {
                continue;
            }
            values.add(seed.toMap());
        }
        return values;
    }

    private static List<Map<String, Object>> nonDataBranchSample(
        List<NonDataBranchEvidence> branches,
        int limit
    ) {
        List<Map<String, Object>> values = new ArrayList<>();
        if (branches == null || limit <= 0) {
            return values;
        }
        for (NonDataBranchEvidence branch : branches) {
            if (branch == null || values.size() >= limit) {
                continue;
            }
            values.add(branch.toMap());
        }
        return values;
    }

    private static List<String> sitePinIdentities(Collection<SitePinInst> pins) {
        List<String> values = new ArrayList<>();
        if (pins == null) {
            return values;
        }
        for (SitePinInst pin : pins) {
            String identity = sitePinIdentity(pin);
            if (!identity.isEmpty()) {
                values.add(identity);
            }
        }
        return sortedUnique(values);
    }

    private static String sitePinIdentity(SitePinInst pin) {
        if (pin == null) {
            return "";
        }
        String site = pin.getSiteInstName();
        String sitePin = pin.getSitePinName();
        if (site != null && !site.isEmpty() && sitePin != null && !sitePin.isEmpty()) {
            return site + "/" + sitePin;
        }
        String name = pin.getName();
        return name == null ? "" : name;
    }

    private static List<String> pipKeys(Collection<PIP> pips) {
        List<String> values = new ArrayList<>();
        if (pips == null) {
            return values;
        }
        for (PIP pip : pips) {
            if (pip != null) {
                values.add(String.valueOf(pip));
            }
        }
        return sortedUnique(values);
    }

    private static List<String> uniqueStrings(Collection<String> values) {
        List<String> result = new ArrayList<>();
        if (values == null) {
            return result;
        }
        Set<String> seen = new LinkedHashSet<>();
        for (String value : values) {
            if (value == null || value.isEmpty() || !seen.add(value)) {
                continue;
            }
            result.add(value);
        }
        return List.copyOf(result);
    }

    private static List<String> sortedUnique(Collection<String> values) {
        List<String> result = uniqueStrings(values);
        result = new ArrayList<>(result);
        result.sort(String::compareTo);
        return List.copyOf(result);
    }

    private static String digest(List<String> values) {
        return digest(String.join("\n", values == null ? List.of() : values));
    }

    private static String digest(String value) {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] bytes = digest.digest(safeString(value).getBytes(StandardCharsets.UTF_8));
            StringBuilder hex = new StringBuilder(bytes.length * 2);
            for (byte item : bytes) {
                hex.append(HEX[(item >>> 4) & 0xf]);
                hex.append(HEX[item & 0xf]);
            }
            return "sha256:" + hex;
        } catch (NoSuchAlgorithmException exc) {
            throw new IllegalStateException("SHA-256 digest unavailable", exc);
        }
    }

    private static String firstNonEmpty(String left, String right) {
        return left == null || left.isEmpty() ? safeString(right) : left;
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }

    private static boolean safeClockNet(Net net) {
        try {
            return net != null && net.isClockNet();
        } catch (RuntimeException exc) {
            return false;
        }
    }

    private static boolean safeStaticNet(Net net) {
        try {
            return net != null && net.isStaticNet();
        } catch (RuntimeException exc) {
            return false;
        }
    }

    private record NonDataBranchEvidence(
        String netName,
        String sinkPinName,
        String changeReason,
        String nonDataReason
    ) {
        private NonDataBranchEvidence {
            netName = safeString(netName);
            sinkPinName = safeString(sinkPinName);
            changeReason = safeString(changeReason);
            nonDataReason = safeString(nonDataReason);
        }

        private Map<String, Object> toMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("net", netName);
            values.put("sink_pin", sinkPinName);
            values.put("change_reason", changeReason);
            values.put("non_data_reason", nonDataReason);
            return values;
        }
    }

    public record ScopeSnapshot(
        List<String> scopeNetNames,
        Map<String, NetFingerprint> nets,
        String status,
        String failureReason
    ) {
        public ScopeSnapshot {
            scopeNetNames = scopeNetNames == null ? List.of() : List.copyOf(scopeNetNames);
            nets = nets == null ? Map.of() : Map.copyOf(nets);
            status = safeString(status);
            failureReason = safeString(failureReason);
        }
    }

    public record NetFingerprint(
        String netName,
        boolean present,
        boolean clockNet,
        boolean staticNet,
        String sourcePinName,
        List<String> sinkPinNames,
        List<String> pipKeys
    ) {
        public NetFingerprint {
            netName = safeString(netName);
            sourcePinName = safeString(sourcePinName);
            sinkPinNames = sortedUnique(sinkPinNames);
            pipKeys = sortedUnique(pipKeys);
        }

        private static NetFingerprint missing(String netName) {
            return new NetFingerprint(netName, false, false, false, "", List.of(), List.of());
        }

        private String sinkDigest() {
            return digest(sinkPinNames);
        }

        private String pipDigest() {
            return digest(pipKeys);
        }

        private Map<String, Object> toMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("present", present);
            values.put("clock_net", clockNet);
            values.put("static_net", staticNet);
            values.put("source_pin", sourcePinName);
            values.put("sink_count", sinkPinNames.size());
            values.put("sink_digest", sinkDigest());
            values.put("sink_sample", bounded(sinkPinNames));
            values.put("pip_count", pipKeys.size());
            values.put("pip_digest", pipDigest());
            values.put("pip_sample", bounded(pipKeys));
            return values;
        }
    }

    private record NetAudit(
        String netName,
        NetFingerprint before,
        NetFingerprint after,
        boolean sourceChanged,
        boolean sinkSetChanged,
        boolean pipChanged
    ) {
        private static NetAudit compare(String netName, NetFingerprint before, NetFingerprint after) {
            NetFingerprint safeBefore = before == null ? NetFingerprint.missing(netName) : before;
            NetFingerprint safeAfter = after == null ? NetFingerprint.missing(netName) : after;
            return new NetAudit(
                safeString(netName),
                safeBefore,
                safeAfter,
                !safeBefore.sourcePinName().equals(safeAfter.sourcePinName()),
                !safeBefore.sinkPinNames().equals(safeAfter.sinkPinNames()),
                !safeBefore.pipKeys().equals(safeAfter.pipKeys())
            );
        }

        private boolean changed() {
            return missingBefore() || missingAfter() || sourceChanged || sinkSetChanged || pipChanged;
        }

        private boolean missingBefore() {
            return before == null || !before.present();
        }

        private boolean missingAfter() {
            return after == null || !after.present();
        }

        private String sourcePinBefore() {
            return before == null ? "" : before.sourcePinName();
        }

        private String sourcePinAfter() {
            return after == null ? "" : after.sourcePinName();
        }

        private String changeReason() {
            List<String> reasons = new ArrayList<>();
            if (missingBefore()) {
                reasons.add("net_created_or_missing_before");
            }
            if (missingAfter()) {
                reasons.add("net_deleted_or_missing_after");
            }
            if (sourceChanged) {
                reasons.add("source_changed");
            }
            if (sinkSetChanged) {
                reasons.add("sink_set_changed");
            }
            if (pipChanged) {
                reasons.add("pip_set_changed");
            }
            return reasons.isEmpty() ? "unchanged" : String.join("+", reasons);
        }

        private String seedPriorityClass(int emittedIndex, int sinkCount) {
            String suffix = sinkCount > MAX_CHANGED_BRANCH_SEEDS_PER_NET
                ? "_capped"
                : "";
            return "repair_scope_" + changeReason() + suffix;
        }

        private List<String> changedSinkPins() {
            LinkedHashSet<String> pins = new LinkedHashSet<>();
            if (sinkSetChanged || missingBefore() || missingAfter()) {
                pins.addAll(before == null ? List.of() : before.sinkPinNames());
                pins.addAll(after == null ? List.of() : after.sinkPinNames());
            } else if (pipChanged || sourceChanged) {
                pins.addAll(after == null ? List.of() : after.sinkPinNames());
                if (pins.isEmpty() && before != null) {
                    pins.addAll(before.sinkPinNames());
                }
            }
            List<String> values = new ArrayList<>(pins);
            values.sort(String::compareTo);
            if (values.isEmpty() && changed()) {
                values.add(netName + "|net_level_branch");
            }
            return List.copyOf(values);
        }

        private String nonDataReasonForBranch(String sinkPin) {
            if ((after != null && after.clockNet()) || (before != null && before.clockNet())) {
                return "clock_net";
            }
            if ((after != null && after.staticNet()) || (before != null && before.staticNet())) {
                return "static_net";
            }
            return SandboxDataTimingProbeFilter.nonDataReason(null, netName, sinkPin);
        }

        private Map<String, Object> toMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("net", netName);
            values.put("changed", changed());
            values.put("missing_before", missingBefore());
            values.put("missing_after", missingAfter());
            values.put("source_changed", sourceChanged);
            values.put("sink_set_changed", sinkSetChanged);
            values.put("pip_changed", pipChanged);
            values.put("change_reason", changeReason());
            values.put("changed_sink_count_for_seed_candidates", changedSinkPins().size());
            values.put("changed_sink_seed_cap", MAX_CHANGED_BRANCH_SEEDS_PER_NET);
            values.put("before", before == null ? Map.of() : before.toMap());
            values.put("after", after == null ? Map.of() : after.toMap());
            return values;
        }
    }

    private static List<String> bounded(List<String> values) {
        if (values == null || values.size() <= MAX_EVIDENCE_ITEMS) {
            return values == null ? List.of() : values;
        }
        return List.copyOf(values.subList(0, MAX_EVIDENCE_ITEMS));
    }
}
