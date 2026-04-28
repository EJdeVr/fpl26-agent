# AGENTS.md

## Purpose
This file gives durable, repo-level guidance for implementing and reviewing the FPL 2026 FPGA backend optimizer. It should tell an implementation agent how to work in this repository and which architectural rules may not be violated.

This file is intentionally stable and compact. It is not the place for detailed phase scopes, file-by-file status tracking, interface deltas, test matrices, assumptions, open issues, handoff narratives, or review notes. Those belong under `docs/codex/`.

## Companion repo-memory files
Keep detailed and fast-changing project memory in these artifacts instead of growing this file:

- `docs/codex/repo_map.md` — planned vs actual tree, create/edit phase per path, phase alignment status
- `docs/codex/module_ownership.md` — module responsibilities and ownership boundaries
- `docs/codex/dependency_map.md` — risky seams, dependency edges, and review-trigger boundaries
- `docs/codex/interface_inventory.md` — Python/Java/Tcl/schema/config/filesystem interfaces and versioned contracts
- `docs/codex/invariants_checklist.md` — auditable non-negotiable rules
- `docs/codex/test_inventory.md` — required unit/integration/golden/benchmark coverage by phase
- `docs/codex/assumptions_ledger.md` — explicit working assumptions and how to verify them
- `docs/codex/open_issues_ledger.md` — unresolved issues and decision points
- `docs/codex/phase_briefs/` — phase-specific scope, blocked files, acceptance checks, and prompt boundaries
- `docs/codex/handoffs/` — per-task and per-review handoff notes

If a change belongs naturally in one of those files, put it there instead of expanding `AGENTS.md`.

## Project objective and contest semantics
Build a contest-aligned optimizer for already placed-and-routed UltraScale+ `xcvu3p` DCPs.

The optimizer consumes an implemented input DCP and must produce an output DCP that is:

- functionally equivalent to the input,
- fully routed,
- hold-clean,
- pulse-width-clean,
- faster on the contest clock.

The optimization target is the contest clock only. Do not optimize generic overall WNS as the primary objective. Treat the relevant clock as explicit input, normally `clk_fpl26contest`.

Treat the scored quantity as contest-clock Fmax, not generic “timing met.” The core contest-clock relation is:

- `Fmax = 1000 / (PERIOD - WNS)`

The evaluator validates the last written output DCP at timeout. Therefore the optimizer must keep the best legal candidate mirrored to the official output location immediately after promotion.

## Contest rules that must shape the code
Treat these as hard engineering constraints:

- The submission is invoked by the contest repository entry flow and must read an input DCP and write an improved output DCP.
- Remote LLM access is allowed only through OpenRouter and only via `OPENROUTER_API_KEY`.
- No other remote LLM service is allowed.
- Other than permitted OpenRouter access, no communication with outside services is allowed.
- The output DCP qualifies only if:
  - `report_route_status` shows fully routed with zero routing errors,
  - `report_timing_summary` shows hold and pulse-width requirements met,
  - the output remains functionally equivalent to the input.

If there is any ambiguity between a convenience implementation choice and these rules, the rules win.

## Searchable reference databases
- Use `docs/api_refs/API_INDEX.md` or `docs/api_refs/API_INDEX.json` to find the relevant capability.
- Use `docs/api_refs/CONTRACTS.md` for shared input/output/type/side-effect conventions.
- Before writing tool-facing code, open the relevant Vivado or RapidWright method card and its `Contract` section.
- Search first with patterns like `rg "timing|clock|route|phys_opt" docs/api_refs/vivado` or `rg "Design|SiteInst|BEL|PIP|checkpoint" docs/api_refs/rapidwright`.
- If you find any information to be incorrect, or when you find useful methods not in the api_refs, change the api_refs accordingly

## Durable implementation lessons from the public materials
The public contest materials imply a flow that is:

- local rather than global,
- persistent rather than repeatedly reopening tool state,
- recipe-based rather than inventing transforms online,
- Vivado-validated rather than trusting approximate timing as final truth.

Runtime policy should mostly choose among prepared actions. Candidate generation, legality checks, signoff timing, and unrestricted transform search remain deterministic and tool-driven.

Prefer incremental repair after bounded local edits. Batch compatible local edits before an expensive Vivado roundtrip when that reduces runtime without widening damage. Abandon or escalate tactics that repeatedly fail to improve contest-clock Fmax.

