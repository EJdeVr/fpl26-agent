# P6 Occupied-Site BEL Legality Handoff

## Context
- Started from clean git status at `71502e0` (`Soften name-only source suspicion`).
- Prior placement search was governed by `only_use_empty_sites`, so medium planning discarded partially occupied SLICE sites even when the target BEL was free.
- Goal: allow medium to consider occupied sites only with deterministic BEL/site-wire/control-set proof, while keeping small conservative and preserving all apply, certificate, Vivado, route, hold, pulse, and equivalence gates.

## Code Changes
- `PlacementSearch`
  - Added `placementTargetHasLegalBelSiteWireProof(...)` and `placementTargetLegalityRejectionReason(...)`.
  - Target evidence now carries:
    - `target_bel_free` / `target_bel_free_proof`
    - `occupied_site_legality_status`
    - `placement_legality_model`, `placement_legality_status`, and `placement_legality_rejection_reason`
    - `required_site_wires_available` plus per-pin `required_site_wire_evidence`
    - `ff_control_set_compatible` plus per-control `ff_control_set_evidence`
    - `empty_site_preferred`, `occupied_site_allowed_by_policy`, and boundary-route proof hook fields
  - Legal occupied-site admission requires target BEL free, policy allowing occupied sites, no existing placed-cell conflict, required BEL pin/site wires free or already on the same boundary/control net, and FF control-set compatibility.
  - Empty sites keep a placement-quality advantage through the occupancy term before lexicographic placement key tie-breaks.
- Apply/pre-apply guards
  - FF controlled clone, LUT clone, and short-cone clone apply/precondition paths now use the shared placement legality rejection reason before `createAndPlaceCell(...)`.
  - RapidWright placement/create calls remain in place; the proof does not bypass RW legality behavior.
- Scoring/evidence
  - FF/LUT/short-cone scoring emits `placement_boundary_route_proof_clean` based on the existing tactic boundary proof.
  - Candidate placement target maps continue to carry the full BEL-local quality and legality evidence.
- Config
  - `replicate.clustered.medium` now sets `only_use_empty_sites: false`.
  - `replicate.clustered.small` remains `only_use_empty_sites: true`.

## Verification
- Requested unit slice:
  - `python -m pytest tests/unit/test_action_presets.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py -q`
  - Result: `182 passed, 47 subtests passed`.
- Direct Java compile:
  - Discovered RapidWright jar with `fpl26_agent.config.discover_rapidwright_jar()`.
  - Compiled `java/rw_worker/src/main/java/**/*.java` to `java/rw_worker/build/classes/java/main` with direct `javac`.
  - Sandboxed compile hit the known RapidWright jar access-denied teardown diagnostic; outside-sandbox direct compile passed cleanly after final edits.
- `git diff --check` passed, with only CRLF conversion warnings.

## Notes
- Occupied BELs are still rejected.
- Occupied sites are rejected in small mode by preset policy.
- Boundary planners remain the hard source of route-proof admission for FF/LUT/short-cone; placement evidence records the target-local proof and scoring records whether the tactic boundary proof was clean.
- No certificate, apply, Vivado signoff, route, hold, pulse, or equivalence gate was weakened.
