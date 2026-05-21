package com.fpl26.rw.sandbox;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

public final class SandboxRunner {
    private static final String EXECUTION_MODE_SERIAL = "single_worker";
    private static final String EXECUTION_MODE_PARALLEL = "bounded_thread_pool";

    public SandboxResult run(SandboxRequest request) {
        if (request == null || request.originalDcp() == null) {
            return SandboxResult.failed(
                "java.lang.IllegalArgumentException",
                "sandbox request requires original DCP"
            );
        }
        List<SandboxJob> jobs = jobsFor(request);
        int workerCount = Math.min(Math.max(1, request.workerCount()), Math.max(1, jobs.size()));
        String executionMode = workerCount > 1 ? EXECUTION_MODE_PARALLEL : EXECUTION_MODE_SERIAL;
        int parallelCandidateCount = workerCount > 1 ? jobs.size() : 0;
        List<SandboxMeasurement> measurements = workerCount == 1
            ? runSerial(request, jobs)
            : runParallel(request, jobs, workerCount);
        measurements.sort(
            Comparator
                .comparingInt(SandboxMeasurement::candidateOrder)
                .thenComparing(SandboxMeasurement::candidateId)
        );
        SandboxComparator.Decision decision = SandboxComparator.chooseWinner(measurements);
        return new SandboxResult(
            decision.status(),
            decision.selectedCandidateId(),
            decision.originalNoopWon(),
            measurements,
            "",
            "",
            workerCount,
            executionMode,
            parallelCandidateCount,
            request.timingContext().criticalPathCount(),
            request.timingContext().criticalPathIndices(),
            decision.decisionKind(),
            decision.decisionReason(),
            decision.decisionMessage(),
            decision.noopWorstRwDelayPs(),
            decision.editWorstRwDelayPs(),
            decision.sandboxDeltaPs()
        );
    }

    private static List<SandboxJob> jobsFor(SandboxRequest request) {
        /*
         * The sandbox score is the worst RapidWright delay over bounded
         * full-path probes. Semantic affected-branch seeds are collected from
         * the whole edit batch so the shared no-op and every edit see the same
         * global edit intent; repair-scope audit seeds remain candidate-local
         * and are added by the worker after apply/repair.
         */
        List<SandboxJob> jobs = new ArrayList<>();
        SandboxTimingIntent sharedIntent = sharedBatchTimingIntent(request);
        List<SandboxAffectedBranchSeed> sharedAffectedBranchSeeds =
            sharedBatchAffectedBranchSeeds(request);
        int order = 0;
        jobs.add(
            new SandboxJob(
                order++,
                true,
                SandboxEditPlan.noop("original_noop", sharedIntent)
                    .withAffectedBranchSeeds(sharedAffectedBranchSeeds),
                ""
            )
        );
        for (SandboxEditPlan plan : request.editPlans()) {
            if (plan == null) {
                continue;
            }
            SandboxEditPlan sharedPlan = plan
                .withTimingIntent(mergeBatchTimingIntent(sharedIntent, plan.timingIntent()))
                .withAffectedBranchSeeds(
                    mergeBatchAffectedBranchSeeds(
                        sharedAffectedBranchSeeds,
                        plan.affectedBranchSeeds()
                    )
                );
            jobs.add(
                new SandboxJob(
                    order++,
                    false,
                    sharedPlan,
                    plan.candidateId()
                )
            );
        }
        return jobs;
    }

