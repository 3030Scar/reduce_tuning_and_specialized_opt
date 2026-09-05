# B_strong_cub/index5 — Evidence Closure: N=2^10 + Best-Single Global Final Confirmation

## 0. 本轮性质

这是一次**证据收口 / 协议修复轮**，不是新的 tuning/search 轮。

上一轮 `B_strong_cub/index4` 已完成：

- retained Official / Extended / Pass-Aware evidence 的 per-N re-mining；
- bounded per-N targeted recovery search；
- exact-N workload-aware dispatch 实现；
- Core-11 independent dispatch validation。

上一轮的工程执行与 correctness/environment 均有效，但最终科研结论仍有两个必须收口的问题：

1. `N=2^10 (1024)` 多次出现约 `+13% ~ +20%` 的正收益信号，但上一轮最终用未在 decision 中预注册的 `7/9` 门槛将其回退 Default；因此不能直接把它解释为“已确认失败”。
2. 上一轮报告 `Best Single Global Policy GM vs Default = 1.020884...`，即约 `+2.09%` aggregate gain，但 compact handoff 没有给出足够清晰的 final-grade per-round / per-N confirmation 证据，不能直接把这个数当成最终答辩级结论。

本轮目标是：

> **不再搜索新 policy，只用已经选定的候选做预注册、same-protocol、independent final confirmation，把 N=1024 和 Best Single Global Tuned Policy 的最终证据一次性判清。**

完成后停止，交网页端 GPT 验收；不得自行进入 NCU、External SOTA、Specialized Kernel 或新的 tuning。

---

## 1. 最高优先级研究目标

继续遵循已纠偏目标：

- 当前优化对象是 RTX 4060 Laptop + Primary FP32 SUM V1 + frozen Core-11；
- 允许 exact per-N workload-aware dispatch；
- CUB Default 是每个 workload 的安全 fallback；
- Best Single Global Policy 是重要辅助 baseline，但不是唯一最终目标；
- 任意真实、correct、fair、independently confirmed 的正收益都必须如实承认；
- 不设置统一 `3% / 5%` 才算优化的门槛；
- 可迁移的是 autotuning / selection / confirmation / dispatch 方法，不是当前 policy 参数表。

本轮不改变 workload semantic、不改变 timed region、不改变 correctness。

---

## 2. 本轮只回答两个研究问题

### Q1 — N=1024 是否存在真实可部署的 workload-specific CUB tuning gain？

必须区分三种可能：

1. exact tuned policy 本身稳定快，actual dispatch 也稳定快；
2. exact tuned policy 稳定快，但 dispatch 实现没有稳定复现收益；
3. direct policy 与 dispatch 都无法稳定确认。

不得把第 2 种情况错误写成“CUB tuning 没有优化”；它只说明 dispatch implementation / tiny-N measurement 仍有问题。

### Q2 — Best Single Global Tuned Policy 的约 +2% aggregate gain 是否能形成 final-grade confirmation？

必须确认：

- exact policy identity；
- Core-11 每个 N 的 paired speedup；
- Core-11 aggregate GM；
- independent-round uncertainty；
- 是否存在可靠 per-N regression。

若 aggregate positive 但存在某些 confirmed SLOW workload：

- 可以承认 `single-policy aggregate optimization`；
- 但不得称其为“无回归、可普适替代 Default 的 global baseline”；
- 这些 regression 不影响该 policy 在其他 workload 的局部价值。

---

## 3. 禁止事项

本轮禁止：

1. 搜索任何新 policy；
2. 扩大 Official / Extended / Pass-Aware search space；
3. boundary probe；
4. 新增 per-N recovery candidate；
5. 修改 Core-11；
6. 修改 FP32 SUM semantics；
7. 修改 correctness tolerance；
8. 修改 benchmark timed region；
9. 修改 CCCL upstream；
10. 运行 NCU；
11. 调研 External SOTA；
12. 实现 Specialized Kernel；
13. 在实验结束后临时增加新的方向计数门槛（例如未经预注册的 `7/9`）；
14. 用 discovery/search 数据直接替代本轮 independent confirmation；
15. 因为某个收益小于 3%/5% 就自动判为失败。

