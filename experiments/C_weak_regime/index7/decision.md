# C_weak_regime/index7 — Existing-Evidence Scaling / Bandwidth Weakness Audit

## 0. 本轮定位

本轮名称：

> **C_weak_regime/index7 — Existing-Evidence Scaling / Bandwidth Weakness Audit**

本轮不是新的 CUB tuning，不重新打开已经关闭的 CUB policy search。

本轮研究问题发生变化。

此前 C/index1–index6 主要尝试回答：

> 是否存在相对于 CUB Default / Tuned / Workload-Aware Selector 仍然稳定存在、且能够通过已有 structural gate 识别出的 policy-resistant weak regime？

其最终结果为：

```text
PRIMARY_V1_FINAL_NO_ACTIONABLE_PROFILING_TARGET
```

但这一结论只说明：

> 旧 weak-regime 判据没有找到可直接进入 NCU 的 target。

它并没有完整回答另一个更基础的问题：

> **Strong CUB 在不同 N 上的运行时间是否符合合理的 scaling law？**
>
> **在进入 large-N memory-bound regime 后，CUB 的 effective/logical bandwidth 是否已经逼近当前 GPU 的可持续 memory bandwidth ceiling？**
>
> **是否存在某些 N / workload regime 明显偏离相邻规模的正常增长规律，并且这种异常不能通过现有 CUB policy selection 消除？**

因此，本轮重新使用已经存在的大量 canonical evidence，从：

```text
scaling law
+
bandwidth efficiency
+
multi-policy persistence
```

三个角度重新审计 Primary FP32 SUM V1。

本轮目标不是为了强行找 weakness，而是为了更加直接地判断：

```text
CUB 是否真的已经接近该 workload regime 的合理硬件性能边界
```

以及：

```text
是否存在值得进入 profiling / SOTA / specialization 的真实异常 workload
```

---

# 1. 最高执行原则：Existing Evidence First

本轮最高工程原则：

> **能用已有数据回答的问题，坚决不重新 benchmark。**
>
> **能复用已有 binary 的情况，坚决不重新编译。**
>
> **能通过 analysis-only 完成的工作，坚决不启动 GPU performance measurement。**

这是本轮最高优先级执行约束。

Codex 必须首先假设：

```text
NO BUILD
NO GPU RUN
NO NEW CUB POLICY
NO NEW TUNING
```

只有后文明确满足“Minimal Fresh Confirmation Gate”时，才允许极少量 fresh measurement。

禁止为了：

- 数据形式更整齐；
- 想让所有 N 来自同一轮；
- 想重新生成更漂亮的图；
- 想重新确认已经有充分历史证据的点；
- 想使用最新 binary；
- 想统一 protocol；
- 想降低分析代码复杂度；

而重新编译或重新跑已有实验。

历史数据来自不同实验批次不是自动重跑理由。

正确做法是：

> **优先在 experiment 内部分析 scaling，再使用其他 experiment 作为独立交叉证据。**

---

# 2. 本轮明确不做什么

禁止：

```text
重新运行 Official 1044-space
重新运行 Extended search
重新运行 per-N tuning
重新运行 Pass-Aware tuning
重新生成 CUB policy
重新搜索 TPB/IPT/Vec/Algorithm/Load
重新构建全部 historical binaries
重新跑完整 Core-11
重新跑完整 26-N diagnostic sweep
dense GPU benchmark sweep
Nsight Compute
Nsight Systems
External SOTA implementation
Specialized kernel
修改 CUB / CCCL upstream
修改 Primary FP32 SUM V1
修改 Core-11
修改 correctness tolerance
```

本轮不是：

```text
B/index11
```

也不是正式：

```text
D_profile_sota
```

而是新的：

> **evidence-reuse weak-regime analysis**

---

# 3. 需要优先复用的 Existing Evidence

Codex 必须先审计并尽可能复用以下 canonical evidence。

至少包括：

## 3.1 C/index1 dense diagnostic matrix

优先级最高。

历史已存在：

```text
26 N
×
7 inherited fixed CUB policies
×
3 independent rounds
```

该数据集的价值是：

- N 轴比 Core-11 更密；
- 同一 experiment；
- 同一 protocol；
- 多 policy 同轮比较；
- 可以直接观察局部 scaling；
- 可以判断异常是否 policy-sensitive。

