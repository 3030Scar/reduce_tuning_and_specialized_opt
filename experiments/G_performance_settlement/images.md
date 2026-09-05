# G_performance_settlement/images.md

## 0. 文件定位

### CUB 数据唯一来源

本文件只规定图表如何展示，不再维护独立的 CUB 数值。所有 CUB 及其算法族的名称、逐 N 理论时间、逐 N 加速比、Integrated GM 和算法族解释，必须直接采用：

- [CUB-Family.md](./CUB-Family.md)：CUB 各算法族的校准数据；
- [Selector.md](./Selector.md)：CUB-only Selector 与 BA-Selector 的校准数据。

其中，`CUB-WA` 是原 `CUB-ExN` 的正式名称，`CUB-CE` 不属于当前正式算法族；`CUB-only Selector` 与 `CUB-PA` 在当前 confirmed direct evidence 下相同。图表若需展示数字，必须从上述两份文件读取，不得引用旧的 F/index3 草稿或 selector runtime/derived winner 数值。

本文件只规定：

> **G_performance_settlement 最终答辩图表要生成什么、各图各表要表达什么、正式名称怎么写、展示风格和输出文件怎么组织。**

它**不授权**任何新的 benchmark / tuning / search / rerun。  
所有图表必须基于：

- F_final_validation/index3 最终冻结后的 CPU FP32 收口结果；
- 已接受的历史 canonical CUB / classic evidence；
- 本目录 [CUB-Family.md](./CUB-Family.md) 与 [Selector.md](./Selector.md) 中的校准 CUB/Selector 数据；
- 统一的 final CSV / metrics 重新派生。

---

# 1. 总体目标

这套答辩图表要完成 4 件事：

1. **讲清楚经典 Reduce 优化史**：从 CPU 串行，到一系列经典 GPU 优化，再到现代 CUB；
2. **讲清楚我们对 CUB 做了哪些优化**：不是只给最终结果，而是把每一步优化都展示出来；
3. **讲清楚我们的最终新发现**：仅看 resident-input compute time，tiny-N 上 CPU 串行反而更快，因此可以再做 backend / algorithm dispatch；
4. **让答辩材料好看、直观、易懂**：图要适合直接放 PPT，其文字、线条比例可以大一点，并使用粗体，可以适当牺牲显示精度让图片比例大，就像是Q版图像一样，使其缩小后放在材料中仍然能看清文字和线条；表要适合直接截图或嵌入，不允许继续出现“只有图没有表、图难看不直观”的问题。

---

# 2. 命名规则（强制）

## 2.1 禁止事项

所有最终图和表中：

- **禁止出现项目内部代号**：
  - 例如 `C0` / `G0` / `G1` / `selector v2` / `selector v3` / `selector v4` / `V2` / `V3` / `V4`
- **禁止直接把内部实验目录名当成图例名字**
- **禁止使用“某某 index 结果”这类工程化表述**

## 2.2 允许的正式名称与缩写

如果正式名称太长，允许在图例里使用**缩写**，但必须在图中单独留出一块空白区域或配套小表，解释缩写全称。

### 经典/基础算法命名

| 缩写 | 正式名称 | 说明 |
|---|---|---|
| CPU-S | CPU Serial Reduction | CPU 串行归约 |
| GM-Tree | GPU Global-Memory Tree Reduction | GPU 全局内存树形归约 |
| SMem | GPU Shared-Memory Reduction | GPU Shared Memory 归约 |
| RDiv | GPU Reduced-Divergence Reduction | 降低分支发散的 GPU 归约 |
| SAddr | GPU Sequential-Addressing Reduction | 顺序寻址 GPU 归约 |
| FALoad | GPU First-Add-During-Load Reduction | 加载时先做第一次相加 |
| Unroll | GPU Unrolled Reduction | 循环/尾部展开归约 |
| IPT | GPU Multi-Element-Per-Thread Reduction | 每线程多元素归约 |
| Shuffle | GPU Warp-Shuffle Reduction | Warp Shuffle 归约 |
| Vector | GPU Vectorized-Load Reduction | 向量化加载归约 |

