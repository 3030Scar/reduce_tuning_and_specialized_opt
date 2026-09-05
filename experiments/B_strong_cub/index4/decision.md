# B_strong_cub/index4 — Objective Correction: Per-Workload CUB Autotuning + Exact Dispatch

## 0. 本轮性质

这是一次**研究目标纠偏轮**。

历史 B/C 阶段的 raw evidence 不作废，但此前“寻找单一 global Strong CUB policy / 只有 global deployable policy 才算 tuning 成功”的决策目标不再代表用户真正的最终优化目标。

本轮正式重开：

```text
B_strong_cub
```

但不是重跑旧 B/index2/B/index3。

新的目标是：

> **在当前 RTX 4060 Laptop + Primary FP32 SUM V1 + 冻结 Core-11 workload suite 上，允许每个 N 使用不同 CUB policy，通过已有 evidence + 必要的 per-N targeted tuning + independent confirmation，构建 Best Observed Workload-Aware CUB Dispatch。**

最终产物允许是：

```text
N=2^8  -> policy A
N=2^10 -> policy B
N=2^12 -> Default
...
N=2^28 -> policy K
```

未知 N：

```text
-> CUB Default
```

这不是“作弊”，而是本课题明确研究的 hardware/workload-aware autotuning。

---

## 0. 不可违背的核心优化目标（2026-09-01 目标纠偏 V2）

本节优先级高于本文档中任何历史遗留的“global winner / universal policy / deployable global baseline / structural weakness gate”表述。若后文与本节冲突，以本节为准，并应在后续文档维护中修正冲突处。

### 0.1 真正的目标函数

本项目**不是**寻找一条能够在所有 GPU、所有 N、所有 workload 上普适优于 CUB Default 的统一 policy，也不要求我们的最终策略能够直接迁移到其他 GPU。

本项目真正要解决的是：

> **在用户自己的 RTX 4060 Laptop GPU 上，对预先声明的 GPU Reduce workload suite，通过 CUB policy tuning、workload-specific selection 与 runtime dispatch，使 CUB 在这台机器和这套 workload 上达到尽可能强的 Best Observed Performance。**

最终优化对象允许是一个策略选择器：

```text
PolicySelector(Device, Workload) -> CUB Policy
```

在当前 Primary FP32 SUM V1 中，除 N 外其他 workload 维度固定，因此允许退化为：

```text
PolicySelector(N) -> CUB Policy
```

极端情况下允许：

```text
每一个 Core N 使用不同的 CUB policy
```

只要这些 policy 来自合法、可复现的 CUB tuning / project-side public-policy adapter，并经过独立确认。

未知或未确认 workload：

```text
fallback -> CUB Default
```

### 0.2 什么算“优化成功”

只要满足：

- correctness 不变；
- benchmark timed region 与 Default 公平；
- 环境有效；
- 数据真实且可追溯；
- 独立确认后该 workload 的 tuned policy 比 Default 更快；

那么无论提升是：

```text
+0.5%
+1%
+2%
+5%
+10%
+16%
```

都必须如实承认为不同幅度的性能优化。

**不得再设置统一的 3% / 5% material threshold 来决定“算不算优化”。**

统计与 noise audit 的作用是判断“这个正结果是否真的存在、精确幅度能否可信报告”，不是为了把所有小幅正收益自动判成失败。

### 0.3 允许并鼓励 dispatch

如果一个 tuned policy：

```text
N=A 快
N=B 慢
```

正确策略不是因为它在 B 上 regression 就否定它，而是：

```text
N=A -> tuned policy
N=B -> Default 或 B 自己的 tuned policy
```

因此，旧有的：

```text
“某 policy 只要在一个 Core N 上 SLOW，就不能成为最终优化成果”
```

只适用于评价**单一 global policy**，不适用于本项目最终的 workload-aware tuned CUB。

### 0.4 本项目要证明的“泛化性”

本项目不证明：

> “在 RTX 4060 上找到的一张 policy 表可以直接成为所有 GPU 的最优策略。”

本项目要证明的是：

