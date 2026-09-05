# C_weak_regime/index5 — Deferred Alignment Fallback + Stage-C Final Closure

## 0. 本轮决策

`C_weak_regime/index4` 正式验收：

```text
PASS
```

canonical evidence：

```text
results/experiments/exp_b37d421f45727523
```

正式 scientific outcome：

```text
DISPATCH_POTENTIAL_NOT_CONFIRMED
```

冻结事实：

```text
D2:
Core-11 GM vs Default    = 1.0037173256
Core-11 GM vs Fast-Track = 0.9984500997
Core excluding 2^10
vs Fast-Track             = 1.0042528073

D3:
Core-11 GM vs Default    = 0.9991739565
Core-11 GM vs Fast-Track = 0.9939305729
Core excluding 2^10
vs Fast-Track             = 0.9934115539
```

两者均：

```text
DISPATCH_CONFIRMED = false
```

且存在独立验证中的稳定局部 regression：

```text
N = 1025
N = 2048
```

因此正式关闭：

```text
N-only regime-aware dispatch optimization path
```

本轮禁止：

```text
重新调 dispatch threshold
重新选择 2/3-policy selector
加入第四个 policy
per-N lookup
继续 dispatch tuning
```

但 `C/index3` 原 decision 中已经预注册的：

```text
Conditional Alignment Fallback
```

当时仅因为：

```text
material_dispatch_potential = true
```

而被要求 early-stop，没有执行。

现在 independent validation 已经推翻 deployable dispatch interpretation，因此本轮只恢复该**预注册且尚未执行**的 alignment fallback。

目标：

```text
用最小的新 workload dimension
完成 Stage C 最后一次 structural-candidate 搜索
```

本轮结束后 Stage C 必须收口为：

```text
ALIGNMENT_PROFILING_CANDIDATE
```

或：

```text
PRIMARY_V1_NO_ACTIONABLE_WEAK_REGIME
```

不得产生新的第三条 optimization branch。

完成后停止，由网页端 GPT 决定下一步。

---

# 1. C/index4 正式冻结输入

不得重新解释或重跑：

```text
status = PASS

stage_outcome =
DISPATCH_POTENTIAL_NOT_CONFIRMED

valid_rounds = 9

samples_per_state = 50

correctness unresolved failures = 0

environment valid = true

new policy search count = 0

CCCL commit =
592fafa3d5e579339318b0aeef0e138833eac2b6

CCCL dirty = false
```

## 1.1 D2 / D3

冻结 mapping：

```text
D2:
N <= 1024 -> Extended_large_best
else      -> CUB_Default
```

```text
D3:
N <= 1024 -> Extended_large_best
N <= 4096 -> CUB_Default
else      -> Official_leader
```

不得再优化。

## 1.2 N=65536 audit

冻结事实：

D2 vs Fast-Track：

```text
GM     = 1.025104
median = 1.000000
stable >1% regression directions = 0/9
```

因此 C/index3 的：

```text
0.928318×
```

historical worst 没有稳定复现。

不得继续围绕 `N=65536` 增加实验。

## 1.3 Stage-C 当前事实边界

当前已经不能确认：

```text
deployable regime-aware dispatch gain
```

也仍不能确认：

```text
N=2^20 structural weakness
```

因此：

```text
不得直接进入 NCU
```

必须先完成此前尚未执行的 alignment fallback。

---

# 2. 文档状态检查

开始 measurement 前最小检查：

```text
docs/研究方向.md
docs/GPU_Reduce_统一评估框架设计思路.md
docs/GPU_Reduce_多阶段实验与决策工作流.md
```

至少确保三份文档均已记录：

```text
C/index4 = PASS
stage outcome =
DISPATCH_POTENTIAL_NOT_CONFIRMED

D2/D3 不成为 deployable baseline

N-only dispatch path closed
```

若某份文档仍停留在：

```text
DISPATCH_PATH_PREFERRED
```

