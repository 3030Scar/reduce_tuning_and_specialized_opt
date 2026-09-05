# C_weak_regime/index4 — Minimal Regime-Aware Dispatch Independent Validation

## 0. 本轮决策

`C_weak_regime/index3` 的科研目标正式验收为：

```text
PASS
```

正式 outcome：

```text
DISPATCH_PATH_PREFERRED
```

但必须严格区分：

```text
material_dispatch_potential
```

和：

```text
independently confirmed deployable dispatch
```

C/index3 没有新增 GPU measurement；2-policy / 3-policy dispatch 均从 C/index1 retained same-protocol matrix 派生得到。

因此当前只能确认：

> workload-aware CUB policy selection 具有 material potential。

尚不能确认：

> runtime dispatch 已稳定获得约 2–3% 的独立性能收益。

本轮只做：

```text
冻结已有 2-policy / 3-policy candidate
        ↓
实现 minimal project-side runtime dispatch
        ↓
使用全新 independent measurements 验证
        ↓
决定是否正式保留 Regime-Aware CUB baseline
```

本轮：

```text
不重新 tuning
不重新优化 dispatch boundary
不生成新 policy
不跑 alignment
不跑 NCU
不调研 external SOTA
不实现 specialized kernel
```

完成后停止，由网页端 GPT 再决定主线下一步。

---

# 1. 前序冻结事实

C/index3 canonical analysis：

```text
results/experiments/exp_cf629fe8bd04a482
```

C/index1 retained matrix：

```text
results/experiments/exp_5c14c62bf38fd6e0/
analysis/diagnostic_full_matrix.json
```

当前 2-policy Core-11 diagnostic：

```text
GM vs Fast-Track = 1.021894581
GM vs Default    = 1.019231334

Core-11 excluding 2^10
vs Fast-Track    = 1.016521039

aggregated worst = 0.928317760
```

其中 worst 位于：

```text
N = 65536 = 2^16
```

historical round ratios：

```text
1.0
0.8
1.0
```

故前序将其判为：

```text
not stable >1% regression
```

当前 3-policy Core-11 diagnostic：

```text
GM vs Fast-Track = 1.026928092
GM vs Default    = 1.024251727

Core-11 excluding 2^10
vs Fast-Track    = 1.022030141

aggregated worst = 0.995581343
```

因此：

> 本轮不得因为上一轮 gate 规定“2-policy 满足即优先”而机械排除 3-policy。

独立数据必须重新回答：

```text
简单性收益
vs
额外 performance / robustness
```

---

# 2. 本轮科研问题

只回答四个问题。

## Q1

C/index3 的约：

```text
+2.19% 2-policy
+2.69% 3-policy
```

在独立 measurement 中是否仍成立？

## Q2

此前 2-policy 在：

```text
N = 65536
```

出现的 `0.928×` aggregated worst 是否只是偶发 measurement anomaly？

## Q3

真实 runtime dispatch 在：

```text
2^10 boundary
以及
2^12 / 4096 附近
```

是否存在新的性能 cliff？

## Q4

最终应保留：

```text
2-policy
3-policy
或
neither
```

作为新的 Regime-Aware CUB baseline？

---

# 3. Phase 0 — 文档状态修复

开始实验前先检查：

```text
docs/GPU_Reduce_多阶段实验与决策工作流.md
```

当前来源文档若仍停留在：

```text
C/index2 PASS
ORACLE_CONFLICT_UNRESOLVED
```

则最小修正为：

```text
C/index3 PASS
Stage-C structural-weakness route closed
stage_c_outcome = DISPATCH_PATH_PREFERRED
C/index4 = independent dispatch validation
```

同时明确：

```text
D_profile_sota = NOT AUTHORIZED
```

这是文档一致性修复：

```text
不需要重新执行 C/index3
不构成 benchmark blocker
```

---

# 4. Phase A — 冻结 Policy Identity

不得根据本 decision 猜测 policy tuple。

必须从 canonical C/index1/B/index3 evidence 中解析并核验：

```text
Extended_large_best
Official_leader
Fast_Track_Strong_CUB
CUB_Default
```

