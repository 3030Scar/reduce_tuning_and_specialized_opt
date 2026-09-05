# B_strong_cub/index3 — Fast-Track Extended + Pass-Aware Closure

## 0. 本轮决策

**决策：进入 Stage B 下一阶段，但采用 selection-oriented Fast Track，不执行大规模 Extended-Space exhaustive search。**

`B_strong_cub/index2` 已正式 `PASS`，Official-Space 关闭。

当前有效事实：

```text
Official nominal candidates = 1044
Official pass1 valid = 1044 / 1044
Competitive pass2 valid = 86 / 86
Correctness failure = 0
Hard environment failure = 0

Official two-pass Project Global leader:
ipt_8.tpb_512.ipv_1
aggregate score = 1.020114

NVIDIA-compatible best observed score ≈ 1.008767
```

当前证据表明：

> Official policy tuning 在目标 RTX 4060 Laptop 上存在真实收益，但总体只有约几个百分点；继续大规模扩大 TPB/IPT 数值搜索的工程收益已经不足。

因此本轮目标不再是：

```text
“尽可能穷尽所有 CUB policy 组合”
```

而是：

> **快速验证 Official-Space 缺失的关键 categorical knob 是否还能带来有意义的额外收益，并用一个小型 Pass-Aware probe 关闭 Strong CUB baseline。**

本轮完成后必须停止，由网页端 GPT 决定是否进入 weak-regime / profiling。

---

# 1. 项目阶段定位

本轮统一称：

```text
B/index3 — Fast-Track Extended + Pass-Aware Closure
```

它仍属于：

```text
Stage B — Strong CUB construction
```

但替代原计划中的：

```text
大规模 Extended-Space
→ 单独 Pass-Aware 大阶段
```

原因是本项目属于短周期超算队选拔展示，而非论文投稿。

本轮采用：

```text
selection-grade evidence
```

而非 publication-grade exhaustive evidence。

不得为了保持旧阶段形式而机械扩大实验。

---

# 2. 本轮科研问题

只回答两个问题。

## Q1

Official-Space 没有覆盖的：

```text
Vec = 1
LOAD_LDG
RAKING_COMMUTATIVE_ONLY
```

是否能在已有高性能 TPB/IPT 区域中带来明显额外收益？

## Q2

允许：

```text
multi_tile != single_tile
```

后，是否存在明显的 small-N / transition 改善，使当前 global tied policy baseline 明显低估 CUB 能力？

除此之外的问题全部延期。

---

# 3. 明确停止扩大 TPB/IPT 大搜索

本轮禁止重新运行：

```text
TPB 128..1024
×
IPT 7..24
×
Extended categorical knobs
```

也禁止继续向 TPB/IPT 数值边界外机械扩展。

原因：

- Official 1044 已完整搜索；
- top candidate 没有形成明确数值边界 hit；
- 当前主要未知量已经从 TPB/IPT 转为 categorical knob；
- build cost 已成为主要时间瓶颈。

后续 TPB/IPT 只允许围绕本 decision 指定 seed 做定向 search。

---

# 4. Extended Phase E1 — categorical knob screen

## 4.1 TPB/IPT seeds

使用以下固定 seed pair：

```text
(IPT=8,  TPB=512)   # Official global leader region
(IPT=18, TPB=448)
(IPT=16, TPB=448)
(IPT=12, TPB=448)
(IPT=10, TPB=448)   # Small regime
(IPT=20, TPB=192)   # Medium regime
(IPT=12, TPB=896)   # Large regime
(IPT=16, TPB=256)   # CUB Default neighborhood
(IPT=12, TPB=768)
(IPT=9,  TPB=800)
```

不得因为某个频率 histogram 看起来高就额外加入几十个 seed。

---

## 4.2 categorical combinations

对每个 seed 搜索：

```text
Vec:
  1
  2
  4

Load:
  LOAD_DEFAULT
  LOAD_LDG

Algorithm:
  WARP_REDUCTIONS
  RAKING_COMMUTATIVE_ONLY
```

理论最大：

```text
10 × 3 × 2 × 2 = 120 candidates
```

其中与 `B/index2` 完全相同的：

```text
WARP_REDUCTIONS
LOAD_DEFAULT
Vec=2/4
```

若 binary / protocol / benchmark semantics provenance 完全一致：

> 优先复用 index2 binary 与可复用 correctness evidence。

performance 若 measurement protocol 完全一致，也允许作为明确标记的 inherited discovery evidence 使用；若当前 orchestration 无法安全证明一致，则只复用 binary，重新 timing。

