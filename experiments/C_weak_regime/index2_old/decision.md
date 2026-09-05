# C_weak_regime/index2 — Same-Protocol Oracle Verification Gate

## 0. 本轮决策

`C_weak_regime/index1` 的工程执行与数据有效性判定为：

```text
PASS
```

但本轮 **不直接进入 D_profile_sota / Nsight Compute**。

原因不是 C/index1 数据无效，而是出现了一个会影响科研分类的证据冲突：

```text
C/index1 fixed-policy diagnostic @ N=2^20:
CUB Default                 = 1.000000
Fast-Track Strong CUB       = 0.978048
Diagnostic Oracle           = 1.000000

但 retained FullObservedOracle @ N=2^20:
speedup                     = 1.033333
source                      = B/index3/E1
policy                      =
multi.ipt_8.tpb_512.vec_2.warp_reductions.load_ldg
__single.ipt_8.tpb_512.vec_2.warp_reductions.load_ldg
```

因此当前事实只能表述为：

> `N=2^20` 在 C/index1 的有限 inherited fixed-policy set 中表现为 tuning-resistant candidate；但整个已观察 CUB evidence 中曾存在一个约 3.3% faster 的 per-N policy。该历史 Oracle evidence 尚未在与 C/index1 相同的 protocol 下得到直接确认。

这意味着：

```text
fixed-policy-set tuning resistance
!=
full-observed-policy-space tuning resistance
```

在把 `N=2^20` 送入 NCU 并讨论 structural weakness 前，必须先排除：

> C/index1 的唯一 tuning-resistant classification 只是因为 diagnostic fixed-policy set 没有包含真正的 per-N Oracle policy。

因此本轮只做一个极小的 **same-protocol Oracle verification gate**。

不重新 tuning，不扩 search space，不运行 NCU，不调研 SOTA，不实现 specialized kernel。

完成后停止，由网页端 GPT 决定是否进入 D_profile_sota。

---

# 1. 本轮科研问题

只回答三个问题。

## Q1 — 历史 FullObservedOracle 是否能在同协议下复现？

在 `N=2^20` 上，把历史 FullObservedOracle exact policy 与：

```text
CUB Default
Fast-Track Strong CUB
```

放到完全相同的 measurement protocol 中直接比较。

回答：

> 历史约 `1.033×` speedup 是可复现的真实 policy headroom，还是 discovery-stage / protocol / noise 造成的偶然 best-observed result？

---

## Q2 — `N=2^20` 是否仍可称 tuning-resistant candidate？

只有当 FullObservedOracle exact policy 在同协议下也无法稳定优于 Default 时，才允许继续保留：

```text
TUNING_RESISTANT_CANDIDATE
```

否则必须改判为：

```text
POLICY_SENSITIVE_CONFIRMED
```

或中间态：

```text
ORACLE_CONFLICT_UNRESOLVED
```

---

## Q3 — `2^20+1` 是否仍是合适的 paired control？

同时测：

```text
N = 2^20 + 1
```

但只作为 paired control。

目的：

> 判断 `2^20` 的现象是否在仅增加一个 tail element 后明显改变。

本轮不因为 control 结果再扩 `2^20-1`、更多 tail 或更多 N。

---

# 2. 必须继承的现有 evidence

读取并记录 canonical provenance：

```text
B_strong_cub/index2 canonical experiment
B_strong_cub/index3 canonical experiment
C_weak_regime/index1 canonical experiment
```

当前已知 C/index1 canonical root：

```text
results/experiments/exp_5c14c62bf38fd6e0
```

必须从 retained raw / analysis evidence 解析并确认：

1. `N=2^20` FullObservedOracle exact requested/resolved policy；
2. 其 source measurement 属于哪个 experiment / round / protocol；
3. C/index1 fixed-policy set 是否确实没有包含该 exact policy；
4. Fast-Track Strong CUB exact requested/resolved policy；
5. CUB Default resolved policy；
6. binary provenance 是否允许 exact reuse。

