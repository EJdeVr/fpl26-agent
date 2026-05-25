## Notes
Track stage and commit after every prompt for a clean working tree and a coherent checkpoint

## Implementation deviations

- Prompt 5 group_path generation uses `timing_startpoint_pin` as the generated Vivado `group_path -from` pin when Vivado rejects `first_data_source_pin` as a valid path startpoint. The fallback is necessary because the real Prompt 5 smoke on `vexriscv_re-place_2025.1` showed `group_path -from <register Q>` fails with Vivado `Constraints 18-513` ("contains no valid startpoints"), while the canonical selector still keeps `first_data_source_pin` for data-branch identity and stable hashing.

## Other LLM written notes
Any benchmark involving vivado has to be requested to run outside of the sandbox, otherwise it wont start
