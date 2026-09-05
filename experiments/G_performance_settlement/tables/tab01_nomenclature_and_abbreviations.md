| 缩写 | 正式名称 | 说明 |
| --- | --- | --- |
| CPU-S | CPU Serial Reduction | CPU 串行归约 |
| GM-Tree | GPU Global-Memory Tree Reduction | 经典 GPU Reduce 路径 |
| SMem | GPU Shared-Memory Reduction | 经典 GPU Reduce 路径 |
| RDiv | GPU Reduced-Divergence Reduction | 经典 GPU Reduce 路径 |
| SAddr | GPU Sequential-Addressing Reduction | 经典 GPU Reduce 路径 |
| FALoad | GPU First-Add-During-Load Reduction | 经典 GPU Reduce 路径 |
| Unroll | GPU Unrolled Reduction | 经典 GPU Reduce 路径 |
| Unroll+ | GPU Fully-Unrolled Reduction | 经典 GPU Reduce 路径 |
| IPT | GPU Multi-Element-Per-Thread Reduction | 经典 GPU Reduce 路径 |
| Shuffle | GPU Warp-Shuffle Reduction | 经典 GPU Reduce 路径 |
| Vector | GPU Vectorized-Load Reduction | 经典 GPU Reduce 路径 |
| CUB-Def | CUB Default | 默认 CUB |
| CUB-Off | Official-Space Tuned CUB | 官方搜索空间调优 |
| CUB-SG | Best Single Global Tuned CUB | 最佳单一全局调优 |
| CUB-WA | Workload-Aware Tuned CUB | 按精确 N 做 workload-aware dispatch |
| CUB-PA | Pass-Aware Exact-N Tuned CUB | multi/single pass 分离的精确 N 调优 |
| BA-Selector | Backend/Algorithm-Aware Final Selector | 最终后端/算法联合选择器 |