至少记录：

```text
canonical label
exact serialized policy
TPB
IPT
Vec
Algorithm
Load
single_tile policy
multi_tile policy
source experiment
binary/build provenance
```

若已有可信 binary：

```text
优先复用
```

若 runtime dispatch adapter 必须重新编译项目侧 binary：

```text
允许 exact-policy rebuild
```

但：

```text
new policy search = 0
```

不得因为编译方便修改任何 tuple。

CCCL：

```text
commit = 592fafa3d5e579339318b0aeef0e138833eac2b6
dirty = false
```

必须保持。

---

# 5. Phase B — Minimal Dispatch Implementation

只在项目侧实现实验用：

```text
RegimeAwareCUBDispatchV1
```

不得修改：

```text
third_party/cccl
```

不得加入复杂 heuristic。

## 5.1 Frozen D2 candidate

按照 C/index3 当前正式 2-policy interpretation：

```text
if N <= 1024:
    Extended_large_best
else:
    CUB_Default
```

研究域外若需要 fallback：

```text
CUB_Default
```

label：

```text
Dispatch_D2_Frozen
```

## 5.2 Frozen D3 candidate

按照 C/index3 已观测 Core segmentation 固定：

```text
if N <= 1024:
    Extended_large_best

elif N <= 4096:
    CUB_Default

else:
    Official_leader
```

label：

```text
Dispatch_D3_Frozen
```

## 5.3 实现要求

runtime selection：

```text
只依赖 N
```

不得：

```text
查 measurement table
逐 N lookup
在线 autotune
cache 历史 benchmark
根据 GPU timing 动态选择
```

不得新增：

```text
allocation
H2D
D2H
额外 GPU kernel
```

每个 benchmark state 必须能记录：

```text
requested implementation
selected policy
selected branch
```

用于证明 dispatcher 实际走了预期路径。

---

# 6. Workload

Primary validation 继续使用完整 Core-11：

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

额外只增加必要 transition probes：

```text
1023
1025
2048
4095
4097
8192
```

其中：

```text
1024
4096
```

已经包含于 Core-11。

总 workload 必须保持紧凑。

特别标记：

```text
N = 65536
```

用于复查 C/index3 的 historical worst anomaly。

不得继续扩 dense N sweep。

---

# 7. Implementations / Comparators

所有 workload 同协议比较：

```text
CUB_Default
Fast_Track_Strong_CUB
Dispatch_D2_Frozen
Dispatch_D3_Frozen
```

不得加入其他 portfolio policy 重新竞赛。

`Extended_large_best` 与 `Official_leader`：

只作为 dispatcher 内部冻结 branch。

除必要 identity/smoke audit 外，不额外将它们作为新的 candidate ranking。

---

# 8. Measurement Protocol

继续冻结：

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

timed region 继续排除：

```text
allocation
input generation
H2D
temporary-storage allocation
D2H
correctness checking
```

Correctness：

```text
rtol = 1e-5
atol = 1e-4
```

Environment：

```text
Adaptive Thermal Protocol V2
anchor_guard_v1
randomized
interleaved
```

Primary confirmation：

```text
5 independent valid rounds
50 cold samples / state / round
```

不得用 C/index1/C/index3 measurement 充当本轮 confirmation round。

本轮数据必须拥有新的 experiment id。

---

# 9. Conditional Extension

正常情况下：

```text
5 valid rounds 后停止
```

只有 candidate 的核心 gate 落在明确灰区时才允许扩到：

```text
最多 9 valid rounds
```

灰区定义：

```text
Core-11 GM vs Fast-Track
落在 1.005 ～ 1.015
```

或：

```text
某个关键 per-N regression
正好落在约 0.5% ～ 1.5%
```

不得因为结果“不够好看”自动扩 round。

最大：

```text
9 valid rounds
```

---

# 10. Analysis

对 D2 / D3 分别计算：

