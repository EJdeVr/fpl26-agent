# LLM Implementation Deviations

## Prompt 8 Live Smoke Command Shape

Prompt 8 suggests using `tools/benchmark/benchmark_manifest.example.yaml` with
`--planner llm-manual`. The current example manifest defines fixed
`null`, `boundary`, and `scripted` scenarios and does not contain an LLM policy
scenario, so the manifest-owned scenario planners would not prove that the LLM
chooses the action. For the live LLM proof, use the CLI-selected policy
scenario instead:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner llm-manual --scenarios policy --filter vexriscv_re-place_2025.1 --max-dcps 1 --max-iterations 1 --compile-worker always
```

This preserves the intended proof path: `LlmPlanner` gathers compact boundary
features, the manual backend returns strict JSON, `ActionGateway` validates the
selected action, and the runtime loop executes the registered action.