---

## 4. 必须复用的 canonical evidence

至少核验并复用：

```text
B/index2 Official evidence
B/index3 Extended / Pass-Aware / selection evidence
B/index4 per_n_final_selection
B/index4 dispatch_validation / dispatch_validation_final
B/index4 final_deployment_policy_map
```

不得只从 compact handoff 猜 policy identity。

所有本轮候选必须记录：

```text
requested policy
resolved policy
policy_id
origin experiment
binary SHA-256
CCCL commit
benchmark semantics
```

若 Best Single Global Policy 的 exact identity 在 canonical evidence 中存在歧义：

```text
STOP -> BLOCKED_POLICY_IDENTITY_AMBIGUOUS
```

不得自行挑一个近似 policy 代替。

---

# 5. Protocol V3 — Final Evidence Closure

本轮新增一个明确版本化 protocol，例如：

```text
final_cold_v3_evidence_closure
```

其核心必须与当前统一评估框架的 final protocol 对齐。

## 5.1 Measurement

每个需要 final confirmation 的 state：

```text
100 cold/no_batch samples / state / independent round
9 independent valid rounds baseline
randomized + interleaved paired design
Adaptive Thermal V2
anchor_guard_v1
FP32 correctness V1
```

不得用 5-round early success 直接结束 final claim。

## 5.2 Ambiguous extension

若 9 valid rounds 后结果属于 `AMBG`，且该 case 会影响最终研究结论：

```text
定向扩展到 15 total valid rounds
```

15 rounds 后仍 `AMBG`：

```text
保留 AMBG
不得再事后增加新的方向计数门槛
```

## 5.3 Classification

继续使用项目已冻结的 A/A-aware 规则：

- `FAST`：candidate 的 independent-round ratio interval / evidence 明确高于 Default empirical noise region；
- `SLOW`：明确低于 noise region；
- `SAME`：落在 empirical noise region 内；
- `AMBG`：无法稳定落入上述三类。

具体实现应复用项目现有 `AAEnvelope(N)`、paired log-speedup 与 bootstrap/statistical analysis，不另造一套临时规则。

## 5.4 Aggregate GM

对 Best Single Global Policy 与最终 workload-aware selector，必须按 independent round 先计算 round-level Core-11 log-GM，再聚合：

```text
GM = geometric mean over frozen Core-11
```

同时输出 aggregate uncertainty / interval。

不得只用把所有 sample 混在一起后的单个 GM 代替 independent-round evidence。

---

# 6. Phase A — Targeted A/A + Tiny-N Precision Audit

本阶段只服务 `N=1024` 的解释，不扩展到所有 workload。

## 6.1 A/A

对 `N=1024` 执行 same-harness Default-vs-Default paired A/A：

```text
9 independent valid rounds
100 cold/no_batch samples/state/round
```

若现有 P1 `AAEnvelope(1024)` 可以直接复用，也必须同时核验：

- protocol compatibility；
- environment compatibility；
- timer/raw timing granularity 是否仍一致。

若不兼容，则本轮 A/A 生成一个版本化、仅用于本轮 N=1024 interpretation 的 empirical envelope。

## 6.2 Raw timer / quantization audit

必须报告：

```text
raw timing level count
minimum positive timing delta
Default median bucket distribution
Tuned median bucket distribution
observed effect / raw-step ratio
quantization risk
```

目的：区分：

- 真正 latency shift；
- 纯 timer bucket 抖动。

量化风险只能限制精确百分比 claim，不能自动把稳定更低 latency 判成失败。

---

# 7. Phase B — N=1024 Direct Policy vs Actual Dispatch Final Confirmation

## 7.1 冻结 candidate

只允许上一轮已经选中的 exact policy：