```text
Core-11 GM vs CUB Default
Core-11 GM vs Fast-Track

Core-11 excluding 2^10 GM vs Fast-Track

worst Core speedup vs Default
worst Core speedup vs Fast-Track

worst transition-probe speedup

per-N paired round ratios
stable regression count
```

另外必须单独报告：

```text
N = 65536
```

的：

```text
all valid round ratios
median/GM ratio
direction count
```

不得只给总 GM。

---

# 11. Independent Confirmation Gate

对 D2 / D3 独立判定。

candidate 成为：

```text
DISPATCH_CONFIRMED
```

必须同时满足：

### Gate A — correctness / environment

```text
correctness unresolved failures = 0
environment valid
CCCL pinned + clean
```

### Gate B — material global gain

```text
Core-11 GM vs Fast-Track >= 1.01
```

### Gate C — 不是只靠 2^10

```text
Core-11 excluding 2^10
GM vs Fast-Track >= 1.005
```

### Gate D — no stable regression

Core-11 和 transition probes 中不得存在：

```text
median speedup <= 0.99
```

且：

```text
至少 4/5 valid rounds
方向均为 >1% regression
```

若扩到 9 rounds：

```text
至少 7/9
```

才记作 stable regression。

分别检查：

```text
vs CUB Default
vs Fast-Track
```

### Gate E — transition robustness

在：

```text
1023 / 1024 / 1025
4095 / 4096 / 4097
8192
```

不得出现由 dispatch boundary 引入的稳定：

```text
>1% regression cliff
```

---

# 12. D2 vs D3 最终选择

禁止预先机械指定 2-policy 一定胜出。

## 情况 A

只有 D2：

```text
DISPATCH_CONFIRMED
```

则：

```text
selected = D2
```

## 情况 B

只有 D3 confirmed：

```text
selected = D3
```

## 情况 C

两者均 confirmed：

优先比较：

```text
Core-11 GM
worst per-N
transition robustness
```

只有当：

```text
D2 GM 与 D3 相差 < 0.5 percentage point
```

且：

```text
D2 worst-case 没有明显更差
```

才因简单性选择：

```text
D2
```

否则：

```text
D3
```

不要为了“policy 少一个”牺牲明显的 robustness 或 performance。

## 情况 D

两者均未通过：

```text
stage_outcome =
DISPATCH_POTENTIAL_NOT_CONFIRMED
```

此时：

```text
停止
```

不得在本轮自动：

```text
重新优化 boundary
换第四个 policy
恢复 dense dispatch search
运行 alignment
运行 NCU
```

由网页端 GPT 决定是否正式接受 Primary V1 当前没有进一步 actionable path。

---

# 13. 本轮允许的最终 Outcome

只能输出以下三类：

## A. REGIME_AWARE_D2_CONFIRMED

含义：

> 一个非常简单的 2-policy N-aware CUB dispatcher 在独立 measurement 中稳定优于当前 Fast-Track Strong CUB，可以成为新的 deployable Strong CUB baseline candidate。

## B. REGIME_AWARE_D3_CONFIRMED

含义：

> 3-policy selector 的额外复杂度得到独立 performance / robustness 数据支持，应优先于 2-policy。

## C. DISPATCH_POTENTIAL_NOT_CONFIRMED

含义：

> C/index3 的 dispatch gain 主要属于 discovery/selection evidence，独立 measurement 未能达到预设 material gate。

这不是实验失败。

不得继续追着数据重新 tuning selector。

---

# 14. 当前研究表述边界

若 A/B 成立，允许写：

> 在当前 RTX 4060 Laptop + Primary FP32 SUM V1 + Core-11 上，单一 global CUB policy 并非最佳 deployable strategy；基于 N 的极简 regime-aware policy dispatch 能获得独立验证的额外性能收益。

不得写：

```text
CUB structural weakness confirmed
our kernel beats CUB
new Reduce algorithm
theoretical optimum
```

因为仍然使用：

```text
CUB DeviceReduce
```

这里只是：

```text
workload-aware policy selection optimization
```

若 C 成立，则正式收回：

```text
DISPATCH_PATH_PREFERRED
```

的 deployable interpretation，只保留其 diagnostic value。

---

