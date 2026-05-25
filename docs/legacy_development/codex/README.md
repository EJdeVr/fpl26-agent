# Codex Repo Memory Routing Map

## Purpose
This directory is the repo-memory pack for implementation agents. It is meant to be searched and sampled, not loaded end-to-end for every task.

Use this file first when deciding which memory artifacts are relevant. Then open only the smallest set that covers the task.

## Fast Start
For most implementation tasks, start with:

1. The current human-authored phase brief in `docs/codex/phase_briefs/`
2. `invariants_checklist.md`
3. The relevant rows or sections of `repo_map.md`
4. The relevant boundary section of `interface_inventory.md`
5. `open_issues_ledger.md` if the work touches an unresolved decision

For tool-facing code, also search `docs/api_refs/API_INDEX.md` and open the relevant method card before writing code.

## Minimum Context By Task Type
| Task type | Minimum context to open | Add when needed |
|---|---|---|
| Phase implementation | Current detailed `phase_briefs/P*.md`, `invariants_checklist.md`, relevant `repo_map.md` rows | `interface_inventory.md`, `dependency_map.md`, `test_inventory.md`, latest handoff |
| New runtime file or directory | `repo_map.md`, current detailed phase brief, `module_ownership.md` | `dependency_map.md` if it creates or changes a risky seam |
| Python/Java/Tcl boundary work | `interface_inventory.md`, `dependency_map.md`, current detailed phase brief | `docs/api_refs/API_INDEX.md`, relevant method cards, `test_inventory.md` |
| Schema, DTO, or dataclass change | `interface_inventory.md`, `dependency_map.md`, `test_inventory.md` | `repo_map.md` if files are created or moved |
| Checkpoint, rollback, promotion, or equivalence work | `invariants_checklist.md`, `interface_inventory.md`, `dependency_map.md`, current detailed phase brief | `open_issues_ledger.md`, `test_inventory.md`, relevant api refs |
| Config or policy thresholds | `interface_inventory.md`, `module_ownership.md`, current detailed phase brief | `assumptions_ledger.md`, `open_issues_ledger.md`, `test_inventory.md` |
| Test planning or test updates | `test_inventory.md`, current detailed phase brief, relevant interface/dependency section | `repo_map.md` if adding test files |
| Review or risk assessment | `dependency_map.md`, `invariants_checklist.md`, relevant changed files | `interface_inventory.md`, `open_issues_ledger.md`, latest handoff |
| Handoff or resume | Latest relevant `handoffs/` note, current detailed phase brief, `open_issues_ledger.md` | Relevant memory artifact named by the handoff |
| Background API lookup | `docs/api_refs/API_INDEX.md` or `API_INDEX.json` | `docs/api_refs/CONTRACTS.md`, topical page, method card |

## File Roles
| File | Use it for | Avoid using it for |
|---|---|---|
| `repo_map.md` | Planned-vs-actual tree, phase alignment, create/edit phase | Detailed interface semantics |
| `module_ownership.md` | Which module owns a responsibility | Live task status |
| `dependency_map.md` | Risky seams, review triggers, split boundaries | File inventory |
| `interface_inventory.md` | Stable contracts across Python, Java, Tcl, schemas, config, filesystem | Tactical task notes |
| `invariants_checklist.md` | Non-negotiable rules and audit checks | Temporary assumptions |
| `test_inventory.md` | Required coverage by phase and seam | Test results logs |
| `assumptions_ledger.md` | Unverified assumptions and how to confirm them | Settled architecture law |
| `open_issues_ledger.md` | Unresolved decisions that should not be settled accidentally | Long explanations of resolved decisions |
| `phase_briefs/` | Phase scope, allowed files, blocked work, acceptance checks | Cross-phase architecture rewrites |
| `handoffs/` | State transfer after bounded seams, reviews, pauses, or resumes | Permanent architecture rules |

## Search Patterns
Prefer `rg` searches over reading everything:

```powershell
rg -n "official_output|scratch_|promotion|rollback" docs/codex
rg -n "ActionId|CandidateResult|FeatureSnapshot|schema" docs/codex
rg -n "Vivado|Tcl|report_route_status|contest clock" docs/codex docs/api_refs
rg -n "RapidWright|DTO|worker|Design.readCheckpoint" docs/codex docs/api_refs
rg -n "open|blocked|phase-owned|needs human choice" docs/codex/open_issues_ledger.md
```

## Usage Rules
- Do not treat every file in this directory as mandatory context.
- Do not let a placeholder phase brief define scope; only detailed briefs are actionable.
- Do not create missing phase briefs or fill skeletal phase-brief placeholders; those are human-authored.
- If a task changes repo truth, update the affected memory artifact in the same bounded seam.
- If code and memory disagree, stop and resolve the mismatch before continuing.
- If a decision is still listed as open, do not silently settle it through implementation convenience.