禁止：

```text
resolved-policy alias deduplication
```

`B/index2` 已证明当前 resolved tuple 不足以支持这种 equivalence。

---

# 5. Build 成本控制

本轮核心加速方式是：

```text
少编译
+
binary reuse
```

不是新造复杂 build system。

## 5.1 必须做

- exact binary provenance reuse；
- content/hash based skip；
- 所有 build 在 performance measurement 前完成；
- compile 完成后重新执行 Thermal V2；
- 记录：
  - new_build_count
  - reused_binary_count
  - build_wall_time
  - mean_build_time

## 5.2 本轮不要求

不得为了本轮专门花大量时间实现：

- 大型 multi-policy runtime-dispatch executable；
- compiler-cache research；
- alias compile dedup；
- 大型 CMake 重构。

### 可选

如果当前代码结构已经可以在很小修改下安全支持：

```text
2-way isolated parallel build
```

允许先用最多 6 个 candidate 做 engineering sanity check。

只有：

- binary provenance 正确；
- 无 output collision；
- build 时间确实下降；
- 实现修改很小；

才允许继续使用。

否则立即回退 serial build。

不得因为 build acceleration 本身延误科研主线。

---

# 6. E1 measurement protocol

保持：

```text
FP32 SUM V1
Core-11
NVBench entropy
no_batch
Adaptive Thermal V2
anchor_guard_v1
```

不修改 correctness tolerance。

每个 E1 candidate 只需要：

```text
1 valid discovery pass
```

输出：

```text
Project Global Score
Small
Medium
Large
per-N
```

E1 不做 100 × 9 final confirmation。

---

# 7. E1 → E2 advancement

E1 后只保留一个小型 finalist union。

至少包括：

```text
Global Top 6
Small Top 2
Medium Top 2
Large Top 2
```

以及任何：

```text
Project Global score
>= Official aggregate leader + 0.5 percentage point
```

的 candidate。

去重后：

```text
最多 16 candidates
```

若超过 16：

按 Project Global 排序截断，但必须至少保留每个 regime 的 best。

---

# 8. Extended Phase E2 — independent confirmation

E2 finalists：

```text
最多 16
```

执行：

```text
第二个 independent seed
完整 Core-11
```

计算两遍 aggregate。

当前 Official baseline 固定为：

```text
Official two-pass leader score = 1.020114
```

定义内部工程判断：

## Material Extended Gain

若 Extended finalist 的 two-pass aggregate：

```text
>= 1.030
```

即相对于 CUB Default 达到约 3% global gain，

或者相对 Official leader 多获得约：

```text
>= 1 percentage point
```

则：

```text
material_extended_gain = true
```

另外，如果 Global 不满足，但 Medium 或 Large 在两遍中都相对当前 Official regime best 增加：

```text
>= 1.5 percentage points
```

也标记：

```text
material_regime_gain = true
```

这些只是 selection-oriented engineering gate，不声称 statistical significance。

---

# 9. 禁止继续自动扩大 Extended

E2 完成后，无论结果如何：

> **不得继续创建第二轮大规模 TPB/IPT Extended search。**

如果收益很大：

保留 best Extended policy，进入 Pass-Aware closure。

如果收益很小：

直接接受结论：

> Categorical Extended tuning 对当前 GPU / workload 的额外收益有限。

然后同样进入 Pass-Aware closure。

本轮不允许陷入 tuning rabbit hole。

---

# 10. Pass-Aware Fast Closure

本轮直接完成一个小规模：

```text
multi_tile != single_tile
```

sanity / closure experiment。

目的不是穷尽所有 policy pair，而是排除最明显的：

> “global tied policy 因 small-N single-tile 不合适而被严重低估”

问题。

---

## 10.1 Multi policy

选择最多：

```text
2 个
```

multi candidates：

1. 本轮 Extended two-pass Global best；
2. 若它与 Official leader 不同，再加入当前 Official leader 或 Large best 中更合适的一个。

不得超过 2 个。

---

## 10.2 Single policy candidates

每个 multi 最多测试以下 8 个 single policy seed：

```text
A. same-as-multi control
B. IPT=10, TPB=448        # official small regime
C. IPT=8,  TPB=512        # official global region
D. IPT=16, TPB=256        # CUB default neighborhood
E. IPT=8,  TPB=128
F. IPT=4,  TPB=128
G. IPT=8,  TPB=64
H. 当前 E1/E2 small-regime best categorical policy
```

