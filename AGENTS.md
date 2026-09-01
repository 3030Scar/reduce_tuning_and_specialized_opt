# Project Rules

1. Read `docs/` and the current `experiments/**/decision.md` before changing code.
2. Never modify `third_party/` unless the current decision explicitly authorizes an experimental patch.
3. Do not run the next experimental stage without a new `decision.md`.
4. Preserve raw evidence; never overwrite a previous run or failed attempt.
5. Do not silently change workload, protocol, or search-space definitions.
6. Describe a tuned policy only as the best observed policy within its declared search space, never as a global or theoretical optimum; independently confirmed per-workload / exact-N dispatch is explicitly allowed.
7. Keep profiler timing separate from NVBench timing.
8. Treat speedups and other derived values as analysis, not raw measurements.
9. Every experiment must emit Markdown/JSON/TXT summaries readable by the web GPT.
10. If blocked, preserve the evidence and report the blocker instead of changing the research semantics.
11. Keep `third_party/cccl` pinned and clean.
12. In P0, do not run full tuning, select a weak regime/SOTA, or implement a specialized kernel.
13. Do not discard a real positive result because the same policy regresses on another workload; select a confirmed policy per workload or fall back to CUB Default.
14. The portability claim applies to the autotuning/selection/dispatch method, not to the current GPU's exact policy map.
