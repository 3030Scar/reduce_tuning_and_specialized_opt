# C_weak_regime/index1 — Oracle-Guided Weak-Regime Discovery

## Status

`PASS`。本轮只完成既有 evidence Oracle audit 与固定 policy diagnostic sweep；没有继续 CUB tuning、运行 NCU、引入 external SOTA 或实现 specialized kernel。

Canonical evidence: `results/experiments/exp_5c14c62bf38fd6e0`。

## Core-11 FullObservedOracle

`FullObservedOracle` 只是不具备部署意义的诊断上界。最大 Oracle gap 位于 `N=1024`：Oracle `1.250000`，Fast-Track `1.160397`，差 `8.960` percentage points，policy `multi.ipt_9.tpb_800.vec_4.warp_reductions.load_ldg__single.ipt_9.tpb_800.vec_4.warp_reductions.load_ldg`。B/index2 discovery 与 B/index3 selection-grade protocol 有细小差别，因此跨阶段 basis-point 差异不作为稳定性能主张。

| N | Official | Fast-Track | FullObservedOracle | Oracle gap vs Fast-Track (pp) | Oracle policy |
|---:|---:|---:|---:|---:|---|
| 256 | 1.000000 | 1.000000 | 1.000000 | 0.000 | `multi.ipt_9.tpb_800.vec_4.warp_reductions.load_ldg__single.ipt_9.tpb_800.vec_4.warp_reductions.load_ldg` |
| 1024 | 1.160397 | 1.160397 | 1.250000 | 8.960 | `multi.ipt_9.tpb_800.vec_4.warp_reductions.load_ldg__single.ipt_9.tpb_800.vec_4.warp_reductions.load_ldg` |
| 4096 | 1.000000 | 1.000000 | 1.000000 | 0.000 | `multi.ipt_9.tpb_800.vec_1.warp_reductions.load_default__single.ipt_9.tpb_800.vec_1.warp_reductions.load_default` |
| 16384 | 1.000000 | 1.000000 | 1.000000 | 0.000 | `multi.ipt_8.tpb_512.vec_2.warp_reductions.load_default__single.ipt_8.tpb_512.vec_2.warp_reductions.load_default` |
| 65536 | 1.000000 | 1.000000 | 1.000000 | 0.000 | `multi.ipt_9.tpb_800.vec_4.warp_reductions.load_default__single.ipt_9.tpb_800.vec_4.warp_reductions.load_default` |
| 262144 | 1.000000 | 1.000000 | 1.000000 | 0.000 | `multi.ipt_8.tpb_512.vec_2.warp_reductions.load_default__single.ipt_8.tpb_512.vec_2.warp_reductions.load_default` |
| 1048576 | 0.974010 | 0.990129 | 1.033333 | 4.320 | `multi.ipt_8.tpb_512.vec_2.warp_reductions.load_ldg__single.ipt_8.tpb_512.vec_2.warp_reductions.load_ldg` |
| 4194304 | 0.993255 | 1.003425 | 1.015451 | 1.203 | `ipt_23.tpb_800.ipv_2` |
| 16777216 | 1.000922 | 1.000922 | 1.013967 | 1.304 | `ipt_15.tpb_832.ipv_1` |
| 67108864 | 1.000141 | 0.998842 | 1.003497 | 0.466 | `ipt_15.tpb_832.ipv_1` |
| 268435456 | 1.002352 | 0.978683 | 1.032082 | 5.340 | `ipt_12.tpb_896.ipv_2` |

## Fixed-policy diagnostic

- Workloads: `26`；去重固定 policies（含 Default）: `7`；`3×50` cold/no_batch。
- `POLICY_SENSITIVE`: `[256, 1024, 4194304, 65535, 1048575, 16777215, 16777217, 4095, 4097, 8192]`。
- `TUNING_RESISTANT_CANDIDATE`: `[1048576]`。
- `ALREADY_GOOD_OR_LOW_PRIORITY`: `[4096, 16384, 65536, 262144, 16777216, 67108864, 268435456, 65537, 1048577, 268435455, 268435457, 512, 2048, 33554432, 134217728]`。
- `N=2^20` 是唯一 tuning-resistant center：Fast-Track 三轮都 regression，而固定 policy Oracle 仍为 `1.0` 附近；`2^20-1` 为 policy-sensitive，`2^20+1` 为 low-priority control，显示 power-of-two 与相邻 tail 的诊断差异。
- Medium 的 Fast-Track/Oracle GM 分别为 `0.998449` / `1.027959`。Large 中没有三轮一致的 stable regression；`7` 个 large workload 为 low priority，唯一非 low-priority large 点是 policy-sensitive 而非 tuning-resistant，因此 large streaming 当前不优先 specialization。
- Medium/Large regression、tail/boundary 和 logical-bandwidth 诊断均在 `metrics.json` per-N summary 中保留；logical bandwidth 只是逻辑诊断量，不是真实 DRAM bandwidth ceiling。
- Tiny-N 使用 `timer_quantization_risk` 单独标记，不能仅凭近似相等 timing 宣称结构性弱点。

## Profiling candidates

- `N=1048576` — stable_policy_regression; Diagnostic Oracle `1.000000`, Fast-Track `0.978048`. 下一轮问题：memory throughput and load efficiency; multi-stage overhead and block scheduling.
- `N=1048577` — paired control for N=1048576 to isolate power-of-two versus tail behavior; Diagnostic Oracle `1.010639`, Fast-Track `1.000000`. 下一轮问题：whether the exact-boundary regression persists at the adjacent tail; load efficiency and multi-stage dispatch differences.

## Direct answers

- Actionable weak regime: `YES`。
- Fast-Track Medium regression 在 `2^20` 得到三轮重确认；Large aggregate 偶有 regression，但没有 workload 在三轮中稳定满足 regression rule。power-of-two `2^20` 与 `2^20±1` 明显不同，下一轮用 `2^20+1` 作 paired control。
- 下一阶段建议：`进入网页端决定的少量 NCU profiling`。
- Alignment fallback: `skipped because actionable profiling candidates were available`。

所有 speedup、Oracle、classification 和 logical bandwidth 都是从保留的 NVBench timing 派生的分析量，不是 raw measurement。Fast-Track policy 仍只称为 B/index3 声明空间内的 best observed policy。