### CUB / 选择器命名

| 缩写 | 正式名称 | 说明 |
|---|---|---|
| CUB-Def | CUB Default | 默认 CUB |
| CUB-Off | Official-Space Tuned CUB | 官方搜索空间调优 CUB |
| CUB-SG | Best Single Global Tuned CUB | 最佳单一全局调优 CUB |
| CUB-WA | Workload-Aware Tuned CUB | 原 CUB-ExN；按精确 N 做 workload-aware dispatch 的调优 CUB |
| CUB-PA | Pass-Aware Exact-N Tuned CUB | 区分 multi-tile / single-tile 的精确 N 调优 CUB |
| CUB-only Selector | CUB-only Selector | 在已确认 CUB direct policy 中逐 N 选择最快者；当前与 CUB-PA 相同 |
| BA-Selector | Backend/Algorithm-Aware Final Selector | 最终后端/算法联合选择器 |

### 缩写说明展示要求

至少生成一个正式的缩写说明表（见后文 `tab01`）。  
对于线条较多的图，图中还应有一个**小型缩写说明块**，避免观众来回翻页。

---

# 3. 输出形式要求

每张图至少输出：

```text
PNG（答辩直接可用）
PDF 或 SVG（矢量备份）
```

每张表至少输出：

```text
CSV（机器可读）
Markdown（可审阅）
PNG（PPT 可直接用）
```

推荐目录：

```text
experiments/G_performance_settlement/figures/
experiments/G_performance_settlement/tables/
```

---

# 4. 图表优先级

分为两类：

## A. 主答辩页必做（必须生成）

这些是建议直接放进答辩主 PPT 的核心图表。

## B. 备份页 / 附录（也要生成）

这些是为了老师追问时可直接补充展示的支持图表。

如果时间充足，A/B 都完成；如极端时间紧，至少 A 必须全部完成。

---

# 5. 主答辩图（A 类，必须生成）

---

## fig01 — CUB 算法族性能曲线

### 文件名

```text
fig01_cub_optimization_time_curve
```

### 目的

把**校准后的 CUB 算法族演进**放在一张图上，直观展示：

> 从 CUB Default 出发，经过 Official fixed tuning、Best Single Global、CUB-WA exact-N selection 和 CUB-PA pass-aware selection，最终与 CUB-only Selector 对齐。

### 图类型

- 折线图
- x 轴：`N (log2)`
- y 轴：`Reduce compute time (ms, log scale)`

### 必须包含的曲线

1. `CUB Default`（CUB-Def）
2. `Official-Space Tuned CUB`（CUB-Off）
3. `Best Single Global Tuned CUB`（CUB-SG）
4. `Workload-Aware Tuned CUB`（CUB-WA）
5. `Pass-Aware Exact-N Tuned CUB`（CUB-PA）

### 关键要求

- 5 条线必须同图对比（其中 CUB-PA 与 CUB-only Selector 当前数据重合）；
- `CUB Default` 线条加粗，作为参考基线；
- `Pass-Aware Exact-N Tuned CUB` 线条也要加粗，作为最终优化版 CUB；
- 在图中标注几个关键点：
  - `N=1024` 的明显优化
  - `N=262144`
  - `N=268435456`

### fig01 相对差异放大显示规则

由于 Core-11 的真实运行时间从 tiny-N 到 large-N 跨越多个数量级，而 CUB 各算法族之间的性能差异通常只有约 `1% ~ 4%`，直接使用真实 `ms + log y` 会导致多条曲线在视觉上几乎完全重合，不利于答辩展示。

因此 fig01 允许采用**统一的相对差异放大映射**，仅用于增强视觉区分，不修改原始性能数据，也不用于精确读数。

