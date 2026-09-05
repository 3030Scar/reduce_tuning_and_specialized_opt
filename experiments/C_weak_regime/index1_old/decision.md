# C_weak_regime/index1 — Oracle-Guided Weak-Regime Discovery

## 0. 本轮决策

`B_strong_cub/index3` 已正式 `PASS`。

Stage B 到此关闭。

当前能够成立的结论是：

```text
CUB policy-level tuning
在目标 RTX 4060 Laptop
+
FP32 SUM V1
+
当前声明 workload/search space
上已经出现明显 diminishing return。
```

关键 evidence：

```text
Official leader:
Project Global = 1.020114

Extended two-pass best:
Project Global = 1.022014

Additional Extended gain:
≈ +0.190 percentage point

Pass-Aware gain vs best tied:
≈ -0.147 percentage point

selection_final_v1:
Fast-Track Strong CUB = 1.011013
Official leader       = 1.010883
```

因此：

> **禁止继续扩大 CUB tuning。**

本轮进入：

```text
Stage C — Weak-Regime Discovery
```

目标不是马上设计 Specialized Kernel，也不是马上运行大量 Nsight Compute。

本轮只回答：

> **CUB policy tuning 已经基本失效的 workload 在哪里？这些现象更像 policy-selection 问题、boundary/transition 问题，还是值得下一阶段 profiling 的 tuning-resistant candidate？**

完成后停止，由网页端 GPT 决定下一轮 profiling。

---

# 1. 当前 Strong CUB 的正确表述

当前 Fast-Track policy：

```text
multi:
  IPT = 8
  TPB = 512
  Vec = 1
  Algorithm = RAKING_COMMUTATIVE_ONLY
  Load = LOAD_DEFAULT

single:
  same as multi
```

它只能称为：

```text
Best Observed Global CUB Policy
within B/index3 Fast-Track declared space
```

不得写成：

```text
universally faster CUB
global/theoretical optimum
all-workload Strong CUB winner
```

原因是 `selection_final_v1` 中已经观察到 Medium/Large regression。

后续分析必须同时保留：

```text
CUB Default
Official leader
Fast-Track Strong CUB
```

不得只保留 Fast-Track policy 而删除 CUB Default。

---

# 2. 本轮科研问题

只回答三个问题。

## Q1 — Per-N policy headroom

在已有 B/index2 + B/index3 evidence 中：

```text
Per-N Oracle(N)
```

比：

```text
CUB Default
Fast-Track global policy
```

还能快多少？

用于区分：

```text
global-policy mismatch
vs.
整个已观察 CUB policy space 都没有明显收益
```

---

## Q2 — tuning-resistant workload 在哪里？

寻找：

```text
CUB Default
Official leader
Fast-Track Strong
Per-N Oracle
```

都无法获得明显额外性能的 workload / regime。

这里只允许称：

```text
tuning-resistant candidate
```

不得直接称：

```text
structural weakness
```

structural claim 必须等待后续 Nsight Compute evidence。

---

## Q3 — 下一阶段应该 profile 哪些 workload？

最终只选择：

```text
2–4 个 representative cases
```

供下一轮 profiling。

不得为了“多找几个现象”无限扩大 workload。

---

# 3. Phase C1 — Existing-Evidence Oracle Audit

这一阶段优先复用已有 raw evidence。

至少读取：

```text
B_strong_cub/index2 canonical experiment
B_strong_cub/index3 canonical experiment
```

以及其 analysis / raw timing。

不得重新运行 1044 official candidate。

不得重新运行 120 Extended candidate。

---

# 4. Core-11 Full Observed Oracle

对 Core-11：