或更早的：

```text
N=2^20 structural/tuning-resistant candidate
```

则只做事实性修正。

这是 documentation consistency repair：

```text
不构成 benchmark blocker
不允许因此重新执行前序实验
```

当前阶段写为：

```text
C_weak_regime/index5
= deferred alignment fallback
```

继续保持：

```text
D_profile_sota = NOT AUTHORIZED
```

直到本轮真正形成 profiling candidate。

---

# 3. 本轮科研问题

只回答三个问题。

## Q1

Primary FP32 SUM V1 在大规模 workload 下，对：

```text
input pointer alignment / element offset
```

是否存在稳定且足够大的性能异常？

## Q2

若存在 anomaly：

```text
CUB Default
与
Fast-Track Strong CUB
```

是否都无法通过不同 policy 消除？

如果一个 policy 能基本修复：

```text
优先解释为
ALIGNMENT_POLICY_SENSITIVE
```

而不是 structural weakness。

## Q3

本轮结束后是否真正拥有一个值得进入：

```text
Nsight Compute
```

的 paired profiling case？

如果没有：

```text
Stage C 正式关闭
```

不得继续扩大 workload search 来寻找 positive result。

---

# 4. Alignment Workload

严格恢复 C/index3 已预注册的 workload。

固定：

```text
N = 2^20
N = 2^24
N = 2^28
```

每个 N：

```text
input element offset = 0
input element offset = 1
input element offset = 2
input element offset = 3
```

offset 单位：

```text
FP32 element
```

总 workload：

```text
3 N × 4 offsets = 12
```

不得加入：

```text
新的 N
offset > 3
随机 offset
dense alignment sweep
```

---

# 5. Comparator / Policy

只允许：

```text
P0 = CUB_Default
P1 = Fast_Track_Strong_CUB
```

Fast-Track 必须复用 C/index4 已核验 exact identity：

```text
IPT       = 8
TPB       = 512
Vec       = 1
Algorithm = RAKING_COMMUTATIVE_ONLY
Load      = LOAD_DEFAULT

multi_tile == single_tile
```

不得加入：

```text
Extended_large_best
Official_leader
FullObservedOracle
新 policy
新的 policy search
```

本轮不是 alignment tuning。

若已有可信 exact-policy binary：

```text
优先复用
```

若 alignment adapter 技术上要求重新构建：

```text
允许 exact-policy project-side rebuild
```

但：

```text
new_policy_search_count = 0
```

必须保持。

---

# 6. Alignment Adapter Semantics

除：

```text
input_offset
```

之外，继续保持冻结：

```text
Primary FP32 SUM V1

device-resident input
→
device-resident scalar

cub::DeviceReduce::Reduce

cuda::std::plus<>

init = 0.0f

cold
no_batch
```

正确性：

```text
rtol = 1e-5
atol = 1e-4
```

timed region 继续只包含：

```text
Reduce execution
```

必须排除：

```text
allocation
input generation
pointer offset setup
H2D
temporary-storage allocation
D2H
correctness checking
```

## 6.1 Buffer

buffer 必须至少支持：

```text
N + 3 elements
```

不得因为 offset 改变实际 Reduce length。

对每个 benchmark state：

```text
logical reduce length = N
```

只改变：

```text
input pointer starting address
```

为了隔离 alignment effect：

> 不要因为 offset 改变 logical workload 或 input semantics。

同一 N 不同 offset state 应使用相同 input generation rule / seed strategy；correctness reference 必须针对实际 logical input 独立计算。

---

# 7. Phase A — Alignment Discovery

执行：

```text
12 workloads
×
2 policies
×
1 valid entropy discovery pass
```

总计：

```text
24 discovery states
```

继续使用：

```text
Adaptive Thermal Protocol V2
anchor_guard_v1
randomized scheduling
NVBench
cold
no_batch
```

所有成功 state 必须：

```text
post-timed-region correctness PASS
```