    private static SandboxTimingIntent sharedBatchTimingIntent(SandboxRequest request) {
        if (request == null || request.timingContext() == null) {
            return SandboxTimingIntent.empty();
        }
        LinkedHashSet<String> affectedNetNames = new LinkedHashSet<>();
        LinkedHashSet<String> reroutedNetNames = new LinkedHashSet<>();
        LinkedHashSet<String> movedCellNames = new LinkedHashSet<>();
        LinkedHashSet<String> movedPinNames = new LinkedHashSet<>();
        LinkedHashSet<String> movedSinkPinNames = new LinkedHashSet<>();
        LinkedHashSet<String> burdenedExistingNetNames = new LinkedHashSet<>();
        LinkedHashSet<String> boundaryNetNames = new LinkedHashSet<>();
        LinkedHashSet<BurdenProbePath> burdenProbePaths = new LinkedHashSet<>();
        LinkedHashSet<String> burdenProbeSinkPinNames = new LinkedHashSet<>();
        for (SandboxEditPlan plan : request.editPlans()) {
            SandboxTimingIntent intent = plan == null ? null : plan.timingIntent();
            if (intent == null) {
                continue;
            }
            /*
             * These are existing comparable structures: they exist in the
             * original no-op design and in every edit copy. Created replica
             * nets are intentionally not part of the shared burden ensemble.
             */
            addAll(affectedNetNames, intent.affectedNetNames());
            addAll(reroutedNetNames, intent.reroutedNetNames());
            addAll(burdenedExistingNetNames, intent.burdenedExistingNetNames());
            addAll(boundaryNetNames, intent.boundaryNetNames());
            addAll(movedCellNames, intent.movedCellNames());
            addAll(movedPinNames, intent.movedPinNames());
            addAll(movedSinkPinNames, intent.movedSinkPinNames());
            addAllBurdenProbePaths(burdenProbePaths, intent.burdenProbePaths());
            addAll(burdenProbeSinkPinNames, intent.burdenProbeSinkPinNames());
        }
        return new SandboxTimingIntent(
            request.timingContext().criticalPaths(),
            List.copyOf(affectedNetNames),
            List.copyOf(reroutedNetNames),
            List.copyOf(movedCellNames),
            List.copyOf(movedPinNames),
            List.copyOf(movedSinkPinNames),
            List.of(),
            List.copyOf(burdenedExistingNetNames),
            List.copyOf(boundaryNetNames),
            List.copyOf(burdenProbePaths),
            List.copyOf(burdenProbeSinkPinNames),
            List.of(),
            List.of()
        );
    }

    private static SandboxTimingIntent mergeBatchTimingIntent(
        SandboxTimingIntent sharedIntent,
        SandboxTimingIntent editIntent
    ) {
        SandboxTimingIntent shared = sharedIntent == null
            ? SandboxTimingIntent.empty()
            : sharedIntent;
        SandboxTimingIntent edit = editIntent == null
            ? SandboxTimingIntent.empty()
            : editIntent;
        return new SandboxTimingIntent(
            shared.criticalPaths(),
            union(shared.affectedNetNames(), edit.affectedNetNames()),
            union(shared.reroutedNetNames(), edit.reroutedNetNames()),
            union(shared.movedCellNames(), edit.movedCellNames()),
            union(shared.movedPinNames(), edit.movedPinNames()),
            union(shared.movedSinkPinNames(), edit.movedSinkPinNames()),
            edit.createdOrDestinationNetNames(),
            union(shared.burdenedExistingNetNames(), edit.burdenedExistingNetNames()),
            union(shared.boundaryNetNames(), edit.boundaryNetNames()),
            unionBurdenProbePaths(shared.burdenProbePaths(), edit.burdenProbePaths()),
            union(shared.burdenProbeSinkPinNames(), edit.burdenProbeSinkPinNames()),
            edit.pathPinRemaps(),
            edit.netRemaps()
        );
    }

    private static List<SandboxAffectedBranchSeed> sharedBatchAffectedBranchSeeds(
        SandboxRequest request
    ) {
        LinkedHashSet<String> seen = new LinkedHashSet<>();
        List<SandboxAffectedBranchSeed> seeds = new ArrayList<>();
        if (request == null) {
            return List.of();
        }
        for (SandboxEditPlan plan : request.editPlans()) {
            if (plan == null) {
                continue;
            }
            addAllAffectedBranchSeeds(seeds, seen, plan.affectedBranchSeeds());
        }
        return List.copyOf(seeds);
    }

    private static List<SandboxAffectedBranchSeed> mergeBatchAffectedBranchSeeds(
        Collection<SandboxAffectedBranchSeed> sharedSeeds,
        Collection<SandboxAffectedBranchSeed> editSeeds
    ) {
        LinkedHashSet<String> seen = new LinkedHashSet<>();
        List<SandboxAffectedBranchSeed> seeds = new ArrayList<>();
        addAllAffectedBranchSeeds(seeds, seen, sharedSeeds);
        addAllAffectedBranchSeeds(seeds, seen, editSeeds);
        return List.copyOf(seeds);
    }

    private static List<String> union(Collection<String> left, Collection<String> right) {
        LinkedHashSet<String> values = new LinkedHashSet<>();
        addAll(values, left);
        addAll(values, right);
        return List.copyOf(values);
    }

