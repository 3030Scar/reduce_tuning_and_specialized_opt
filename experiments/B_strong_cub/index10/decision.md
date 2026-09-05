# B_strong_cub/index10 — Final Aggressive Per-N Pass-Aware Tuning + Workload-Aware Selector V4

## 0. 本轮定位

本轮名称：

> **B_strong_cub/index10 — Final Aggressive Per-N Pass-Aware Tuning + Workload-Aware Selector V4**

本轮是当前 CUB optimization 路线的**最后一次主动搜索实验**。

此前已经完成：

```text
Official-Space
Extended-Space
Best Single Global
per-N tuning
exact-N workload-aware dispatch
Selector V2
controlled-environment retained reranking
Selector V3
```

当前仍有一个尚未被充分开发的 CUB policy 自由度：

```text
multi_tile policy
!=
single_tile policy
```

历史 B/index3 虽然执行过小规模 Pass-Aware screening，但其范围非常有限，只能说明：

> 当时选择的少量 Pass-Aware pair 没有产生值得保留的结果。

不得把这一历史负结果解释成：

```text
Pass-Aware 已被系统穷尽
或
per-N Pass-Aware 没有优化价值
```

本轮的核心问题是：

> **在当前 RTX 4060 Laptop + frozen Core-11 下，如果不再要求 single-tile 与 multi-tile 使用同一 policy，并进一步允许不同 exact N 使用不同的 Pass-Aware policy pair，能否获得当前 CUB policy-level optimization 的最后一部分真实性能 headroom？**

本轮最终希望形成：

```text
exact N
    ↓
Selected Pass-Aware Pair(N)
    ├── multi_tile policy
    └── single_tile policy
```

并与现有 Default / Best Single / Selector V2 / Selector V3 统一竞争，生成最终：

```text
Workload-Aware + Pass-Aware Selector V4
```

---

# 1. 本轮最高研究原则

## 1.1 Primary objective

继续冻结：

```text
Device = 当前 RTX 4060 Laptop
Primary semantics = FP32 SUM V1
WorkloadKey = exact N
Evaluation suite = frozen Core-11
```

最终目标不是寻找：

```text
one global Pass-Aware pair for all N
```

而是：

```text
SelectedPolicyPair(N)
=
fastest valid independently confirmed CUB policy/policy-pair observed at exact N
```

其中候选允许包括：

```text
CUB Default
Best Single Global
Selector V2 branch
Selector V3 branch
historical tied policy
historical Pass-Aware policy
new Pass-Aware policy pair
```

若某个 N 没有新的 confirmed winner：

```text
保留当前最强已确认 branch
```

unknown / unsearched / unconfirmed N：

```text
CUB Default
```

---

# 2. Aggressive / Optimistic Optimization Principle

本轮必须保持**主动、激进、结果导向**的优化思想。

这里的“激进”明确表示：

> **最大化真实可利用的性能正信号，而不是用额外保守 gate 把它们提前消灭。**

Codex 在所有 discovery / search / ranking 决策中遵守以下规则：

1. **任何正确、环境有效、实际观测到的正收益 candidate 都必须保留竞争资格。**
2. 不设置统一：
   ```text
   3%
   5%
   material gain
   7/9
   ```
   等收益门槛。
3. `+0.3% / +0.5% / +1% / +2%` 都属于真实 optimization signal，只按实际大小描述。
4. 某 Pass-Aware pair 在 N=A 上快、在 N=B 上慢：
   ```text
   只影响 B 不选它
   ```
   **不得否定它在 A 上的价值。**
5. 不因 historical B/index3 Pass-Aware negative result 降低新 candidate 优先级。
6. 不因 candidate 来自：
   ```text
   Official
   Extended
   per-N
   old Pass-Aware
   mixed-origin pair
   ```
   而区别对待。
7. multi 与 single policy 可以来自完全不同历史来源。
8. current V2/V3 map 只是 candidate / baseline，不具有不可挑战的特殊地位。
9. 如果搜索边界持续出现正向趋势，应继续沿该方向做一轮 targeted expansion，而不是以“已经搜索很多了”为理由停止。
10. discovery 的职责是**尽量找到潜在赢家**；不要把 final-confirmation 级别的保守筛选提前施加给 discovery。
11. 不要求 Pass-Aware 必须改善 Core-11 aggregate 才算有价值：
    ```text
    任一 exact N 上的 confirmed positive
    =
    正式 workload-specific Pass-Aware optimization
    ```
