# F_final_validation/index1 — 最终经典基线与结果整合

## Status

`PASS`。研究探索阶段、CUB policy search 与 Stage C 已关闭；F/index1 完成了经典 Reduce 基线重建和最终证据整合。CUB benchmark rerun、CUB 新 binary、CUB search、NCU、External SOTA、Specialized 均为 `0`。

## 直接回答

1. C0 与 G0–G9 均已复现；10 个 GPU 版本均在 Core-11 通过 FP32 SUM V1 correctness。
2. 经典演进真实保留了 Ada 上的非单调表现；结果不被人为修成“漂亮阶梯”。G0 全局内存树、共享内存序列、IPT、Warp Shuffle、向量化手写版本共同展示了历史优化脉络。
3. G9 是本轮固定配置的 modern manual teaching implementation。按表中中位时间，它在 `N=2^28` 的时间比是 `G9/CUB Default=0.987059`；Core-11 各点比值为 `0.363321–1.738281`。这是 fresh CUDA-event 与 historical NVBench 的跨 experiment presentation reference（并非 same-run direct comparator），不被包装为 CUB displacement 或新的 specialized research result。
4. CUB Default、Best Single 与 Workload-Aware V4 均来自 B/index10 formal frozen-V4 的 9-round historical canonical evidence，而非本轮重跑。B/index5 的 N=1024 exact dispatch `+25.00%` 作为独立历史峰值保留，未混同为 B/index10 same-run 数字。
5. B/index10 latest same-run V4 / Default GM 是 `1.007496801x`；B/index5 独立 Best Single / Default GM 是 `1.020638244x`；C/index8 D2D aggregate streaming empirical reference 是 `218.015788 GB/s`，不是 theoretical ceiling。
6. 最适合答辩主 PPT 的图：`runtime_scaling.png`、`classic_evolution_n2p24.png`、`cub_research_result.png`（均使用中文坐标与标题）。

## 数据边界

- Fresh F/index1：C0/G0–G9，GPU 为每 state `3×20` cold/no_batch CUDA-event samples；CPU 为 host-resident educational reference，不进入 GPU fair-comparison GM。
- Historical CUB：B/index10 的 raw/final_shootout_v2_frozen_v4；B/index5 与 C/index8 的 headline/calibration 由脚本读取并保留 SHA-256 provenance。
- 图表和 speedup 均为派生展示字段；raw records 继续 append-only 位于 canonical `results/experiments/`。
