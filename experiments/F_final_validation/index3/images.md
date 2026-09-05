# F_final_validation/index3/images.md

## 0. 文件定位

本文件只规定：

> **F_final_validation/index3 最终答辩图表要生成什么、各图各表要表达什么、正式名称怎么写、展示风格和输出文件怎么组织。**

它**不授权**任何新的 benchmark / tuning / search / rerun。  
所有图表必须基于：

- F_final_validation/index3 最终冻结后的 CPU FP32 收口结果；
- 已接受的历史 canonical CUB / classic evidence；
- 统一的 final CSV / metrics 重新派生。

---

# 1. 总体目标

这套答辩图表要完成 4 件事：

1. **讲清楚经典 Reduce 优化史**：从 CPU 串行，到一系列经典 GPU 优化，再到现代 CUB；
2. **讲清楚我们对 CUB 做了哪些优化**：不是只给最终结果，而是把每一步优化都展示出来；
3. **讲清楚我们的最终新发现**：仅看 resident-input compute time，tiny-N 上 CPU 串行反而更快，因此可以再做 backend / algorithm dispatch；
4. **让答辩材料好看、直观、易懂**：图要适合直接放 PPT，表要适合直接截图或嵌入，不允许继续出现“只有图没有表、图难看不直观”的问题。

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
| CUB-ExN | Exact-N Workload-Aware Tuned CUB | 按精确 N 做 workload-aware dispatch 的调优 CUB |
| CUB-CE | Controlled-Environment Exact-N Tuned CUB | 在受控环境重排后冻结的精确 N 调优 CUB |
| CUB-PA | Pass-Aware Exact-N Tuned CUB | 区分 multi-tile / single-tile 的精确 N 调优 CUB |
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
experiments/F_final_validation/index3/result/figures/
experiments/F_final_validation/index3/result/tables/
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

## fig01 — CUB 优化全过程：运行时间曲线

### 文件名

```text
fig01_cub_optimization_time_curve
```

### 目的

把**我们对 CUB 做过的每一步优化**都放在一张图上，直观展示：

> 从 CUB Default 出发，经过官方 tuning、最佳单一策略、exact-N dispatch、受控环境重排、pass-aware dispatch，最终走到当前最强的优化版 CUB。

### 图类型

- 折线图
- x 轴：`N (log2)`
- y 轴：`Reduce compute time (ms, log scale)`

### 必须包含的曲线

1. `CUB Default`（CUB-Def）
2. `Official-Space Tuned CUB`（CUB-Off）
3. `Best Single Global Tuned CUB`（CUB-SG）
4. `Exact-N Workload-Aware Tuned CUB`（CUB-ExN）
5. `Controlled-Environment Exact-N Tuned CUB`（CUB-CE）
6. `Pass-Aware Exact-N Tuned CUB`（CUB-PA）

### 关键要求

- 6 条线必须同图对比；
- `CUB Default` 线条加粗，作为参考基线；
- `Pass-Aware Exact-N Tuned CUB` 线条也要加粗，作为最终优化版 CUB；
- 在图中标注几个关键点：
  - `N=1024` 的明显优化
  - `N=262144`
  - `N=268435456`
- 图中要有一个小型缩写说明块，解释 CUB-Off / CUB-SG / CUB-ExN / CUB-CE / CUB-PA

### 备注

如果 `Official-Space Tuned CUB` 没有完整同构 final curve，可用已接受的 protocol-compatible official final result构建其 Core-11 曲线；必须在图注里注明“历史已接受 canonical evidence”。

---

## fig02 — CUB 优化全过程：相对 CUB Default 的加速比曲线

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
3. CUB-ExN
4. CUB-CE
5. CUB-PA

> `CUB Default` 自己不画成曲线，只画 `y=1.0` 基准线。

### 关键要求

- 必须直观展示每一步优化相对 Default 的收益；
- 必须把 `N=1024` 的局部大收益突出显示；
- 同时又要让 `1.00x ~ 1.03x` 这个窄区间可看清；
- 可使用“主图 + 局部放大 inset”的方式，但不要做得杂乱；
- `Pass-Aware Exact-N Tuned CUB` 要重点突出。

### 图注必须说明