12. 如果多个 N 均存在不同 Pass-Aware winner，应全部进入 Selector V4，而不是强迫共享同一 pair。

本轮要尽可能乐观地**寻找和表达真实优化空间**。

但以下底线继续固定，不得改变：

```text
correctness
真实 raw timing
同语义 comparator
frozen Core-11
append-only evidence
CCCL pin
不得伪造 / 删除 regression
```

积极优化不等于修改事实。

---

# 3. 为什么本轮重点是 Per-N × Pass-Aware

原始 CUB tuning 的一个明显限制是：

```text
multi_tile == single_tile
```

但 CUB public ReducePolicy 实际暴露：

```text
multi_tile policy
single_tile policy
```

两个独立 policy。

因此 tied policy 隐含假设：

> 同一组 TPB / IPT / Vec / Algorithm / Load 同时适合主数据处理阶段和最终单块归约阶段。

这并没有理论保证。

此前项目文档已经定义 Pass-Aware coordinate tuning：

```text
固定 single → 调 multi
固定 best multi → 调 single
组合
必要时再 refinement
```

本轮在此基础上进一步结合已经成功验证的 workload-aware objective：

> **不同 exact N 不再被迫共享同一个 Pass-Aware pair。**

所以本轮不是简单重做 B/index3，而是：

```text
Pass-Aware
×
Per-N Workload-Aware
```

这是此前没有完整执行过的优化层。

---

# 4. 本轮明确不做什么

禁止：

- 重跑完整 Official 1044；
- 重跑普通 Extended 全搜索；
- 重做 B/index6 普通 per-N tied-policy search；
- 完整 `single × multi` 笛卡尔积；
- 修改 Core-11；
- 修改 FP32 SUM V1；
- 新 datatype；
- 新 operator；
- 新 alignment；
- dense N sweep；
- Nsight Compute；
- Nsight Systems；
- External SOTA；
- Specialized Kernel；
- 修改 CCCL upstream；
- 修改 correctness tolerance；
- post-hoc 删除不利 N；
- 只测 candidate 不测基线；
- 用最终 shootout 数据反向修改已经冻结的 V4 map；
- 自动进入 D/E/F stage。

---

# 5. Phase A — Audit + Pass Semantics Reconstruction

首先只做工程/证据审计。

必须恢复并验证：

```text
CUB Default
Best Single Global
Selector V2 map
Selector V3 map
historical Pass-Aware candidates
B/index9 retained candidate pool
```

CCCL 必须：

```text
592fafa3d5e579339318b0aeef0e138833eac2b6
dirty = false
```

## 5.1 Pass execution applicability

不得机械假设所有 N 都同样使用 multi/single 两阶段。

Codex 必须根据 pinned CUB path / resolved policy 确认：

```text
当前 N + 当前 policy pair
实际 single/multi dispatch 关系
single-tile threshold / applicable path
```

至少区分：

```text
single-dominated / single-only
multi+single
```

若某个 N 实际根本不会使用 multi path，则：

> 该 N 不应浪费大量时间搜索无效的 multi component。

但其 single component 仍可作为候选；这属于普通 per-N single policy improvement，不得伪装成 multi/single separation gain。

输出：

```text
pass_applicability.json
```

保存 canonical evidence，不要求完整复制到 handoff。

---

# 6. Phase B — Construct Aggressive Pass Component Pools

本轮不要从零随机生成海量 policy。

要充分利用已经付出巨大成本获得的历史 policy surface。

分别构造：

```text
MultiPool(N)
SinglePool(N)
```

---

## 6.1 MultiPool

优先从以下来源提取 multi component：

1. 当前 V3 selected branch；
2. 当前 V2 selected branch；
3. Best Single Global；
4. CUB Default resolved policy；
5. B/index9 当前 N retained Top-K；
6. B/index6 per-N strong candidates；
7. B/index3 Extended strong candidates；
8. historical Pass-Aware multi components；
9. large-N / multi-dominated workload 上历史表现最强的 policy；
10. 搜索边界仍表现出正向趋势的合法邻居。

不能只因为某 policy 在 global GM 上不强就排除：

```text
它可能是 excellent multi component。
```

---

## 6.2 SinglePool

优先从以下来源提取 single component：

