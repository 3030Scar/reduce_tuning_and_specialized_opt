| 正式名称 | 缩写 | 核心优化思想 | GM vs Default | 代表性局部收益 | 备注 |
| --- | --- | --- | --- | --- | --- |
| CUB Default | CUB-Def | 工业基线 | 1.000000× | — | 安全 fallback |
| Official-Space Tuned CUB | CUB-Off | 官方 1044-space | 1.020114× | 官方 leader | historical best observed |
| Best Single Global Tuned CUB | CUB-SG | 单一全局策略 | 1.020638× | N=1024 +25% direct evidence | independent historical |
| Exact-N Workload-Aware Tuned CUB | CUB-ExN | 逐 N 策略选择 | 1.014431× | N=1024 +25% | historical independent validation |
| Controlled-Environment Exact-N Tuned CUB | CUB-CE | retained pool rerank | 1.007030× | per-N confirmed map | not aggregate headline |
| Pass-Aware Exact-N Tuned CUB | CUB-PA | multi/single 分离 | 1.007497× | N=2^28 +2.685% | latest same-run |