- 这里只比较 **CUB 体系内部的优化**
- 不含 classic algorithm dispatch
- 不含最终 CPU/GPU 跨 backend selector

---

## fig03 — 经典 Reduce 优化史对比图：时间曲线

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
- `CUB Default` 与 `Pass-Aware Exact-N Tuned CUB` 需要更粗、更醒目；
- classic 线条可以适当偏细，避免压住重点；
- 图中应有一块单独区域解释 classic 缩写；
- 如果 12 条线太拥挤，可以采用：
  - 主图保留全部线条；
  - 图例分组（Classic / CUB）；
  - 缩写说明区单独放在右侧或下方；
- 不允许把这张图变成“只有五颜六色的一坨线看不清”。

### 图注必须说明

- classic curves 是统一协议下的 fresh/accepted benchmark；
- `Pass-Aware Exact-N Tuned CUB` 是最终优化版 CUB；
- 这张图**不包含最终跨 backend selector**，因为它的任务是展示算法演进与 CUB 优化前后对比。

---

## fig04 — 经典算法 / 最终优化 CUB：相对 CUB Default 的加速比曲线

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
- 建议把 classic 曲线放浅一点，把 `CUB-PA` 放深色粗线；
- 若 CPU tiny-N 的超大优势会让 y 轴过于夸张，可使用 log y 轴；
- 图注必须明确：
  - CPU/GPU resident-input 语义不同；
  - H2D/D2H 未计时；
  - 这张图是“经典算法与现代 CUB”展示，不等价于最终 selector 图。

---

## fig05 — 最终发现：Final Selector 与 CUB Default 的时间曲线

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
  - `Pass-Aware Exact-N Tuned CUB`
  - 或 F/index3 最终冻结出的真实 winner
- 图注必须写明：
  - CPU = host-resident input
  - GPU = device-resident input
  - Transfer excluded
- 这张图要清楚说明“这是新的 dispatch 发现”，不能让人误以为我们在说 GPU kernel 本身全都更快了。

---

## fig06 — 最终发现：Final Selector 相对 CUB Default 的加速比曲线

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

- 明显标出：
  - `N=256`
  - `N=1024`
  - `N=4096`
- 图中注明总体指标：
  - `Final Selector vs CUB Default GM`
  - 若可行，也标 `vs final optimized CUB`
- 图中需要简短说明 tiny-N 为何会有大收益：
  - 并不是算上搬运时间后“作弊”
  - 而是即使只算 resident-input compute time，tiny-N 上 CPU 串行仍更快

---

## fig07 — 最终精确 N winner map / dispatch map

### 文件名

```text
fig07_final_winner_map
```

### 目的

把最终 exact-N 选择结果做成**一眼就能懂**的可视化图，而不是只给一堆表格或文字。

### 图类型（推荐二选一）

优先推荐：

- **横向 exact-N winner map**
  - x 轴：`N (log2)`
  - y 轴：固定单行或少量类别
  - 每个 N 一个标记，标记旁写 winner 名称

或：

- **分类色块图**
  - 每个 N 一个色块
  - 不同颜色表示不同 winner
  - 上方/下方写 full name 或缩写

### 必须表达的信息

- 每个 Core-11 N 的最终 winner
- winner 属于哪一类：
  - CPU Serial Reduction
  - CUB Default
  - Best Single Global Tuned CUB
  - Pass-Aware Exact-N Tuned CUB
  - 其他如果 F/index3 最终结果确实如此
- unknown `N=257` fallback `CUB Default` 应在图注或角落小框中说明

### 关键要求

- 这张图要比之前那个简单散点图更美观、更直观；
- 要适合放 PPT，不要像科研 debug 图；
- 名称不能过长导致图中挤满字；
- 如使用缩写，必须配缩写说明块。

---

# 6. 备份图（B 类，也要生成）

---

## fig08 — CUB 最终 per-N winner family map（仅 CUB 内部）

### 文件名

```text
fig08_final_cub_only_winner_map
```

### 目的

专门展示 **CUB 内部** 最终每个 N 选的是哪一类策略（例如 Default / Single Global / Pass-Aware）。  
这个图适合老师追问：

> “那你们最终 CUB 自己内部到底是怎么 dispatch 的？”

---

