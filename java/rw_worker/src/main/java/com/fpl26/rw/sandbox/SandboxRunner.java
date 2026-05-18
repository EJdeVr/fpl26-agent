package com.fpl26.rw.sandbox;

import java.util.ArrayList;
import java.util.List;

public final class SandboxRunner {
    public SandboxResult run(SandboxRequest request) {
        if (request == null || request.originalDcp() == null) {
            return SandboxResult.failed(
                "java.lang.IllegalArgumentException",
                "sandbox request requires original DCP"
            );
        }
        if (request.workerCount() != 1) {
            return SandboxResult.failed(
                "java.lang.UnsupportedOperationException",
                "generic sandbox initial runner supports worker_count=1 only"
            );
        }
        SandboxWorker worker = new SandboxWorker();
        List<SandboxMeasurement> measurements = new ArrayList<>();
        measurements.add(
            worker.measureOriginal(
                request.originalDcp(),
                SandboxWorker.affectedNetUnion(request.editPlans())
            )
        );
        for (SandboxEditPlan plan : request.editPlans()) {
            measurements.add(worker.runEdit(request.originalDcp(), plan));
        }
        SandboxMeasurement winner = SandboxComparator.chooseWinner(measurements);
        return new SandboxResult(
            SandboxResult.STATUS_OK,
            winner.candidateId(),
            winner.originalNoop(),
            measurements,
            "",
            ""
        );
    }
}