必须优先从 canonical raw / normalized evidence 重建，而不是使用 hand-written summary 数字。

---

## 3.2 C/index2 exact Oracle verification

用于：

```text
N = 2^20
N = 2^20 + 1
```

的更高质量 historical verification。

不得因为旧 outcome 是：

```text
ORACLE_CONFLICT_UNRESOLVED
```

而忽略其中 raw timing。

本轮可以在新的 scaling/bandwidth 问题下重新解释这些真实测量，但不得改写历史结论。

---

## 3.3 B/index5 / B/index7 / B/index8

用于获得：

```text
historical confirmed strong-CUB / selector evidence
```

特别是：

```text
N=1024 confirmed +25% positive control
```

以及不同批次 Core-11 performance range。

这些数据可用于：

- 检验 scaling anomaly 是否曾被 tuning 修复；
- 区分 policy mismatch 与 structural anomaly；
- 估计 cross-run batch variation。

---

## 3.4 B/index9

优先级非常高。

其价值：

```text
616 retained policies
1965 applicable candidate-N states
controlled-condition reranking
per-N finalist confirmation
```

应尽量用于回答：

> 某个 scaling anomaly 是否已经被大量 retained CUB policy 尝试过而仍然存在？

禁止重跑这 616 policy。

---

## 3.5 B/index10

用于最终 Pass-Aware evidence。

特别关注：

```text
N=268435456
```

以及最终 Strong CUB / V4 与历史 V2/V3 comparator。

不得重新执行 Pass-Aware search。

---

# 4. Phase A — Canonical Evidence Audit

本阶段必须完全 analysis-only。

首先建立：

```text
evidence_inventory.json
```

至少记录：

```text
experiment
protocol
N coverage
policy coverage
round count
sample count
environment validity
correctness status
raw timing availability
logical/effective bandwidth availability
binary availability
```

目标是回答：

1. 哪些 N 已经有 dense same-experiment 数据？
2. 哪些 N 有多 policy 数据？
3. 哪些 N 有 final Strong CUB confirmation？
4. 哪些数据可以用于绝对时间 scaling？
5. 哪些数据只能用于 same-run relative comparison？
6. 哪些 historical 数据存在明显 protocol incompatibility？
7. 哪些问题真的无法由现有数据回答？

不得因为不同 experiment protocol 不完全一致而直接放弃旧数据。

必须优先采取：

```text
within-experiment analysis
→ cross-experiment qualitative replication
```

而不是：

```text
强行把不同 experiment 拼成一条绝对时间曲线
```

---

# 5. Phase B — Reconstruct Same-Experiment Scaling Curves

核心分析优先从：

```text
C/index1
```

开始。

对每个 policy 独立生成：

```text
N
median time
time ratio vs previous N
logical bytes
logical bandwidth
```

不得把不同 policy 或不同 experiment 的绝对时间混在一起拟合。

---

## 5.1 Scaling regimes

至少按数据自动识别/解释：

```text
Tiny / latency-dominated
Transition / occupancy-wave-sensitive
Large / streaming-memory-dominated
```

不强制提前指定精确边界。

可参考：

```text
single-tile threshold
multi-tile transition
GPU saturation trend
bandwidth plateau
```

但最终 regime 应由数据支持。

---

## 5.2 Local scaling ratio

对于相邻 N：

```text
R_time(N_i)
=
T(N_i) / T(N_{i-1})
```

同时记录：

```text
R_N
=
N_i / N_{i-1}
```

对于 large streaming regime：

理论预期应逐渐接近：

```text
T(N) ≈ fixed overhead + bytes / sustainable bandwidth
```

因此当固定 overhead 相对较小时：

```text
R_time ≈ R_N
```

Tiny regime 不应用该假设。

---

# 6. Phase C — Empirical Bandwidth Ceiling Analysis

本阶段继续优先 analysis-only。

本轮不要求立刻额外运行 bandwidth benchmark。

先从 existing evidence 建立：

> **Observed Large-N Streaming Ceiling**

方法：

从同一 experiment / 同一 policy 中选取最大若干 N，例如：

```text
2^24
2^26
2^28
```

或已有更密 large-N points。

计算：

```text
BW_observed(N)
=
logical_bytes / measured_time
```