```text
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

构造：

```text
FullObservedOracle(N)
```

候选来源允许包含：

```text
valid B/index2 Official-Space candidates
valid B/index3 Extended candidates
valid B/index3 Pass-Aware candidates
```

只使用：

```text
environment valid
correctness valid
semantics compatible
```

的 evidence。

如果不同阶段 measurement protocol 存在细小差别：

- Oracle 只能作为 diagnostic / discovery evidence；
- 不把跨阶段几十个 basis point 的差异宣传成稳定 performance claim。

必须输出每个 Core N：

```text
Default speedup = 1.0
Official leader speedup
Fast-Track Strong speedup
FullObservedOracle speedup
Oracle policy label
Oracle gap vs Fast-Track
```

---

# 5. 不要把 Oracle 当成 deployable baseline

必须明确：

```text
Per-N Oracle
!=
runtime implementation
```

它只回答：

> 已观察的 CUB policy space 在这个 N 上理论上还能不能靠换 policy 获得明显性能。

如果 Oracle 很快但 global policy 不快：

```text
优先分类为 POLICY_SENSITIVE
```

而不是 structural weakness。

---

# 6. Phase C2 — Fixed-Policy Diagnostic Sweep

Core-11 全是规则 power-of-two workload。

这不足以判断：

```text
transition
tail
boundary
```

是否存在异常。

因此运行一个小型 diagnostic workload sweep。

---

# 7. Diagnostic workload set

基础必须包含：

## A. Core-11

```text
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

## B. 已冻结 static tails

```text
2^16 - 1
2^16 + 1

2^20 - 1
2^20 + 1

2^24 - 1
2^24 + 1

2^28 - 1
2^28 + 1
```

中心点已在 Core-11 中，不重复。

## C. 当前 single-tile threshold

当前主要 policy threshold 均集中在约：

```text
4096
```

加入：

```text
4095
4096
4097
```

其中 4096 与 Core 去重。

## D. small / transition interpolation

加入：

```text
512
2048
8192
```

用于观察：

```text
256
→ 512
→ 1024
→ 2048
→ 4096
→ 8192
→ 16384
```

的趋势。

## E. large interpolation

加入：

```text
2^25
2^27
```

用于检查 large streaming plateau。

总 workload 保持小型。

不得自动增加几十上百个 N。

---

# 8. Diagnostic policy set

禁止重新 tuning。

只允许使用前序阶段已经存在的固定 policy。

至少：

```text
1. CUB Default
2. Official global leader
3. Fast-Track Strong CUB
```

另外从 retained evidence 中加入去重后的：

```text
Official small regime best
Official medium regime best
Official large regime best
Extended large regime best
Extended medium regime best
```

最终：

```text
policy count <= 8
```

这些 policy 是：

```text
diagnostic fixed set
```

不是新 search space。

不得根据 C2 第一遍结果继续生成新的 TPB/IPT/Vec candidate。

---

# 9. Binary reuse

优先 100% 复用已有 exact-policy binary。

若某个 inherited policy binary 无法安全复用：

允许 exact rebuild。

但：

```text
new policy invention = 0
```

记录：

```text
binary_reuse_count
exact_rebuild_count
build_wall_time
```

不得为了 C 阶段重新建设 tuning infrastructure。

---

# 10. Measurement protocol

使用：

```text
FP32 SUM V1
device-resident → device scalar
cold
no_batch
Adaptive Thermal V2
anchor_guard_v1
randomized + interleaved
```

本轮采用 selection-grade：

```text
3 independent rounds
50 cold samples / state
```

若当前 runner 使用 100 samples 几乎没有额外成本，可以保留 100。

不得自动增加到：

```text
9 / 15 rounds
```

本轮目的为选择 profiling cases，不是 publication-grade final claim。

---

# 11. Diagnostic Oracle

对 C2 diagnostic workload 构造：

```text
FixedPolicyDiagnosticOracle(N)
```

即：

> 在本轮固定 <=8 个 inherited policy 中，该 N 最快的 policy。

必须与：

```text
FullObservedOracle(Core-11)
```

分开命名。

不得混为同一个 Oracle。

---

# 12. 必须计算的指标

每个 workload 至少输出：

```text
N
CUB Default time
Official speedup
Fast-Track speedup
Diagnostic Oracle speedup
Oracle policy
logical bandwidth
Fast-Track regression vs Default
Oracle gap vs Fast-Track
```

Core-11 额外输出：

```text
FullObservedOracle speedup
FullObservedOracle policy
```

logical bandwidth 只作为诊断量，不宣传成真实 DRAM bandwidth ceiling。

---

# 13. Weak-regime 分类

使用 selection-oriented engineering classification。

## A. POLICY_SENSITIVE

若：

```text
Oracle speedup >= 1.02
```

并且 Oracle 相对 Fast-Track global policy 仍有：

```text
>= 1 percentage point
```

优势，

则优先分类：

```text
POLICY_SENSITIVE
```

