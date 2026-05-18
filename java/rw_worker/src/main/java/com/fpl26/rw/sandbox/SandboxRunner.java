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
        SandboxMeasurement winner = SandboxComparator.chooseWinner(measurements);
        return new SandboxResult(
            SandboxResult.STATUS_OK,
            winner.candidateId(),
            winner.originalNoop(),
            measurements,
            "",
            "",
            workerCount,
            executionMode,
            parallelCandidateCount
        );
    }

    private static List<SandboxJob> jobsFor(SandboxRequest request) {
        List<SandboxJob> jobs = new ArrayList<>();
        jobs.add(
            new SandboxJob(
                0,
                true,
                SandboxEditPlan.noop("original_noop"),
                SandboxWorker.affectedNetUnion(request.editPlans())
            )
        );
        int order = 1;
        for (SandboxEditPlan plan : request.editPlans()) {
            jobs.add(
                new SandboxJob(
                    order++,
                    false,
                    plan,
                    plan == null || plan.repairScope() == null
                        ? List.of()
                        : plan.repairScope().affectedNetNames()
                )
            );
        }
        return jobs;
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
                job.timingNetNames(),
                job.candidateOrder()
            );
        }
        return worker.runEdit(request.originalDcp(), job.plan(), job.candidateOrder());
    }

    private static SandboxMeasurement jobFailure(SandboxJob job, Throwable exc) {
        long now = System.currentTimeMillis();
        return SandboxMeasurement.failure(
            job.plan() == null || job.plan().candidateId().isEmpty()
                ? "unnamed_sandbox_candidate"
                : job.plan().candidateId(),
            job.candidateOrder(),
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
        List<String> timingNetNames
    ) {
        private SandboxJob {
            timingNetNames = timingNetNames == null ? List.of() : List.copyOf(timingNetNames);
        }
    }
}