不得因为发现一个“大数字”立即停止。

必须完成全部 12 workload × 2 policy discovery matrix。

---

# 8. Discovery Analysis

对每个：

```text
N
policy
offset
```

至少计算：

```text
time

policy speedup vs CUB_Default
at same offset

alignment slowdown ratio:
T(offset) / T(offset=0)

delta vs aligned control
```

特别区分：

```text
offset = 0
```

作为 same-N aligned control。

## 8.1 Candidate selection

最多选择：

```text
2 个 (N, offset) anomaly workload
```

进入 confirmation。

优先级：

1. Default 与 Fast-Track 均相对 offset=0 变慢；
2. shared slowdown effect 更大；
3. Medium/Large timing granularity risk 更低；
4. effect 不是单个 policy 独有；
5. 不因为某个 policy-order reversal 本身就认定 structural candidate。

若没有 shared anomaly，可保留最明显的：

```text
ALIGNMENT_POLICY_SENSITIVE
```

作为 diagnostic result，但不因此进入 NCU。

不得为了凑满 2 个 candidate 而确认无明显 anomaly 的 state。

---

# 9. Phase B — Alignment Confirmation

每个 selected candidate：

```text
(N, misaligned_offset)
```

必须同时测：

```text
same-N offset=0 control
```

并同时保留：

```text
CUB_Default
Fast_Track_Strong_CUB
```

即每个 candidate 最多：

```text
2 offsets × 2 policies = 4 states
```

最多两个 candidate：

```text
8 states / round
```

执行：

```text
3 independent valid rounds
50 cold samples / state / round
randomized + interleaved
Adaptive Thermal Protocol V2
anchor_guard_v1
```

不得自动扩展到：

```text
9 rounds
15 rounds
100 samples
```

本轮是 selection-grade profiling-candidate gate，不是 publication-grade final comparison。

---

# 10. Timer Granularity Check

对进入 confirmation 的 candidate，必须从 raw NVBench sample 审计：

```text
unique raw timing levels
minimum positive raw delta
effect size in raw timing-step units
```

至少输出：

```text
timer_quantization_risk =
LOW / MATERIAL / UNKNOWN
```

若观测到的 alignment effect 与一个或极少数 raw timing step 同量级：

```text
不得升级为 profiling candidate
```

不得仅根据 summary 中重复时间值判断 quantization。

---

# 11. Alignment Classification

## 11.1 ALIGNMENT_POLICY_SENSITIVE

若出现：

```text
Fast-Track 与 Default
随 offset 的相对排序明显变化
```

或：

```text
一个 policy 能把另一个 policy
出现的 alignment regression
基本修复到 <=1%
```

则分类：

```text
ALIGNMENT_POLICY_SENSITIVE
```

含义仅为：

> alignment 会改变最佳 CUB policy/path choice。

这仍属于：

```text
policy/path sensitivity
```

不得直接进入 structural profiling。

---

## 11.2 ALIGNMENT_PROFILING_CANDIDATE

只有同时满足以下所有条件：

### Gate A — material slowdown

misaligned 相对 same-policy aligned control：

```text
T(offset) / T(offset=0) >= 1.03
```

即：

```text
至少约 3% slowdown
```

### Gate B — repeated direction

3 个 valid confirmation rounds：

```text
3/3 均为同方向 degradation
```

### Gate C — policy-resistant

必须满足：

```text
Default 与 Fast-Track
均出现明显同方向 degradation
```

或至少：

```text
两种 policy 都无法把该 degradation
修复到 <=1%
```

### Gate D — correctness

```text
0 unresolved correctness failure
```

### Gate E — environment

```text
all confirmation rounds valid
```

### Gate F — timing precision

```text
timer_quantization_risk != MATERIAL
```

全部满足才允许：

```text
ALIGNMENT_PROFILING_CANDIDATE
```

最多保留：

```text
2 candidates
```

当前只允许描述为：

