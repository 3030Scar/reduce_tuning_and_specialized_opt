# C_weak_regime/index6 result

## Direct answers

1. Final Selector V2 后不存在可行动的 weak regime：`PRIMARY_V1_FINAL_NO_ACTIONABLE_PROFILING_TARGET`。
2. Primary profiling target: `None`；secondary targets: `[]`。
3. 因此没有 workload 可在当前证据下以 structural weak-regime 名义进入 NCU。
4. `N=65536` 的 index8 -2.47% residual 在最小确认中为 `CONFIRMED_SELECTOR_POSITIVE`；它不能支持结构性 target。
5. `N=4194304` 的 index8 -0.93% residual 在最小确认中为 `CONFIRMED_SELECTOR_POSITIVE`；历史 C1 同时将其标为 policy-sensitive。
6. historical `N=2^20` 仍为 `ORACLE_CONFLICT_UNRESOLVED` historical diagnostic；Selector V2 没有新异常，故不升级为 target。
7. `N=1024` 保留为 strong positive optimization control；B/index5 已独立确认 real dispatch +25.00%。
8. 不推荐以 weak-regime driven 依据进入 `D_profile_sota`。网页端可另行决定：收口 Primary V1、版本化扩展 workload semantics，或仅以机制研究目的主动 exploratory profiling。

## Validity and scope

- No new policy search, candidate generation, Selector V2 map change, Nsight Compute, external SOTA, or specialized kernel was run.
- Targeted confirmation covered only N=65536 and N=4194304, with the complete frozen three-implementation group. FP32 SUM V1 correctness unresolved failures: `0`.
- All ratios and intervals are derived analysis over append-only NVBench timings. Canonical raw artifacts remain in `results/experiments`; this handoff intentionally contains no raw copies.
