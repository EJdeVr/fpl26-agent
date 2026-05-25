# AGENTS.md

## Purpose

This file is the durable operating contract for agents working on `fpl26-agent`. It should stay compact, current, and architecture-focused. Detailed historical development notes live under `docs/legacy_development/`; do not treat them as current runtime truth.

## Project Objective

Build a contest-aligned optimizer for already placed-and-routed UltraScale+ `xcvu3p` DCPs.

The optimizer consumes an implemented input DCP and must produce an output DCP that is:

- functionally equivalent to the input,
- fully routed,
- hold-clean,
- pulse-width-clean,
- faster on the contest clock.

The optimization target is the contest clock only. Treat the relevant clock as explicit input, normally `clk_fpl26contest`. Do not optimize generic overall WNS as the primary objective.

The scored quantity is contest-clock Fmax:

```text
Fmax = 1000 / (PERIOD - WNS)
```

The evaluator validates the last written output DCP at timeout. Therefore every accepted improvement must be mirrored to the official output checkpoint immediately after promotion.

## Current Architecture

The Python runtime loop is the control plane. The primary loop is `fpl26_agent.runtime.loop.run_optimizer_loop(...)`.

Core split:

- Python runtime owns run context, measurement, planning, action dispatch, checkpoint/tool-state coordination, candidate records, and promotion orchestration.
- Vivado remains the signoff, timing, legality, repair, hold, pulse-width, and promotion oracle.
- The RapidWright worker remains the physical analysis and local edit helper. RapidWright evidence can guide or generate candidates, but it is not signoff truth.
- Planners choose only bounded registered actions.
- `ActionRegistry` is the source of allowed action IDs, parameter schemas, tool contracts, equivalence modes, and executable action objects.
- The promotion gate is the only path to durable official output.

Future LLM policy plugs into `planning.ActionPlanner`. No live LLM client is implemented now.

## Required Docs

Use these current docs for live architecture:

- `README.md` - project overview, current CLI/benchmark entry points, repository shape, and quick commands.
- `docs/architecture.md` - system split across runtime, planners, actions, recipes, Vivado, RapidWright, validation, and artifacts.
- `docs/runtime_loop.md` - exact control-loop shape, measurement flow, planner/action dispatch, promotion handling, and result model.
- `docs/action_registry.md` - allowed action metadata, parameter schemas, executable action objects, and how to add actions without changing the loop.
- `docs/planning.md` - planner interfaces, null/scripted planners, compatibility policy notes, and future LLM integration boundary.
- `docs/benchmarking.md` - general benchmark harness, manifests, fake vs real smoke runs, required outputs, and DCP retention controls.
- `docs/testing.md` - compile/test commands, real-tool testing expectations, and rewrite/delete policy for old tests.
- `docs/artifacts.md` - checkpoint ownership, candidate evidence, benchmark output layout, cleanup defaults, and artifact retention rules.
- `docs/codex/README.md` - routing note explaining that `docs/codex` is no longer the active development-memory tree.

Keep these docs tidy and edited in place. Do not append random change logs or loose notes at the bottom. Update `runtime_loop.md` when control flow, promotion, measurement, or tool-state behavior changes; `action_registry.md` when actions, schemas, tool contracts, or executable action wiring changes; `planning.md` when planner interfaces or decision semantics change; `benchmarking.md` when benchmark manifests, flags, outputs, or DCP retention behavior changes; `testing.md` when test commands, markers, or rewrite/delete policy changes; and `artifacts.md` when checkpoint, candidate, evidence, or cleanup behavior changes. Update `architecture.md` for cross-cutting structure changes and `README.md` for user-facing commands or repo shape changes.

Preserved historical material is under `docs/legacy_development/`. Do not edit `docs/legacy*` unless explicitly asked. Do not use legacy docs as current API truth without verifying against code.

Do not edit `docs/api_refs/` or `docs/sources/` during ordinary runtime documentation cleanup unless the task specifically asks for API-reference or source-material maintenance.

## Contest Rules

Treat these as hard constraints:

- The submission must read an input DCP and write an improved output DCP.
- Remote LLM access is allowed only through OpenRouter and only via `OPENROUTER_API_KEY`.
- No other remote LLM service is allowed.
- Other than permitted OpenRouter access, no communication with outside services is allowed.
- The output DCP qualifies only if route status is clean, hold and pulse-width checks pass, and the output remains functionally equivalent to the input.

If convenience conflicts with these rules, the rules win.

## Runtime Invariants

### Persistent Sessions

Vivado and RapidWright are intended to stay warm for a run. Repeated cold starts are correctness fallbacks, not the normal path. Any restart path must reload from an explicit checkpoint path.

### Checkpoint Ownership

- Original benchmark inputs are read-only sources.
- `official_output.dcp` is the durable contest-facing best checkpoint.
- Scratch checkpoints are candidates until promoted.
- Low-level Vivado and RapidWright load methods remain literal: `open_checkpoint(...)` and `reload_from(...)` must not silently skip because two files have the same bytes.
- On rejection, restore every dirty or stale required engine before discarding candidate files.
- On promotion, overwrite `official_output.dcp`, verify identity, record promoted metrics, mark current engines clean when valid, and reload only engines that missed the promoted mutation or are stale.