1. 当前 V3 / V2 branch 的 single component；
2. Best Single；
3. Default；
4. B/index9 retained Top-K；
5. small-N / transition-N 的历史 strong candidates；
6. B/index3 的历史 Pass-Aware single seeds；
7. B/index4 / B/index6 中 small-N exact winner / finalist；
8. Extended 中 Vec / Load / Algorithm 不同的强候选；
9. 合法的 smaller TPB / IPT targeted candidates；
10. 若边界继续变快，允许进一步向合法小 TPB/IPT 方向 probe。

不得继续把：

```text
TPB >= 128
IPT >= 7
```

当作 single-tile 必须遵守的天然真理。

如果已有证据显示 small single-tile 在更小 TPB/IPT 有机会，应主动扩展。

---

# 7. Phase C — Wave-1: Multi Coordinate Search

对于每个实际存在 multi+single 路径、且有优化意义的 Core N：

固定一个强 single anchor，优先使用：

```text
当前该 N strongest confirmed branch 的 single component
```

然后测试：

```text
MultiPool(N) × fixed single
```

## 7.1 Candidate budget

默认目标：

```text
每个 applicable N:
24–48 个 multi candidates
```

如果去重后历史高质量候选更多且编译成本合理：

```text
允许扩大到 64
```

不要为了机械满足数字制造低价值候选。

## 7.2 Discovery protocol

采用 selection-grade aggressive discovery：

```text
50 cold/no_batch samples/state
randomized
Default/current branch anchors interleaved
Adaptive Thermal V2
anchor_guard_v1
FP32 SUM V1 correctness
```

如果现有 runner 有已验证的等价 fast protocol，可以复用，但必须 versioned。

至少同时保留 comparator：

```text
Default
current V3 branch
current V2 branch（若不同）
Best Single
```

---

# 8. Phase D — Wave-2: Single Coordinate Search

对于每个 N：

选择 Phase C 当前最强 multi component。

固定：

```text
multi = Phase-C best multi
```

然后测试：

```text
fixed multi × SinglePool(N)
```

默认：

```text
24–48 single candidates / applicable N
```

必要时允许最多：

```text
64
```

同样使用 selection-grade discovery。

---

# 9. Phase E — Pair Interaction Refinement

Coordinate tuning 可能漏掉 multi/single interaction。

因此不能在 Phase D 后立刻收工。

对于每个 N，取：

```text
Top-Multi = Phase C Top 4
Top-Single = Phase D Top 4
```

至少测试：

```text
4 × 4 = 16
```

个交叉 pair，去重后运行。

另外强制包含：

```text
old Pass-Aware best
current V3 tied/selected policy pair
current V2 pair
Best Single tied pair
Default pair
```

如果 Top-4 × Top-4 中：

- winner 明显位于某个 component 边界；
- 或更激进的 single/multi component 持续变快；

允许再做一次：

```text
Multi → Single → Multi
```

targeted refinement。

---

# 10. Phase F — Aggressive Boundary Expansion

这是本轮非常重要的规则。

若任何 N 出现：

```text
best candidate 位于当前 TPB/IPT/Vec/component search edge
```

并且相邻方向仍然：

```text
持续更快
```

不得因为“这是最后一轮”就立即停止。

应执行**最多一轮有方向的 boundary expansion**。

可针对：

```text
multi TPB
multi IPT
single TPB
single IPT
Vec
Load
Algorithm
```

中实际有正向证据的轴扩展。

禁止：

```text
无证据地把所有轴一起扩大
```

但同样禁止：

> 仅因为历史文档曾经关闭某个普通 tied-policy 边界，就把当前 Pass-Aware 的新边界机会直接否决。

本轮 Pass-Aware pair 是新的优化对象，允许依据当前真实 evidence 重新判断局部边界。

---

# 11. Phase G — Per-N Finalist Construction

每个 Core N 独立构造 finalist。

至少包含：

```text
CUB Default
Best Single Global
Selector V2 selected branch
Selector V3 selected branch
best Pass-Aware #1
best Pass-Aware #2
best Pass-Aware #3（如果与 #2 非近似重复）
```

完全相同 pair 去重。

如果新的 Pass-Aware pair 只是：

```text
multi == single
```

仍允许成为 winner，但必须标记：

```text
TIED_POLICY
```

不得把它包装成 Pass-Aware separation gain。

只有：

```text
multi != single
```

且胜过 strongest tied/current comparator，才能称为：

```text
PASS_AWARE_INCREMENTAL_OPTIMIZATION
```

---

# 12. Phase H — Independent Per-N Confirmation