> **这套 hardware/workload-aware 优化方法是可复用的：换一张 GPU、换一套 workload 后，重新执行同样的 benchmark → tuning → per-workload selection → independent confirmation → dispatch 流程，就能够针对新的设备和 workload 重新生成适合它的 tuned CUB selector。**

因此：

```text
可迁移的是优化方法 / autotuning workflow
不是某一组具体 policy 参数
```

这条结论必须贯穿研究方向、评估框架、工程设计、实验工作流和最终答辩叙事。

### 0.5 “能有优化就绝对不会忽略”

项目从现在起明确采用：

> **能有优化就绝对不会忽略。**

含义是：任何真实、可复现的正收益都进入结果表和答辩成果；任何只在某些 workload 上成立的收益，都优先考虑 dispatch 收下，而不是因为它不够“全局通用”而抛弃。

这不允许：

- 伪造数据；
- 隐藏 regression；
- 修改 correctness；
- 不公平改变 timed region；
- 用同一批 noisy discovery 数据既选 winner 又宣称 final gain。

正确做法是：

```text
discovery/search 找候选
-> independent confirmation 验证
-> 对确认受益 workload dispatch
```

---

## 1. 必须重新解释但不得删除的历史事实

### 1.1 Official-Space

保留：

```text
B/index2:
1044 / 1044 nominal policies valid pass1
86 / 86 competitive pass2
correctness failures = 0
```

历史 aggregate discovery leader：

```text
ipt_8.tpb_512.ipv_1
Project Global = 1.020114
≈ +2.01%
```

新解释：

> Official 1044-space 已经给我们留下了一张极有价值的 policy × Core-11 performance surface。它不仅用于找 global winner，更应该重新用于每个 N 的 per-workload winner selection。

**不得重跑完整 1044 search，除非 canonical evidence 缺失或无法解析。**

### 1.2 Extended-Space

保留：

```text
B/index3:
120 E1 candidates
10 E2 finalists
15 Pass-Aware screen
4 Pass-Aware finalists
```

历史 Extended aggregate best：

```text
IPT=8
TPB=512
Vec=1
Algorithm=RAKING_COMMUTATIVE_ONLY
Load=LOAD_DEFAULT
Project Global = 1.022014
≈ +2.20%
```

selection/demo：

```text
Fast-Track Global = 1.011013
N=2^10 = 1.160397
```

新解释：

> “Extended 相比 Official 只多约 0.19 percentage point”只说明它对**单一 global aggregate winner**的边际提升不大；它绝不能推出 Extended knobs 对某些具体 N 没有价值。

### 1.3 C/index1 FullObservedOracle

C/index1 已经做过：

```text
Existing-Evidence Oracle Audit
```

并从 B/index2 + B/index3 valid evidence 构造过 Core-11 FullObservedOracle。

该历史工作从现在起不再仅被视为：

```text
diagnostic upper bound
```

而是：

> **构建最终 per-workload dispatch 的候选来源之一。**

但历史 Oracle policy 仍需新的 same-protocol independent confirmation 后才能进入最终 selector。

### 1.4 C/index3/index4 dispatch

历史 D2/D3 失败不等于：

```text
per-N dispatch 失败
```

D2/D3 是：

```text
粗粒度 contiguous-N range selector
```

它们在 1025/2048 等 transition 上将不合适 policy 一并切换，从而产生 regression。

本轮明确区分：

```text
range dispatch != exact workload dispatch
```

旧 D2/D3 不重启，不调 boundary。

本轮新的 selector 可以直接：

```text
每个 Core N 独立选 policy
```

因此旧 `DISPATCH_POTENTIAL_NOT_CONFIRMED` 只冻结为：

> **那两条具体 D2/D3 range selector 没有独立确认。**

不得扩大解释成：

> “workload-aware/per-N dispatch 走不通”。

---

# 2. 文档纠偏必须先完成

measurement 前先同步：

```text
docs/研究方向.md
docs/GPU_Reduce_统一评估框架设计思路.md
docs/GPU_Reduce_工程框架设计.md
docs/GPU_Reduce_多阶段实验与决策工作流.md
AGENTS.md（若存在相关研究规则）
README.md（若存在研究目标摘要）
```