如果第 1–3 项无法从 retained evidence 验证：

```text
BLOCKED: ORACLE_PROVENANCE_UNRESOLVED
```

停止，不得猜测 policy。

---

# 3. 冻结 workload

本轮只允许两个 workload：

```text
N = 1048576   # 2^20, primary gate case
N = 1048577   # 2^20 + 1, paired control
```

不得自动加入：

```text
2^20 - 1
其他 Core N
4095/4096/4097
large N
alignment offsets
```

本轮不是重新做 weak-regime sweep。

---

# 4. 冻结 policy

本轮只比较 3 个 implementation/policy state。

## P0 — CUB Default

保持当前 Primary FP32 SUM V1 的真实 CUB Default。

---

## P1 — Fast-Track Strong CUB

使用 B/index3 已冻结的 tied policy：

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

不得修改。

---

## P2 — `FullObservedOracle_2p20`

从 retained evidence 验证后使用 exact policy：

```text
multi:
  IPT = 8
  TPB = 512
  Vec = 2
  Algorithm = WARP_REDUCTIONS
  Load = LOAD_LDG

single:
  same as multi
```

若 retained evidence 的 resolved policy 与以上 nominal description 存在差异：

- 以 retained evidence 中可证明的 exact requested/resolved identity 为准；
- 在 result 中同时记录 requested 与 resolved；
- 不得为了匹配文字描述自行发明或调整参数。

本轮：

```text
new policy invention = 0
policy search = 0
candidate generation = 0
```

---

# 5. Binary reuse

优先复用已有 exact-policy binary。

如果 P2 没有可证明安全复用的 exact binary：

允许：

```text
1 次 exact rebuild
```

但只允许构建上述已经冻结的 P2 policy。

记录：

```text
binary_reuse_count
exact_rebuild_count
build_wall_time
binary_sha256
source_commit
cccl_commit
sm_arch
```

不得借 rebuild 机会修改 benchmark semantics 或 policy。

---

# 6. Measurement semantics

继续使用：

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

timed region 不包含：

```text
allocation
input generation
H2D
temporary-storage allocation
D2H
correctness
profiling
```

correctness 继续使用：

```text
rtol = 1e-5
atol = 1e-4
```

---

# 7. Environment / scheduling protocol

使用当前已冻结：

```text
Adaptive Thermal Protocol V2
anchor_guard_v1
randomized + interleaved
paired design
```

要求：

- AC / performance mode 等环境约束保持不变；
- 每轮随机 workload 与 policy 顺序；
- 同一 N 的 P0/P1/P2 尽量时间相邻；
- performance validity 与 correctness validity 分开记录；
- invalid attempt append-only 保留；
- 不把 mixed-workload power spread 单独当作 invalid reason。

---

# 8. Sampling protocol

本轮属于 **gate-critical targeted confirmation**，不是大规模 discovery。

每个 state：

```text
100 cold samples
```

先运行：

```text
5 independent valid rounds
```

然后按以下 adaptive rule 决定是否扩到 9 rounds。

## 8.1 可在 5 rounds 停止的情况

只有当 `N=2^20` 上 P2 相对 Default 同时满足：

```text
1. 按现有 AAEnvelope / independent-round rule 判定为 FAST；
2. paired aggregate speedup >= 1.02；
3. 没有明显相反方向的 valid round；
4. correctness 全通过；
5. environment 5/5 valid；
```

才允许 5 rounds 提前停止。

这时 gate outcome：

```text
POLICY_SENSITIVE_CONFIRMED
```

因为已经证明历史 per-N policy headroom 可在同协议下复现。

---

## 8.2 必须扩到 9 rounds 的情况

以下任一成立：

```text
P2 vs Default = SAME
P2 vs Default = AMBG
1.01 < aggregate speedup < 1.02
存在方向冲突的 valid round
Fast-Track regression 的稳定性需要重新确认
```