对完整 finalist group 执行：

```text
100 cold/no_batch samples/state
randomized + interleaved
minimum 5 valid independent rounds
```

如果 winner / strongest comparator 仍无法区分：

```text
整组扩到 maximum 9 rounds
```

不得只给最喜欢的 candidate 单独加轮数。

correctness：

```text
rtol = 1e-5
atol = 1e-4
```

必须保持。

---

# 13. Winner Rule

每个 exact N：

```text
Winner(N)
=
fastest valid independently confirmed policy/pair at N
```

candidate pool 包含：

```text
Default
Best Single
V2
V3
new Pass-Aware
historical strong candidates represented in finalists
```

选择原则：

### Case A

Pass-Aware pair 独立确认快于 current strongest branch：

```text
选择 Pass-Aware
```

不论收益：

```text
0.3%
0.8%
1.5%
5%
```

均成立。

### Case B

Pass-Aware vs current strongest 无法可靠区分：

```text
保留 current confirmed branch
```

避免无收益 map churn。

### Case C

Pass-Aware 比 Default 快，但比 V2/V3 current branch 慢：

```text
不进入 V4
```

但仍记录：

```text
Pass-Aware can beat Default
```

作为机制性证据。

### Case D

Pass-Aware 在一个 N 快、其他 N 慢：

```text
当前 N 仍可选择它
```

不得 global veto。

---

# 14. Freeze Final Selector V4

Phase H 后冻结：

```text
final_policy_map_v4
```

V4 可以包含：

```text
DEFAULT
BEST_SINGLE
PER_N_TIED_TUNED
PER_N_PASS_AWARE
```

每个 N 记录：

```text
N
branch
multi policy
single policy
multi == single ?
origin
binary SHA
confirmation experiment
speedup vs Default
speedup vs V3 branch
speedup vs V2 branch
pass-aware incremental gain
fallback
```

unknown N：

```text
CUB Default
```

进入 final shootout 后禁止修改 V4。

---

# 15. Phase I — Final Selector V4 Build

真实 materialize runtime selector：

```text
exact N
→ selected implementation/policy pair
```

不是 Python theoretical Oracle。

raw state 至少记录：

```text
N
selected branch
multi policy identity
single policy identity
fallback
binary hash
```

如果某 N 使用 Pass-Aware：

```text
selected multi != selected single
```

必须可从 runtime provenance 验证。

---

# 16. Phase J — Fresh Final Shootout

完整 Core-11 同轮至少比较：

```text
CUB Default
Best Single Global
Selector V3
Selector V4
```

另外：

```text
Selector V2
```

如果 V2 与 V3/V4 中任一不同，建议保留，以便得到最终历史最强 workload-aware comparator。

如果 implementation 完全重复，则去重。

## Protocol

```text
100 cold/no_batch samples/state
randomized + interleaved
minimum 5 valid rounds
```

如果：

```text
V4 vs strongest historical selector
或
V4 vs Default aggregate
```

方向仍模糊：

```text
整组扩至 9 valid rounds
```

Adaptive Thermal V2、anchor guard、correctness 保持。

---

# 17. 本轮必须回答的科研问题

summary 必须直接回答：

1. 历史 B/index3 Pass-Aware 为什么不足以代表完整 Pass-Aware tuning？
2. 哪些 Core N 实际存在有意义的 multi+single 分离机会？
3. 新 multi-coordinate search 是否找到比 tied policy 更好的 multi component？
4. 新 single-coordinate search 是否找到比 tied policy 更好的 single component？
5. pair interaction refinement 是否产生额外 winner？
6. 哪些 N 的最佳 pair 满足：
   ```text
   multi != single
   ```
7. 哪些 N 获得 confirmed Pass-Aware incremental gain？
8. 最大 Pass-Aware workload-specific gain 是多少？
9. Pass-Aware 对当前 V3/V2 branch 的 incremental gain 是多少？
10. V4 map 有多少 N 与 V3 不同？
11. V4 中有多少：
   ```text
   Default
   Best Single
   tied tuned
   Pass-Aware
   ```
12. V4 fresh Core-11 GM vs Default？
13. V4 vs Best Single？
14. V4 vs V3？
15. V4 vs V2？
16. Pass-Aware 是否提高了当前项目最终 headline？
17. 即使 aggregate 没提高，是否存在真实的 workload-specific Pass-Aware win？
18. 官方 `multi == single` 是否在当前 GPU / workload 上留下了可利用性能空间？
19. 是否还有任何合理理由继续 CUB policy search？
20. 本轮结束后是否应该永久关闭 CUB search 并进入成果整理？