然后观察 large-N 是否趋向稳定平台。

---

## 6.1 两种 ceiling 必须区分

### A. Theoretical memory bandwidth

来自当前 GPU hardware specification 的理论值。

只用于参考。

### B. Observed / empirical streaming ceiling

来自本项目 existing evidence 中 large-N 的实际稳定平台。

本轮 primary analysis 优先使用：

```text
Observed Streaming Ceiling
```

避免把 theoretical spec 直接等同于本机实际可持续 bandwidth。

---

## 6.2 Efficiency

定义：

```text
BandwidthEfficiency(N)
=
BW_observed(N)
/ BW_streaming_ceiling
```

注意：

Tiny / small-N 不应用该指标直接判断 headroom。

只有进入明显 streaming regime 后：

```text
BandwidthEfficiency
```

才具有接近“硬件利用率”的意义。

---

# 7. Phase D — Scaling Residual Analysis

建立局部或分段 expected scaling model。

禁止使用一个 global linear model 拟合全部 N。

至少允许：

```text
Tiny model
Transition model
Large streaming model
```

对每个 N 计算类似：

```text
ScalingResidual(N)
=
ActualTime(N)
/ ExpectedTime(N)
```

重点不是追求数学模型复杂，而是识别：

> 某个 N 是否明显比同 regime 左右邻居预测出来的时间更慢。

---

## 7.1 Local-neighbor anomaly

优先使用 robust local comparison。

例如对中间 N：

```text
expected log(T_N)
≈
interpolation(
  log(N_left), log(T_left),
  log(N_right), log(T_right)
)
```

得到：

```text
local_residual
=
T_actual / T_expected
```

该方法优先用于：

```text
dense same-experiment N sweep
```

---

## 7.2 不预设统一 material threshold

本轮 discovery 不设置：

```text
3%
5%
10%
```

作为自动淘汰线。

所有 residual 连续报告。

但用于是否值得 fresh confirmation / profiling 的优先级时，应综合：

```text
residual magnitude
round stability
neighbor consistency
multi-policy persistence
bandwidth gap
historical replication
```

而不是只看一个百分比。

---

# 8. Phase E — Multi-Policy Persistence Test

这是本轮最重要的 structural screening。

对于每个被 scaling/bandwidth analysis 标记为异常的 N：

检查已有多个 CUB policy 的表现。

分类：

---

## 8.1 POLICY_SENSITIVE_ANOMALY

如果：

```text
Default 异常
但一个或多个 tuned policy 明显恢复到正常 scaling
```

则分类：

```text
POLICY_SENSITIVE_ANOMALY
```

含义：

> 更像 policy mismatch，不是 Specialized 首选目标。

例如 historical N=1024 可以作为 positive control：

```text
scaling anomaly
→
通过 per-N tuning 获得显著改善
```

---

## 8.2 POLICY_RESISTANT_SCALING_ANOMALY

如果：

```text
Default
Official
Extended
Best Single
per-N strong candidate
retained strong candidate
Pass-Aware（若 applicable）
```

在已有证据允许比较的情况下，都表现出相似异常，则分类：

```text
POLICY_RESISTANT_SCALING_ANOMALY
```

这是最值得后续 profiling 的类别。

---

## 8.3 INSUFFICIENT_EVIDENCE

如果：

```text
现有数据无法判断
```

则明确标记：

```text
INSUFFICIENT_EVIDENCE
```

不得自动重跑。

只有满足后文 Minimal Fresh Confirmation Gate 才允许补测。

---

# 9. Phase F — Cross-Experiment Replication

对于 Phase E 中排名靠前的 anomaly：

使用其他 experiment 做独立交叉检查。

例如：

```text
C/index1 dense curve
→
B/index5/7/8
→
B/index9
→
B/index10
```

但必须遵守：

> **不同 experiment 之间优先比较异常“方向与相对结构”，不要直接把绝对时间拼接。**

可以比较：

```text
该 N 是否在另一批次仍是局部低谷
该 N 的 bandwidth efficiency 是否仍偏低
该 N 是否仍然比左右 Core N 更异常
该 N 是否被 later tuned policy 修复
```

---

# 10. Phase G — Weakness Ranking

生成：

```text
scaling_weakness_ranking.md
```