# 15. Handoff

继续保持最小交付：

```text
result/
├── summary.md
└── metrics.json
```

只有 blocker：

```text
issues.md
```

不新增 CSV，除非 compact metrics 无法表达 per-N gate。

完整 raw evidence：

```text
results/experiments/<new_experiment_id>/
```

append-only 保存。

## summary.md

目标：

```text
3–5 KiB
```

只回答：

1. D2 / D3 是否成功实现？
2. exact policy identity 是否核验？
3. 独立 measurement 是否有效？
4. D2 Core-11 GM vs Default / Fast-Track？
5. D3 Core-11 GM vs Default / Fast-Track？
6. excluding 2^10 结果？
7. N=65536 anomaly 是否复现？
8. boundary 是否有 cliff？
9. D2 / D3 各自 gate？
10. 最终 selected dispatch / outcome？
11. 下一轮最值得做什么？

## metrics.json

目标：

```text
<= 25 KiB
```

只保留：

```text
status
blockers
stage_outcome

policy_identity
  extended_large_best
  official_leader
  fast_track
  cub_default

dispatch
  d2_mapping
  d3_mapping

measurement
  required_rounds
  valid_rounds
  extended
  workload_count
  state_count

d2
  core_gm_vs_default
  core_gm_vs_fast_track
  core_excluding_2p10_gm
  worst_vs_default
  worst_vs_fast_track
  stable_regressions
  boundary_status
  gate

d3
  core_gm_vs_default
  core_gm_vs_fast_track
  core_excluding_2p10_gm
  worst_vs_default
  worst_vs_fast_track
  stable_regressions
  boundary_status
  gate

n_65536_audit

selection
  selected
  reason

correctness
environment_validity
cost
canonical_paths
```

---

# 16. Docs Update

结束后最小同步：

```text
GPU_Reduce_多阶段实验与决策工作流.md
GPU_Reduce_统一评估框架设计思路.md
研究方向.md
```

只写最终事实：

```text
D2 confirmed
D3 confirmed
或
dispatch not confirmed
```

不得提前授权：

```text
D_profile_sota
E_specialization
```

---

# 17. 明确禁止

本轮禁止：

1. 新 TPB/IPT/Vec/Algorithm/Load search；
2. Official tuning；
3. Extended tuning；
4. Pass-Aware tuning；
5. 重新求 best 2/3-policy selector；
6. 根据本轮 measurement 改 dispatch threshold；
7. arbitrary per-N lookup；
8. 在线 autotuning；
9. 扩 dense N；
10. alignment sweep；
11. Nsight Compute；
12. Nsight Systems；
13. external SOTA；
14. Specialized Kernel；
15. 修改 CCCL upstream；
16. 修改 Primary FP32 SUM V1；
17. 因 validation 不通过自行追加新策略；
18. 自动创建下一轮 decision。

---

# 18. 验收标准

本轮 `PASS` 需要：

1. C/index3 文档状态缺口已修复；
2. 4 个 frozen policy identity 已核验；
3. D2 / D3 均按冻结 mapping 实现；
4. 无新 policy search；
5. Core-11 全覆盖；
6. transition probes 全覆盖；
7. 至少 5 independent valid rounds；
8. correctness 0 unresolved failure；
9. environment valid；
10. N=65536 anomaly 单独审计；
11. D2/D3 gate 分别完成；
12. 最终只选择 D2 / D3 / neither；
13. 无 boundary retuning；
14. 无 alignment / NCU / SOTA / specialization；
15. CCCL pinned + clean；
16. handoff compact；
17. 完成后停止。

---

# 19. 给 Codex 的最终提醒

本轮不是为了证明 C/index3 一定正确。

真正目标是：

> 用没有参与 selector 构造的新数据，尝试推翻 C/index3 的 dispatch hypothesis。

如果独立数据仍然支持它：

```text
我们才拥有真正可信的
Regime-Aware Strong CUB baseline
```

如果不能支持：

```text
接受结果
关闭 dispatch path
```

不要重新调 boundary，直到结果变好为止。

完成本 decision 后停止。