则扩到：

```text
9 independent valid rounds
```

不得自动扩到 15 rounds。

本轮 selection gate 到 9 rounds 后仍不明确，就如实返回 unresolved。

---

# 9. Gate classification

最终只允许三种主结论。

## A. `POLICY_SENSITIVE_CONFIRMED`

若 `N=2^20` 的 P2：

```text
AA/noise-aware class = FAST
paired aggregate speedup >= 1.02
```

则：

```text
撤销 N=2^20 的 tuning-resistant classification
```

正式解释：

> C/index1 的 tuning-resistant result 是有限 diagnostic fixed-policy set 的结果；完整 retained CUB evidence 中仍存在可复现的 per-N policy headroom。当前问题优先属于 policy-selection / regime-dispatch mismatch，而不是 structural weakness candidate。

此时：

```text
NCU structural profiling priority = DOWNGRADE
```

本轮停止。

不得自行进入 regime-aware dispatch 实现；由网页端 GPT 决定后续是做 dispatch、换 weak-regime 目标，还是调整课题收敛方式。

---

## B. `TUNING_RESISTANT_CONFIRMED`

只有在 9 valid rounds 后，`N=2^20` 的 P2：

```text
AA/noise-aware class = SAME
aggregate speedup <= 1.01
```

并且 Fast-Track Strong 仍表现为：

```text
SLOW
或稳定方向一致的 regression evidence
```

才允许输出：

```text
TUNING_RESISTANT_CONFIRMED
```

正式解释：

> 历史 FullObservedOracle 的约 3.3% discovery result 没有在同协议 gate confirmation 中复现；在当前已观察 policy evidence 的直接复测下，Default 仍处于性能前沿，而 Fast-Track global policy 存在稳定 regression。

此时才建议下一轮：

```text
进入少量 NCU profiling
```

profiling pair 推荐继续：

```text
2^20
2^20 + 1
```

但本轮仍然不得运行 NCU。

---

## C. `ORACLE_CONFLICT_UNRESOLVED`

若 9 valid rounds 后：

```text
P2 不是稳定 FAST
也不是稳定 SAME
或 speedup 落在 1.01–1.02 的灰区
或 round direction 明显冲突
```

则：

```text
ORACLE_CONFLICT_UNRESOLVED
```

不得强行写：

```text
tuning-resistant
structural weakness
policy-sensitive confirmed
```

停止，由网页端 GPT 决定是否值得继续投入。

---

# 10. `2^20+1` control 的解释边界

`N=2^20+1` 只回答：

> P2 / Fast-Track / Default 的相对排序是否在增加一个 tail element 后明显改变？

必须报告：

```text
P1 speedup vs Default
P2 speedup vs Default
与 2^20 的方向差异
```

但不得用一个 control 单独推出：

```text
power-of-two causes the weakness
tail fixes the weakness
boundary is the structural bottleneck
```

这些机制结论仍需要 profiler evidence。

---

# 11. 本轮明确禁止

禁止：

1. 继续 CUB TPB/IPT tuning；
2. 生成任何新 policy；
3. 扩 Vec/Load/Algorithm search；
4. Pass-Aware tuning；
5. 重跑 Official 1044-space；
6. 重跑 Extended 120-space；
7. 扩 workload；
8. alignment fallback；
9. Nsight Compute；
10. Nsight Systems；
11. external SOTA / 文献 baseline；
12. Specialized Kernel；
13. 修改 CCCL upstream；
14. regime-aware dispatch 实现；
15. 自动创建下一阶段 decision；
16. 把历史 FullObservedOracle 当 deployable baseline；
17. 在 gate 未解决前称 `N=2^20` 为 structural weakness。

---

# 12. 需要输出的分析量

每个 N 至少：

```text
default_time
fast_track_speedup
oracle_candidate_speedup
valid_rounds
AA/noise-aware class:
  Fast-Track vs Default
  OracleCandidate vs Default
paired per-round speedups
aggregate log-space speedup
correctness status
environment validity
```