> misalignment-sensitive performance anomaly worth profiling.

不得提前写成：

```text
vectorization failure confirmed
memory coalescing bottleneck confirmed
load efficiency bottleneck confirmed
structural weakness confirmed
```

这些必须等待 NCU。

---

# 12. Stage-C Final Outcome

本轮最终 scientific outcome 只允许以下两类。

## A. ALIGNMENT_PROFILING_CANDIDATE

条件：

```text
至少一个 workload
通过全部 alignment profiling gate
```

含义：

> N-only weak-regime 与 regime-aware dispatch 均未形成可靠 actionable path，但预注册 alignment diagnostic 找到一个跨 independent round、跨现有强 CUB policy 均无法消除的稳定性能 anomaly。

此时：

```text
Stage C = CLOSED / PROFILING TARGET FOUND
```

下一轮才建议授权：

```text
D_profile_sota/index1
```

优先只运行少量：

```text
Nsight Compute
```

profiling pair：

```text
same N
same policy

misaligned candidate
vs
offset=0 aligned control
```

不得在本轮直接运行 NCU。

---

## B. PRIMARY_V1_NO_ACTIONABLE_WEAK_REGIME

条件：

```text
没有 candidate
通过全部 alignment profiling gate
```

正式结论：

> 在当前 RTX 4060 Laptop + Primary FP32 SUM V1 + 已完成的 Official / Extended / Pass-Aware CUB tuning、dense-N weak-regime analysis、independent dispatch validation 与 alignment fallback 范围内，没有发现足够稳定、足够大的 actionable structural weak regime。

允许总结：

```text
CUB Default 本身已经很强；

Official policy tuning
存在有限 discovery headroom；

Extended / Pass-Aware
没有形成稳定的大额额外收益；

不同 N / workload
存在明显 policy sensitivity；

analysis-only dispatch potential
没有通过 independent validation；

alignment 也没有形成
policy-resistant structural candidate。
```

此时：

```text
Stage C = CLOSED
```

并且：

```text
D_profile_sota
不得因“流程下一步本来是 D”
而机械启动。
```

由网页端 GPT 再决定：

```text
接受 Primary V1 negative closure
并转入成果整理 / final validation
```

或：

```text
通过新的明确 decision
版本化扩展新的 workload semantic
```

不得由 Codex 自行扩研究范围。

---

# 13. 明确禁止

本轮禁止：

1. 重跑 C/index4；
2. 调整 D2/D3 boundary；
3. 新 dispatch selector；
4. arbitrary per-N lookup；
5. 新 TPB/IPT/Vec/Algorithm/Load search；
6. Official tuning；
7. Extended tuning；
8. Pass-Aware tuning；
9. 新 CUB policy；
10. `N=65536` 追加确认；
11. `N=2^20` Oracle 追加 round；
12. alignment offset > 3；
13. 新 alignment N；
14. dense alignment sweep；
15. Nsight Compute；
16. Nsight Systems；
17. external SOTA 调研/实现；
18. Specialized Kernel；
19. 修改 CCCL upstream；
20. 修改 Primary FP32 SUM V1；
21. 因 alignment 为负结果继续增加其他 workload；
22. 自动创建下一阶段 decision。

---

# 14. Handoff

继续保持最小：

```text
result/
├── summary.md
└── metrics.json
```

仅有重要 blocker 时：

```text
issues.md
```

不得新增：

```text
CSV
plot
长 timing dump
raw telemetry copy
```

完整 evidence 继续 append-only：

```text
results/experiments/<new_experiment_id>/
```

---

# 15. summary.md

目标：

```text
3–5 KiB
```

只回答：

