# assumptions_ledger.md

## Purpose
This file tracks working assumptions that are useful enough to proceed with implementation planning but are not yet fully nailed down as immutable repo rules. Each entry states what is assumed, why it is currently acceptable, how it should be verified, and what changes if it turns out to be wrong.

Documented contest facts and approved architectural rules belong in `invariants_checklist.md`, not here. This file is for uncertainty that still matters.

## Status vocabulary
- **working** — acceptable planning assumption for now
- **confirm early** — should be verified in the first relevant phase
- **defer** — real issue, but later phases own the exact answer
- **resolved elsewhere** — now an invariant or a fixed documented decision

## Assumptions
| ID | Status | Assumption | Why it is acceptable now | Verify / resolve by |
|---|---|---|---|---|
| A01 | resolved elsewhere | The contest clock name is normally `clk_fpl26contest` on official benchmarks. | P1 seam 2 verified the configured clock path against the read-only `vexriscv_re-place_2025.1.dcp` public benchmark. | Keep the clock name configurable through CLI/config. |
| A02 | working | The optimizer entry point will receive enough information to determine input/output DCP paths and a benchmark ID or equivalent run identifier. | The architecture requires these concepts, but the exact CLI surface is not fixed yet. | Resolve in P1 CLI contract and README. |
| A03 | resolved elsewhere | The exact local transport used between Python and the Java RapidWright worker can be chosen later as long as it is persistent, local, and testable. | P2 seam 1 chose line-delimited JSON over stdin/stdout of a persistent local Java subprocess. | `interface_inventory.md`, `RWWorkerClient`, `RwWorkerServer.java`, `tests/integration/test_rw_worker_lifecycle.py` |
| A04 | resolved elsewhere | A stable checkpoint fingerprint method can be defined that is sufficient to prove both engines reloaded the same checkpoint after rollback/promotion. | P2 seam 3 uses `{path, byte_count, sha256}` over the checkpoint file and verifies RW reload responses against disk identity. | `interface_inventory.md`, `CheckpointManager.reload_engines`, checkpoint-manager tests |
| A05 | resolved elsewhere | Exact logical-netlist fingerprinting is feasible for physical-only equivalence checks without introducing unacceptable runtime overhead. | P4 seam 2 fixed the method as Vivado `write_edif -force -security_mode all` from explicit DCP paths plus Python EDIF-token canonicalization and `logical-edif-sha256:<sha256>` comparison, with raw/canonical EDIF evidence artifacts. | `validation/equivalence.py`, `VivadoSession.write_logical_edif`, `interface_inventory.md`, `tests/unit/test_equivalence.py` |
| A06 | resolved elsewhere | The structured certificate format for topology-changing equivalence can remain unspecified until clustered replication work starts. | P6 seam 1 fixes `schemas/replication_certificate.schema.json` and a validator/dispatch path for clustered-replication certificates before either replication action is executable. | `schemas/replication_certificate.schema.json`, `validation/recipe_certificates.py`, `validation/equivalence.py`, replication certificate tests |
| A07 | working | The current repo-memory pack is the normal Codex context after Phase 0, and the PDFs should not be reloaded into ordinary implementation prompts except to resolve genuine ambiguity. | This is central to token discipline and is explicitly supported by the Codex realization manual. | Reconfirm once phase briefs and handoff flow exist. |
| A08 | working | Native Windows is the primary implementation surface, but runtime code must remain portable to the contest runtime environment. | This matches the realization manual and avoids mixing setup choices into runtime contracts. | Verify through Phase 0/1 setup documentation and portability checks. |
| A09 | resolved elsewhere | Original benchmark inputs remain read-only under `C:\THESIS\fpl26-benchmarks\Input\`; mutable output/checkpoint artifacts belong under `C:\THESIS\fpl26-benchmarks\Output\` and `C:\THESIS\fpl26-benchmarks\Scratch\`. | Phase 0 now records the convention in setup docs, `AGENTS.md`, and the benchmark manifest. | `AGENTS.md`, `docs/setup/phase0_windows.md`, `benchmarks/public/manifest.yaml` |
| A10 | resolved elsewhere | Public benchmark scale categories can be mapped into the `small` / `medium` / `large` / `huge` design-scale enum without changing the enum names. | P3 seam 3 fixed deterministic bucketing as `small < 50k`, `medium < 200k`, `large < 750k`, and `huge >= 750k` using `lut_count + ff_count`. | `features/baseline.py`, `interface_inventory.md`, feature-module tests |
| A11 | resolved elsewhere | Repo-local evidence roots are `artifacts/env/`, `artifacts/logs/`, `artifacts/runs/`, `artifacts/equivalence/`, and `artifacts/qualification/`; large checkpoint outputs use the sibling benchmark `Output` and `Scratch` roots. | This gives setup checks and future agents stable destinations without committing generated evidence or benchmark binaries. | `.gitignore`, `docs/setup/phase0_windows.md` |
| A12 | resolved | The placeable-site database and geometry JSONs are heuristic aids for movement/ranking, not authoritative legality sources. | P7 detour planning/apply docs and source tests now record that FeatureSnapshot/RapidWright geometry are planner evidence only: target legality is revalidated through `PlacementSearch.belLocalPlacementQualityEvidence(...)`, movement proof is not a promotion substitute, and exact logical hash plus Vivado route/hold/pulse/timing signoff remain final authority. | `interface_inventory.md`, `dependency_map.md`, `repo_map.md`, `tests/unit/test_worker_feature_source.py` |
| A13 | working | RWRoute and the RapidWright timing model will be treated as ranking/localization aids only, not final timing truth. | This is directly aligned with the strategy and timing-model documents. | Keep as planning assumption until fully codified in P1/P4 invariants and tests. |
| A14 | confirm early | The controller will be able to log enough “observed external-tool facts” for handoff/review without storing giant raw logs in normal prompts. | Token discipline depends on summarized tool facts rather than pasted logs. | Resolve in P1 logging helpers and handoff conventions. |
| A15 | defer | The exact naming convention for handoff files can remain open for now because handoffs are created during bounded work. Phase briefs are human-authored and must not be created or filled by Codex. | Keeps implementation agents from inventing scope docs while preserving room to define handoff naming later. | Resolve handoff naming before the first handoff is required. |
| A16 | resolved elsewhere | `clockopt.once` may appear in enums/schemas before it is policy-admitted, provided its phase gating is explicit everywhere else. | P4 seam 4 action-catalog rules keep `clockopt.once` visible but non-executable with reason `clockopt_blocked_until_p10` before P10. | `policy/action_catalog.py`, `policy/rules.py`, `interface_inventory.md`, policy action tests |

| A17 | defer | P3 baseline snapshot wiring derives `benchmark_id` as `Path(input_dcp).stem`. | The user explicitly approved keeping the minimal `controller.py` P3 snapshot wiring, and benchmark override/ID infrastructure is out of scope for this QA hardening pass. | Resolve explicit benchmark-ID/override behavior in the later phase that owns contest integration or public benchmark overrides. |
| A18 | resolved elsewhere | P3 worker feature support values are real extractor-backed support data rather than whole-design synthetic proxy formulas. | The corrective hardening pass now uses Vivado-exported contest critical paths, aligned explicit per-net branch pins, and Vivado path net/logic delay split as the authoritative critical-path population, with RapidWright limited to official contest-style node-chain detour for the Vivado contest source/sink branch, endpoint/cell tiles, clock regions, repeated critical objects, and real fabric/site resources. Tcl export errors instead of compacting unresolved branch pins, parser/client/worker checks reject branch-count mismatches, missing contest-path evidence is a hard worker/client error rather than an all-zero snapshot, and `critical_path_source` must be `vivado_contest_paths`. | `contest_clock.tcl`, `TimingGraphService.java`, `GeometryService.java`, worker feature tests, captured-output parser coverage, parser-to-worker real-worker extraction, opt-in live Vivado smoke, and `interface_inventory.md` |

## Assumptions that should become invariants once confirmed
These items should move out of this ledger once implemented and tested:
- checkpoint fingerprint/reload proof method
- chosen Python↔Java transport

## Update rules
Update this ledger when:
- a working assumption is confirmed, disproved, narrowed, or replaced,
- a new temporary assumption is needed to proceed safely,
- a prior uncertainty becomes a hard invariant or a resolved issue.