## Expected repository shape
Keep the stable high-level architecture below unless a human explicitly approves an architecture change.

```text
fpl26-agent/
├── pyproject.toml
├── README.md
├── configs/
├── schemas/
├── src/fpl26_agent/
│   ├── sessions/
│   ├── metrics/
│   ├── features/
│   ├── policy/
│   ├── recipes/
│   ├── validation/
│   ├── history/
│   └── utils/
├── java/rw_worker/
├── tcl/
└── tests/
```

Interpretation:

- `configs/` holds defaults, benchmark overrides, and action presets.
- `schemas/` holds versioned JSON schemas for policy, feature snapshots, candidate results, and equivalence results.
- `src/fpl26_agent/` is the Python control plane.
- `java/rw_worker/` is the persistent RapidWright worker.
- `tcl/` holds bounded Tcl entrypoints and preset wrappers for Vivado.
- `tests/` holds unit, integration, golden, and benchmark-facing tests.

Detailed ownership, file-by-file phase plans, and actual-vs-planned drift belong in `docs/codex/repo_map.md`.

## Contest integration principle
The optimizer must fit into the contest repository’s invocation flow rather than requiring a custom orchestration environment. Benchmark-scale differences matter; small, medium, large, and huge designs should not all trigger the same action policy.

External setup details such as benchmark download commands, machine-local paths, or shell conventions belong in setup documentation or phase briefs, not here.

## Architectural thesis
The system is a persistent local-ECO engine, not a broad search tool and not an open-ended agentic runtime.

Core split:

- **Python control plane** orchestrates run state, policy, validation, logging, and promotion logic.
- **Persistent Java RapidWright worker** handles fast physical analysis, geometry-aware candidate generation, approximate ranking support, local edit planning/application, and checkpoint rewrites.
- **Persistent Vivado session** is the only legality and signoff oracle. It owns authoritative contest-clock timing, incremental repair, route completeness checks, hold checks, pulse-width checks, and final promotion truth.
- **LLM runtime policy**, when eventually enabled, is a bounded selector over a fixed action library. It is never allowed to invent unrestricted Tcl, arbitrary ECOs, or replace deterministic measurement and validation.

## Development surface vs target runtime
Phase 0 setup is Windows-native, but runtime code must remain portable to the contest runtime environment. Do not bake Windows-only assumptions into optimizer runtime logic, path handling, subprocess behavior, or file conventions.

## Phase 0 path policy
Use one path universe for setup and agent work: native Windows paths, native Windows Vivado, and PowerShell. WSL2 may be used later for shell ergonomics only; it is not the baseline.

Keep immutable benchmark inputs outside the repo. For this workspace, the path policy is:

