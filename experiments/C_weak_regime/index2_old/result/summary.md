# C_weak_regime/index2 — Same-Protocol Oracle Verification Gate

## Status

`PASS`；gate outcome：`ORACLE_CONFLICT_UNRESOLVED`。只运行冻结的 `N=2^20` / `2^20+1` 与 Default、Fast-Track、FullObservedOracle 三个状态；没有 tuning、NCU、SOTA、dispatch 或 specialized 实现。

## Conflict resolution

- 历史 Oracle provenance：B/index3 E1 的 exact `IPT=8, TPB=512, Vec=2, WARP_REDUCTIONS, LOAD_LDG` tied policy；C/index1 固定 policy set 确实未包含它。历史 discovery speedup 为 `1.033333`。
- `N=2^20` same-protocol Oracle speedup：`1.012677`（AMBG；95% ratio CI `0.997688`–`1.025831`）。
- Fast-Track at `N=2^20`：`0.998467`（AMBG）。
- `N=2^20+1` paired control：Fast-Track `0.999851`（AMBG）；Oracle `0.999851`（AMBG）。这只报告排序差异，不解释其机制。

## Protocol and validity

- 严格执行冻结的 `2 workloads × 3 states` 矩阵：每个 state/round `100` 个 cold/no_batch samples。所有有效 target state 都通过 benchmark 的 post-timed-region correctness validation；未运行 profiler、policy search、external baseline、dispatch 或 specialized path。
- 先完成 `5` 个有效 round。P2 未满足 FAST、aggregate 至少 `1.02`、无反向 valid round 的提前停止条件，故按 decision 扩至 `9` 个有效 round，而没有扩至 `15`。第 4 round 的首次 attempt 被环境规则判为无效并 append-only 保留；retry 有效，最终 correctness 0 unresolved failure。
- 每个有效 round 均先通过 Adaptive Thermal Protocol V2；性能期用 inherited `anchor_guard_v1` 复核。`N=2^20` 的 class 使用 C/index1 per-N A/A envelope；非-Core paired control 只使用 retained global A/A envelope 作 reporting，绝不参与主 gate。

## What the numbers do and do not establish

历史与 same-protocol Oracle geometric-mean 差为 `-0.020656`。Oracle 的 9 个 center paired speedup 范围为 `0.967742`–`1.033333`，包含快慢两个方向；Fast-Track 也有方向冲突。因此结果既不支持“历史 `1.033333×` 在本协议稳定复现”，也不满足 Default 稳定前沿且 Fast-Track 稳定回归的 tuning-resistant confirmation 条件。

`N=2^20+1` control 的三个状态几乎相同，只能说明本轮 relative ordering 与 center 不同；它不能证明 power-of-two、tail、load path 或任何 structural mechanism。FullObservedOracle 仍是历史观测上界，不是 deployable baseline。

## Decision-boundary answer

`N=2^20` 不再以 C/index1 的有限 fixed-policy result 单独代表全观察 CUB policy evidence。下一轮进入 NCU：否；先由网页端 GPT 决定如何处理 unresolved conflict。

所有 speedup、class 和 CI 都是从 append-only NVBench raw timing 的派生分析，非 raw measurement；历史 Oracle 仍不是 deployable baseline。

Canonical raw evidence、thermal telemetry、anchor records、NVBench sidecars、binary hashes 与 dependency identity 位于 `results/experiments/exp_15b9c493f331effa`；本 handoff 仅保留网页端决策所需的 compact summary 和 metrics。