```text
multi_tile:
  IPT=16
  TPB=256
  Vec=4
  Algorithm=WARP_REDUCTIONS
  Load=LOAD_LDG

single_tile:
  IPT=10
  TPB=1024
  Vec=1
  Algorithm=RAKING_COMMUTATIVE_ONLY
  Load=LOAD_DEFAULT
```

对应上一轮 policy label：

```text
multi.ipt_16.tpb_256.vec_4.warp_reductions.load_ldg__single.ipt_10.tpb_1024.vec_1.raking_commutative_only.load_default
```

不得替换成新候选。

## 7.2 必须比较的 implementation

同一 randomized/interleaved experiment 中至少比较：

```text
A. CUB Default
B. Exact tuned policy direct adapter
C. Actual exact-N workload-aware dispatch implementation
```

C 在 `N=1024` 必须实际选择 B 的同一 resolved policy。

每个 raw state 必须记录：

```text
requested implementation
selected policy
selected branch
fallback_used
```

## 7.3 必须做 parity audit

Codex 必须确认 B 与 C：

- reduce semantics 一致；
- resolved policy 一致；
- correctness 一致；
- timed region 定义一致；
- 除 selector/dispatch 必要逻辑外，不存在其他实现差异。

如果 B 明确 FAST、C 却不是 FAST：

必须输出：

```text
DIRECT_POLICY_POSITIVE_DISPATCH_NOT_CONFIRMED
```

并说明差异是否可能来自 selector overhead、implementation path 或 measurement instability。

不得把这种情况写成“tuning 没有优化”。

## 7.4 N=1024 final outcome

### `N1024_DISPATCH_OPTIMIZATION_CONFIRMED`

要求：

- B vs Default = `FAST`；
- C vs Default = `FAST`；
- correctness/environment valid；
- direct/dispatch policy parity audit 通过。

### `N1024_POLICY_OPTIMIZATION_CONFIRMED_DISPATCH_NOT_CONFIRMED`

要求：

- B vs Default = `FAST`；
- C vs Default ∈ {`SAME`, `AMBG`, `SLOW`}。

### `N1024_OPTIMIZATION_NOT_CONFIRMED`

B vs Default 经过最多 15 valid rounds 后仍不属于 `FAST`。

若 15 rounds 后为 `AMBG`，必须保留：

```text
N1024_AMBIGUOUS_POSITIVE_OR_NOISE
```

不得写成已证明“没有任何潜在收益”。

---

# 8. Phase C — Best Single Global Policy Final Confirmation

## 8.1 冻结 policy identity

从 B/index4 canonical evidence 中解析：

```text
Best Single Global Policy
```

该 policy 必须对应上一轮报告：

```text
best_single_global_gm_vs_default ≈ 1.0208842775
```

不得凭历史 label 猜测；必须写出 exact requested/resolved policy 与 provenance。

## 8.2 Frozen Core-11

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

比较：

```text
CUB Default
vs
Frozen Best Single Global Tuned Policy
```

执行：

```text
9 independent valid rounds baseline
100 cold/no_batch samples/state/round
randomized + interleaved
```

若 aggregate 或关键 per-N classification 在 9 rounds 后仍 `AMBG` 且影响最终 claim，定向扩到 15 rounds。

## 8.3 必须输出

逐 N：

```text
GM speedup
FAST/SAME/SLOW/AMBG
valid rounds
uncertainty / interval
AA envelope relation
```

Aggregate：

```text
Core-11 GM vs Default
aggregate interval
fast/same/slow/ambg counts
worst per-N speedup
```

## 8.4 Global outcome

### `BEST_SINGLE_GLOBAL_AGGREGATE_OPTIMIZATION_CONFIRMED`

若：

```text
Core-11 aggregate GM > 1
且 aggregate independent-round evidence / interval confirms positive direction
```

则正式承认 single-policy aggregate tuning optimization。

不要求 +3% / +5%。

### `BEST_SINGLE_GLOBAL_NO_REGRESSION_BASELINE_CONFIRMED`

只有在上项成立，且 Core-11 没有 confirmed `SLOW` workload 时，才允许额外给出该更强结论。

