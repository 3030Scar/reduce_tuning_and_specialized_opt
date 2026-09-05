# C_weak_regime/index3 — Stage-C Closure: Dispatch Recovery + Conditional Alignment Fallback

## 0. 本轮决策

`C_weak_regime/index2` 正式验收：

```text
PASS
```

但科研 gate 为：

```text
ORACLE_CONFLICT_UNRESOLVED
```

冻结事实：

```text
N = 2^20

Historical FullObservedOracle:
1.033333×

Same-protocol FullObservedOracle:
1.012677×
class = AMBG
95% ratio interval = [0.997688, 1.025831]

Fast-Track Strong CUB:
0.998467×
class = AMBG
```

`N=2^20+1`：

```text
Fast-Track       = 0.999851×
Oracle candidate = 0.999851×
```

因此当前不得继续称 `2^20` 为：

```text
TUNING_RESISTANT_CONFIRMED
POLICY_SENSITIVE_CONFIRMED
STRUCTURAL_WEAKNESS
```

本轮明确：

```text
不继续给 2^20 增加 round
不运行 NCU
不进入 D_profile_sota
不重新 tuning
```

Stage B 保持关闭。

本轮仍处于 Stage C，只完成一次最终的方向收口：

```text
恢复 C/index1 缺失的
2-policy / 3-policy contiguous dispatch analysis
        ↓
若存在 material dispatch potential
→ DISPATCH_PATH_PREFERRED
→ 停止

若不存在
        ↓
执行此前跳过的最小 Conditional Alignment Fallback
        ↓
若形成稳定 anomaly
→ ALIGNMENT_PROFILING_CANDIDATE

否则
→ PRIMARY_V1_NO_ACTIONABLE_WEAK_REGIME
→ 建议关闭 Stage C
```

完成本 decision 后停止，由网页端 GPT 决定下一步。

---

# 1. C/index2 冻结输入

不得重跑：

```text
canonical:
results/experiments/exp_15b9c493f331effa

status:
PASS

gate_outcome:
ORACLE_CONFLICT_UNRESOLVED

valid_rounds:
9

correctness_unresolved_failures:
0

exact_rebuild_count:
0
```

不得把 unresolved 改写成 positive 或 negative result。

---

# 2. 本轮科研问题

只回答四个问题：

## Q1

C/index1 原 decision 要求的：

```text
Best 2-policy contiguous-N dispatch
Best 3-policy contiguous-N dispatch
material_dispatch_potential
```

到底是否已经计算？

若 canonical evidence 中已有：

```text
verify + surface
```

若没有：

```text
只从 retained C/index1 same-protocol matrix 重建
```

不得重新 benchmark。

## Q2

C/index2 的 `2^20` percent-level signal 是否受到 timing granularity 限制？

必须审计 raw timing，而不是只看 compact summary。

## Q3

简单 workload-aware contiguous dispatch 是否比继续追 `2^20` 更有研究价值？

## Q4

若 dispatch 没有 material potential，之前跳过的 alignment fallback 是否能形成新的 actionable profiling candidate？

---

# 3. Phase A — Dispatch Evidence Recovery

读取：

```text
results/experiments/exp_5c14c62bf38fd6e0
```

优先寻找：

```text
dispatch analysis artifact
dense diagnostic matrix
policy portfolio manifest
workload ordering
```

若已有 dispatch artifact：

```text
reuse + verify
```

若没有：

```text
recompute from retained matrix
```

本 Phase：

```text
GPU measurement = 0
new policy = 0
new build = 0
```

## 3.1 Portfolio

只允许使用 C/index1 dense sweep 中具有完整 same-protocol measurement matrix 的固定 policies。

C/index2 的：

```text
FullObservedOracle_2p20
```

只在 `2^20 / 2^20+1` 获得 same-protocol 数据。

因此不得：

```text
外推到其他 N
补齐不存在的 matrix cell
直接加入全 N dispatch optimization
```

除非 canonical evidence 能证明它已经存在完整同协议数据。

## 3.2 Dispatch 定义

只允许：