### Promotion Authority

Only `validation.promotion_gate.run_promotion_gate(...)` may promote a candidate. Actions and recipes may write candidates, but they must not make them durable directly.

Promotion requires:

- fast legality gate pass,
- contest-clock Fmax improvement,
- declared equivalence pass,
- successful candidate/evidence persistence,
- synchronized tool state.

Improvement without equivalence is failure. Equivalence without contest-clock gain is not a promoted optimization.

### Planner Boundaries

A planner may return `stop`, `invalid`, or a registered action choice. It must never emit:

- arbitrary Tcl,
- arbitrary RapidWright edit scripts,
- direct checkpoint mutations,
- action IDs not in `ActionRegistry`,
- params that bypass the action schema.

Runtime mutation must flow through executable action objects and deterministic recipes.

### Schema And Config Discipline

Cross-boundary data should remain structured and versioned. This includes Python to Java, Python to Tcl, planner decisions, feature snapshots, candidate records, and equivalence results.

Heuristic thresholds belong in config, not hidden branches. Benchmark-specific overrides belong in config files, not action code.

### Modular Code Boundaries

Keep code easy to extend by preserving clear ownership boundaries. Adding a recipe, planner, feature field, benchmark behavior, validation check, or tool call should normally require edits in one owning module plus its tests/docs, not scattered branches across the loop. Prefer stable interfaces between runtime, planning, actions, recipes, measurement, sessions, validation, and artifacts. Do not add action-specific logic to `runtime.loop` when it belongs in an `Action` or recipe; do not make planners know tool internals; do not make benchmark code become production control flow. If a change needs many cross-cutting edits, first introduce or refine the boundary object/protocol that should own that interaction.

## Tooling And Historical Directories

`tools/benchmark/` is the current general control-loop benchmark harness. It must pass after restructuring seams.

`tools/phase6` and `tools/phase7` are historical. Do not edit them for current runtime cleanup.

Generated DCPs, scratch checkpoints, worker build output, benchmark output runs, and temporary tool directories must not be committed.

## Testing Expectations

For code changes, run the focused tests for the touched boundary and then the relevant broad suite:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
python -m pytest tests\unit tests\golden -q
python -m pytest tests\integration -q
```

For benchmark-sensitive changes, also run:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run
```

Benchmark flags agents should know:

- `--manifest <yaml>`: preferred scenario definition path.
- `--dry-run`: parse scenarios and write artifacts without Vivado/RapidWright.
- `--runtime loop|compat`: use production loop directly or manifest-compatibility adapter.
- `--planner scripted|null|current-policy`: choose scripted smoke, no-action, or compatibility label.
- `--scenarios <ids>`: comma-separated scenario/action IDs such as `physopt.runtime`.
- `--filter <text>` and `--max-dcps N`: select small smoke DCPs.
- `--max-iterations N`: bound loop iterations.
- `--benchmarks-root`, `--output-dir`, `--work-dir`: control input discovery and output/work locations.
- `--compile-worker auto|always|never`: control Java worker compilation.
- `--save-output-dcp` and `--save-scratch-dcps`: retain bulky DCPs; by default benchmark DCP bundles are deleted after evidence is recorded.
- `--include-output-dcps`: include generated Output/Scratch DCPs in discovery; normally leave off.
- `--vivado-command-timeout-sec`: temporary smoke override for Vivado command timeout.
- `--records` and `--summary`: optional aggregate JSON/Markdown output paths.

When Vivado, Java/RapidWright, and benchmark DCPs are available, run light real smokes outside restrictive sandboxes:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter amd_mini-isp_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1
```

If real tools or DCPs are unavailable, report that as an environment blocker. Do not claim real-tool proof from dry runs or skipped tests.

## Test Maintenance Policy

Rewrite tests that protect permanent behavior:

- runtime loop,
- action registry,
- planner validation,
- measurement,
- checkpoint and tool state,
- promotion, rejection, and rollback,
- equivalence,
- feature snapshots,
- config/resources,
- Vivado/RapidWright protocols,
- benchmark artifacts.

Delete tests only when they preserve removed development wording, historical source shape, or obsolete wrapper names. Do not broad-skip failures to get a green run.

## Working Rules For Agents

- Read the current docs and code before changing behavior.
- Prefer `rg` and targeted file reads.
- Keep edits scoped to the requested seam.
- Preserve user changes in the worktree.
- Use `apply_patch` for manual edits.
- Do not touch `docs/legacy*`, `docs/api_refs`, `docs/sources`, `tools/phase6`, or `tools/phase7` unless explicitly requested.
- For real benchmark runs in this workspace, request outside-sandbox execution each time so Vivado and Java can start.
- End bounded seams with tests, documentation updates, and a coherent git checkpoint when the task calls for an implementation checkpoint.