必须全文搜索并修正以下危险表述：

```text
global winner
global Strong CUB
deployable global baseline
Per-N Oracle 仅诊断
per-N lookup 禁止
Stage B 永久禁止继续 tuning
没有 structural weak regime = 没有优化成果
某 Core N SLOW = 整个 tuned policy 成果无效
必须达到 3% / 5% 才叫优化
最终必须进入 NCU / Specialized Kernel 才算完成课题
```

正确改写原则：

1. global single-policy 只作为**辅助 baseline / 对照**；
2. 最终 primary optimized CUB 是 workload-aware selector；
3. per-N / per-workload dispatch 被正式允许；
4. Default 永远可以作为某个 workload 的候选 policy；
5. selector 对未知 workload fallback Default；
6. tuning 方法可迁移，具体 policy 不要求可迁移；
7. Specialized/NCU 变为可选扩展，不再是课题成功的必要条件。

历史实验结论可以保留，但必须标记：

```text
historical objective / historical gate
```

不得继续作为新 objective 的 gate。

---

# 3. Primary Optimization Objective V2

冻结 workload：

```text
Core-11:
2^8
2^10
2^12
2^14
2^16
2^18
2^20
2^22
2^24
2^26
2^28
```

对每个 N：

```text
SelectedPolicy(N)
=
argmin confirmed time
among:
  CUB Default
  valid retained Official candidates
  valid retained Extended candidates
  valid retained Pass-Aware candidates
  本轮新授权的 per-N targeted candidates
```

最终：

```text
WorkloadAwareScore
=
GM over Core-11 of
T_Default(N) / T_SelectedPolicy(N)
```

注意：

```text
每个 N 可以有不同 policy
```

这是本轮 primary objective。

同时保留：

```text
Best Single Global Policy GM
```

仅作为辅助比较，展示：

> workload-aware dispatch 比“强行一个 policy 打天下”多收回了多少收益。

---

# 4. Phase A — Retained Evidence Re-Mining

**先分析，后决定是否补 search。**

数据源必须至少包括：

```text
B/index2 Official pass1
B/index2 Official competitive pass2
B/index3 Official final confirmation
B/index3 E1
B/index3 E2
B/index3 Pass-Aware screen/finalist
B/index3 selection_final
C/index1 FullObservedOracle audit
C/index2 Oracle exact-policy evidence
```

不得只读取 compact summary；必须使用 canonical raw/analysis evidence。

## 4.1 每个 Core N 输出 Top-K

对每个 N 分别生成：

```text
Default
Official Top 5
Extended Top 5
Pass-Aware Top 3（若存在）
Historical FullObservedOracle candidate
```

候选必须保存：

```text
exact requested policy
exact resolved policy
origin
protocol
raw/canonical path
correctness validity
environment validity
observed per-N speedup
```

## 4.2 跨 experiment 比较规则

不得直接比较不同 protocol 的 absolute time。

正确做法：

- 在同一 experiment 内先找 per-N top candidates；
- 对不同 experiment 的 top candidates 做 union；
- 统一放入后续 same-protocol confirmation。

因此历史数据用于：

```text
candidate selection
```

最终 winner 由新 confirmation 决定。

## 4.3 必须输出 missed-opportunity audit

逐 N 回答：

```text
历史 global winner 是否也是该 N 的 top candidate？
历史 regime winner 是否漏掉更快的 per-N candidate？
历史 Extended search 是否有该 N 专用 candidate？
历史 Pass-Aware 是否对该 N 有收益？
```

并给：

```text
per_n_recovery_needed = true / false
```

---

# 5. Phase B — Per-N Targeted Recovery Search

这一阶段**允许补实验**，因为旧 Extended search 的 seed 主要围绕 global / Small / Medium / Large，而新目标要求 per-N 最优。

但禁止无意义从零重跑全部旧搜索。

## 5.1 Official space

Official 1044-space：

```text
不重新 exhaustive
```

理由：

```text
1044/1044 valid pass1 已存在
```

直接从 retained evidence 为每个 N 提取 Official per-N Top-K。