对 E/F/G：

若 public CUB policy interface 或当前 implementation 明确不允许该组合：

```text
SKIPPED_UNSUPPORTED
```

不得为了凑数量修改 upstream。

总 pass-aware candidate：

```text
<= 16
```

---

# 11. Pass-Aware first screen workload

第一遍只跑：

```text
2^8
2^10
2^12
2^14
2^16
2^24
2^28
```

前 5 个用于 single/transition，

最后 2 个用于确认 multi 性能没有明显破坏。

排序优先看：

```text
Small/Transition GM
```

同时设最简单的 engineering guard：

若：

```text
Large sanity
```

明显比其对应 multi-only policy 慢超过约 2%，则淘汰。

不为这个 gate 做复杂 CI。

---

# 12. Pass-Aware finalists

Pass-Aware screen 后最多取：

```text
Top 4
```

跑完整 Core-11 第二遍。

若最佳 pass-aware policy 相比最佳 tied policy：

```text
Global improvement >= 0.5 percentage point
```

或者：

```text
Small/Transition improvement >= 2 percentage points
且 Medium/Large 基本不退化
```

则保留为：

```text
Fast-Track Strong CUB
```

否则：

> 直接保留最佳 tied Extended/Official policy 作为本项目后续 Strong CUB baseline。

不得继续做第三轮 coordinate search。

---

# 13. Selection-grade final confirmation

本轮不执行旧 publication-style：

```text
100 samples × 9 independent rounds
```

对最终只保留：

```text
CUB Default
Official leader
最终 Fast-Track Strong CUB
```

若 Official leader 与最终 Strong CUB 相同则去重。

创建：

```text
selection_final_v1
```

建议：

```text
50 cold samples / state
3 independent rounds
randomized + interleaved
Core-11
```

继续：

- correctness；
- Thermal V2；
- anchor guard；
- paired speedup。

这组结果的定位明确写成：

```text
selection/demo confirmation
```

而不是 publication-grade final evidence。

如果已有 NVBench / runner 结构使 50 samples 不方便而 100 samples 没有明显额外时间成本：

```text
允许保留 100 samples
```

但 independent rounds 仍只要求：

```text
3 rounds
```

不得自动扩到 9/15 rounds。

---

# 14. 本轮之后的强制路线 gate

本轮结束后禁止继续自行新增 CUB tuning。

summary 必须给网页端 GPT 一个明确建议：

## 情况 A

如果 Extended / Pass-Aware 相比 Official leader 仍只有：

```text
< 1 percentage point global additional gain
```

且不存在明显的新 regime gain：

建议：

```text
STOP further CUB tuning
→ 进入 weak-regime / profiling / structural optimization
```

## 情况 B

如果找到非常明显的：

```text
>= 1 percentage point additional global gain
```

或：

```text
明显 regime-specific gain
```

同样不自动扩大搜索，只报告：

```text
Fast-Track Strong CUB
```

下一步由网页端 GPT 决定 profiling 哪些 workload。

换句话说：

> **无论本轮结果好坏，都不要再自动开始另一轮大规模 tuning。**

---

# 15. 关于实验严谨度的项目规则更新

同步最小修改到：

```text
GPU_Reduce_统一评估框架设计思路.md
GPU_Reduce_多阶段实验与决策工作流.md
```

加入一条明确的项目现实约束：

> 本项目当前目标是短周期超算队选拔展示，而非论文投稿。探索阶段优先保证结论方向正确、correctness 有效、baseline 公平、raw evidence 可追溯；不要求每个搜索阶段都采用 publication-grade exhaustive search 与最大重复次数。

区分：

```text
discovery / selection-grade
publication-grade
```

允许网页端 decision 在时间受限时：

- 缩小 search space；
- 减少 finalists；
- 减少 independent rounds；
- 使用 adaptive early stop；
- 跳过收益明显不足的进一步 refinement。

但以下底线不得放宽：

```text
correctness
baseline semantics
raw evidence retention
不伪造性能
不删除失败记录
不把不稳定结果宣传为稳定结论
third_party clean/pinned
```

---

# 16. Handoff 进一步精简

上一轮 `metrics.json` 已包含大量完整 label 列表和 pass delta，网页端负担偏大。

本轮默认：

```text
result/
├── summary.md
└── metrics.json
```

只有 blocker 才增加：

```text
issues.md
```

## summary.md

目标：

```text
约 3–6 KiB
```

只写：