```text
2-policy contiguous-N dispatch
3-policy contiguous-N dispatch
```

例如：

```text
N <= B1      -> Policy A
N >  B1      -> Policy B
```

或：

```text
N <= B1          -> Policy A
B1 < N <= B2     -> Policy B
N > B2           -> Policy C
```

不得逐 N arbitrary lookup。

必须报告：

```text
Core-11 GM vs Default
Core-11 GM vs Fast-Track Strong

Dense diagnostic GM vs Default
Dense diagnostic GM vs Fast-Track Strong

worst per-N speedup
chosen boundaries
chosen policies
per-N contribution
```

另外报告：

```text
Core-11 excluding 2^10
```

防止收益完全由 tiny-N 特例驱动。

---

# 4. Timing Granularity Audit

只读取：

```text
C/index2 raw NVBench samples
NVBench timing metadata
已有 timer / clock metadata
```

不得新跑 measurement。

必须区分：

```text
raw sample granularity
round summary granularity
```

至少输出：

```text
timing_granularity_status:
  OK
  LIMITING
  UNKNOWN

unique_raw_timing_levels
minimum_positive_raw_delta
unique_round_summary_levels

historical_1p033333_effect_in_granularity_units
same_protocol_1p012677_effect_in_granularity_units
```

如果 raw evidence 表明 `2^20` 的约 1–3% effect 与一个或极少数 timing step 同量级：

```text
two_p20_precision_limited = true
```

并正式记录：

```text
2^20 NCU priority = LOW
```

不得仅因为 compact metrics 中 timing 重复就直接断言 timer quantization；结论必须来自 raw evidence。

---

# 5. Dispatch Material Gate

`material_dispatch_potential = true` 只有同时满足：

```text
1. Core-11 GM 相对 Fast-Track Strong >= 1.01

2. 不存在约 >1.0% 的稳定 per-N regression

3. 收益不是只由 2^10 一个
   timer_quantization_risk workload 驱动

4. Core-11 excluding 2^10
   不劣于 Fast-Track excluding 2^10

5. 至少一个 N >= 2^18 的 workload
   对 dispatch 有正贡献
```

若 2-policy 满足：

```text
优先保留 2-policy
```

只有 2-policy 不满足、3-policy 满足时才保留 3-policy。

若成立：

```text
stage_c_outcome = DISPATCH_PATH_PREFERRED
```

立即停止。

本轮不得：

```text
实现 runtime dispatch
做新的 dispatch confirmation
跑 alignment
跑 NCU
```

下一轮由网页端 GPT 决定是否实现并独立验证 minimal regime-aware dispatch。

---

# 6. Conditional Alignment Fallback

只有：

```text
material_dispatch_potential = false
```

才执行。

这是恢复 C/index1 原 decision 中已经定义、但当时因为存在 `2^20` actionable candidate 而跳过的 fallback。

## 6.1 Workload

冻结：

```text
N = 2^20
N = 2^24
N = 2^28
```

每个 N：

```text
input element offset = 0, 1, 2, 3
```

总计：

```text
12 workloads
```

offset 单位为 FP32 element。

Reduce length N 不改变。

## 6.2 Policy

只比较：

```text
P0 = CUB Default
P1 = Fast-Track Strong CUB
```

不得加入：

```text
FullObservedOracle
Official leader
新 policy
```

本轮不是 alignment tuning。

## 6.3 Semantics

除 `input_offset` 外继续保持：

```text
Primary FP32 SUM V1

device-resident input
→ device-resident scalar

CUB DeviceReduce::Reduce
cuda::std::plus<>
init = 0.0f

cold
no_batch
```

correctness：

```text
rtol = 1e-5
atol = 1e-4
```

timed region 继续排除：

```text
allocation
input generation
H2D
temporary-storage allocation
D2H
correctness
```

---

# 7. Alignment Measurement

先执行：

```text
12 workloads
×
2 policies
×
1 valid entropy discovery pass
```

继续：

```text
Adaptive Thermal Protocol V2
anchor_guard_v1
randomized scheduling
```

然后最多选择：

```text
2 个 alignment anomaly candidate
```

