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
15. Workload-aware dispatch is per exact workload: for every known N, select the fastest valid, independently confirmed policy observed at that N from Default, Best Single Global, retained candidates, and new per-N candidates. A policy's global score or regression at another N must never disqualify it at the current N.
16. CUB Default is a candidate and the fallback for unknown, unsearched, or unconfirmed N; use it for a known N only when no tuned candidate is faster there. Best Single Global is likewise a per-N candidate, not a universal replacement requirement.
17. Do not impose a uniform material-gain threshold on valid per-N optimization. Positive signals enter finalists; only the small finalist set receives final confirmation. Historical global, contiguous-range, structural-weak-regime, and profiling gates apply only to their labelled historical objectives unless a current decision explicitly reuses them.