此外输出：

```text
gate_outcome
historical_oracle_speedup
same_protocol_oracle_speedup
historical_vs_same_protocol_delta
```

不要把 derived speedup 冒充 raw measurement。

---

# 13. Handoff

默认只交付：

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
3–5 KiB
```

只回答：

1. C/index1 的 `2^20` classification conflict 是否被复现并解决？
2. 历史 FullObservedOracle exact policy 在 same protocol 下是否真的 > Default？
3. Fast-Track regression 是否仍成立？
4. `2^20+1` control 与 center 是否有明显排序差异？
5. 最终 gate outcome 是哪一个：
   - `POLICY_SENSITIVE_CONFIRMED`
   - `TUNING_RESISTANT_CONFIRMED`
   - `ORACLE_CONFLICT_UNRESOLVED`
6. 是否建议下一轮进入 NCU？

不要复制完整 per-round 表；只保留关键数字。

---

## metrics.json

目标：

```text
<= 25 KiB
```

只保留：

```text
status
blockers
gate_outcome

historical_evidence
  oracle_policy
  oracle_speedup
  source

protocol
  requested_rounds
  valid_rounds
  samples_per_state

per_n
  default_time
  fast_track_speedup
  oracle_candidate_speedup
  fast_track_class
  oracle_candidate_class
  per_round_speedups

environment_validity
correctness

binary_provenance
  binary_reuse_count
  exact_rebuild_count
  build_wall_time

cost
  measurement_wall_time

canonical_paths
```

完整 raw timing、NVBench artifact、telemetry、binary hash、invalid attempts 留在 canonical `results/experiments/<experiment_id>/`。

---

# 14. Docs update

若本轮 `PASS`，只最小更新：

```text
GPU_Reduce_统一评估框架设计思路.md
GPU_Reduce_多阶段实验与决策工作流.md
```

记录：

- C/index1 的 classification conflict；
- C/index2 same-protocol Oracle gate；
- 最终 gate outcome；
- canonical evidence root；
- 是否已具备进入 NCU 的条件。

不要复制 timing 表。

工程框架文档只有在实际新增 runner / schema 能力时才更新；否则不改。

---

# 15. 验收标准

`PASS` 需要：

1. retained FullObservedOracle provenance 已核验；
2. C/index1 fixed-policy set 是否遗漏 P2 已明确；
3. 只运行冻结的 2 workloads × 3 policies；
4. correctness 0 unresolved failure；
5. environment validity 满足当前 protocol；
6. 5 rounds adaptive gate 正确执行；
7. 需要时扩到 9 rounds，但不超过 9；
8. 明确给出三选一 gate outcome；
9. handoff compact；
10. CCCL pinned + clean；
11. 未运行 NCU / SOTA / specialization；
12. 未新增任何 tuning candidate。

若 evidence/provenance 无法支撑 exact P2 identity，则返回 blocker，不得用近似 policy 代替。

---

# 16. 给 Codex 的最终提醒

本轮不是为了继续“刷 CUB”。

它只解决一个科学一致性问题：

> 如果我们声称 `2^20` 是 tuning-resistant，就必须先解释为什么已有 FullObservedOracle 曾在这个 N 上看到约 3.3% 的 CUB policy headroom。

最小而正确的做法不是继续扩大 search，也不是马上上 profiler，而是：

```text
把那个 exact historical Oracle policy
放进与当前 candidate 完全相同的 protocol
直接复测
```

只有这个 conflict 被解决后，下一步的方向才清楚：

```text
Oracle 可复现
→ policy-selection / dispatch 问题优先

Oracle 不可复现，Default 仍领先
→ tuning-resistant evidence 变强
→ 再进入 NCU structural diagnosis

仍然模糊
→ 如实报告 unresolved
```

完成本 decision 后停止。