至少包含：

```text
N / regime
same-experiment scaling residual
bandwidth efficiency
local bandwidth trough?
number of policies inspected
policy-sensitive or policy-resistant
cross-experiment replication
historical interpretation
fresh confirmation needed?
profiling priority
```

建议 primary ranking：

```text
P0 = strong profiling candidate
P1 = interesting but needs confirmation
P2 = explainable / low priority
CLOSED = already explained by tuning or latency regime
```

---

# 11. Minimal Fresh Confirmation Gate

默认：

```text
NO GPU RUN
```

只有满足以下全部条件，才允许 fresh confirmation：

1. Existing evidence analysis 已完成；
2. 候选已经是：
   ```text
   POLICY_RESISTANT_SCALING_ANOMALY
   ```
   或接近该分类；
3. scaling residual 明显；
4. bandwidth / throughput evidence 也支持异常；
5. 至少一个其他 experiment 提供同方向 historical evidence；
6. 现有 raw evidence 因 protocol / round count / batch ambiguity 无法决定；
7. fresh confirmation 的结果将直接改变：
   ```text
   是否进入 NCU / SOTA / specialization
   ```
   的网页端决策。

如果不满足全部条件：

> **禁止重跑。**

---

# 12. Fresh Confirmation 最大范围

若确实触发 Phase H fresh confirmation：

默认最多：

```text
1–3 个 target N
```

禁止完整 Core-11。

禁止完整 26-N sweep。

对于每个 target：

优先只比较：

```text
CUB Default
Final strongest applicable CUB branch
```

必要时最多加：

```text
1 个代表性的 historical alternate policy
```

不要重新测试大量 policy。

---

## 12.1 邻居

若确认 scaling anomaly 必须依赖邻居：

最多允许：

```text
target N
+
left neighbor
+
right neighbor
```

并尽量复用已有 neighbor evidence。

只有确实缺失同协议 neighbor 数据时才补测。

---

# 13. Build Prohibition / Reuse Rule

Fresh confirmation 即使触发，也继续遵守：

> **已有可验证 binary 则禁止 rebuild。**

优先复用：

```text
B/index5
B/index7
B/index8
B/index9
B/index10
C/index1–index6
```

中已有 exact binary。

必须先检查：

```text
policy identity
CCCL pin
SM arch
compiler/build compatibility
binary SHA-256
benchmark semantics
```

只要满足当前确认语义：

```text
REUSE
```

---

## 13.1 唯一允许 build 的情况

只有：

```text
fresh confirmation 已通过全部 gate
+
所需 exact implementation 没有任何现存可验证 binary
```

才允许构建。

即使如此：

```text
只构建必须的 1–3 个 binary
```

禁止：

```text
rebuild all
recompile historical pool
重新 materialize candidate inventory
```

---

# 14. Fresh Measurement Protocol

仅在 Phase H 被触发时使用。

保持：

```text
Primary FP32 SUM V1
cold / no_batch
100 samples/state
randomized + interleaved
Adaptive Thermal V2
anchor_guard_v1
correctness:
  rtol=1e-5
  atol=1e-4
```

minimum：

```text
5 valid rounds
```

只有方向仍影响最终 gate 时：

```text
最多扩至 9
```

不得为了“数据更漂亮”机械扩展。

---

# 15. 关于 Memory Bandwidth Calibration

本轮默认：

```text
不运行新的 memory benchmark
```

首先使用 existing evidence 的：

```text
Observed Large-N Streaming Ceiling
```

完成分析。

只有当最终出现以下情况：

```text
某个 target 是否接近 bandwidth roof
```

成为是否进入 specialization 的唯一关键不确定性时，才在 handoff 中建议网页端下一轮考虑：

```text
minimal empirical DRAM bandwidth calibration
```

本轮不得自行运行。

---

# 16. Profiling / SOTA Gate

本轮禁止 NCU / SOTA。

但本轮必须给出下一阶段候选。

只有以下情况可以建议：

```text
D_PROFILE_TARGET_READY
```

至少要求：

1. anomaly 在 same-experiment scaling 中存在；
2. anomaly 不只是 tiny-N latency；
3. 不是简单 policy mismatch；
4. 多 policy evidence 显示 persistence；
5. 最好存在 cross-experiment replication；
6. bandwidth/scaling 至少一个维度显示明确 performance gap；
7. correctness / environment evidence valid。