含义：

> 当前问题仍主要可能来自 policy selection / regime dispatch。

这类 workload 不作为第一优先 structural profiling case。

---

## B. TUNING_RESISTANT_CANDIDATE

如果：

```text
Oracle speedup <= 1.01
```

或者所有主要 inherited policy 基本集中在 Default 附近，

同时存在以下至少一种现象：

```text
1. Fast-Track / Official 出现稳定 regression；
2. transition / tail 出现明显局部 anomaly；
3. medium/large logical-bandwidth curve 出现明显低谷；
4. 相邻 workload scaling 出现无法由单纯 N 增长解释的 discontinuity。
```

则标记：

```text
TUNING_RESISTANT_CANDIDATE
```

注意：

> 这仍然不等于 structural weakness。

下一阶段 NCU 才负责解释原因。

---

## C. ALREADY_GOOD_OR_LOW_PRIORITY

如果：

- Default 已是 Oracle 附近；
- curve 平滑；
- 没有明显 transition/tail anomaly；
- large regime 已形成稳定 throughput plateau；

则标记：

```text
ALREADY_GOOD_OR_LOW_PRIORITY
```

不要为了必须“找弱点”而强行选择它。

---

# 14. Tiny-N quantization guard

前序实验中 tiny N 已多次出现近似：

```text
1.0 / exact equal timing
```

的量化现象。

因此本轮必须标记：

```text
timer_quantization_risk
```

若某个 tiny workload 的 measured timing 已接近 benchmark timer resolution，使不同 policy 无法可靠区分：

不得仅凭这个 workload 宣称 structural weakness。

可作为 latency phenomenon 保留，但 profiling priority 下调。

---

# 15. Large-N 特别判断

当前 selection_final 已出现：

```text
Fast-Track Strong
在 large N 没有稳定收益甚至 regression
```

因此本轮特别检查：

```text
2^24
2^25
2^26
2^27
2^28
及 static tails
```

需要回答：

> large regime 是“policy tuning 已完全饱和”，还是存在特定 N / tail anomaly？

如果整个 large curve：

- Default≈Oracle；
- throughput 已稳定形成 plateau；
- 没有明显 discontinuity；

则 summary 必须明确：

```text
large streaming currently appears low priority for specialization;
profiling may verify whether this is a bandwidth-ceiling regime.
```

不得因为“大 N 看起来重要”就强行选择它作为最终优化对象。

---

# 16. Conditional alignment fallback

只有在：

```text
Core + transition + static tail
完全没有形成可行动的 profiling candidate
```

时，才允许执行一个极小的 alignment diagnostic。

固定：

```text
N:
2^20
2^24
2^28

input element offset:
0
1
2
3
```

只测：

```text
CUB Default
Fast-Track Strong
```

该测试定位：

```text
diagnostic only
```

不进入 Project Global Score。

不得继续扩大 offset / alignment Cartesian space。

如果前面的 workload 已经足够选出 profiling candidate：

直接跳过此 fallback。

---

# 17. Profiling candidate selection

本轮最终只选：

```text
2–4 workloads
```

推荐优先覆盖不同机制，例如：

```text
1 个 small/transition
1 个 medium
1 个 large
1 个 tail/boundary
```

但不得为了凑类别选择没有现象的 workload。

优先级：

```text
stable anomaly
>
tuning resistant
>
低 timer quantization risk
>
代表不同 regime
```

每个 candidate 必须写清：

```text
为什么值得 profile
当前现象是什么
Oracle 能否解决
下一阶段最想用 NCU 验证什么
```

例如：

```text
memory throughput / latency
occupancy
load efficiency
instruction issue
multi-stage overhead
block scheduling
```

这里只写 profiling question。

不得本轮自行跑 NCU。

---

# 18. 如果没有 actionable weak regime

允许得到：

```text
NO_ACTIONABLE_WEAK_REGIME
```

这不是实验失败。

若：

- Default≈Oracle；
- curve 平滑；
- transition/tail 也无明显异常；

则必须如实报告：

> 在当前 FP32 SUM V1 diagnostic workload 中，尚未观察到明显的 tuning-resistant performance anomaly。

然后停止。

不得为了课题必须有“创新点”而继续随机扩 workload 或制造异常。

网页端 GPT 再决定：