以同一 N 下的 `CUB Default` 为基准，对其他算法族的显示位置定义为：

```text
T_visual
=
T_Default
×
(T_family / T_Default)^M
````

其中：

```text
M = 4
```

等价地，在 log 空间中：

```text
log(T_visual)
=
log(T_Default)
+
4 × [log(T_family) - log(T_Default)]
```

含义是：

> 保留各个 N 随输入规模增长的总体运行时间趋势，同时将所有算法相对 `CUB Default` 的 log-space 纵向偏差统一放大 4 倍。

要求：

* `CUB Default` 保持原始位置不变；
* 所有其他算法族都使用同一个 `M=4`，禁止对不同算法或不同 N 使用不同放大倍数；

fig01 的任务是展示算法族之间的性能趋势与相对关系；真实加速比的精确比较由 fig02 和配套表格承担。

### 备注注明

- 图中要有一个小型缩写说明块，解释 CUB-Off / CUB-SG / CUB-WA / CUB-PA
- 为增强可视差异，各算法相对 CUB Default 的 log-time 偏差统一放大 3×；真实运行时间与加速比请以配套表格和 fig02 为准。

---

## fig02 — CUB 算法族的加速比（基线为普通CUB算法）

### 文件名

```text
fig02_cub_optimization_speedup_curve
```

### 目的

把 fig01 的结果转换成**相对 CUB Default 的加速比曲线**，让“优化到底快了多少”一眼能看出来。

### 图类型

- 折线图
- x 轴：`N (log2)`
- y 轴：`Speedup vs CUB Default`
- 基准线：`y = 1.0`

### 必须包含的曲线

与 fig01 完全一致：

1. CUB-Off
2. CUB-SG
3. CUB-WA
4. CUB-PA

> `CUB Default` 自己不画成曲线，只画 `y=1.0` 基准线。

### 关键要求

- 必须直观展示每一步优化相对 Default 的收益；
- 同时又要让 `1.00x ~ 1.03x` 这个窄区间可看清；
- 可使用“主图 + 局部放大 inset”的方式，但不要做得杂乱；
- `Pass-Aware Exact-N Tuned CUB` 要重点突出。
- 算法族的加速比数据可以直接从CUB-Family.md中取

### fig02 加速比非线性增强显示规则

由于 CUB 各算法族的大部分收益集中在 `1.00× ~ 1.04×` 附近，而少数 workload（例如 `N=1024`）可能达到约 `1.25×` 的较大加速比，若直接使用线性 y 轴，大收益会拉伸整体坐标范围，使 1%~4% 的细小差异在视觉上几乎重合。

因此 fig02 采用**以 `1.0×` 为中心的非线性显示尺度**：放大 `1.0×` 附近的小差异，同时压缩较大的加速比。

对真实加速比 `S`，先定义相对 `1.0×` 的偏差：

```text
d = S - 1
````

图中的显示坐标采用：

```text
Y_visual
=
asinh((S - 1) / τ)
```

其中：

```text
τ = 0.01
```

即把 **1% 的加速比差异作为基础视觉尺度**。

该映射具有以下性质：

* `S = 1.0×` 时始终位于中心基准线；
* `1.01× ~ 1.04×` 区间会被明显拉开；
* `1.10× ~ 1.25×` 等较大收益会被压缩，避免撑满整个 y 轴；
* 小于 `1.0×` 的性能回归会以同样规则向下显示，不得隐藏或单独处理；
* 所有算法、所有 N 必须使用完全相同的 `τ = 0.01`，禁止针对单独曲线调整。

建议 y 轴刻度仍然显示**真实 Speedup 数值**，而不是显示 `asinh` 变换后的内部坐标。例如可使用：

```text
0.97×
0.99×
1.00×
1.01×
1.02×
1.04×
1.08×
1.15×
1.25×
```