    private static List<BurdenProbePath> unionBurdenProbePaths(
        Collection<BurdenProbePath> left,
        Collection<BurdenProbePath> right
    ) {
        LinkedHashSet<BurdenProbePath> values = new LinkedHashSet<>();
        addAllBurdenProbePaths(values, left);
        addAllBurdenProbePaths(values, right);
        return List.copyOf(values);
    }

    private static void addAll(Set<String> target, Collection<String> values) {
        if (target == null || values == null) {
            return;
        }
        for (String value : values) {
            if (value != null && !value.isEmpty()) {
                target.add(value);
            }
        }
    }

    private static void addAllBurdenProbePaths(
        Set<BurdenProbePath> target,
        Collection<BurdenProbePath> values
    ) {
        if (target == null || values == null) {
            return;
        }
        for (BurdenProbePath value : values) {
            if (
                value != null
                    && !value.sourcePinName().isEmpty()
                    && !value.sinkPinName().isEmpty()
            ) {
                target.add(value);
            }
        }
    }

    private static void addAllAffectedBranchSeeds(
        List<SandboxAffectedBranchSeed> target,
        Set<String> seen,
        Collection<SandboxAffectedBranchSeed> values
    ) {
        if (target == null || seen == null || values == null) {
            return;
        }
        for (SandboxAffectedBranchSeed value : values) {
            if (value != null && seen.add(value.stableKey())) {
                target.add(value);
            }
        }
    }

    private static List<SandboxMeasurement> runSerial(
        SandboxRequest request,
        List<SandboxJob> jobs
    ) {
        List<SandboxMeasurement> measurements = new ArrayList<>();
        SandboxWorker worker = new SandboxWorker();
        for (SandboxJob job : jobs) {
            measurements.add(runJob(worker, request, job));
        }
        return measurements;
    }

    private static List<SandboxMeasurement> runParallel(
        SandboxRequest request,
        List<SandboxJob> jobs,
        int workerCount
    ) {
        ExecutorService executor = Executors.newFixedThreadPool(workerCount);
        try {
            List<Future<SandboxMeasurement>> futures = new ArrayList<>();
            for (SandboxJob job : jobs) {
                futures.add(
                    executor.submit(() -> runJob(new SandboxWorker(), request, job))
                );
            }
            List<SandboxMeasurement> measurements = new ArrayList<>();
            for (int index = 0; index < futures.size(); index++) {
                SandboxJob job = jobs.get(index);
                try {
                    measurements.add(futures.get(index).get());
                } catch (InterruptedException exc) {
                    Thread.currentThread().interrupt();
                    measurements.add(jobFailure(job, exc));
                } catch (ExecutionException exc) {
                    Throwable cause = exc.getCause() == null ? exc : exc.getCause();
                    measurements.add(jobFailure(job, cause));
                }
            }
            return measurements;
        } finally {
            executor.shutdownNow();
        }
    }

    private static SandboxMeasurement runJob(
        SandboxWorker worker,
        SandboxRequest request,
        SandboxJob job
    ) {
        if (job.originalNoop()) {
            return worker.measureOriginal(
                request.originalDcp(),
                job.plan(),
                job.candidateOrder(),
                job.comparisonGroupId(),
                request.probeBudget()
            );
        }
        return worker.runEdit(
            request.originalDcp(),
            job.plan(),
            job.candidateOrder(),
            job.comparisonGroupId(),
            request.probeBudget()
        );
    }

    private static SandboxMeasurement jobFailure(SandboxJob job, Throwable exc) {
        long now = System.currentTimeMillis();
        return SandboxMeasurement.failure(
            job.plan() == null || job.plan().candidateId().isEmpty()
                ? "unnamed_sandbox_candidate"
                : job.plan().candidateId(),
            job.candidateOrder(),
            job.comparisonGroupId(),
            job.originalNoop(),
            "infrastructure_exception",
            exc.getClass().getName(),
            exc.getMessage() == null ? "" : exc.getMessage(),
            now,
            now,
            0L
        );
    }

    private record SandboxJob(
        int candidateOrder,
        boolean originalNoop,
        SandboxEditPlan plan,
        String comparisonGroupId
    ) {
        private SandboxJob {
            comparisonGroupId = comparisonGroupId == null ? "" : comparisonGroupId;
        }
    }
}