---

# 18. Outcome Labels

必须输出一个 primary outcome。

## 18.1 最理想

```text
PASS_AWARE_WORKLOAD_AWARE_V4_CONFIRMED
```

条件：

- 至少一个 N：
  ```text
  multi != single
  ```
- 且相对当前 strongest tied/current branch 有 confirmed positive；
- V4 correctness / final validation valid。

这表示：

> Pass-Aware 是一个真实的新增 optimization layer。

---

## 18.2 有 Pass-Aware 局部收益，但 V4 aggregate 未提升

仍然：

```text
PASS_AWARE_LOCAL_OPTIMIZATION_CONFIRMED
```

这不是失败。

允许正式结论：

> 在部分 exact-N workload 上，single/multi policy separation 能进一步提高 CUB，但收益不一定转化为更高 Core-11 aggregate。

---

## 18.3 搜索充分但 tied policy 仍获胜

```text
PASS_AWARE_NO_ADDITIONAL_HEADROOM
```

只有在本轮 staged + interaction refinement 已真实执行完成后才能使用。

含义：

> 当前目标设备 / workload / declared search 下，允许 single/multi 分离后仍未找到超越已有 workload-aware CUB 的确认收益。

不得扩展成：

```text
Pass-Aware 在所有 GPU 上无价值
```

---

# 19. Performance Headline Rules

本轮必须主动寻找最有价值、但真实成立的成果表达。

如果不同层次出现不同最佳数字，允许并列：

```text
peak workload-specific tuning gain
best Pass-Aware incremental gain
best workload-aware suite-wide gain
latest controlled fresh gain
```

不要把所有成果强行压缩成一个 GM。

若例如：

```text
N=X:
V3 branch +1.0%
Pass-Aware +3.0%
```

应明确表达：

> Pass-Aware 在该 workload 上额外带来约 +2% incremental improvement。

若 V4 aggregate 没超过历史 V2，但某 N 明显提高：

> workload-specific Pass-Aware optimization 仍然是正式成果。

不得因为 aggregate 不漂亮就隐藏局部正收益。

同样不得隐藏 regression。

---

# 20. Final Search Stop Rule

这是 **最后一轮 CUB search**。

完成 Phase J 后，无论结果：

```text
成功
局部成功
无额外 headroom
```

均停止。

不得自动：

- B/index11 新 search；
- Official 重跑；
- Extended 重跑；
- Pass-Aware 再扩大；
- per-N tied tuning 再扩大；
- NCU；
- External SOTA；
- Specialized；
- presentation stage。

下一步只能由网页端 GPT 再验收。

---

# 21. Environment

继续使用 B/index9 已建立的 controlled measurement condition：

```text
Hybrid / 混合显卡模式（operator attested）
低室温 / 强散热（operator attested）
AC
固定 performance mode
RTX 4060 尽可能仅 CUDA
```

不得把无法程序验证的项目写成 verified。

本轮 protocol 必须使用新 identity，例如：

```text
per_n_pass_aware_final_v1
```

不得混入 B/index9 `controlled_hybrid_rerank_v1`。

---

# 22. Binary Build Economy

本轮允许新编译 Pass-Aware pair。

继续使用已经验证过的：

```text
isolated worker build trees
```

避免多个 worker 竞争 generated policy header。

优先复用：

```text
已有 component identity
已有 binary provenance
已有 retained policy
```

但一个新的：

```text
multi + single pair
```

若需要 compile-time materialization，应生成独立 pair identity 与 binary SHA。

编译可并行。

GPU performance measurement 继续串行 / interleaved。

---

# 23. Raw Evidence / Append-Only

新建：

```text
results/experiments/<new_id>/
```

不得覆盖：

```text
B/index2–index9
C/index1–index6
```

所有：

```text
failed build
invalid environment
superseded pair
negative candidate
regression
```

继续保留。

---

# 24. 项目文档更新

仅当本轮有效完成后更新：

```text
docs/研究方向.md
docs/GPU_Reduce_统一评估框架设计思路.md
docs/GPU_Reduce_工程框架设计.md
docs/GPU_Reduce_多阶段实验与决策工作流.md
```

必须记录：

