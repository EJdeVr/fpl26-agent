## 2026-06-01 - Prompt 4 final-matrix hold overlay boundary

Prompt 4 rewrites the planner-facing group feature view and keeps it strict: provider
`get_group_features(...)` / `get_most_critical_group_features()` still require
`hold_slack_min_ns` before returning. The extraction-time `final_feature_matrix.json`
is built before provider-level hold-risk overlay runs, so `llm_matrix` uses the same
compact projection but does not require hold slack there yet. Chunk 5 owns final
matrix proof/lifecycle closure.
