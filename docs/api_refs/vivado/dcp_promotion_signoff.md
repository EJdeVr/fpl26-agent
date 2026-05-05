# DCP Promotion Signoff

## Purpose
Define the Vivado-side promotion gate that decides whether a candidate can replace the current best checkpoint.

## Required promotion checks
- Contest-clock setup timing on the original scoring constraint
- Fully routed status
- Zero routing errors
- Clean hold
- Clean pulse width
- No blocking DRC damage

## Verified command set
- `report_timing_summary`
- `report_timing`
- `report_route_status -boolean_check <check_name>`
- `report_drc`
- `get_drc_violations`
- `report_pulse_width`
- `write_checkpoint` for candidate archival/save operations

## Recommended promotion sequence
1. Establish the candidate design in Vivado:
   - Default path-based flow: open the candidate DCP.
   - P5.5+ lifecycle-proven flow: if the lifecycle coordinator proves the current Vivado design is the saved candidate for the explicit candidate path and identity, keep the current design resident and do not reopen.
2. Ensure the original contest clock period is restored.
3. Run route-status and DRC gate.
4. Run hold and pulse-width gate.
5. Run contest-clock setup timing extraction.
6. If all gates pass and contest-clock score improves, promote through the project checkpoint owner:
   - Lifecycle-proven flow: `CheckpointLifecycle.promote_saved_candidate(...)` copies the already-saved candidate to `official_output.dcp`, verifies file identity, keeps Vivado resident on the promoted design, and reloads RapidWright if it missed the Vivado-side mutation.
   - Path-based fallback: `CheckpointManager.promote(...)` owns the official overwrite and required engine reload/reconciliation.
7. Log the acceptance reason or rejection reason.

## Minimum logged fields
- candidate DCP path
- baseline promoted DCP path used for comparison
- contest clock name
- contest period
- contest worst slack
- derived contest Fmax
- fully-routed pass/fail
- route-error pass/fail
- DRC violation count
- hold pass/fail
- pulse-width pass/fail
- rejection reason enum or text

## Rejection reasons worth standardizing
- `route_not_clean`
- `drc_not_clean`
- `hold_not_clean`
- `pulse_width_not_clean`
- `contest_clock_not_improved`
- `command_failed`

## Caveats
- Broader whole-design timing summaries are useful context, but they are secondary to the contest-clock objective.
- A candidate that improves generic WNS but hurts the contest clock should be rejected.
- Promotion should be based on a freshly reopened candidate if there is any doubt about current in-memory state contamination.
- Loaded-current signoff is allowed only with P5.5+ lifecycle proof that the current Vivado design is the saved candidate. Missing, stale, or incomplete proof must fall back to path-based reopen.
- Vivado `write_checkpoint` may save a candidate DCP, but P5.5 official-output promotion is a checkpoint lifecycle/manager operation, not a direct Vivado-session write to the durable best path.

## Sources
- AMD UG835, `report_timing_summary`, `report_route_status`, `report_drc`, `report_pulse_width`, `write_checkpoint`
- AMD UG906, final timing validation guidance