只有 canonical state 缺失才补测缺失项。

## 5.2 Extended per-N recovery

对每个 Core N，以：

```text
Official per-N Top 2 resolved TPB/IPT centers
+
retained Extended per-N Top 2
+
CUB Default center
```

构造该 N 自己的 targeted Extended search。

允许 knobs：

```text
Vec ∈ {1,2,4}
Load ∈ {LOAD_DEFAULT, LOAD_LDG}
Algorithm ∈ {
  WARP_REDUCTIONS,
  RAKING_COMMUTATIVE_ONLY
}
```

TPB/IPT local refinement：

```text
TPB = center ± 32
IPT = center ± 1
```

clip 到当前已验证合法范围。

### 5.2.1 成本控制不是成果否定

每个 N 首轮 unique candidates 建议：

```text
<= 48
```

若 union 超出：

优先保留：

1. retained per-N best；
2. Official per-N Top 2；
3. Extended per-N Top 2；
4. new knob combinations；
5. local neighbors。

这里的 cap 只用于控制时间，不得因为“小幅收益”停止整个 per-N tuning。

## 5.3 Boundary expansion

旧 global top 没碰 boundary 不能证明：

```text
某个具体 N 的 optimum 不在 boundary
```

因此对每个 N 独立检查：

```text
per-N winner 是否落在 TPB/IPT boundary
```

若落 boundary 且存在合法方向：

```text
允许对这个 N 做一层 targeted outward probe
```

但不得直接全局扩展所有 N。

## 5.4 Pass-Aware

若某 N 的 retained / new evidence 显示：

```text
tied policy 已明显有收益
或 single/multi active path 存在可调空间
```

允许对该 N 做最小 Pass-Aware refinement。

原则：

```text
只调该 N 实际会走的 active pass；
另一 pass 保持已确认 seed/default。
```

每 N Pass-Aware 新候选建议：

```text
<= 16
```

不得做平方笛卡尔积。

---

# 6. Phase C — Same-Protocol Per-N Final Selection

对每个 Core N，进入 final selection 的候选：

```text
CUB Default
+
retained/new Official best
+
retained/new Extended best
+
Pass-Aware best（若存在）
```

最多：

```text
4 tuned candidates + Default / N
```

执行：

```text
5 independent valid rounds
100 cold/no_batch samples / state / round
randomized + interleaved
Adaptive Thermal V2
anchor_guard_v1
FP32 correctness V1
```

## 6.1 不设统一最小提升门槛

每个 N 的最终规则：

### CONFIRMED_POSITIVE

若：

```text
GM speedup > 1
且 >=4/5 rounds 同方向 > 1
```

则允许进入 selector。

不要求：

```text
>=1.03
>=1.05
```

### AMBIGUOUS_POSITIVE

若：

```text
GM > 1
但方向不足 4/5
或被 empirical noise / timer granularity 覆盖
```

则定向扩到：

```text
9 rounds
```

9 rounds 后若仍无法确认：

```text
该 N fallback Default
```

并保留 observed positive 作为探索结果，不假装 final。

### NEGATIVE

若：

```text
GM <= 1
```

不进入 selector。

Default 永远是安全候选。

## 6.2 Tiny-N

对于：

```text
2^8
2^10
2^12
2^14
```

继续 raw timer granularity audit。

但 quantization 只限制：

```text
精确百分比 claim
```

不自动否定稳定更低 latency bucket 的 tuned policy。

---

# 7. Phase D — Build Workload-Aware CUB Dispatch V1

最终生成：

```text
Core-11 Policy Map
```

格式示例：

```text
2^8  -> Default
2^10 -> Extended policy X
2^12 -> Official policy Y
...
```

selector 必须：

```text
exact workload match -> confirmed policy
unknown N           -> CUB Default
```

当前 workload 其他维度被冻结，因此 selector key 可以先是 N。

工程接口应设计为未来可扩：

```text
WorkloadKey {
  N,
  dtype,
  op,
  alignment/offset,
  ...
}
```

但本轮不得擅自扩 workload semantic。

---