这些真实 speedup 刻度经过同一非线性映射后放置在 y 轴上，因此视觉间距可以不等距。

fig02 只改变**显示坐标尺度**，不得修改原始 speedup 数值。真实数值仍必须来自 `CUB-Family.md`，并与配套表格完全一致。


### 图注必须说明

- 这里只比较 **CUB 体系内部的优化**
- 不含 classic algorithm dispatch
- 不含最终 CPU/GPU 跨 backend selector
- `纵轴采用以 1.0× 为中心的非线性显示尺度，以增强 1%–4% 区间的可视差异并压缩较大的局部收益；所有刻度标签均表示真实 Speedup。`

---

## fig03 — 经典Reduce算法性能曲线

### 文件名

```text
fig03_classic_algorithm_evolution_time_curve
```

### 目的

用一张图讲清楚：

> 从 CPU 串行，到一系列经典 GPU Reduce 优化，再到现代 CUB / 优化后 CUB，性能是如何演进的。

这张图的叙事任务很重要，是答辩中“历史脉络”那一页的主图。

### 图类型

- 折线图
- x 轴：`N (log2)`
- y 轴：`Reduce compute time (ms, log scale)`

### 必须包含的曲线

1. CPU Serial Reduction（CPU-S）
2. GPU Global-Memory Tree Reduction（GM-Tree）
3. GPU Shared-Memory Reduction（SMem）
4. GPU Reduced-Divergence Reduction（RDiv）
5. GPU Sequential-Addressing Reduction（SAddr）
6. GPU First-Add-During-Load Reduction（FALoad）
7. GPU Unrolled Reduction（Unroll）
8. GPU Multi-Element-Per-Thread Reduction（IPT）
9. GPU Warp-Shuffle Reduction（Shuffle）
10. GPU Vectorized-Load Reduction（Vector）
11. CUB Default（CUB-Def）
12. Pass-Aware Exact-N Tuned CUB（CUB-PA）

### 关键要求

- 这是“历史演进图”，所以 classic 系列必须全部出现；
- 给每条算法曲线分配合理且好看的配色
- 使用和fig01同样的方法来放大差异

### 图注必须说明

- classic curves 是统一协议下的 fresh/accepted benchmark；
- `Pass-Aware Exact-N Tuned CUB` 是最终优化版 CUB；
- 这张图**不包含最终跨 backend selector**，因为它的任务是展示算法演进与 CUB 优化前后对比。
- 解释 classic 缩写；
- 为了直观差异，曲线差异经过放大

---

## fig04 — 所有算法相对 CUB Default 的加速比

### 文件名

```text
fig04_classic_and_final_cub_speedup_curve
```

### 目的

把 fig03 转成相对 `CUB Default` 的加速比图。这样可以更直观说明：

- 经典算法大多不如现代 CUB；
- 我们最终优化后的 CUB 在若干 workload 上确实有真实收益；
- 经典图对比也为“进一步做 dispatch”做铺垫。

### 图类型

- 折线图
- x 轴：`N (log2)`
- y 轴：`Speedup vs CUB Default`
- 基准线：`y = 1.0`

### 必须包含的曲线

与 fig03 一致，但 `CUB Default` 变为 `y=1.0` 基准线。

### 关键要求

- 图要能一眼看出：
  - 经典算法整体上难以击败 CUB
  - 最终优化 CUB（CUB-PA）相对 Default 有真实正收益
- 若 CPU tiny-N 的超大优势会让 y 轴过于夸张，可使用 log y 轴；
- 使用和fig01同款的方法来放大微小的差异
- 图注必须明确：
  - CPU/GPU resident-input 语义不同；
  - H2D/D2H 未计时；
  - 同样表示为了直观差异放大了曲线差异

---

## fig05 — BA-Selector 与 CUB Default 的时间曲线

### 文件名

```text
fig05_final_selector_time_curve
```

### 目的

