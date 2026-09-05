# C_weak_regime/index3 — Stage-C Closure: Dispatch Recovery + Conditional Alignment Fallback

## Status

`PASS`。C/index2 已 `PASS`，但 gate 仍为 `ORACLE_CONFLICT_UNRESOLVED`；因此本轮没有重跑 `N=2^20`、没有新增 policy、没有 NCU。canonical analysis：`results/experiments/exp_cf629fe8bd04a482`。

## 2^20 不再是 structural target

历史 FullObservedOracle `1.033333×` 与 C/index2 同协议 `1.012677×` 不一致，后者的 95% ratio interval 为 `[0.997688, 1.025831]`、分类 `AMBG`。这不足以把 `2^20` 写成 tuning-resistant、policy-sensitive confirmed 或 structural weakness；本轮改为补齐 C/index1 遗漏的 deployable-shape dispatch 问题。

## Dispatch recovery

C/index1 没有已有 dispatch artifact；本轮只从其保留的 `26 N × 7 policy × 3 round` same-protocol matrix 重算，GPU measurement/new build/new policy 均为 0。

- Best 2-policy contiguous selector：Core-11 vs Fast-Track GM `1.021895×`，vs Default `1.019231×`，worst `0.928318×`；`N=256..1024 -> Extended_large_best；N=4096..268435456 -> CUB_Default`。
- Best 3-policy selector：Core-11 vs Fast-Track GM `1.026928×`，vs Default `1.024252×`，worst `0.995581×`；`N=256..1024 -> Extended_large_best；N=4096..4096 -> CUB_Default；N=16384..268435456 -> Official_leader`。
- 2-policy 的 `N=65536` aggregated worst 值来自一轮性偏离（round ratios `1.0, 0.8, 1.0`），并非三轮稳定 >1% 回归；排除 `2^10` 后 2-policy Core GM 仍为 `1.016521×`，且 `N=2^18` 对 dispatch 的贡献为正。因此按冻结 gate 优先保留 2-policy，而非 3-policy。

## Timing granularity audit

审计了 C/index2 的 `27` 个成功 `N=2^20` state、`2700` 个 raw NVBench samples：`56` 个 raw timing level，最小正 delta `3.19978426e-08 s`；round summary 只有 `7` 个 level。历史 `1.033333×` 和同协议 `1.012677×` effect 分别约为 `31.7`、`12.3` 个 raw timing step，故 `timing_granularity_status=OK`、`two_p20_precision_limited=false`。

## Conditional alignment fallback

未执行。`material_dispatch_potential=true`，决策规定此时立即 early-stop；所以没有运行 12-state alignment discovery/confirmation，也没有实现 runtime dispatch。

## Final outcome

`DISPATCH_PATH_PREFERRED`：现有 CUB evidence 支持一个简单 2-policy contiguous workload-aware selector 比继续追 `2^20` structural story 更值得投入。下一轮仅建议由网页端 GPT 决定是否做 minimal regime-aware dispatch 的实现与独立验证；本轮到此停止。

所有 GM、speedup、effect-in-steps 与 gate 判定均为对 retained NVBench raw evidence 的派生分析，不是 raw measurement。所用 Fast-Track 仍只是 B/index3 声明搜索空间内的 best observed policy。