- 是否 profile 一个 ceiling-like representative；
- 是否扩展 workload dimension；
- 或重新收敛课题贡献。

---

# 19. 本轮禁止

禁止：

1. 继续 CUB TPB/IPT tuning；
2. 新增 Vec/Load/Algorithm search；
3. 继续 Pass-Aware coordinate tuning；
4. 重新跑 1044 Official search；
5. 新增 100+ candidate；
6. Nsight Compute；
7. external SOTA；
8. Specialized Kernel；
9. 修改 CCCL upstream；
10. 把 Oracle 当 deployable implementation；
11. 把 tuning-resistant 直接写成 structural weakness；
12. 为了得到漂亮结果反复增加 workload；
13. 自动创建下一阶段 decision。

---

# 20. Handoff

默认只交付：

```text
result/
├── summary.md
└── metrics.json
```

有 blocker 才增加：

```text
issues.md
```

## summary.md

目标约：

```text
4–7 KiB
```

必须直接回答：

1. Full Core Oracle 比 global policy 还有多少空间？
2. 哪些 N 是 POLICY_SENSITIVE？
3. 哪些 N 是 TUNING_RESISTANT_CANDIDATE？
4. 哪些 N 看起来已经 ALREADY_GOOD / ceiling-like？
5. Fast-Track Strong 的 Medium/Large regression 是否稳定？
6. power-of-two 与 tail/boundary 是否存在明显差异？
7. 最值得 NCU profiling 的 2–4 个 workload 是谁？
8. 每个 workload 下一阶段希望验证什么 hypothesis？
9. 是否存在 actionable weak regime？
10. 下一阶段是否建议进入 profiling？

---

## metrics.json

目标：

```text
<= 40 KiB
```

只保留：

```text
status
blockers

core_oracle
  per_n
  largest_oracle_gap

diagnostic
  workload_count
  policy_count
  per_n_summary
  classifications

regimes
  small
  medium
  large
  boundary

profiling_candidates
  N
  classification
  reason
  oracle_speedup
  fast_track_speedup
  proposed_profiling_questions

alignment_fallback
  executed
  summary

cost
  exact_rebuild_count
  binary_reuse_count
  build_wall_time
  measurement_wall_time

canonical_paths
```

完整 per-policy matrix 放：

```text
results/experiments/<id>/analysis/
```

不要塞入 handoff。

---

# 21. Docs update

本轮若 `PASS`，最小更新：

```text
GPU_Reduce_统一评估框架设计思路.md
GPU_Reduce_多阶段实验与决策工作流.md
```

只记录：

- Stage B 已关闭；
- Stage C weak-regime discovery 状态；
- 当前 classification；
- profiling candidate；
- canonical evidence root。

不要把整张实验表复制进 docs。

---

# 22. 本轮验收标准

`PASS` 需要：

1. 未继续 CUB tuning；
2. B/index2 + B/index3 retained evidence 已完成 Oracle audit；
3. Core-11 FullObservedOracle 完成；
4. fixed-policy diagnostic workload sweep 完成；
5. correctness 0 unresolved failure；
6. environment validity 满足当前 protocol；
7. POLICY_SENSITIVE / TUNING_RESISTANT / LOW_PRIORITY 分类完成；
8. Medium/Large regression 得到重新确认或否定；
9. 选出 2–4 个 profiling candidate，或明确 `NO_ACTIONABLE_WEAK_REGIME`；
10. handoff compact；
11. CCCL pinned + clean；
12. 未运行 NCU / SOTA / specialized implementation。

完成后停止。

---

# 23. 给 Codex 的最终提醒

Stage B 已经完成它真正的科研任务：

> 排除“只是 CUB Default 参数没调好”这一简单解释。

B/index3 的结果不是失败。

Extended 和 Pass-Aware 几乎无法继续提高 global performance，本身就是重要 evidence：

```text
policy-level headroom is small
```

Stage C 的任务不是继续想办法把 score 从：

```text
1.011
```

刷到：

```text
1.012 / 1.013
```

而是利用已经建立的 Strong CUB evidence 回答：

> **哪些 workload 对 policy 已经不敏感，却仍呈现值得解释的性能现象？**

只有这些 workload 才值得进入下一阶段 Nsight Compute 与 structural optimization。

完成本 decision 后停止。