若 aggregate positive 但存在 `SLOW`：

```text
AGGREGATE_OPTIMIZATION_CONFIRMED_WITH_PER_N_REGRESSION
```

这仍然是 tuning 成果，但不能称“统一 policy 无回归替代 Default”。

### `BEST_SINGLE_GLOBAL_OPTIMIZATION_NOT_CONFIRMED`

若 aggregate final evidence 不能确认 `>1`。

---

# 9. Phase D — Conditional Final Workload-Aware Selector Validation

仅在：

```text
N1024_DISPATCH_OPTIMIZATION_CONFIRMED
```

成立时执行。

## 9.1 Selector map

构建：

```text
N=1024 -> confirmed tuned policy
其他 Core N -> CUB Default
unknown N -> CUB Default
```

除非本轮 evidence 直接来自已经冻结、已经 independent-confirmed 的旧 winner，否则不得顺便把其他 N 加入 map。

## 9.2 Fresh independent validation

必须使用**新的 round seed / fresh independent measurement**，不得直接复用 Phase B 的 N=1024 confirmation 作为整个 selector 的 final proof。

比较：

```text
CUB Default
Best Single Global Tuned Policy
Final Workload-Aware Dispatch
```

Core-11：

```text
9 independent valid rounds
100 cold/no_batch samples/state/round
randomized + interleaved
```

若 aggregate workload-aware GM 在 9 rounds 后仍影响结论且 `AMBG`，扩到 15。

## 9.3 Workload-aware outcome

### `WORKLOAD_AWARE_CUB_OPTIMIZATION_CONFIRMED`

若：

```text
Final selector Core-11 aggregate GM > 1
且 aggregate independent confirmation 为 positive
```

同时必须报告：

```text
non_default_workload_count
per-N selected policy
per-N speedup
Core-11 GM vs Default
Best Single Global GM vs Default
incremental GM vs Best Single
```

因为 selector 其余 N 使用 Default，任何单一 tuned policy 在其他 N 的 regression 不影响该 selector。

若 N=1024 未达到 dispatch confirmed，本 Phase 不执行，final selector 保持全 Default。

---

# 10. Correctness / Fairness / Environment

必须保持：

```text
Primary FP32 SUM V1
rtol=1e-5
atol=1e-4
correctness outside timed region
```

不得放宽。

环境：

```text
Adaptive Thermal V2
anchor_guard_v1
AC / performance mode / pinned software stack
third_party/cccl clean
```

任何 invalid environment attempt：

```text
append-only 保留
不进入 final analysis
```

---

# 11. 本轮科研决策规则

本轮结束后，Codex 不得自行选择下一阶段，只能输出 evidence。

网页端 GPT 将按以下逻辑验收：

### Case A

```text
N1024 dispatch confirmed
+
Best Single Global aggregate confirmed
```

则可以正式形成：

> CUB tuning 在目标 RTX 4060 Laptop 上确认存在 aggregate 优化；并且至少一个 workload 还存在可由 exact per-N dispatch 收下的显著额外收益。

### Case B

```text
N1024 direct policy confirmed
但 dispatch 未确认
```

则说明：

> workload-specific CUB policy optimization 存在，但当前 runtime dispatch 实现/测量尚未形成 deployable evidence。

不得把它归结为“tuning 无收益”。

### Case C

```text
N1024 不确认
但 Best Single Global aggregate confirmed
```

则关闭 exact-per-N 增量路线，保留：

> 当前已确认的主要 CUB tuning 成果是约几个百分点的 aggregate single-policy optimization；per-N dispatch 没有额外稳定增益。

### Case D

两者都不能确认：

保留历史 discovery evidence，但不把它们包装成 final optimization claim；下一步由网页端 GPT 决定是否进入成果整理或新的结构级研究。

---

# 12. Handoff

网页端只交：

```text
result/
├── summary.md
├── metrics.json
└── confirmation_table.md
```

仅当 Phase D 实际执行并生成新的 selector 时，再增加：

```text
final_policy_map.md
```