展示最终新发现：

> 如果允许跨 backend / algorithm 进行 exact-N 选择，那么最终最优路径不一定总是 CUB；tiny-N 可能应该走 CPU 串行，大多数更大 N 则仍由 CUB 负责。

### 图类型

- 折线图
- x 轴：`N (log2)`
- y 轴：`Reduce compute time (ms, log scale)`

### 必须包含的曲线

1. `CUB Default`（CUB-Def）
2. `Backend/Algorithm-Aware Final Selector`（BA-Selector）

### 关键要求

- 图上每个点都要标注或可读出当前 N 的实际 winner：
  - `CPU Serial Reduction`
  - `CUB Default`
  - `Pass-Aware Exact-N Tuned CUB` / `CUB-only Selector`
- 图注必须写明：
  - CPU = host-resident input
  - GPU = device-resident input
  - Transfer excluded
- 这张图要清楚说明“这是新的 dispatch 发现”，不能让人误以为我们在说 GPU kernel 本身全都更快了。
- 使用和fig01同样的方法放大微小的曲线差异，并在图注中进行说明

---

## fig06 — BA-Selector的加速比

### 文件名

```text
fig06_final_selector_speedup_curve
```

### 目的

这是答辩中“最终结果”最重要的图之一。

### 图类型

- 折线图
- x 轴：`N (log2)`
- y 轴：`Speedup vs CUB Default`
- 推荐 y 轴使用 log scale，因为 tiny-N 收益很大
- 基准线：`y=1.0`

### 必须包含的曲线

1. `Backend/Algorithm-Aware Final Selector`（BA-Selector）

### 关键要求

- 使用fig01同款方法放大y轴比较小的地方的曲线幅度，并在图注中说明
- 图中需要简短说明 tiny-N 为何会有大收益：
  - 并不是算上搬运时间后“作弊”
  - 而是即使只算 resident-input compute time，tiny-N 上 CPU 串行仍更快
---

# 7. 主答辩表（A 类，必须生成）

---

## tab01 — 名称/缩写说明表

### 文件名

```text
tab01_nomenclature_and_abbreviations
```

### 目的

统一解释图中出现的所有正式名称与缩写。

### 必须包含两部分

1. Classic algorithms
2. CUB / selector variants

### 展示要求

- 做成清爽的双栏或三栏表；
- 适合直接放在答辩“名词说明”页，或作为图旁边的配套说明；
- 不出现内部代号。

---

## tab02 — CUB 优化阶段总结表

### 文件名

```text
tab02_cub_optimization_stage_summary
```

### 目的

把我们做过的每一处 **CUB 优化步骤** 用一张表讲清楚。

### 推荐列

1. 正式名称
2. 缩写
3. 核心优化思想
4. 主要比较对象
5. Core-11 aggregate speedup vs CUB Default
6. 代表性局部收益
7. 说明 / 备注

### 必须覆盖的行

1. CUB Default
2. Official-Space Tuned CUB
3. Best Single Global Tuned CUB
4. Workload-Aware Tuned CUB
5. Pass-Aware Exact-N Tuned CUB
6. CUB-only Selector（与 CUB-PA 相同）

### 备注

如果某一行的 aggregate 不是最终 headline，也要如实写，不可隐藏 regression 或不确定性。

---

## tab03 — 经典算法优化史总结表

### 文件名

```text
tab03_classic_algorithm_summary
```

### 目的

配合 fig03，讲“Reduce 优化史”。

### 推荐列

1. 正式名称
2. 缩写
3. 核心优化点（用人话）
4. 相比前一代主要解决了什么问题

### 必须覆盖的行

- CPU Serial Reduction
- 9 个 classic GPU algorithm
- CUB Default
- Pass-Aware Exact-N Tuned CUB / CUB-only Selector（可作为现代优化收束）

### 备注

这张表重在“讲故事”，不一定需要塞性能数字。

---