1. C/index4 是否正式 PASS？
2. 为什么 dispatch path 被关闭？
3. N=65536 historical anomaly 是否复现？
4. alignment adapter 是否正确实现？
5. 12 个 frozen alignment workloads 是否全部完成？
6. discovery 最强 alignment anomaly 是什么？
7. confirmation 测了哪些 candidate？
8. 是否存在 ALIGNMENT_POLICY_SENSITIVE？
9. 是否存在 ALIGNMENT_PROFILING_CANDIDATE？
10. timer granularity 是否影响结论？
11. Stage-C 最终 outcome？
12. 是否真正具备进入 NCU 的条件？

---

# 16. metrics.json

目标：

```text
<= 20 KiB
```

只保留：

```text
status
blockers
stage_c_outcome

c4_acceptance
  status
  stage_outcome
  d2_core_gm_vs_fast_track
  d3_core_gm_vs_fast_track
  stable_regression_summary
  n_65536_anomaly_reproduced

alignment
  executed
  workloads
  policies
  discovery_state_count
  discovery_valid
  selected_candidates

  per_candidate
    N
    offset
    default_alignment_slowdown
    fast_track_alignment_slowdown
    round_directions
    timer_quantization_risk
    policy_sensitive
    profiling_gate

  confirmed_candidate_count

correctness
environment_validity

cost
  new_policy_search_count
  exact_policy_rebuild_count
  measurement_wall_time_s

canonical_paths
```

完整 12×2 timing matrix：

```text
只保留在 canonical analysis/raw evidence
```

不要塞进 compact metrics。

---

# 17. Docs Update

结束后同步：

```text
docs/研究方向.md
docs/GPU_Reduce_统一评估框架设计思路.md
docs/GPU_Reduce_多阶段实验与决策工作流.md
```

只记录最终事实。

若 positive：

```text
C/index5 PASS
Stage C CLOSED
outcome = ALIGNMENT_PROFILING_CANDIDATE
profiling target = ...
D_profile_sota remains pending web-GPT authorization
```

若 negative：

```text
C/index5 PASS
Stage C CLOSED
outcome = PRIMARY_V1_NO_ACTIONABLE_WEAK_REGIME
D_profile_sota remains NOT AUTHORIZED
```

`GPU_Reduce_工程框架设计.md`：

只有实际新增了可复用的：

```text
input-offset benchmark capability
```

才进行最小更新。

---

# 18. 验收标准

本轮 `PASS` 需要：

1. C/index4 正式冻结且未重跑；
2. D2/D3 不再优化；
3. project docs 当前状态一致；
4. alignment 只使用 `2^20 / 2^24 / 2^28`；
5. offset 只为 `0/1/2/3`；
6. comparator 只有 Default + Fast-Track；
7. 12×2 discovery 全覆盖；
8. 最多 2 个 confirmation candidate；
9. confirmation 仅 `3×50`；
10. correctness 0 unresolved failure；
11. environment valid；
12. timer granularity 已审计；
13. alignment policy sensitivity 与 profiling candidate 分开；
14. 最终只输出：
    - `ALIGNMENT_PROFILING_CANDIDATE`
    - `PRIMARY_V1_NO_ACTIONABLE_WEAK_REGIME`
15. 无 tuning / dispatch retuning；
16. 无 NCU / SOTA / specialization；
17. CCCL pinned + clean；
18. handoff compact；
19. raw evidence append-only；
20. 完成后停止。

---

# 19. 给 Codex 的最终提醒

这一轮不是为了“最后再想办法找一个 CUB 弱点”。

真正目标是：

> 执行在 dispatch 结果出现之前就已经预注册、但由于 early-stop 尚未执行的最后一个 Stage-C diagnostic。

如果 alignment 出现：

```text
>=3%
跨 round 一致
跨 Default / Fast-Track 都存在
且不是 timer artifact
```

那么我们第一次拥有一个真正值得送入 Nsight Compute 的 profiling target。

如果没有：

```text
接受 negative result
关闭 Stage C
```

不要再继续扩大 N、offset、policy 或 workload，直到结果变成 positive。

科研上：

```text
没有 actionable weak regime
```

本身就是有效结论。

完成本 decision 后停止。