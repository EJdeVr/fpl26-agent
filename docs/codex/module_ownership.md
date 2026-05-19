# module_ownership.md

## Purpose
This file records stable module responsibilities and ownership boundaries. Each responsibility should be stated exactly once. If two modules appear to own the same concern, that is a design smell unless the split is intentional and explicitly documented here.

This is a pre-implementation ownership map. It defines what each layer is expected to own before any runtime code exists.

## Ownership rules
- The Python control plane owns orchestration and policy, not physical-edit mechanics.
- The Java RapidWright worker owns warm physical state and explicit ECO-style edits, not signoff truth.
- Tcl files are thin Vivado-side helpers and preset wrappers, not a second control plane.
- JSON schemas own boundary contracts, not business logic.
- Config files own thresholds and presets, not hard-coded heuristics in Python or Java.
- Validation owns legality, equivalence, promotion, rollback enforcement, and candidate admission/rejection rules.
- History owns accumulated run memory; it must not become a shadow policy layer.
- Tests own proof of boundary behavior; they must not redefine architecture.

## Top-level ownership map
| Module / path | Owns | Does not own |
|---|---|---|
| `AGENTS.md` | durable repo guidance and non-negotiable repo rules | phase-local execution detail, test matrices, issue logs |
| `docs/codex/README.md` | routing guidance for choosing the smallest relevant repo-memory context | architecture policy, implementation status |
| `docs/codex/repo_map.md` | planned-vs-actual tree and phase alignment status | architecture policy itself |
| `docs/codex/module_ownership.md` | ownership boundaries | live implementation status |
| `docs/codex/dependency_map.md` | risky seams and review-trigger edges | file-by-file planned tree |
| `docs/codex/interface_inventory.md` | boundary contracts and versioned shapes | tactical review notes |
| `docs/codex/invariants_checklist.md` | auditable hard rules | temporary decisions |
| `docs/codex/test_inventory.md` | required coverage by phase and seam | test results |
| `docs/codex/assumptions_ledger.md` | tracked uncertainty and verification plans | settled invariants |
| `docs/codex/open_issues_ledger.md` | unresolved decisions and blockers | resolved design law |
| `docs/setup/` | human-facing local setup and environment conventions | optimizer runtime behavior |
| `docs/sources/` | background/provenance source material | authoritative repo memory or installed-tool truth |
| `README.md` | human-facing overview, setup, qualification summary | durable implementation rules that belong in AGENTS |
| `tools/phase0/` | local setup and repo-readiness checks | optimizer runtime logic or contest invocation |
| `tools/phase7/run_recipe_portfolio_benchmark.py` | P7 full-run benchmark orchestration, scenario/output/report formatting, movement plan/apply tracing, planner-rejection evidence classification, benchmark artifact summaries, and benchmark-local forensic preservation policy | controller behavior, worker mutation semantics, Vivado signoff truth, exact-hash implementation, promotion decisions, or Phase 6 benchmark ownership |
| `benchmarks/public/` | public benchmark metadata and manifest paths | benchmark DCP storage or mutable run outputs |
| `C:\THESIS\fpl26-benchmarks\Input\` | read-only local benchmark inputs outside the repo | optimizer outputs or scratch checkpoints |
| `C:\THESIS\fpl26-benchmarks\Output\` | mutable optimizer output checkpoints outside the repo | original benchmark inputs |
| `C:\THESIS\fpl26-benchmarks\Scratch\` | mutable trial scratch checkpoints outside the repo | original benchmark inputs or promoted official outputs |
| `artifacts/` | generated evidence, logs, and qualification output roots | benchmark DCPs or large checkpoint outputs |
| `configs/` | named thresholds, benchmark overrides, action presets | logic that interprets those values |
| `schemas/` | versioned external and cross-language contracts | algorithmic behavior |
| `src/fpl26_agent/` | Python control plane and runtime orchestration | Java worker internals or Tcl implementation details |
| `java/rw_worker/` | RapidWright-side persistence, feature services, edit services | signoff timing, final legality, policy |
| `tcl/` | bounded Vivado helper entrypoints and presets | orchestration and run state |
| `tests/` | proof that boundaries and behaviors hold | production logic |

## Python control-plane ownership
| Path | Owns | Key boundaries |
|---|---|---|
| `src/fpl26_agent/main.py` | CLI entry point and process start/exit contract | human/API-facing entry |
| `src/fpl26_agent/resources.py` | deterministic single-run resource-plan resolution such as Vivado thread budget from config and OS-visible logical cores | config-to-tool-startup; no scheduler or process-affinity ownership |
| `src/fpl26_agent/config.py` | loading and exposing config values, including P3 feature-extraction bounds/thresholds | YAML→Python contract |
| `src/fpl26_agent/types.py` | shared enums/dataclasses mirrored by schemas and DTOs | Python↔schema, Python↔Java |
| `src/fpl26_agent/controller.py` | top-level control loop, sequencing, stop decisions, and orchestration between tools; P4 owns the validation-noop path, while the explicit-phase general `run_control_loop(...)` dispatches implemented P5/P6/P7 lifecycle recipes including physopt, hybrid selective reroute, clustered replication preplanning, detour movement preplanning, provenance/certificate/movement-proof artifacts, promotion gate, cleanup, and auditable planning/post-plan failure records; phase-specific P5/P6/P7 loops are compatibility delegates only | all major boundaries; highest-risk file |
| `src/fpl26_agent/sessions/vivado_session.py` | lifecycle of the persistent Vivado process and authoritative Tcl invocation | Python↔Tcl↔Vivado |
| `src/fpl26_agent/sessions/rw_worker_client.py` | lifecycle and client contract for the Java RapidWright worker; P3 feature requests require checkpoint identity, feature-extraction config, and Vivado contest critical-path evidence; P7 detour movement plan requests validate source identity, normalized action params, critical-path evidence, and movement-plan response digests | Python↔Java |
| `src/fpl26_agent/sessions/llm_client.py` | bounded OpenRouter client and schema-validated request/response handling | Python↔OpenRouter |
| `src/fpl26_agent/metrics/*` | authoritative timing and legality measurement packaging | Vivado authoritative output only |
| `src/fpl26_agent/features/*` | deterministic compact state extraction and pathology classification | Python↔Java feature contracts |
| `src/fpl26_agent/policy/rules.py` | deterministic first-pass action admission and phase/feature gates | config→policy |
| `src/fpl26_agent/policy/bandit.py` | learned-lite ranking after enough history exists | history→policy |
| `src/fpl26_agent/policy/llm_policy.py` | bounded LLM arbitration logic and gating | policy↔schema↔LLM |
| `src/fpl26_agent/policy/action_catalog.py` | known action metadata, equivalence declarations, and phase implementation status | policy↔recipes↔config |
| `src/fpl26_agent/policy/action_ranker.py` | numerical ranking and tie-breaking | features/history→policy |
| `src/fpl26_agent/recipes/base.py` | common recipe interface | recipe contracts only |
| `src/fpl26_agent/recipes/*` | bounded transforms and recipe-local helper logic | Python↔Java, Python↔Tcl, validation/equivalence |
| `src/fpl26_agent/validation/fast_gate.py` | quick reject path | candidate legality/equiv gate |
| `src/fpl26_agent/validation/promotion_gate.py` | authoritative promotion decision | signoff/equivalence/promotion |
| `src/fpl26_agent/validation/checkpoint_manager.py` | `official_output.dcp` and `scratch_<iteration>.dcp` ownership | filesystem/tool-state boundary |
| `src/fpl26_agent/validation/equivalence.py` | semantic exact-hash checks and dispatch to recipe-certificate validation | validation/equivalence boundary |
| `src/fpl26_agent/validation/recipe_certificates.py` | P5 physical-only certificate validation and P6 clustered-replication certificate validation, including FF-driver boundary-pin completeness, LUT actual pin-map proof, equivalent-driver semantic structural digest proof, and short-cone root/depth/topology/internal-net/clone/property/boundary/input-coverage/placement proof with cloned-root driver binding | validation/equivalence boundary |
| `src/fpl26_agent/history/candidate_store.py` | append-only candidate/equivalence record paths under the P4 artifact convention | policy decisions or promotion decisions |
| `src/fpl26_agent/history/regression_log.py` | compact rejection/no-gain JSONL records for later history consumers | P8 stop rules, learned ranking, or benchmark-specific policy |
| `src/fpl26_agent/history/*` | action memory, candidate memory, regression reasons | history→policy |
| `src/fpl26_agent/utils/*` | low-level shared helpers | no architecture ownership beyond utilities |

## Python feature-module ownership
| Path | Owns | Does not own |
|---|---|---|
| `features/baseline.py` | resource-count packaging, design-scale bucketing, contest metric packaging | worker transport, Vivado queries |
| `features/path_signature.py` | delay-fraction means and repeated critical object counts from normalized path records | raw timing-report parsing |
| `features/fanout.py` | hot fanout net counts and cluster-score aggregation | replication admission or recipe selection |
| `features/detour.py` | detour ratios and path-length inflation metrics | movement planning |
| `features/geometry.py` | spread, clock-region span, hard-block crossing, endpoint mix | donor-site ranking or edit planning |
| `features/congestion.py` | congestion and route-fragility proxy aggregation | Vivado route legality |
| `features/pathology_classifier.py` | deterministic pathology classification from `FeatureSnapshot` plus thresholds | tool access, policy/action ranking |
| `features/snapshot.py` | final P3 `FeatureSnapshot` assembly and schema validation from Vivado metrics plus RW support data | policy/action ranking, recipe execution |

## Python recipe-module ownership
| Path | Owns | Does not own |
|---|---|---|
| `recipes/clustered_replication.py` | P6 clustered-replication params, hard safety cap normalization, plan/request objects, plan/scope digests including zero-replica equivalent-driver plans and bounded short-cone fields with per-cone-cell placement target validation, tamper-checkable plan payload digest helpers, the direct non-controller replication execution harness, and `execute_planned(...)` for controller-supplied plans that applies FF fanout, LUT clone, equivalent-driver rewire, and short-cone certificates without owning lifecycle promotion/restore | Controller loop selection/no-repeat policy, lifecycle promotion/restore, Java primitive internals, final legality/timing signoff |
| `recipes/detour_local_move.py` | P7 detour-move action params, hard caps, cap reason tags, plan/apply/proof contract dataclasses, stable P7 movement digests, movement proof schema validation, direct/planned Python movement attempt orchestration, targeted Vivado route repair calls for declared repair nets, movement proof artifact writing, and direct-harness cleanup after post-apply failures | Java movement planning/apply implementation, controller lifecycle selection/no-repeat policy, promotion, Vivado signoff authority, or replacement for exact logical hash |

## Java RapidWright worker ownership
| Path | Owns | Does not own |
|---|---|---|
| `RwWorkerServer.java` | worker process entry point and exposed local service surface; P6 exposes replication plan/apply contract methods and P7 exposes detour movement plan/apply dispatch through `EditService`; parses shared top-level `timing_context` once per request before dispatch | final legality, policy, DCP ownership, feature extraction, or ECO planning |
| `context/*` | worker-level Vivado timing context DTOs: critical path source, top critical path skeletons, aligned per-net source/sink pins, path metadata, and parser helpers shared by feature extraction, clustered replication, detour movement, and generic sandbox timing | action-specific ranking, sandbox edit semantics, Vivado queries, or RapidWright timing measurement |
| `DcpStore.java` | current loaded RapidWright `Design` ownership and checkpoint metadata | orchestration, canonical optimizer state |
| `FeatureService.java` | P3 worker-side feature subset extraction from an explicitly requested checkpoint, config-backed feature-extraction settings, and shared worker timing context with aligned explicit per-net branch pins | final signoff timing, policy, promotion, recipe planning |
| `EditService.java` | bounded ECO service endpoints; P5 selective-reroute local damage, P6 clustered-replication plan/apply support for FF fanout, LUT clone, equivalent-driver rewire, and bounded multi-cell short-cone clone with Java-side plan-digest recomputation, embedded plan/request agreement checks, source-driver proof, pre-mutation source-net sink recovery, shared region-aware sink partitioning, ECOTools EDIF uniqueness precondition, LUT INIT/actual pin-map/boundary preservation with distinct replica-cell and replica-net response shaping, equivalent-driver exact structural proof, short-cone acyclic topology/internal-net/property/boundary proof with fail-closed boundary-net safety, deterministic planner behavior evidence for short-cone default reachability, post-mutation certificate evidence generation, and recovery reload identity verification; P7 routes bounded detour movement plan/apply requests to `DetourMoveService` | promotion, legality truth, Vivado signoff, controller lifecycle decisions |
| `edit/DetourMoveService.java` | P7 detour movement worker primitive: read-only detour planning, bounded detour apply, source checkpoint identity validation, plan/scope digest validation, feature snapshot evidence validation, impacted-net and repair-scope checks, minimal conservative LUT/FF movement candidate search, empty-site `PlacementSearch` target evidence, fence evidence, rejection diagnostics, RapidWright unroute/place of one planned existing cell, requested candidate DCP write, movement proof response shaping, and source reload recovery after mutation failure | Vivado repair/signoff, exact logical-hash equivalence, promotion, controller lifecycle decisions, policy, or official-output mutation |
| `sandbox/*` | tactic-agnostic RapidWright sandbox operation model and optional final-chooser runner: generic clone/place/connect/disconnect/sink-move/net-create/net-unroute/fanout-cut operation records, per-candidate fresh `Design.readCheckpoint(...)`, declared-net RW route repair, and the single sandbox timing mode `vivado_path_skeleton_delta`. Sandbox timing consumes shared `WorkerTimingContext` path skeletons plus generic `SandboxTimingIntent` edit semantics (`affected/rerouted/moved/burdened` anchors plus optional pin/net remaps), resolves the selected skeletons after apply/repair, and compares paired original no-op/edit measurements. The runner emits explicit skip/inconclusive evidence when optional sandbox timing cannot execute. | FF/LUT/short-cone/equivalent-driver tactic semantics, structural ranking, Vivado signoff, promotion, certificate proof, WNS selection, affected-branch timing proxies, corridor max-path timing, full-design timing fallback on unrelated nets, or shared mutable `Design` ownership |
| `GeometryService.java` | analysis-only critical-path geometry, clock-region, hard-block, fabric-density, congestion, and fragility support features | high-level recipe admission, edit planning, site ranking |
| `TimingGraphService.java` | repeated-object, high-fanout, explicit-branch contest-style node-chain detour, endpoint-only mix, and tile support extraction around Vivado contest paths | signoff, Vivado contest truth, global RapidWright max-delay path selection, global-pin-order branch inference, whole-tree or hop-count detour inflation |
| `CheckpointService.java` | load/write/reload/clone service facade over `DcpStore` | official-output policy |
| `dto/*` | mirrored transport objects | business logic |

## Tcl ownership
| Path | Owns | Does not own |
|---|---|---|
| `contest_clock.tcl` | contest-clock-specific metric queries and bounded top contest-path export with aligned per-net branch source/sink pins | policy, worker detour calculation |
| `fast_gate.tcl` | quick legality/timing checks | orchestration |
| `promotion_gate.tcl` | authoritative promotion-side helper calls | candidate ranking |
| `physopt_presets.tcl` | bounded physopt and later specialist preset wrappers | free-form transform generation |
| `route_repair.tcl` | bounded repair-route wrappers after RW route damage | routing policy logic |

## Config ownership
| File | Owns |
|---|---|
| `configs/default.yaml` | default thresholds, P3 feature-extraction bounds/thresholds, runtime guards, LLM caps |
| `configs/public_benchmarks.yaml` | benchmark-specific overrides and calibration exceptions |
| `configs/action_presets.yaml` | action IDs, discrete preset parameters including current P7 two-net movement repair/impact caps, estimated risk/runtime metadata |

## Schema ownership
| File | Owns |
|---|---|
| `schemas/candidate_result.schema.json` | versioned serialized result contract |
| `schemas/feature_snapshot.schema.json` | versioned compact state-vector contract |
| `schemas/equivalence_result.schema.json` | versioned equivalence verdict contract |
| `schemas/replication_certificate.schema.json` | versioned clustered-replication topology-certificate contract, including seam-5 LUT pin-map, equivalent-driver semantic structural-proof fields, and short-cone root/depth/internal-connectivity/internal-net/clone/property/boundary/input-coverage/placement/root-driver proof fields |
| `schemas/movement_proof.schema.json` | versioned P7 detour physical-move proof artifact contract for audit evidence under exact-hash equivalence |
| `schemas/policy_request.schema.json` | versioned bounded LLM request contract |
| `schemas/policy_response.schema.json` | versioned bounded LLM response contract |

## Test ownership
| Path | Owns |
|---|---|
| `tests/unit/` | pure logic, config, schema, math, and small contract tests |
| `tests/integration/` | real boundary tests across Python/Java/Tcl/Vivado/RW seams |
| `tests/golden/` | stable schema, fingerprint, and representative-result checks |
| `tests/benchmarks/` | benchmark-facing qualification and representative end-to-end runs |

## Ownership anti-patterns
The following are considered drift unless explicitly approved:

- Tcl files accumulating orchestration logic that belongs in Python.
- Java worker code performing signoff or promotion decisions that belong to Vivado-backed validation.
- Python policy directly reading raw timing reports when that should be normalized into compact features or authoritative metric helpers.
- Config files encoding hidden logic through implicit semantics with no matching documentation in `interface_inventory.md`.
- Tests becoming the only place where a boundary contract is discoverable.