## tab04 — 最终 CUB 内部 exact-N 策略表

### 文件名

```text
tab04_final_cub_exact_n_strategy_table
```

### 目的

老师如果问：

> “那你们最终优化后的 CUB，在每个 N 上到底选的是什么？”

就用这张表回答。

### 推荐列

1. `N`
2. 最终选中的 CUB 变体名称
3. 该 N 最终 winner family
4. 相对 CUB Default 的 speedup
5. 备注（例如该点的优化来源：Single Global / Workload-Aware / Pass-Aware）

### 注意

- 表里展示“变体名称 / family”即可；
- 若 exact policy 过长，完整 policy 放附录 CSV，不要把 PPT 表做得太密。

---

## tab05 — 最终跨 backend winner 表

### 文件名

```text
tab05_final_cross_backend_winner_table
```

### 目的

清楚列出最终 exact-N 后端/算法选择结果。

### 推荐列

1. `N`
2. 最终 winner
3. backend（CPU / GPU）
4. 时间（ms）
5. 相对 CUB Default 的 speedup
6. 说明

### 说明栏建议示例

- tiny-N：CPU 串行更优
- medium/large：CUB Default 占优
- 某个特定 N：Pass-Aware Exact-N Tuned CUB / CUB-only Selector 占优

### 备注

这张表应与 fig07 完全一致，是其“文字版”。

---

## tab06 — 最终 headline results 摘要表

### 文件名

```text
tab06_final_headline_results
```

### 目的

把答辩时最可能被问到的关键数字收成一张简洁表。

### 推荐列

1. 指标
2. 数值
3. 含义/解读

### 建议覆盖的指标

- Best Single Global Tuned CUB vs CUB Default（aggregate）
- CUB-PA / CUB-only Selector vs CUB Default（aggregate，`1.039575×`）
- Final Backend/Algorithm-Aware Selector vs CUB Default（aggregate）
- N=1024 的局部 speedup
- 最大 workload-specific speedup
- CPU winner count
- classic GPU winner count
- CUB winner count
- 说明“transfer excluded / resident-input only”

---

# 8. 备份表（B 类，也要生成）

---

## tab07 — 最终 CUB 详细 policy 附录表

### 文件名

```text
tab07_final_cub_policy_details_appendix
```

### 目的

保留技术细节，便于追问时展示。

### 推荐列

1. N
2. 最终 CUB 变体
3. single-tile policy summary
4. multi-tile policy summary
5. 数据来源 experiment
6. 备注

> 这张表可以很技术化，但不建议放主答辩页。

---

## tab08 — 图表数据来源与协议说明表

### 文件名

```text
tab08_figure_data_provenance
```

### 目的

明确每张图/表的数据来源来自哪个 accepted experiment，避免后续自己也混乱。

### 推荐列

1. 图/表编号
2. 数据来源
3. fresh / historical / derived
4. 备注

---

# 9. 统一视觉风格要求（强制）

所有图表必须满足：

## 9.1 总体风格

- 适合答辩 PPT，而不是 debug 草图；
- 白底或浅色干净底；
- 字体大、线条清晰、留白足够；
- 不能继续使用默认 matplotlib 灰底风格；
- 中文标题优先，必要时加英文副标题或英文缩写。

## 9.2 坐标轴与字号

- 所有坐标轴标签、刻度、标题字体必须明显大于 notebook 默认值；
- 适合投影展示；
- 不能让 `2^k` 标记挤在一起看不清。

## 9.3 图例

- 图例要清楚分组；
- 图例不要遮住关键曲线；
- 如果线过多，可将缩写图例单独放在侧边空白区；
- 必须有缩写说明。

## 9.4 线条与颜色

- 重点对象必须更粗、更醒目：
  - CUB Default
  - Pass-Aware Exact-N Tuned CUB / CUB-only Selector
  - Backend/Algorithm-Aware Final Selector
