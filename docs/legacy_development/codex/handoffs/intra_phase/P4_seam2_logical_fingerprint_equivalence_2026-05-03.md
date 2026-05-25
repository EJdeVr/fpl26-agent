# P4 seam 2 handoff: logical fingerprint and equivalence engine

## Scope completed
- Implemented `EXACT_LOGICAL_HASH` equivalence for physical-only actions using Vivado logical EDIF export from explicit before/after DCP paths.
- Added EDIF-token canonicalization and `logical-edif-sha256:<sha256>` comparison with raw/canonical EDIF and comparison JSON evidence artifacts.
- Added fail-closed `RECIPE_CERTIFICATE` handling for P4: missing, malformed, and parseable certificates all reject with stable reason codes until P6 owns certificate validation.
- Added a bounded `VivadoSession.write_logical_edif(...)` wrapper around `open_checkpoint` plus `write_edif -force -security_mode all`.
- QA hardening: `VivadoSession.write_logical_edif(...)` now catches `close_design`, `open_checkpoint`, and `write_edif` failures in Tcl, requires a bounded success record in Python, and raises `VivadoSessionError` on error/missing success records.
- QA hardening: `build_logical_fingerprint(...)` now removes expected raw/canonical EDIF targets before export and raises `LogicalFingerprintError` if export fails or writes nothing, preventing stale `.logical.edn` evidence from producing a false hash match.
- QA hardening: `compare_exact_logical_hash(...)` now pre-cleans all expected before/after raw/canonical EDIF targets before either export, so a failed before export cannot leave stale unattempted after evidence in the artifact directory.
- Updated repo memory and local API references for the resolved logical fingerprint method.

## Files changed
- `src/fpl26_agent/validation/equivalence.py`
- `src/fpl26_agent/sessions/vivado_session.py`
- `tests/unit/test_equivalence.py`
- `docs/codex/repo_map.md`
- `docs/codex/dependency_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
- `docs/codex/assumptions_ledger.md`
- `docs/codex/open_issues_ledger.md`
- `docs/api_refs/API_INDEX.md`
- `docs/api_refs/API_INDEX.json`
- `docs/api_refs/vivado/capability_inventory.md`
- `docs/api_refs/vivado/session_and_checkpointing.md`

## Commands and tests run
- `$env:PYTHONPATH='src'; python -m py_compile src\fpl26_agent\validation\equivalence.py src\fpl26_agent\sessions\vivado_session.py tests\unit\test_equivalence.py` -> passed.
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_equivalence` -> 13 tests passed.
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_equivalence tests.golden.test_candidate_result_schema` -> 18 tests passed.
- `$env:PYTHONPATH='src'; python -m unittest discover tests\unit` -> 140 tests passed.
- `$env:PYTHONPATH='src'; python -m unittest discover tests\golden` -> 14 tests passed.
- `python -m json.tool docs\api_refs\API_INDEX.json > $null` -> passed.
- QA hardening rerun: `$env:PYTHONPATH='src'; python -m py_compile src\fpl26_agent\validation\equivalence.py src\fpl26_agent\sessions\vivado_session.py tests\unit\test_equivalence.py tests\unit\test_vivado_session.py` -> passed.
- QA hardening rerun: `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_equivalence tests.unit.test_vivado_session` -> 25 tests passed.
- QA hardening rerun: `$env:PYTHONPATH='src'; python -m unittest discover tests\unit` -> 146 tests passed.
- QA hardening rerun: `$env:PYTHONPATH='src'; python -m unittest discover tests\golden` -> 14 tests passed.
- QA hardening rerun: `$env:PYTHONPATH='src'; python -m py_compile src\fpl26_agent\validation\equivalence.py tests\unit\test_equivalence.py` -> passed.
- QA hardening rerun: `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_equivalence` -> 16 tests passed.
- QA hardening rerun: `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_equivalence tests.unit.test_vivado_session` -> 26 tests passed.
- QA hardening rerun: `$env:PYTHONPATH='src'; python -m unittest discover tests\unit` -> 147 tests passed.
- QA hardening rerun: `$env:PYTHONPATH='src'; python -m unittest discover tests\golden` -> 14 tests passed.

## Observed facts
- The chosen fingerprint method hashes Vivado-exported logical EDIF content, not DCP bytes or timing/route reports.
- EDIF export success is explicit; a missing `FPL26_LOGICAL_EDIF ... status=ok` line is treated as a tool failure.
- Pre-existing raw/canonical fingerprint files are deleted before export, so export failure or no-output behavior cannot reuse stale evidence.
- Before/after raw/canonical fingerprint paths are also pre-cleaned as a set before an exact-hash comparison begins, so early before-export failure does not leave stale after-side debug artifacts.
- Canonicalization removes EDIF writer `status` metadata and normalizes whitespace/line endings outside quoted EDIF strings while preserving quoted logical values such as INIT strings.
- Evidence artifacts are intended for the P4 seam 1 equivalence artifact root, typically `artifacts/equivalence/<benchmark_id>/<run_id>/`.
- Python `TemporaryDirectory` produced inaccessible root-level `tmp*` directories in this Windows sandbox; the new unit tests create normal repo-local directories under `tests/unit/work/` and clean them up.

## Open risks
- The method depends on Vivado `write_edif` being deterministic for the same logical netlist. Unit tests cover canonicalization and mismatch behavior through a fake exporter; a future real-tool smoke can confirm installed-version behavior on public DCPs.
- Several inaccessible root-level `tmp*` directories from the initial failed test run remain in the worktree. PowerShell `Remove-Item -Recurse -Force`, an escalated retry, and `takeown` did not remove them because the current user lacks access/administrator ownership.
- Promotion-gate integration is still future P4 seam 3 work; this seam does not promote, rollback, or execute recipes.

## Next smallest bounded task
- P4 seam 3: implement fast gate, promotion metrics, and promotion gate using the concrete equivalence engine and proving every rejection rolls both engines back to `official_output.dcp`.