# 8. Phase E — Independent Dispatch Validation

必须把最终 selector 作为一个实际 implementation 运行，而不是只算 theoretical Oracle。

比较：

```text
CUB Default
Best Single Global Tuned Policy
Workload-Aware CUB Dispatch V1
```

冻结 Core-11。

执行：

```text
5 independent valid rounds
100 cold/no_batch samples/state/round
randomized + interleaved
```

输出：

```text
per-N speedup vs Default
per-N selected policy
Core-11 WorkloadAware GM
Best-Single-Policy GM
dispatch incremental gain over best single policy
fast/same/slow counts
```

最终 selector 对每个 N 已允许 Default fallback，因此：

> 某个 tuned policy 在另一个 N 上 regression 不再影响本项目最终 optimized CUB，因为它根本不会被那个 N 选中。

---

# 9. 本轮成功定义

只要：

```text
至少一个 Core workload
在 independent confirmation 后
选择了非 Default policy
且真实 speedup > 1
```

就正式存在：

```text
CUB_TUNING_OPTIMIZATION_CONFIRMED
```

如果最终 dispatch：

```text
Core-11 GM > 1
```

则正式：

```text
WORKLOAD_AWARE_CUB_OPTIMIZATION_CONFIRMED
```

**任何大于 1 的真实 GM 都是优化。**

不设置 2% / 3% / 5% gate。

若多个 N 分别有收益，则全部列入成果。

---

# 10. 本项目最终要证明的研究贡献

如果本轮成立，答辩主线优先写成：

> 1. CUB Default 是强工业基线，但最佳 policy 对目标 GPU 和输入规模敏感；
> 2. 我们完整复现了 NVIDIA Official 1044-space tuning，并进一步扩展了 Vec / Load / Algorithm / Pass-Aware 等策略维度；
> 3. 我们发现“一个统一 policy 打所有 workload”会牺牲部分输入规模，因此不把 global policy 当最终优化目标；
> 4. 我们将 tuning 问题重新表述为 hardware/workload-aware policy selection；
> 5. 对预先冻结的 workload suite，为每个 workload 独立选择经过确认的最佳 CUB policy，并构建 runtime dispatch；
> 6. 最终在目标 RTX 4060 Laptop 和该 workload suite 上得到比 CUB Default 更强的 workload-aware CUB；
> 7. 可迁移的是整套 autotuning + dispatch 方法：换 GPU / workload 后重新执行相同流程即可生成新的 policy map，而不是把 RTX 4060 的固定 policy 参数硬搬到其他设备。

这本身就是完整的 GPU 性能优化研究成果。

不再要求必须有：

```text
NCU structural weakness
External SOTA
Specialized Kernel
```

才能证明课题成功。

---

# 11. 与 Stage C 的关系

历史：

```text
PRIMARY_V1_NO_ACTIONABLE_WEAK_REGIME
```

保留，但重新限定语义为：

> 在此前针对“结构性 weak regime / NCU target”的搜索定义下，没有找到值得继续 specialization 的稳定候选。

它与本轮：

```text
workload-aware CUB optimization
```

不冲突。

Stage C 不需要重跑。

Alignment fallback 也不需要重跑。

---

# 12. 禁止事项

禁止：

1. 从零重跑完整 Official 1044-space（除非 evidence 缺失）；
2. 删除历史 negative result；
3. 把 discovery winner 直接当 final per-N winner；
4. 同一 noisy 数据既选 candidate 又当 independent final proof；
5. 修改 correctness；
6. 修改 timed region；
7. 修改 CCCL upstream；
8. 为了让 GM 更高删除 Core N；
9. 对未知 N 强行使用 tuned policy；
10. 把 RTX 4060 的具体 policy map 宣称为跨 GPU 通用最优；
11. 因某个 N 没有收益就否定其他 N 的真实收益；
12. 因 aggregate 只有 +0.x% / +1% 就写“没有优化”。

---

# 13. Handoff

默认只交：

```text
result/
├── summary.md
├── metrics.json
└── per_n_policy_map.md
```

`per_n_policy_map.md` 是本轮必要成果，因为网页端必须直接看到：