---

## 16.1 如果没有 target

正式允许：

```text
SCALING_AND_BANDWIDTH_AUDIT_NO_ACTIONABLE_WEAK_REGIME
```

此时可以得出更强的 closure：

> 在已有 dense scaling、多 policy 与 large-N bandwidth evidence 下，没有发现足以支持 structural specialization 的明显异常 workload。

这比旧：

```text
PRIMARY_V1_FINAL_NO_ACTIONABLE_PROFILING_TARGET
```

更进一步，因为新的结论额外考虑：

```text
scaling law
+
bandwidth ceiling
```

---

## 16.2 如果找到 target

正式：

```text
SCALING_ANOMALY_PROFILE_TARGET_READY
```

然后网页端 GPT 再决定是否进入：

```text
D_profile_sota
```

本轮不得自动执行。

---

# 17. 本轮必须回答的问题

summary.md 必须用简单明确的形式回答：

1. 现有 evidence 是否足以完成主要 scaling analysis？
2. 本轮是否完全 analysis-only？
3. 是否触发 fresh benchmark？
4. 是否发生任何新 build？
5. 如果发生，为什么 existing evidence 不足？
6. CUB large-N bandwidth 是否出现明显 plateau？
7. observed streaming ceiling 大约是多少？
8. 哪些 N 已经接近该 ceiling？
9. 哪些 N 明显尚未接近？
10. 未接近 ceiling 是否可以由 latency / occupancy / transition regime 合理解释？
11. 哪些 N 出现明显 local scaling anomaly？
12. 哪些 N 出现 local bandwidth trough？
13. 这些异常是否跨多个 policy 存在？
14. 哪些属于 policy-sensitive？
15. 哪些属于 policy-resistant？
16. historical N=1024 是否能作为“异常可被 tuning 修复”的 positive control？
17. 中等 N（例如 2^20–2^24 附近）是否存在值得进一步分析的异常？
18. N=2^28 是否已经接近 large-N streaming ceiling？
19. 是否存在 1–3 个值得 fresh confirmation 的 workload？
20. 是否存在值得进入 NCU 的正式 target？
21. 当前 evidence 更支持：
   ```text
   CUB 已接近合理 regime 性能边界
   ```
   还是：
   ```text
   仍存在 policy-resistant structural anomaly
   ```
22. 是否值得进入 External SOTA / Specialized？

---

# 18. 结果表达规则

禁止写：

```text
CUB theoretical optimal
CUB absolutely SOTA
CUB has zero optimization space
```

即使没有 anomaly，也只能说：

> 在当前 RTX 4060 Laptop、Primary FP32 SUM V1、已有 workload coverage 和现有证据下，没有观察到明显的可行动 structural weak regime。

若 large-N 接近 observed ceiling：

可以说：

> Large streaming workloads 已接近本机当前实验条件下观察到的 memory-throughput plateau，因此继续通过普通 Reduce specialization 获得大幅收益的空间可能有限。

如果中等 N 存在 anomaly：

必须单独报告，不能因为 large-N 很强而隐藏。

---

# 19. Data Integrity

所有 derived metrics 必须从 canonical evidence 自动重建。

禁止：

```text
手工录入 timing
手工修改 bandwidth
手工删除 outlier round
只选择有利 policy
隐藏 regression
post-hoc 删除 N
```

所有历史 raw evidence继续 append-only。

analysis 输出必须带：

```text
analysis_version
source experiment IDs
source artifact hashes/path
```

---

# 20. 推荐新增 Analysis Artifact

canonical evidence 建议生成：

```text
analysis/
  evidence_inventory.json
  scaling_curves.json
  bandwidth_ceiling.json
  scaling_residuals.json
  multi_policy_persistence.json
  weakness_ranking.json
```

网页端 compact handoff 只需要：

```text
summary.md
metrics.json
scaling_weakness_ranking.md
```

如图表能明显帮助判断，可增加最多：

```text
2–3 张核心图
```

例如：

1. `time_vs_N`
2. `bandwidth_vs_N`
3. `scaling_residual_vs_N`

不要把所有 policy 各画几十张图塞入 handoff。

---

# 21. metrics.json 最低字段