每个 candidate 同时保留：

```text
same-N offset=0 control
```

确认：

```text
3 independent valid rounds
50 cold samples / state / round
randomized + interleaved
```

不得把全部 alignment states 扩成：

```text
100 × 9
```

---

# 8. Alignment Analysis

每个：

```text
N
policy
offset
```

至少报告：

```text
time

policy speedup vs Default
at same offset

alignment slowdown:
T(offset) / T(offset=0)

paired direction across confirmation rounds

timer_quantization_risk
```

## 8.1 ALIGNMENT_POLICY_SENSITIVE

若：

```text
Fast-Track 与 Default 排序随 offset 明显改变
```

或：

```text
一个 policy 能基本消除另一个 policy 的 offset regression
```

则分类：

```text
ALIGNMENT_POLICY_SENSITIVE
```

这仍优先解释为 policy/path selection 问题。

不得自动进入 structural profiling。

## 8.2 ALIGNMENT_PROFILING_CANDIDATE

只有同时满足：

```text
1. offset 相对 offset=0 slowdown >= 1.03

2. 3 个 valid confirmation rounds
   方向一致

3. Default 与 Fast-Track
   均出现明显同方向 degradation，
   或两者都无法把 degradation
   修复到 <= 1%

4. correctness 全通过

5. environment 全有效

6. effect 不属于 timing-granularity-limited artifact
```

才允许输出：

```text
ALIGNMENT_PROFILING_CANDIDATE
```

最多保留：

```text
2 candidates
```

此时只能解释为：

```text
misalignment-sensitive performance anomaly
worth profiling
```

不得提前宣称：

```text
vectorization failure confirmed
memory coalescing bottleneck confirmed
load efficiency bottleneck confirmed
structural weakness confirmed
```

---

# 9. Stage-C 最终 Outcome

只能输出以下三种之一。

## A. DISPATCH_PATH_PREFERRED

含义：

> 现有 CUB policy evidence 支持简单 contiguous workload-aware selector 存在 material potential，当前比继续追逐 `2^20` structural story 更值得投入。

下一轮建议：

```text
minimal regime-aware dispatch
implementation + independent validation
```

不是继续 tuning。

## B. ALIGNMENT_PROFILING_CANDIDATE

含义：

> N-only weak-regime 没有形成稳定 structural candidate，但 alignment fallback 得到了低量化风险、跨 round 一致、现有两种强 CUB policy 都无法消除的 anomaly。

下一轮才建议：

```text
少量 Nsight Compute
```

profiling pair：

```text
candidate misaligned offset
vs
same-N offset=0 aligned control
```

## C. PRIMARY_V1_NO_ACTIONABLE_WEAK_REGIME

条件：

```text
dispatch 无 material potential
且
alignment 无合格 profiling candidate
```

正式结论：

> 在当前 RTX 4060 Laptop + Primary FP32 SUM V1 + 已完成 CUB policy evidence 下，没有发现足够稳定、足够大的 actionable structural weak regime。

这不是实验失败。

允许形成的研究结论是：

```text
CUB Default 已经很强；

global CUB tuning 只有有限额外收益；

不同 workload 存在明显 policy sensitivity；

但当前 Primary FP32 SUM V1
没有形成足够稳定的 structural weakness。
```

此时：

```text
Stage C = CLOSED
```

不得为了必须找到 positive result 继续扩 N、继续 tuning 或强行 NCU。

---

# 10. 明确禁止

禁止：

1. 把 C/index2 扩到 15 rounds；
2. 重跑 same-protocol Oracle gate；
3. 新 TPB/IPT/Vec/Algorithm/Load candidate；
4. Official tuning；
5. Extended tuning；
6. Pass-Aware tuning；
7. 把 P2 外推到未测 workload；
8. arbitrary per-N lookup dispatch；
9. 实现 production dispatch；
10. Nsight Compute；
11. Nsight Systems；
12. external SOTA；
13. Specialized Kernel；
14. 修改 CCCL upstream；
15. 扩大 alignment Cartesian search；
16. 修改 Primary FP32 SUM semantics；
17. 因 negative result 自行扩实验范围；
18. 自动创建下一阶段 decision。

