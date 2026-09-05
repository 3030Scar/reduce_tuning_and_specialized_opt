| 正式名称 | 缩写 | 核心优化思想 | Core-11 GM vs Default | 代表性局部收益 | 说明 |
| --- | --- | --- | --- | --- | --- |
| CUB Default | CUB-Def | 工业基线 | 1.000000× | — | 未知/未确认 N 的 fallback |
| Official-Space Tuned CUB | CUB-Off | 官方空间固定 leader | 1.020114× | N=1,024：1.250000× | 校准 direct-policy evidence |
| Best Single Global Tuned CUB | CUB-SG | 一条 policy 覆盖 Core-11 | 1.020638× | N=1,024：1.249565× | 存在小幅 regression，完整保留 |
| Workload-Aware Tuned CUB | CUB-WA | 每个 N 选择已确认 direct policy | 1.038525× | N=4,194,304：1.059677× | exact-N selection |
| Pass-Aware Exact-N Tuned CUB | CUB-PA | multi/single policy 可不同 | 1.039575× | N=268,435,456：1.026854× | CUB-only confirmed direct 上界相同 |
| CUB-only Selector | CUB-only Selector | CUB 内逐 N 最快 direct policy | 1.039575× | N=1,024：1.250000× | Selector.md；当前与 CUB-PA 完全相同 |