不要把 raw timing、telemetry、build log、JSONBIN 全塞进网页 handoff；全部保留在 canonical append-only evidence。

---

# 13. summary.md 必须回答

1. 本轮是否完全遵守“无新 search”的范围？
2. N=1024 A/A 与 timer quantization audit 结果如何？
3. N=1024 exact tuned policy direct adapter 的 final speedup / classification？
4. N=1024 actual dispatch 的 final speedup / classification？
5. direct policy 与 actual dispatch 是否 parity？若不一致，原因是什么？
6. N=1024 最终属于哪一种 outcome？
7. Best Single Global exact policy 是什么？
8. Best Single Global Core-11 final GM vs Default 是多少？
9. 该 aggregate gain 是否 final confirmed？
10. 是否存在 confirmed per-N regression？
11. 如果存在 regression，为什么这不等于“没有 tuning optimization”？
12. 若执行 Phase D，final workload-aware selector 的 Core-11 GM 是多少？
13. 最终有多少 Core N 选择非 Default？
14. 当前可以用于答辩的 confirmed claim 是什么？
15. 哪些历史正收益现在仍只能称 discovery/ambiguous evidence？

---

# 14. metrics.json 建议字段

```text
status
blockers

protocol
  name
  baseline_rounds
  ambiguous_extension_rounds
  samples_per_state
  aa_aware

n1024_aa
  valid_rounds
  envelope
  raw_timing_levels
  min_positive_delta
  quantization_risk

n1024_direct
  requested_policy
  resolved_policy
  origin
  valid_rounds
  gm_speedup
  interval
  classification

n1024_dispatch
  selected_policy
  selected_branch
  fallback_used
  valid_rounds
  gm_speedup
  interval
  classification
  parity_with_direct
  outcome

best_single_global
  requested_policy
  resolved_policy
  origin
  per_n
  valid_rounds
  core11_gm_vs_default
  aggregate_interval
  fast_same_slow_ambg_counts
  worst_per_n_speedup
  outcome

workload_aware_final
  executed
  non_default_workload_count
  core11_gm_vs_default
  aggregate_interval
  best_single_global_gm_vs_default
  incremental_gm_vs_best_single
  outcome

correctness
environment_validity
canonical_paths
cost
```

---

# 15. 验收标准

本轮 PASS 要求：

1. 不新增 tuning/search candidate；
2. policy identity 由 canonical evidence 精确解析；
3. 使用版本化 final evidence protocol；
4. final claim 至少完成 9 valid independent rounds；
5. 影响结论的 AMBG 定向扩到 15，而不是临时发明 7/9 等新门槛；
6. N=1024 完成 A/A / quantization audit；
7. N=1024 direct exact-policy 与 actual dispatch 同轮公平比较；
8. direct/dispatch parity 完成审计；
9. Best Single Global 在完整 Core-11 完成 independent final confirmation；
10. aggregate gain 与 per-N regression 分开解释；
11. correctness/fairness/environment 不放宽；
12. 如果 N=1024 dispatch confirmed，使用 fresh independent rounds 验证新的 final workload-aware selector；
13. 如果 N=1024 未确认，不强行保留 tuned selector；
14. 所有 raw evidence append-only；
15. compact handoff 足够网页端做下一步科研决策；
16. 完成后停止，不自动进入 NCU / SOTA / specialization。

---

# 16. 给 Codex 的最高优先级提醒

本轮不是继续“找更快参数”。

你要解决的是两个证据问题：

> **N=1024 那个反复出现的十几个百分点收益，到底是真实 workload-specific 优化，还是 tiny-N 测量不稳定？**

以及：

> **我们目前看到的约 +2% Best Single Global aggregate tuning gain，能不能形成没有歧义的 final-grade 结论？**

请不要再用实验结束后新增的门槛替代预注册 protocol。

如果结果是正的，就如实承认优化；如果仍 ambiguous，就如实保留 ambiguous；如果是负的，就关闭该条路线。

完成后停止，等待网页端 GPT 验收。