```json
{
  "status": "...",
  "stage": "C_weak_regime/index7",
  "protocol": "existing_evidence_scaling_bandwidth_audit_v1",

  "reuse": {
    "experiments_audited": [],
    "gpu_benchmark_runs": 0,
    "new_binaries_built": 0,
    "historical_binaries_reused": 0
  },

  "coverage": {
    "dense_same_experiment_N": [],
    "core_N": [],
    "policies_analyzed": 0
  },

  "bandwidth": {
    "observed_streaming_ceiling_gbps": null,
    "large_N_efficiency": {},
    "plateau_detected": false
  },

  "scaling": {
    "anomalous_N": [],
    "policy_sensitive_N": [],
    "policy_resistant_N": [],
    "insufficient_evidence_N": []
  },

  "confirmation": {
    "fresh_confirmation_triggered": false,
    "targets": [],
    "rounds": {}
  },

  "profiling_gate": {
    "ready": false,
    "targets": [],
    "reason": ""
  },

  "recommended_next_stage": "WEB_GPT_DECISION_REQUIRED"
}
```

---

# 22. Success Criteria

本轮 PASS 至少要求：

1. 优先复用已有 canonical evidence；
2. 没有无意义重跑 CUB；
3. 没有重新 tuning；
4. 没有重新生成 policy；
5. 没有大规模 rebuild；
6. C/index1 dense matrix 成功重建；
7. 至少完成 same-experiment scaling analysis；
8. 至少完成 observed streaming bandwidth ceiling analysis；
9. 至少完成 local scaling residual analysis；
10. 对 anomaly 执行 multi-policy persistence test；
11. 不把 different-experiment absolute timing 直接拼接；
12. historical outcomes 不被篡改；
13. 若 existing evidence 足够，则 GPU benchmark count = 0；
14. 若触发 fresh confirmation，必须满足全部 gate；
15. fresh target 不超过 1–3 个；
16. 若 existing exact binary 可复用，则 build count = 0；
17. correctness / environment 规则不放宽；
18. 不运行 NCU；
19. 不实现 SOTA；
20. 不实现 Specialized；
21. 明确给出是否存在 `D_PROFILE_TARGET_READY`；
22. 下一阶段仍由网页端 GPT 决定。

---

# 23. Stop Rule

完成 analysis 后：

### Case A — 没有 high-value anomaly

直接停止：

```text
SCALING_AND_BANDWIDTH_AUDIT_NO_ACTIONABLE_WEAK_REGIME
```

不得为了“已经开了这一轮”强行制造 fresh benchmark。

---

### Case B — existing evidence 已足以确认 anomaly

输出：

```text
SCALING_ANOMALY_PROFILE_TARGET_READY
```

并停止。

不得自行运行 NCU。

---

### Case C — 有高价值 anomaly，但 existing evidence 差一点无法决定

只允许：

```text
minimal fresh confirmation
```

确认结束后停止。

不得扩大成新 sweep。

---

# 24. 本轮研究叙事目标

本轮希望回答一个此前 Stage C 没有完整回答的问题：

> **CUB 没有被旧 weak-regime detector 标成异常，是因为 detector 没找到 regression，还是因为 CUB 的性能真的已经符合合理的 scaling law，并在大规模时逼近 memory-throughput ceiling？**

如果没有异常：

可以形成更强结论：

> **在目标 RTX 4060 Laptop + FP32 SUM Primary V1 下，大规模 Strong CUB 已逐渐进入接近 memory-bandwidth ceiling 的 streaming regime；中小规模性能变化能够被 latency / occupancy / execution-regime transition 合理解释，且已有多 policy evidence 未显示稳定的 policy-resistant scaling anomaly。因此当前没有高价值 Specialized target。**

如果发现异常：

则形成：

> **在已有 CUB tuning / workload-aware dispatch 已基本收尽 policy-level headroom 后，N=X / regime=Y 仍明显偏离同类 workload 的正常 scaling，并在多个 CUB policy 下持续存在，因此它成为下一阶段 profiling / SOTA / Specialized 的优先 target。**

无论哪种结果：

> **本轮不重新打开 CUB tuning。**
>
> **Existing evidence first。**
>
> **能不编译、不重跑，就坚决不编译、不重跑。**