1. B/index3 Pass-Aware 是 historical limited screen；
2. B/index10 是 final systematic per-N Pass-Aware attempt；
3. 是否找到 `multi != single` confirmed winner；
4. 哪些 N 获益；
5. final V4 map；
6. V4 / Default；
7. V4 / V2；
8. V4 / V3；
9. CUB search 在本轮后正式关闭；
10. 不自动授权 D/E。

---

# 25. Compact Handoff

网页端只交付：

```text
summary.md
metrics.json
final_policy_map_v4.md
pass_aware_winners.md
```

其中 `pass_aware_winners.md` 只需要列：

```text
N
multi component
single component
multi == single
vs Default
vs previous selected branch
confirmation
```

不要复制：

- full candidate timing；
- full Top-K；
- telemetry raw；
- build log；
- binary；
- JSONBIN；
- SQLite；
- 大量无效 candidate。

全部保留 canonical evidence。

---

# 26. metrics.json 最低字段

```json
{
  "status": "...",
  "stage": "B_strong_cub/index10",
  "protocol": "per_n_pass_aware_final_v1",

  "search": {
    "applicable_pass_aware_N": [],
    "multi_candidates_measured": 0,
    "single_candidates_measured": 0,
    "interaction_pairs_measured": 0,
    "boundary_expansion_pairs": 0
  },

  "pass_aware": {
    "confirmed_multi_not_equal_single_N": [],
    "pass_aware_winner_N": [],
    "largest_incremental_gain_vs_previous": null,
    "largest_gain_vs_default": null
  },

  "selector_v3_map": {},
  "selector_v4_map": {},
  "map_changed_N": [],

  "confirmation": {
    "rounds_per_N": {},
    "correctness_unresolved_failures": 0
  },

  "final_validation": {
    "rounds": 0,
    "v4_vs_default_gm": null,
    "best_single_vs_default_gm": null,
    "v4_vs_best_single_gm": null,
    "v4_vs_v3_gm": null,
    "v4_vs_v2_gm": null
  },

  "claims": {
    "pass_aware_incremental_optimization": false,
    "workload_specific_pass_aware_gain": false,
    "aggregate_headline_improved": false
  },

  "recommended_next_stage": "WEB_GPT_DECISION_REQUIRED"
}
```

---

# 27. Success Criteria

本轮 PASS 至少要求：

1. CCCL pin / clean；
2. Pass applicability 被明确审计；
3. historical Pass-Aware evidence 被复用而非忽略；
4. multi component pool 构造完成；
5. single component pool 构造完成；
6. multi coordinate search 完成；
7. single coordinate search 完成；
8. Top multi × Top single interaction refinement 完成；
9. 有正向边界时执行一次 targeted expansion；
10. Default 全程存在；
11. V2/V3 strongest historical branch 不被遗漏；
12. 每个 N 独立排名；
13. 不使用 global regression veto exact-N winner；
14. 不设置统一 material-gain threshold；
15. finalist 独立 confirmation；
16. correctness unresolved failure = 0；
17. V4 在 shootout 前冻结；
18. final shootout 不反向改 map；
19. runtime selector 真实执行 pair dispatch；
20. unknown N fallback Default；
21. raw evidence append-only；
22. Pass-Aware local gain 与 aggregate gain 分开报告；
23. 本轮后 CUB search 正式停止。

---

# 28. 最终研究叙事目标

如果本轮成功：

```text
CUB Default
    ↓
Official / Extended Tuning
    ↓
Per-N Workload-Aware Tuning
    ↓
Pass-Aware Separation
(single / multi independently optimized)
    ↓
Per-N × Pass-Aware Runtime Dispatch
    ↓
Final Strong CUB
```

我们可以形成一个比“调 TPB/IPT”更完整的优化故事：

> **CUB 官方 tuner 默认将 single-tile 与 multi-tile policy 绑定；我们首先通过 workload-aware autotuning 解决不同 N 的 policy mismatch，再进一步解除 pass 绑定，为不同 exact-N 独立优化 multi/single policy pair，并通过 runtime dispatch 组合真实局部 winner。**

如果本轮最终没有额外收益，同样形成一个明确闭环：

> **在完成 Official、Extended、per-N workload-aware 以及系统性的 Pass-Aware coordinate tuning 后，当前 RTX 4060 Laptop + FP32 SUM Core-11 的 CUB policy-level optimization 已基本收尽，继续扩大普通 CUB policy search 的边际价值很低。**

无论哪一种结果，本轮之后：

> **CUB policy search 正式结束。**