- repo: `C:\THESIS\fpl26-agent\`
- read-only benchmark inputs: `C:\THESIS\fpl26-benchmarks\Input\`
- optimizer outputs: `C:\THESIS\fpl26-benchmarks\Output\`
- scratch checkpoints: `C:\THESIS\fpl26-benchmarks\Scratch\`

Do not store large/binary benchmark DCPs inside the repo. Do not scan the full benchmark tree unless a task explicitly requires it; use `benchmarks/public/manifest.yaml` and direct paths instead. Runtime code must never mutate original inputs, must keep `official_output.dcp` in the configured output area, and must keep trial `scratch_<iteration>.dcp` files in the configured scratch area.

## Non-negotiable constraints
These are architectural rules, not style preferences.

1. **Strict phase order**
   - Work remains phase-oriented.
   - Do not pull later-phase runtime behavior forward unless an approved phase brief explicitly permits it.
   - Do not widen scope by convenience.

2. **Deterministic infrastructure before runtime model policy**
   - Measurement, checkpoint management, legality checks, schemas, feature extraction, rules, and validation come before online model policy.
   - Before Phase 9 there is no online LLM usage.

3. **Persistent-session discipline**
   - Vivado and RapidWright are intended to stay warm for the run.
   - Repeated cold starts are correctness fallbacks, not the normal control path.
   - Any restart path must preserve deterministic reload semantics from an explicit checkpoint path.

4. **Canonical checkpoint ownership and rollback**
   - At startup, canonicalize the accepted input checkpoint to `official_output.dcp`.
   - Load that exact `official_output.dcp` into both Vivado and RapidWright as the starting best state.
   - `official_output.dcp` is the authoritative best legal checkpoint on disk.
   - Each iteration starts from `scratch_<iteration>.dcp` cloned from `official_output.dcp`.
   - RapidWright edits only the scratch clone.
   - Vivado repairs and validates only the scratch clone.
   - On rejection, discard or quarantine scratch and reload `official_output.dcp` in both engines.
   - On promotion, overwrite `official_output.dcp` with the promoted scratch, record the promoted metrics, and reload that checkpoint in both engines.

5. **Immediate promotion semantics**
   - The contest validates the last written output file at timeout.
   - Every new best legal candidate must therefore be mirrored to the official output path immediately.

6. **Equivalence is a hard gate**
   - Improvement without equivalence is still failure.
   - Every recipe must declare its equivalence class before entering the action catalog.
   - Physical-only actions must prove no logical-netlist change.
   - Topology-changing actions must emit a recipe-local equivalence certificate and pass the equivalence gate before promotion.

7. **Schema-first modularity**
   - All cross-language boundaries must be schema-backed and versioned.
   - This includes Python↔Java, Python↔Tcl, policy request/response, candidate results, and equivalence results.
   - When a dataclass changes, update the matching schema, DTO mirror, and boundary tests in the same phase.

8. **Config-governed policy**
   - Heuristic thresholds belong in config, not hidden code.
   - Benchmark-specific overrides belong in `configs/public_benchmarks.yaml`, not code branches.
   - Terms such as *moderate*, *strong*, *weak*, or *near zero* are invalid unless backed by named config keys.
   - Active threshold values must be logged in the run record.

9. **Contest-semantic alignment**
   - Optimize the contest clock, not generic overall WNS.
   - Favor local post-route ECO tactics over broad reimplementation.
   - Keep the best legal checkpoint continuously available.
   - Do not spend model calls on work deterministic APIs already perform cheaply and reliably.

10. **RapidWright/Vivado truth hierarchy is fixed**
    - RapidWright is for fast analysis, geometry, ranking support, local candidate generation, selective unplace/move/unroute, clustered replication planning, and batched edits.
    - RapidWright timing or RWRoute output may help localization and ranking but are not signoff truth.
    - Vivado alone owns authoritative timing, legality, hold, pulse-width, and final promotion decisions.

11. **Bounded runtime LLM role**
    - No online LLM before Phase 9.
    - After Phase 9, the LLM may only choose among schema-listed actions and presets.
    - The LLM is allowed only after deterministic rules and cheap sweeps are exhausted or the top actions are genuinely close.
    - LLM output must be schema-validated and guarded on time, budget, and action whitelist.
    - The LLM must never emit unrestricted Tcl, arbitrary ECO plans, or free-form action spaces.

12. **Stop rules and anti-thrashing discipline**
    - Do not spend the hour on repeated near-identical failed heavy actions.
    - Avoid broad search branches without explicit abandonment criteria.
    - Prefer a few high-leverage local actions with logged reasons for retry, fallback, or abandonment.

13. **Design-scale conservatism**
    - Full or near-full reimplementation is not the default strategy.
    - Localized ECO surgery, batching, and selective repair are the norm.
    - Be especially conservative on the largest designs.

14. **Specialist recipe guardrails**
    - `clockopt.once` is a specialist wrapper, not a general early-phase action.
    - `clockopt.once` is not available for policy admission before Phase 10 even if the enum exists earlier.
    - Tightened-clock bootstrap must restore the original constraint state before final promotion.

15. **No unconstrained late expansion**
    - Do not add unconstrained action families late in the project.
    - Do not rewrite stable architecture once module contracts are established.

## Measurement and validation guidance
Treat measurement as a first-class subsystem.

- Query contest-clock timing authoritatively and explicitly.
- Do not assume the top line of a generic timing summary is the contest answer on multi-clock designs.
- Keep separate fast-gate and promotion-gate logic.
- Fast gate rejects obvious failures quickly: illegality, unrouted design, hold regression, pulse-width regression, equivalence failure, or no-gain candidates.
- Promotion gate is authoritative and conservative.
- Always log enough data to explain why a candidate was rejected, promoted, or abandoned.

## Repo-memory maintenance rules
`AGENTS.md` is not the execution log. Keep it stable. Update the repo-memory files when the following happens.

### Always update after a bounded seam that changes repo truth
Update the affected `docs/codex/` files in the same seam whenever code, interfaces, or project memory changed materially.

Minimum rule:
- if code changed but the relevant repo-memory artifact is now stale, the seam is not complete.

### Update rules by artifact
- Update `docs/codex/repo_map.md` when:
  - a new file or directory is created,
  - a planned file appears,
  - a file is renamed, moved, or deleted,
  - a file becomes phase-misaligned relative to the plan.
- Update `docs/codex/module_ownership.md` when:
  - a module responsibility changes,
  - ownership shifts across directories or layers,
  - a new stable module or subsystem appears.
- Update `docs/codex/dependency_map.md` when:
  - a new risky seam appears,
  - a new cross-language boundary is introduced,
  - rollback, equivalence, validation, or external-tool coupling changes.
- Update `docs/codex/interface_inventory.md` when:
  - a dataclass, schema, DTO, Tcl contract, config schema, or filesystem contract changes,
  - a new boundary interface is introduced,
  - a versioned contract changes shape or semantics.
- Update `docs/codex/invariants_checklist.md` when:
  - a durable repo invariant is added, clarified, split, or retired,
  - a prior ambiguity in a non-negotiable rule is resolved.
- Update `docs/codex/test_inventory.md` when:
  - a phase introduces new required coverage,
  - a new failure mode requires a new test class,
  - benchmark qualification scope changes.
- Update `docs/codex/assumptions_ledger.md` when:
  - work proceeds on a documented assumption,
  - an assumption is confirmed, disproved, narrowed, or replaced,
  - a temporary working assumption is needed to proceed safely.
- Update `docs/codex/open_issues_ledger.md` when:
  - a new unresolved issue or decision point appears,
  - an old issue is resolved, deferred, or invalidated.

### Handoffs and review notes
Create or update a handoff note under `docs/codex/handoffs/` when:

- a bounded seam ends,
- work stops before the phase is complete,
- a review thread finds actionable issues,
- a branch is abandoned and a smaller retry is needed,
- a human checkpoint needs a concise state summary.

A handoff note should capture:
- scope completed,
- files changed,
- commands/tests run,
- observed external-tool facts,
- accepted and rejected outcomes,
- open risks,
- the next smallest bounded task.

### Phase briefs
Do not invent or rewrite phase briefs casually.

Create the missing phase brief under `docs/codex/phase_briefs/` before starting implementation for a phase if it does not already exist.

Update a phase brief only when:
- the approved phase boundary changes,
- the allowed or blocked file list changes,
- the acceptance checks change,
- a human explicitly approves a resequencing or scope correction.

Do not let ad hoc code changes silently redefine the phase brief.

## Default operating model
Default repo workflow:

- one fresh git worktree per phase,
- one primary mutable implementation thread per worktree,
- separate read-only review only for high-risk seams,
- one human checkpoint at phase exit.

## When to split or resequence work
If a patch crosses multiple language, tool, or schema boundaries, or grows beyond one clean interface seam, stop and split by seam rather than continuing as one large patch.

Codex should propose seams. It should not silently fan out the project structure or open parallel mutable work on its own.

## Review and QA rule
Use separate read-only review plus human review for cross-language, schema, external-tool, checkpoint, equivalence, runtime-LLM, or late specialist-recipe boundary changes.

## Required pre-task context
Do not rely on `AGENTS.md` alone when the task depends on phase status, recent boundary decisions, unresolved issues, or prior review findings.

Before touching code, load the smallest repo-native context bundle that fully covers the task. As a default minimum, consult:

- the current phase brief,
- `docs/codex/invariants_checklist.md`,
- the relevant slice of `docs/codex/repo_map.md`,
- the relevant slice of `docs/codex/interface_inventory.md`,
- the last relevant handoff note,
- the exact files in scope,
- the exact tests to run.

If a required handoff or phase brief does not exist yet, create the missing artifact before implementation begins.

## Bounded-seam exit rule
Every bounded seam must end with all three of the following:

- the exact tests appropriate to the touched boundary have been run,
- the relevant `docs/codex/` memory artifacts and any required handoff note have been updated,
- the seam is committed as a coherent checkpoint.

Do not leave code changed while handoff notes, repo memory, or verification records still describe the old state.