## fig09 — N=1024 局部放大图 / 重点案例图

### 文件名

```text
fig09_n1024_case_study
```

### 目的

N=1024 是我们最重要的局部优化案例之一，最好有单独一张图说明。

### 建议内容

- 只展示 `N=1024`
- 比较：
  - CUB Default
  - Best Single Global Tuned CUB
  - Exact-N Workload-Aware Tuned CUB
  - Pass-Aware Exact-N Tuned CUB（如与该 N 相关）
  - Final Selector
- 图类型可用柱状图或点图
- 必须标出 speedup vs CUB Default

---

## fig10 — 最终 headline results summary 图

### 文件名

```text
fig10_headline_results_summary
```

### 目的

做成一张**结果摘要图**，适合答辩最后总结页。

### 建议内容

可做成简洁信息图或大数字摘要，至少展示：

- Best confirmed CUB-only aggregate gain vs CUB Default
- Final CUB-PA aggregate gain vs CUB Default（如果这是最终 freeze 采用指标）
- Final BA-Selector aggregate gain vs CUB Default
- Max workload-specific gain
- tiny-N CPU winner count
- classic GPU winner count
- CUB winner count

> 这张图更偏“汇总海报风格”，但数字必须来自最终冻结数据。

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
4. Exact-N Workload-Aware Tuned CUB
5. Controlled-Environment Exact-N Tuned CUB
6. Pass-Aware Exact-N Tuned CUB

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
- Pass-Aware Exact-N Tuned CUB（可作为现代优化收束）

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
- 某个特定 N：Pass-Aware Exact-N Tuned CUB 占优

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
- Pass-Aware Exact-N Tuned CUB vs CUB Default（aggregate）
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
  - Pass-Aware Exact-N Tuned CUB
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

> 仅为 Codex 的执行提示，最终以 F/index3 冻结结果为准。

## CUB 优化过程图（fig01 / fig02 / tab02 / tab04）

优先使用：

- CUB Default：B/index10 或 F/index3 final frozen provenance
- Official-Space Tuned CUB：B/index2 accepted final official evidence
- Best Single Global Tuned CUB：B/index5 / B/index7 / B/index8 里最终采用的正式结果
- Exact-N Workload-Aware Tuned CUB：B/index7 / B/index8 冻结结果
- Controlled-Environment Exact-N Tuned CUB：B/index9
- Pass-Aware Exact-N Tuned CUB：B/index10

注意：  
这些图表是“优化过程展示”，允许使用历史 accepted canonical evidence，但要在 provenance 表中讲清楚来源。

## classic 对比图（fig03 / fig04 / tab03）

优先使用：

- CPU Serial Reduction：F/index3 final CPU FP32 result（若需要单独展示“经典起点”）
- classic GPU algorithms：G/index1 final accepted classic NVBench evidence
- CUB Default：同上 accepted final CUB evidence
- Pass-Aware Exact-N Tuned CUB：B/index10 / F/index3 frozen result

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

---

# 13. 推荐主答辩排版顺序（建议，不强制）

推荐在答辩 PPT 中按下面顺序使用：

1. `tab01` 名称/缩写说明（可简短）
2. `fig03` 经典 Reduce 优化史时间曲线
3. `tab03` 经典算法优化史总结表
4. `fig01` CUB 优化全过程时间曲线
5. `fig02` CUB 优化全过程 speedup 曲线
6. `tab02` CUB 优化阶段总结表
7. `fig05` Final Selector vs CUB Default 时间曲线
8. `fig06` Final Selector speedup 曲线
9. `fig07` Final winner map
10. `tab05` 最终跨 backend winner 表
11. `tab06` Final headline results 摘要表

附录页再放：

- `fig04`
- `fig08`
- `fig09`
- `fig10`
- `tab04`
- `tab07`
- `tab08`

---

# 14. 一句话执行摘要

> **请生成一套适合答辩直接使用的最终图表：既要完整展示经典 Reduce 优化史，也要完整展示我们对 CUB 的每一步优化，还要单独清楚展示最终 backend/algorithm-aware dispatch 的新发现；图表必须美观、直观、去除内部代号，并且所有数字都严格来自 F_final_validation/index3 最终冻结数据或已接受的 canonical historical evidence。**