- status；
- candidate/build 数；
- Official vs Extended vs Pass-Aware 最佳成绩；
- categorical knob 结论；
- 是否存在 material gain；
- final Fast-Track Strong CUB；
- 下一阶段建议；
- canonical evidence root。

## metrics.json

目标：

```text
<= 40 KiB
```

不得再嵌入：

- 全 competitive pool label；
- 全 candidate list；
- 全 pass delta list；
- 完整 per-candidate matrix；
- 完整 alias list。

只保留：

```text
status
blockers

baseline
  official_leader
  official_score

extended
  candidate_count
  reused_binary_count
  new_build_count
  build_wall_time
  top10
  global_best
  regime_best
  material_extended_gain
  material_regime_gain
  knob_summary

pass_aware
  candidate_count
  top4
  best
  gain_vs_best_tied

selection_final
  rounds
  samples
  per_n_speedup
  global_score
  worst_speedup

cost
  build_wall_time
  measurement_wall_time

canonical_paths
```

完整 ranking 存：

```text
results/experiments/<id>/analysis/
```

只在 metrics 中给 path。

---

# 17. Schema 小修正

上一轮：

```text
completion.binary_reused = 225
```

但部分 phase-specific 字段又报告：

```text
binary_reused = 0
```

容易造成 handoff 语义混乱。

本轮明确拆成：

```text
binary_cache_hits_total
binary_cache_hits_current_phase
binary_provenance_records_reused
new_binary_builds
```

不要让同一个 `binary_reused` 表示不同概念。

---

# 18. 本轮验收标准

本轮 `PASS` 不要求 exhaustive Extended。

满足以下即可：

1. index2 Official evidence 未覆盖；
2. new experiment identity 正确；
3. categorical E1 完成；
4. finalist E2 完成；
5. correctness 0 unresolved failure；
6. Extended categorical knob 已形成明确工程结论；
7. small Pass-Aware probe 完成；
8. 最终 Strong CUB candidate 已选定；
9. selection_final_v1 完成；
10. build/reuse 成本有 compact summary；
11. handoff <= 本 decision 规定规模；
12. 未进入 weak-regime / NCU / external SOTA / specialized implementation；
13. CCCL pinned + clean。

允许：

```text
unsupported pass-aware candidate
```

只要如实记录且不影响整体 closure。

---

# 19. 本轮网页端必须能够直接回答的问题

summary 最后必须直接回答：

1. Extended categorical knob 是否值得？
2. `LOAD_LDG` 是否有效？
3. `Vec=1` 是否有效？
4. `RAKING_COMMUTATIVE_ONLY` 是否有效？
5. Extended 最终比 Official 多快多少？
6. Pass-Aware 是否值得？
7. 最终 Fast-Track Strong CUB 是谁？
8. 它相对 CUB Default 的 Global / Small / Medium / Large 收益是多少？
9. 是否还有继续 tuning 的工程价值？
10. 下一轮是否应该进入 weak-regime / profiling？

---

# 20. 明确禁止

本轮禁止：

1. 再跑 1000+ candidate Extended search；
2. 扩 TPB/IPT 大边界；
3. alias/resolved-policy dedup；
4. 修改 CCCL upstream；
5. 100×9 全 candidate confirmation；
6. 15-round AMBG escalation；
7. 第三轮以上 finalist refinement；
8. 为了统计漂亮反复跑到结果满意；
9. Nsight Compute；
10. external SOTA；
11. specialized kernel；
12. 自动创建下一阶段 decision。

---

# 21. 给 Codex 的最终提醒

这轮最重要的目标不是：

> “把 CUB tuning 再做得更完整。”

而是：

> **用尽量少的额外时间确认：Official-Space 没覆盖的几个关键 knob 和 single/multi 分离到底还能不能带来明显收益。**

`B/index2` 已经证明 exhaustive TPB/IPT tuning 的 global 收益大约只有几个百分点，同时 build 成本远高于 measurement 成本。

因此本轮应始终优先：

```text
减少 candidate
复用 binary
快速筛 categorical knob
快速关闭 Pass-Aware
```

而不是继续追求搜索完备性。

如果最终额外只能再提升零点几个百分点，这不是失败。

它本身就是下一阶段的重要研究结论：

> **在目标 RTX 4060 Laptop + FP32 SUM Core-11 上，CUB policy-level optimization 的可利用空间已经较小，继续获得显著收益更可能需要 workload-aware structural specialization。**

完成本 decision 后停止。