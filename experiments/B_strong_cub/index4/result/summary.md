# B_strong_cub/index4 result

## Status

`PASS`（实验协议完成；优化 outcome 见第 13 项）。Blockers: `none`.

1. **可复用历史 evidence 与旧目标偏差**：B/index2 Official pass1/pass2、B/index3 E1/E2/Pass-Aware/selection、C/index1 FullObservedOracle 与 C/index2 exact Oracle evidence 均作为候选来源复用。旧流程主要围绕单一 global policy / structural gate；本轮不删除历史事实，只把 primary objective 改为 exact per-N selection。
2. **Official 1044 完整性**：`official_1044_complete=True`，pass1 `1044/1044`，competitive pass2 `86/86`；未重跑 1044 exhaustive search。
3. **逐 N retained Top candidates**：完整 requested/resolved policy、origin、protocol、raw path、validity 与 observed speedup 在 `per_n_policy_map.md` 和 canonical `analysis/per_n_remining.json`。
4. **需要 recovery 的 N**：Core-11 全部需要 bounded per-N recovery，因为旧 Extended seeds 服务于 global/regime objective，没有逐 N local categorical refinement。
5. **补充 search**：首轮 union `303` 个 exact candidate（每 N 不超过 48）；boundary probes `4`；minimal Pass-Aware candidates `14`。
6. **逐 N final winner**：N=256 -> CUB Default; N=1024 -> CUB Default; N=4096 -> CUB Default; N=16384 -> CUB Default; N=65536 -> CUB Default; N=262144 -> CUB Default; N=1048576 -> CUB Default; N=4194304 -> CUB Default; N=16777216 -> CUB Default; N=67108864 -> CUB Default; N=268435456 -> CUB Default。
7. **tuned winner confirmed speedup**：最终部署 map 没有非 Default winner。候选证据轨迹：N=1024: Phase C 1.185720x, actual dispatch 1.131980x (5/9), 最终回退 Default; N=16777216: Phase C 1.056139x, actual dispatch 0.975024x (2/5), 最终回退 Default。
8. **N=2^10 历史约 1.160397x 的复验**：历史值 `1.160397x`；Phase C `1.185720x (4/5)`；初始 Phase E `1.195441x (4/5)`；selector 重建后的 9 轮 actual dispatch `1.131980x (5/9)`，未达到 7/9，最终回退 Default。
9. **非 Default workload 数**：`0` / 11。
10. **Workload-Aware Dispatch Core-11 GM vs Default**：`1.000560908359688`；由于最终 map 为全 Default，这只是 actual selector 与 Default 的等价性/测量噪声结果，不是优化收益。
11. **Best Single Global Policy GM vs Default**：`1.020884277529108`。
12. **dispatch 相对 best single 额外收回**：`0.9800923869465308`。
13. **最终 outcome**：`WORKLOAD_AWARE_CUB_OPTIMIZATION_NOT_CONFIRMED`。
14. **可直接用于答辩的叙事**：我们完整复用了 Official 1044-space 和 Extended/Pass-Aware surface，把“一个 policy 打天下”重新表述为目标 GPU/目标 workload 上的 policy selection 问题。Phase C 对 N=1024 与 N=16777216 找到正候选，但 actual-dispatch 验证分别在重建后 9 轮与初始 5 轮中未满足冻结方向规则，因此最终 selector 保守回退 CUB Default；本轮证明了完整方法与可审计的 fallback，而没有确认可部署的 workload-aware 优化。
15. **可迁移性边界**：可迁移的是 benchmark → tuning → per-workload selection → independent confirmation → dispatch 方法；当前 RTX 4060 Laptop 的具体 policy map 不宣称跨 GPU 通用。

所有 speedup、GM、direction count 和 outcome 都是从 append-only NVBench raw timing 派生的 analysis，不是 raw measurement。correctness 与 timed region 未放宽；未知 N 始终 fallback CUB Default。