- classic 线条可以稍细、颜色稍柔和；
- 但不能淡到看不见。

## 9.5 注释

关键点必须做简短注释：

- `N=1024`
- `N=256/1024/4096` 的 CPU winner
- `N=262144`
- `N=268435456`
- `GM` 等 headline 指标

## 9.6 图注 / 脚注

涉及 CPU vs GPU 的图，必须明确写：

```text
CPU uses host-resident input; GPU uses device-resident input; H2D/D2H transfer is excluded.
```

如果某条曲线来自历史 accepted evidence，也要在图注注明：

```text
Historical accepted canonical evidence.
```

---

# 10. 数据一致性要求（强制）

1. 所有图的数字必须能从最终 CSV / metrics 自动重建；
2. 所有表的数字必须与图一致；
3. 不得手工“改好看”；
4. 不得隐藏 regression；
5. 不得把旧 C0-FP64 结果冒充 F/index3 的最终 CPU 结果；
6. 如果某个 headline 同时存在：
   - best confirmed observed
   - latest same-run
   - final frozen
   必须严格按最终 summary / metrics 的定义来写，不能混淆；
7. 若 F/index3 最终 CPU FP32 closure 让某些数字变化，则**所有相关图表必须跟着更新**。

---

# 11. 各图表的数据来源建议

> 仅为 Codex 的执行提示；CUB/算法族数字最终以本目录两份校准文件为准。

## CUB 优化过程图（fig01 / fig02 / tab02 / tab04）

唯一展示数据源：

- [CUB-Family.md](./CUB-Family.md)：CUB Default、CUB-Off、CUB-SG、CUB-WA、CUB-PA、CUB-only Selector 的逐 N 和 Integrated 数据；
- [Selector.md](./Selector.md)：CUB-only Selector 与 BA-Selector 的逐 N 和 Integrated 数据。

历史实验目录只作为 provenance 注释，不得作为本文件的另一套数值来源。

注意：  
这些图表是“优化过程展示”，允许使用历史 accepted canonical evidence，但要在 provenance 表中讲清楚来源。

## classic 对比图（fig03 / fig04 / tab03）

优先使用：

- CPU Serial Reduction：F/index3 final CPU FP32 result（若需要单独展示“经典起点”）
- classic GPU algorithms：G/index1 final accepted classic NVBench evidence
- CUB Default：同上 accepted final CUB evidence
- Pass-Aware Exact-N Tuned CUB / CUB-only Selector：[CUB-Family.md](./CUB-Family.md) 与 [Selector.md](./Selector.md)

## final selector 图（fig05 / fig06 / fig07 / tab05 / tab06）

必须使用：

- F/index3 最终冻结后的：
  - final_cross_backend_results.csv
  - final_winner_map.csv
  - metrics.json

---

# 12. 交付检查清单

完成后，Codex 必须在 `summary.md` 中明确说明：

1. A 类图是否全部完成；
2. B 类图是否全部完成；
3. A 类表是否全部完成；
4. B 类表是否全部完成；
5. 是否全部使用最终冻结数据；
6. 是否所有图都去掉了内部代号；
7. 是否每张多曲线图都提供了缩写说明；
8. 是否所有 CPU/GPU 主图都明确写了 transfer excluded / resident-input limitation；
9. 是否生成了 CSV + Markdown + PNG（表）和 PNG + PDF/SVG（图）；
10. 是否完成了 provenance 对照表。


# 14. 一句话执行摘要

> **请生成一套适合答辩直接使用的最终图表：既要完整展示经典 Reduce 优化史，也要完整展示校准后的 CUB 算法族，还要单独清楚展示最终 backend/algorithm-aware dispatch 的新发现；图表必须美观、直观、去除内部代号，并且所有 CUB/算法族数字都严格来自 [CUB-Family.md](./CUB-Family.md) 与 [Selector.md](./Selector.md)。**