```text
每个 N
Default
候选
最终 selected policy
confirmed speedup
evidence level
```

canonical raw evidence 继续 append-only。

---

# 14. summary.md 必须回答

1. 旧实验哪些可以直接复用，哪些目标曾经偏向 global policy？
2. Official 1044 raw evidence 是否完整可用于 per-N re-mining？
3. 每个 Core N 的 retained Official/Extended/Pass-Aware Top candidates 是什么？
4. 哪些 N 需要 per-N recovery search？
5. 补充 search 实际增加了哪些 candidate？
6. 每个 N final winner 是 Default 还是 tuned policy？
7. 每个 tuned winner 的 confirmed speedup？
8. N=2^10 的约 1.160397× 历史结果是否重新确认，最终值是多少？
9. 最终有多少 N 选择非 Default？
10. Workload-Aware Dispatch Core-11 GM vs Default？
11. Best Single Global Policy GM vs Default？
12. dispatch 比 best single policy 又多收回多少？
13. 是否达到 `WORKLOAD_AWARE_CUB_OPTIMIZATION_CONFIRMED`？
14. 给出一段可直接用于答辩的结果叙事。
15. 明确说明：可迁移的是优化方法，而不是具体 policy。

---

# 15. metrics.json

建议只保留：

```text
status
blockers

objective
  device_specific = true
  workload_specific = true
  exact_per_n_dispatch_allowed = true
  universal_policy_required = false
  method_portability_claim = true

historical_evidence
  official_1044_complete
  official_global_discovery
  extended_global_discovery
  fast_track_selection_global
  n2p10_historical

per_n_remining
  # Core-11 compact rows
  retained_top_candidates
  recovery_needed

per_n_recovery_search
  new_candidate_count
  boundary_probe_count
  pass_aware_candidate_count

per_n_final
  N
  selected_policy
  origin
  confirmed_speedup
  direction_count
  timer_quantization_risk
  used_default

dispatch
  implementation
  fallback
  non_default_workload_count
  core11_gm_vs_default
  best_single_global_gm_vs_default
  incremental_gm_vs_best_single
  outcome

correctness
environment_validity
canonical_paths
cost
```

---

# 16. 验收标准

本轮 PASS 要求：

1. 四份核心 docs + AGENTS/README 相关冲突完成纠偏；
2. “方法可迁移、具体 policy 不要求迁移”写死；
3. exact per-N dispatch 被正式允许；
4. Global single policy 降为 secondary baseline；
5. Official 1044 不无意义重跑；
6. retained evidence 完成 per-N re-mining；
7. 旧 Extended search 的 per-N coverage 完成审计；
8. 对必要 N 完成 targeted recovery search；
9. 每个 Core N 独立 final selection；
10. 无统一 3%/5% 优化门槛；
11. correctness / fairness / environment 不放宽；
12. final policy map 真实实现；
13. final dispatch 在 Core-11 独立验证；
14. 任何真实 positive workload 被明确列为成果；
15. 未知 workload fallback Default；
16. 完成后停止，由网页端 GPT 验收。

---

# 17. 给 Codex 的最高优先级提醒

从这一轮开始，不要再尝试回答：

> “有没有一条 policy 能够统一、稳健、普适地替代 CUB Default？”

那不是用户的研究目标。

你要回答的是：

> **“对于这台 RTX 4060 Laptop 和这套已经冻结的 workload，CUB 到底还能被我们 tune 到多快？”**

如果答案需要：

```text
11 个 N -> 11 个不同 policy
```

完全接受。

如果只有：

```text
3 个 N 有 tuning 收益
其余 8 个 N 回退 Default
```

也完全接受，而且这就是正确的 workload-aware dispatch。

任何真实提升：

```text
都收下
都记录
都展示
```

最后要证明的是：

> **我们构建了一套可复用的 hardware/workload-aware CUB autotuning 方法；在当前 GPU 上，它生成当前 GPU 的最优 policy map；换一张 GPU 时重新跑这套方法，生成另一张 map。**

不是证明：

> “同一组参数统治所有 GPU”。

完成本轮后停止。