---

# 11. Handoff

默认仅：

```text
result/
├── summary.md
└── metrics.json
```

只有 blocker：

```text
issues.md
```

原则：

> 不要再把 canonical evidence 复制进 handoff。

完整 raw evidence 继续放：

```text
results/experiments/<experiment_id>/
```

---

# 12. summary.md

目标：

```text
3–5 KiB
```

只回答：

1. C/index2 是否 PASS？
2. 为什么不继续追 `2^20`？
3. C/index1 dispatch analysis 此前是漏交还是未计算？
4. 2-policy / 3-policy dispatch potential？
5. `2^20` timing granularity audit 结果？
6. alignment fallback 是否执行？
7. 若执行，最强 anomaly 是什么？
8. 最终 outcome：
   - DISPATCH_PATH_PREFERRED
   - ALIGNMENT_PROFILING_CANDIDATE
   - PRIMARY_V1_NO_ACTIONABLE_WEAK_REGIME
9. 下一轮最推荐做什么？

不要复制完整 timing table。

---

# 13. metrics.json

目标：

```text
<= 25 KiB
```

只保留：

```text
status
blockers
stage_c_outcome

c2_acceptance
  status
  gate_outcome
  oracle_speedup
  oracle_class
  fast_track_speedup
  fast_track_class

dispatch_recovery
  artifact_existed
  recomputed
  portfolio_count
  best_2_policy
  best_3_policy
  material_dispatch_potential
  core11_gm_vs_fast_track
  core11_excluding_2p10_gm_vs_fast_track
  dense_gm_vs_fast_track
  worst_speedup
  boundaries
  policies

timing_granularity
  status
  unique_raw_levels
  min_positive_raw_delta
  unique_round_summary_levels
  two_p20_precision_limited

alignment
  executed
  discovery_states
  confirmed_candidates
  per_candidate_summary

correctness
environment_validity
cost
canonical_paths
```

---

# 14. Docs Update

PASS 后只最小更新：

```text
GPU_Reduce_统一评估框架设计思路.md
GPU_Reduce_多阶段实验与决策工作流.md
```

记录：

- C/index2 unresolved 后 `2^20` 不再作为当前 structural target；
- dispatch recovery 结果；
- timing granularity audit；
- alignment 是否执行；
- 最终 Stage-C outcome；
- canonical evidence root；
- 是否真正具备进入 NCU 的条件。

`GPU_Reduce_工程框架设计.md`：

只有实际新增 reusable runner / analysis capability 时才更新。

---

# 15. 验收标准

PASS 需要：

1. 不重跑 C/index2；
2. 不新增 policy；
3. C/index1 dispatch requirement 已恢复；
4. 2-policy / 3-policy contiguous dispatch 均已计算；
5. dispatch material gate 严格执行；
6. C/index2 raw timing granularity 已审计；
7. dispatch material 时正确 early-stop；
8. dispatch 不 material 时才执行 alignment；
9. alignment 仅固定 3 N × 4 offsets × 2 policies；
10. confirmation 最多 2 candidates、3×50；
11. correctness 0 unresolved failure；
12. environment valid；
13. 最终三选一 Stage-C outcome；
14. 无 NCU / SOTA / specialization；
15. CCCL pinned + clean；
16. handoff compact。

---

# 16. 给 Codex 的最终提醒

不要把科研过程变成：

```text
一个候选不成立
→ 再多跑几轮
→ 还不成立
→ 再随便找另一个点
```

C/index2 已经表明：

> `2^20` 不足以继续承担 structural weakness 主线。

现在首先补完整 C/index1 本来就应该回答的 dispatch 问题。

如果简单 2/3-policy contiguous dispatch 已有 material potential：

```text
优先 workload-aware policy selection
```

如果没有：

```text
执行此前合理跳过的最小 alignment fallback
```

如果 alignment 也没有稳定 anomaly：

```text
接受负结果
关闭 Stage C
```

不要为了预设路线强行制造 positive result。

完成本 decision 后停止。