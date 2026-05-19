package com.fpl26.rw.sandbox;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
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
         * The sandbox timing model uses one fixed Vivado critical-path
         * ensemble for every candidate. That makes the original design's
         * no-op timing a shared baseline, not a per-candidate overlay. The
         * no-op is still submitted as a normal job so it participates in the
         * same bounded worker pool as the edit measurements.
         */
        List<SandboxJob> jobs = new ArrayList<>();
        int order = 0;
        jobs.add(
            new SandboxJob(
                order++,
                true,
                SandboxEditPlan.noop("original_noop", sharedNoopTimingIntent(request)),
                ""
            )
        );
        for (SandboxEditPlan plan : request.editPlans()) {
            if (plan == null) {
                continue;
            }
            jobs.add(
                new SandboxJob(
                    order++,
                    false,
                    plan,
                    plan.candidateId()
                )
            );
        }
        return jobs;
    }

    private static SandboxTimingIntent sharedNoopTimingIntent(SandboxRequest request) {
        if (request == null || request.timingContext() == null) {
            return SandboxTimingIntent.empty();
        }
        return new SandboxTimingIntent(
            request.timingContext().criticalPaths(),
            List.of(),
            List.of(),
            List.of(),
            List.of(),
            List.of(),
            List.of(),
            List.of(),
            List.of(),
            List.of(),
            List.of()
        );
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
                job.comparisonGroupId()
            );
        }
        return worker.runEdit(
            request.originalDcp(),
            job.plan(),
            job.candidateOrder(),
            job.comparisonGroupId()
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
