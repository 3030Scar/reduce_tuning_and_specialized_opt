| 正式名称 | 缩写 | 核心优化点 | 叙事角色 |
| --- | --- | --- | --- |
| CPU Serial Reduction | CPU-S | 单线程左到右累加 | 主机端基础起点 |
| GPU Global-Memory Tree Reduction | GM-Tree | 固定经典 GPU Reduce 实现 | 经典优化演进 |
| GPU Shared-Memory Reduction | SMem | 固定经典 GPU Reduce 实现 | 经典优化演进 |
| GPU Reduced-Divergence Reduction | RDiv | 固定经典 GPU Reduce 实现 | 经典优化演进 |
| GPU Sequential-Addressing Reduction | SAddr | 固定经典 GPU Reduce 实现 | 经典优化演进 |
| GPU First-Add-During-Load Reduction | FALoad | 固定经典 GPU Reduce 实现 | 经典优化演进 |
| GPU Unrolled Reduction | Unroll | 固定经典 GPU Reduce 实现 | 经典优化演进 |
| GPU Fully-Unrolled Reduction | Unroll+ | 固定经典 GPU Reduce 实现 | 经典优化演进 |
| GPU Multi-Element-Per-Thread Reduction | IPT | 固定经典 GPU Reduce 实现 | 经典优化演进 |
| GPU Warp-Shuffle Reduction | Shuffle | 固定经典 GPU Reduce 实现 | 经典优化演进 |
| GPU Vectorized-Load Reduction | Vector | 固定经典 GPU Reduce 实现 | 经典优化演进 |
| CUB Default | CUB-Def | 工业级通用实现 | 现代强基线 |
| Pass-Aware Exact-N Tuned CUB / CUB-only Selector | CUB-PA | 按 exact-N 区分 pass policy | 现代 CUB 优化收束 |
