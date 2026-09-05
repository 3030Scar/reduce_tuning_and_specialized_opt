# B_strong_cub/index2 — Official-Space Protocol Repair + Resume Decision

## 0. 本轮决策

**决策：继续 Stage B / Official-Space，不进入 Extended-Space。**

上一轮 `B_strong_cub/index1` 的 scientific objective 未完成，正式状态维持：

```text
BLOCKED
```

但 blocker 的性质已经足够明确：

> **当前 `Adaptive Thermal Protocol V2` 的 3% power-window 稳定性规则适合固定 precondition workload 的 thermal-ready 判定，不适合直接作为 randomized mixed Core-11 performance period 的环境失效判据。**

因此本轮不要求换机器、不回退 Stage A，也不机械重跑上一轮原协议。

本轮执行：

> **Official-Space Protocol Repair + Resume：保留 Thermal V2 作为固定负载 precondition，新增 workload-aware performance environment validity；先用已保留的 shard-1 binaries 做小规模 protocol gate，gate 通过后在同一轮自动恢复 1044 nominal official-space full search，并完成 competitive-pool second pass。**

本轮仍属于：

```text
Stage B — Official-Space
```

不是原计划中的 Extended-Space。

因此工作流中的 Stage B 编号顺延：

```text
B/index1 = Official-Space first attempt / blocked
B/index2 = Official-Space protocol repair + resume   ← 本轮
B/index3 = Extended-Space                            ← 仅当本轮 PASS 后由网页端 GPT 再决定
```

本轮完成后必须停止。

---

# 1. 上一轮正式验收

## 1.1 总体状态

`B_strong_cub/index1`：**BLOCKED，不能判 PASS，也不能形成 Official-Space performance conclusion。**

原因不是 candidate/build/correctness/upstream path 失败，而是 performance validity protocol 在 mixed workload 上持续触发：

```text
REPEATED_INVALID_ENVIRONMENT_SHARD_1
```

三次 precondition 均成功 ready：

```text
80 s
60 s
60 s
```

进入 randomized mixed Core-11 后，30 s power median relative spread 为：

```text
6.03%
6.89%
5.83%
```

超过 frozen 3%。

14 个受影响 candidate attempts 全部没有进入 ranking，这个停止行为是正确的。

## 1.2 上一轮已经有效完成、无需推倒重来的内容

以下工程/语义证据继续有效：

### Official nominal manifest

```text
official nominal candidate count = 1044
candidate_manifest_hash =
eb4d0c9a16bbfdc9b4a98e16ea527a5883a1fea4400d6cbf7bfba682025bd9f7
```

### Shard manifest

```text
shuffle_seed = 2026083001
shard_size = 64
shard_count = 17
shard_manifest_hash =
6ff478de4c6f7e4807babc120fe50208a6dfd95171e0753b22937c69416216ea
```

这些必须继续沿用。

不得重新洗牌。

### Cross-path preflight

native exact-policy path vs project path：

```text
aggregate project/native time ratio GM = 1.0000204
correctness = PASS
```

因此当前没有证据要求重做 adapter。

### Build path

shard 1：

```text
64 / 64 build success
0 retry
0 build failure
```

已保留：

```text
64 binary snapshots
200,991,744 bytes
```

这些 binary 允许在满足 provenance/hash 检查后跨新 experiment 复用。

### third_party

继续冻结：

```text
CCCL commit =
592fafa3d5e579339318b0aeef0e138833eac2b6

dirty = false
```

---

# 2. 对 blocker 的正式研究解释

## 2.1 本轮拍板：不是“三次真实环境失稳”的充分证据

上一轮三次行为高度一致：

```text
fixed workload precondition
    → Thermal V2 ready
    → randomized mixed Core-11
    → power spread > 3%
```

同时结果报告：

- SM clock 稳定；
- memory clock 稳定；
- P0 占比稳定；
- 没有报告 correctness failure；
- 唯一持续触发项是 mixed performance period 的 power spread。

Core-11 从 tiny latency regime 一直到 large streaming regime，且 candidate/policy 也不同。

因此不同时间窗的 GPU 功耗本来就会随：

- N；
- GPU active ratio；
- memory traffic；
- candidate policy；
- host-side benchmark gap；

变化。

所以：

> **把 fixed-load thermal stabilization 的“power median spread <= 3%”直接套到 heterogeneous workload period，会把 workload-induced power variation 混同为 environment drift。**

这属于 protocol interpretation defect。

不是继续重复 precondition 就能解决的问题。

## 2.2 Thermal V2 不废除

上一轮反而证明 Thermal V2 的 fixed-load precondition 可以稳定 ready。

因此本轮冻结：

> **Adaptive Thermal Protocol V2 继续作为 benchmark 开始前的 fixed-load thermal readiness gate。**

不修改：

```text
precondition workload = CUB Default, FP32 SUM, N=2^26
minimum = 60 s
maximum = 180 s
10 s bins
30 s recent window
P0 >= 90%
SM clock spread <= 30 MHz
memory clock spread <= 50 MHz
power relative spread <= 3%
temperature spread <= 1.0 C
no hard thermal/hardware slowdown
```

但这些 fixed-load bin 条件 **不再直接复用到 randomized mixed performance period**。

## 2.3 本轮仍不能形成任何 policy 性能结论

上一轮：

```text
pass1_valid = 0
ranking_rows_accepted = 0
```

因此目前不能宣布：

- Official-Space Discovery Leader；
- global top policy；
- small/medium/large best；
- boundary hit；
- Project Global vs NVIDIA native disagreement；
- Extended-Space region；
- Final Strong CUB；
- weak regime。

所有这些必须等本轮得到 valid ranking 后再讨论。

---

# 3. 新协议：Thermal Readiness 与 Performance Validity 分离

## 3.1 新 Discovery protocol version

创建新的版本化 discovery protocol：

```text
tuning_entropy_v3
```

保留：

```text
NVBench stopping criterion = entropy
no_batch
throttle_threshold = 0
correctness = FP32 V1
thermal readiness = adaptive_thermal_v2
```

新增：

```text
performance_environment_validity = anchor_guard_v1
```

旧的：

```text
tuning_entropy_v2
```

不得覆盖或重命名。

## 3.2 mixed-workload power telemetry 的新语义

performance 期间继续连续采集：

- power；
- temperature；
- SM clock；
- memory clock；
- P-state；
- throttle/event reasons；
- utilization（若已有）；
- timestamp。

但从本轮开始：

> **randomized mixed Core-11 period 的跨 workload power spread 仅作为 diagnostic telemetry，不再单独触发 `INVALID_ENVIRONMENT`。**

特别地：

```text
mixed workload 30 s power relative spread > 3%
```

本身不再等于 invalid。

不得删除 power telemetry；只是修改其 scientific interpretation。

## 3.3 Hard environment failure

以下事件仍可直接判定当前 measurement segment 无效：

1. GPU reset / driver reset / Xid / benchmark process abnormal termination；
2. 明确 hardware thermal slowdown；
3. 明确 hardware power-brake / severe hardware slowdown；
4. thermal protection 导致的持续显著 clock collapse；
5. fixed-load Thermal V2 在 180 s 内不能 ready；
6. 本 decision 定义的 Default anchor drift gate 失败。

`SW power cap` / 普通 DVFS / workload-dependent power draw **不得单独作为 hard failure**。

如果 power-management 行为真正导致性能状态漂移，应通过 fixed-workload Default anchors 的 timing drift 被检测出来。

---

# 4. `anchor_guard_v1`

## 4.1 为什么用 fixed-workload anchor

环境有效性要回答的是：

> **相同 workload 在当前时间段前后是否仍处于可比较的性能工作点？**

因此 performance period 不再比较“不同 workload 的功耗是否一样”，而比较：

```text
CUB Default Core-11 before
vs.
CUB Default Core-11 after
```

这是 workload-matched control。

## 4.2 一次性 Discovery Guard A/A calibration

在恢复 candidate ranking 前，先做一个小型 calibration。

使用：

```text
CUB Default
完整 Core-11
tuning_entropy_v3
```

运行：

```text
9 个 A/A paired rounds
```

建议组织为：

```text
3 个 thermal-ready epochs
每个 epoch 3 个 A/A paired rounds
```

每个 epoch 开始前执行 Thermal V2。

目的不是替代 P1 final A/A，而是获得与本轮 discovery protocol 匹配的：

```text
DiscoveryAAEnvelope(N)
DiscoveryGlobalAAEnvelope
```

计算仍以 independent paired log-ratio 为单位。

对每个 N：

```text
GuardEnvelope(N)
=
conservative union(
    P1 AAEnvelope(N),
    DiscoveryAAEnvelope(N)
)
```

Global：

```text
每个 paired round:
global_ratio = GM(T_B(N) / T_A(N)) over Core-11

DiscoveryGlobalAAEnvelope
= 95% bootstrap interval of paired global_ratio
```

若 P1 canonical evidence 可以重建对应 Global A/A envelope，可与 Discovery Global 取 conservative union。

若不能可靠重建 P1 Global A/A：

```text
GlobalGuardEnvelope = DiscoveryGlobalAAEnvelope
```

不要伪造 P1 global interval。

### tiny-N rule

若某 tiny-N 由于 timer quantization 出现 exact `[1,1]`：

> 不得把它当作“noise = 0”。

它不能单独使 measurement segment invalid。

## 4.3 Measurement subsegment

保留：

```text
compile shard size = 64
```

但 performance 阶段把每个 shard 按原 deterministic shuffled candidate order 切成：

```text
measurement_segment_size = 16 candidates
```

即普通 64-candidate shard 有 4 个 performance segments。

不得改变 candidate/shard membership。

## 4.4 每个 performance segment 的标准流程

```text
若为 shard 第一段 / 前面发生 compile / 人工中断 / invalid recovery
    ↓
Adaptive Thermal V2
    ↓
CUB Default Core-11 anchor_before
    ↓
16 candidates × Core-11
    ↓
CUB Default Core-11 anchor_after
    ↓
anchor_guard_v1 validity review
    ↓
valid → ingest candidate performance
invalid → 整段不 ingest，重新 precondition 后重跑该段
```

正常连续进入同一 shard 的下一 segment 时：

- 若上一 segment valid；
- 中间没有 build/compile；
- 没有长时间人工中断；
- 没有 hard telemetry event；

则不要求机械再做 60 s precondition。

下一 segment 自己仍有 before/after Default anchors。

## 4.5 Anchor drift calculation

对每个 Core N：

```text
R_N = T_Default_after(N) / T_Default_before(N)
```

并计算：

```text
R_global = GM(R_N) over Core-11
```

### coherent-drift invalid rule

一个 segment 因 timing drift 判 invalid，至少同时满足：

```text
A. R_global 落在 GlobalGuardEnvelope 之外
```

并且：

```text
B. 至少 3 个 Core N
   在同一方向落在各自 GuardEnvelope(N) 之外
```

同时：

```text
C. 这至少 3 个 N 中
   至少 1 个来自 Medium 或 Large bucket
```

方向必须一致，例如整体都表现为 after slower 或整体都为 after faster。

仅有：

- 一个 tiny-N timer step；
- 一两个 isolated N outlier；
- mixed-period power spread > 3%；

不得直接 invalid 整段。

这些情况标记：

```text
ENV_REVIEW
```

但只要不满足 coherent-drift rule 且无 hard failure，segment 可以进入 discovery ranking。

## 4.6 Default denominator

对 valid segment 内 candidate 的 Project speedup，使用该 segment 的 local bracketing reference：

```text
T_Default_ref(N)
=
GM(
  T_Default_before(N),
  T_Default_after(N)
)
```

然后：

```text
speedup(N)
=
T_Default_ref(N) / T_candidate(N)
```

这样不再让几个小时以前的一次 Default measurement 成为整个搜索的唯一分母。

`score_nvidia_native` 仍严格按 pinned CCCL native scoring semantics 计算，不得因为 Project local anchor 改写 NVIDIA-compatible score 定义。

## 4.7 Invalid segment retry

若 segment invalid：

1. candidate performance 不进入 ranking；
2. raw evidence append-only 保留；
3. binary 不重编译；
4. 重新 Thermal V2；
5. 重跑整个 16-candidate segment。

同一 segment 最多允许：

```text
2 次 recovery retry
```

即：

```text
initial + 2 retry = 3 attempts
```

若三次都因 `anchor_guard_v1` / hard environment failure 无效：

> 本轮停止为 `BLOCKED`。

不得再放宽 guard。

---

# 5. 新 experiment identity 与旧 evidence 复用

本轮修改了 scientific protocol。

因此必须创建：

```text
新的 resolved manifest
新的 experiment_id
新的 canonical experiment root
```

不得把新协议数据直接追加到：

```text
results/experiments/exp_8af767071430ad16
```

旧 experiment 继续保持 immutable。

新 manifest 至少记录：

```text
parent_experiment =
results/experiments/exp_8af767071430ad16

protocol_parent = tuning_entropy_v2
protocol_current = tuning_entropy_v3
performance_validity = anchor_guard_v1
```

## 5.1 可以复用的旧 artifact

允许复用 shard-1 的 64 binary snapshots，前提是逐项验证：

- candidate label；
- resolved policy；
- source/CCCL commit；
- build flags；
- architecture；
- binary hash；
- benchmark semantics；

与新 experiment 完全一致。

复用只改变 orchestration/protocol，不改变 binary code。

新 experiment 必须保存：

```text
reused_from_parent_experiment
source artifact path/hash
verification result
```

## 5.2 旧 invalid timing 不得“重新解释成 valid”

上一轮 14 个 candidate attempts：

```text
performance timing = 永久属于 tuning_entropy_v2 / INVALID_ENVIRONMENT evidence
```

本轮不得因为我们现在修改了 protocol，就把旧 timing 直接导入 v3 ranking。

这些 performance 必须重测。

---

# 6. Correctness ledger 修正

上一轮 summary 表示：

```text
14 个 candidate attempts 已完成 FP32 correctness
```

但 compact metrics 写：

```text
completion.correct = 0
```

这两个语义不一致。

本轮修正 completion schema，使：

```text
correctness validity
```

与：

```text
performance environment validity
```

分离。

至少区分：

```text
correctness_passed
correctness_failed
correctness_reused
performance_pass1_valid
performance_invalid_environment
```

若上一轮 14 个 correctness evidence：

- 对应 binary/hash；
- workload；
- correctness protocol；
- tolerance；

全部不变，则允许在新 experiment 中以 provenance reference 复用，不必因为 performance invalid 重做 correctness。

若无法证明 provenance，则重做 correctness，不猜测。

---

# 7. Resolved-policy equivalence audit

## 7.1 新发现

上一轮 preflight 已出现：

```text
requested TPB = 1024
resolved TPB = 512
IPT = 24
Vec = 4
```

说明：

> **official nominal label space 与 target GPU 上真正执行的 resolved policy space 可能存在 many-to-one mapping。**

这会直接影响：

- boundary-hit；
- top-1% / top-5% parameter concentration；
- Extended-Space 向哪个方向扩；
- competitive pool 是否被 alias label 的 measurement lottery 扭曲。

因此本轮在 full search 恢复前必须完成 resolved-policy audit。

## 7.2 必须生成的 mapping

对全部 1044 nominal labels 生成：

```text
nominal_label
requested_tpb
requested_ipt
requested_vec
resolved_tpb
resolved_ipt
resolved_vec
resolved_algorithm
resolved_load
resolved_single_policy
resolved_multi_policy
resolved_policy_id
```

保存 canonical mapping。

至少统计：

```text
nominal_count
unique_resolved_policy_count
alias_class_count
max_alias_multiplicity
alias_multiplicity_distribution
requested boundary → resolved boundary mapping
```

不得把：

```text
requested TPB=1024
```

的 top hit 自动解释成真实 execution policy 在 TPB=1024 附近最优。

## 7.3 First pass 仍完整覆盖 1044 nominal labels

为了保持 Official-Space / NVIDIA-compatible reproduction：

> **first pass 仍然跑全部 1044 nominal candidates。**

不得因为 resolved alias 提前删掉 nominal labels。

## 7.4 Search-space shape 同时输出 nominal view 与 resolved view

NVIDIA-compatible / upstream label reproduction：

```text
nominal view
```

用于真正决定 Extended-Space：

```text
resolved view
```

至少对以下分析同时给出 resolved-space 结果：

- top parameter concentration；
- boundary hits；
- promising TPB region；
- promising IPT region；
- Vec findings；
- per-regime mode。

网页端后续决定“往哪里扩”时：

> **resolved-space evidence 优先于 nominal-label frequency。**

## 7.5 Competitive pool 防 alias lottery

完成 full pass1 后，先执行 alias-equivalence sanity check。

至少选择：

```text
3 组 resolved_policy_id 相同、nominal label 不同的 alias pairs/classes
```

检查：

- resolved metadata；
- correctness；
- Core-11 timing；
- speedup；

是否在 empirical discovery noise 内一致。

### 若 alias equivalence 得到支持

构造 `resolved competitive pool`：

1. 先按上一轮 decision 的 A–F 规则得到 nominal competitive union；
2. 映射到 `resolved_policy_id`；
3. 对同 resolved class 的 pass1 score 在 log-space 做 robust aggregate；
4. second pass 对每个 resolved class 只选一个 deterministic canonical representative label。

canonical representative 选择规则必须固定并记录，例如：

```text
lexicographically smallest exact nominal label
```

这样避免同一真实 policy 因存在多个 nominal aliases 而获得更多“抽中一个噪声 winner”的机会。

### 若 alias equivalence 不成立

不得强行 collapse。

继续以 nominal label 为 independent candidate，并报告：

```text
resolved_tuple_not_sufficient_for_equivalence = true
```

等待网页端下一轮解释。

---

# 8. 本轮 protocol gate

不要一上来直接再次跑剩余几小时。

利用已保留 shard-1 binaries，先验证新 validity design。

## 8.1 Gate A — Discovery Guard A/A

先完成第 4.2 节的：

```text
9-round Default Core-11 Discovery A/A
```

必须能够形成有效 GuardEnvelope。

若连固定 Default 的 discovery A/A 都出现无法解释的持续 drift：

> `BLOCKED`，停止。

## 8.2 Gate B — 两个真实 mixed segments

沿用 shard 1 原 deterministic order。

依次执行：

```text
segment 1 = first 16 candidates
segment 2 = next 16 candidates
```

使用完整：

```text
Thermal V2
anchor_before
mixed candidate measurements
anchor_after
anchor_guard_v1
```

要求：

- 两个 segment 最终都 valid；
- mixed power spread 可以记录并允许 >3%；
- Default anchors 必须通过 guard；
- 无 hard failure。

若某段第一次 invalid，可按本 decision retry。

若任一段耗尽 3 attempts：

> 停止，不继续 full 1044。

## 8.3 Gate PASS 后自动继续

如果 Gate A + Gate B 均通过：

> **不需要再等待网页端 GPT。**

本轮直接继续原 Official-Space full-search objective。

这是同一个已经授权的研究问题，不属于新的阶段决策。

---

# 9. Gate 通过后的 Full Official-Space Resume

除本 decision 明确修改的 validity / resolved-space / correctness 语义外，上一轮 `B_strong_cub/index1 decision.md` 的研究目标继续生效。

## 9.1 First pass

全部：

```text
1044 nominal official candidates
```

必须各完成至少：

```text
1 valid Core-11 discovery pass
```

Core：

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

保持：

```text
FP32 SUM V1
rtol = 1e-5
atol = 1e-4
```

## 9.2 Sharding / compile

继续：

```text
64 candidates / compile shard
same manifest
same shuffle seed
```

shard 内：

```text
compile all pending
↓
binary snapshot/cache
↓
performance segments of 16
```

compile 与 performance 不交错。

shard-1 binaries 优先复用。

其余 shard 正常按 build-before-measure 执行。

## 9.3 Scoring

继续输出：

```text
ProjectGlobalScore
NVIDIA-compatible native score
Small bucket score
Medium bucket score
Large bucket score
Per-N Official-Space Oracle
```

Project Global：

```text
GM(speedup(N))
over equal-weight Core-11
```

其中 Default denominator 使用本 decision 的 local bracketing reference。

NVIDIA-compatible score 继续与 Project score 明确分名。

## 9.4 Competitive pool

原 deterministic pool rule继续：

```text
A. ProjectGlobalScore Top 32
B. Small Top 12
C. Medium Top 12
D. Large Top 12
E. 每个 Core N 的 per-N Top 5
F. first-pass ProjectGlobalScore 距 leader <= 1.0%
```

F 原始数量若过大：

```text
最多保留 ProjectGlobalScore 前 256
```

随后按第 7.5 节处理 resolved alias。

## 9.5 Second independent pass

competitive pool 使用：

```text
新的 independent random seed
完整 Core-11
tuning_entropy_v3
anchor_guard_v1
```

完成第二 independent pass。

继续输出：

- Spearman；
- Kendall tau（若已有实现）；
- Top-5 Jaccard；
- Top-10 Jaccard；
- Top-20 Jaccard；
- pass1/pass2 score delta；
- two-pass aggregate ranking。

two-pass aggregate 继续以 independent pass 为统计单位。

---

# 10. 本轮可以形成与不能形成的结论

如果 full objective PASS，本轮可以称：

```text
Official-Space Discovery Leader
Official-Space Competitive Pool
Official-Space Best Observed per Regime
Official-Space Best Observed per N
Official-Space Resolved-Policy Shape
```

不得称：

```text
Final Strong CUB
Global/Theoretical Optimal CUB
Structural Weakness Proven
```

本轮仍禁止进入 weak-regime / NCU / SOTA / specialized kernel。

---

# 11. 文档同步

只做最小、事实驱动同步。

## 11.1 `GPU_Reduce_统一评估框架设计思路.md`

明确区分：

### Thermal Readiness

```text
Adaptive Thermal V2
fixed workload
power spread <= 3% 仍有效
```

### Performance Environment Validity

```text
randomized heterogeneous workload
anchor_guard_v1
mixed power spread = diagnostic only
fixed Default timing anchors = validity control
```

记录这是 B/index1 真实实验触发的 protocol refinement，不是任意改规则。

同时加入：

```text
nominal policy
vs.
resolved policy
```

分析边界。

## 11.2 `GPU_Reduce_多阶段实验与决策工作流.md`

把 Stage B 顺序更新为：

```text
B/index1 — Official-Space first attempt / blocked
B/index2 — Official-Space protocol repair + resume
B/index3 — Extended-Space
B/index4+ — 后续 Pass-Aware，编号顺延
```

不要因为编号顺延改科研主线。

## 11.3 `GPU_Reduce_工程框架设计.md`

记录：

- performance segment；
- anchor guard；
- cross-experiment binary cache provenance；
- correctness/performance validity 分离；
- nominal → resolved policy mapping。

不要重写整个工程文档。

---

# 12. Result / handoff

继续 compact handoff。

默认只交付：

```text
result/
├── summary.md
├── metrics.json
└── issues.md       # only if blocker / important partial
```

如果本轮 PASS，且网页端需要直接查看 frontier，可额外：

```text
decision_frontier.csv
```

不要上传 full 1044 raw measurement matrix。

完整 raw evidence 继续只存 canonical `results/`。

---

# 13. `metrics.json` 新增必须字段

除上一轮 B1 已要求的 ranking/scoring 字段外，至少增加：

```text
status
blockers

parent_experiment
current_experiment

protocol
  discovery_protocol_version = tuning_entropy_v3
  thermal_protocol_version = adaptive_thermal_v2
  performance_validity_version = anchor_guard_v1

guard_calibration
  rounds
  epochs
  per_n_guard_envelopes
  global_guard_envelope

protocol_gate
  segment_1
    attempts
    valid
    mixed_power_spread
    anchor_global_ratio
    coherent_drift_count
  segment_2
    ...

environment_validity
  valid_segments
  invalid_segments
  invalid_retries
  hard_failure_count
  mixed_power_only_exceedance_count

resolved_space
  nominal_count
  unique_resolved_policy_count
  alias_class_count
  max_alias_multiplicity
  alias_multiplicity_distribution
  alias_equivalence_status

completion
  compiled
  binary_reused
  correctness_passed
  correctness_reused
  correctness_failed
  pass1_valid
  competitive_pool_size_nominal
  competitive_pool_size_resolved
  pass2_valid

score_distribution
top_global
regime_rankings
per_n_oracle
ranking_stability
parameter_concentration
  nominal
  resolved
boundary_hits
  nominal
  resolved

stage_b_extended_inputs
  promising_tpb_region_resolved
  promising_ipt_region_resolved
  vec_findings
  native_vs_project_score_disagreement
  suggested_extended_seeds
```

---

# 14. 异常处理

## 14.1 Thermal V2 fixed-load 180 s 仍不 ready

这次才视为真正的 thermal readiness blocker。

```text
BLOCKED
```

保存 evidence，停止 performance。

## 14.2 Guard A/A 本身不稳定

若 9-round Default A/A 无法得到可解释 envelope，或存在持续 coherent drift：

```text
BLOCKED
```

不要继续 1044。

## 14.3 mixed power >3%，但 anchors valid

这是本轮明确允许的情况。

```text
VALID
```

记录 telemetry，不 retry。

## 14.4 Anchor drift invalid

只 invalidate 当前 16-candidate segment。

不 invalidate 整个 shard。

按：

```text
initial + 2 retries
```

恢复。

耗尽后停止。

## 14.5 Alias equivalence 不成立

不阻塞 nominal 1044 full search。

但：

- 不 collapse competitive pool；
- 不基于 resolved tuple 去重 second pass；
- summary 明确报告；
- Extended-Space region 不得过度解释。

## 14.6 Binary snapshot provenance 不匹配

只对不匹配 binary 重编译。

不得为了“省时间”复用不可证明一致的 artifact。

## 14.7 Candidate build/run failure

继续沿用上一轮规则：

- 一次干净 retry；
- retry 仍失败则记录；
- 非系统性 failure 时其余可继续；
- 未解决 official candidate failure → 最终不能 full PASS。

---

# 15. 本轮验收标准

本轮写 `PASS` 至少要求：

1. 新 experiment identity 已创建，旧 B/index1 evidence 未被覆盖；
2. candidate manifest/hash 与 shard manifest/hash 原样继承；
3. shard-1 binary reuse 有完整 provenance；
4. `tuning_entropy_v3 + anchor_guard_v1` 已版本化；
5. 9-round discovery guard A/A 有效；
6. protocol gate 两个真实 mixed segments 通过；
7. mixed-workload power-only exceedance 不再被错误当作唯一 invalid 条件；
8. 1044 nominal candidates 全部完成一个 valid Core-11 pass；
9. 所有进入 ranking 的 candidate correctness 有效；
10. nominal → resolved mapping 完成；
11. boundary/concentration 至少同时有 nominal + resolved view；
12. competitive pool 按 deterministic rule 完成；
13. resolved alias 处理遵守 equivalence gate；
14. competitive pool 完成 second independent pass；
15. ranking stability 指标完整；
16. Project Global 与 NVIDIA-compatible score 分开；
17. `third_party/cccl` 仍 pinned + clean；
18. handoff 保持 compact；
19. 未进入 Extended/Pass-Aware/weak-regime/NCU/SOTA/specialized。

若未完成 1044 valid pass1：

```text
PARTIAL/BLOCKED
```

不得宣布 Official-Space leader。

---

# 16. 本轮完成后网页端 GPT 要拍板的问题

若本轮 PASS，summary 最后必须准备以下 evidence：

1. Official-Space global leader 与两 pass 稳定性；
2. nominal ranking 与 resolved-policy ranking 是否一致；
3. resolved space 实际 unique policy 数量；
4. high TPB nominal aliases 是否大量被 scale 到较低 TPB；
5. Global / Small / Medium / Large 的 resolved policy mode；
6. resolved boundary hit 到底出现在哪些真实参数边界；
7. Project Global 与 NVIDIA native score 是否冲突；
8. `Vec=1` 是否应加入 Extended；
9. `LOAD_LDG` 是否应加入 Extended；
10. `RAKING_COMMUTATIVE_ONLY` 是否应加入 Extended；
11. Extended TPB/IPT region；
12. 是否需要在进入 Extended 前先对极少数 official finalists 做 stronger confirmation。

网页端收到结果后再决定：

```text
B_strong_cub/index3 — Extended-Space
```

---

# 17. 明确禁止

本轮禁止：

1. 进入 Extended-Space；
2. 加 `Vec=1` 进 official 1044 first-pass；
3. 加 `LOAD_LDG` 进 official candidate；
4. Pass-Aware search；
5. weak-regime detection；
6. Nsight Compute；
7. External SOTA；
8. Specialized Kernel；
9. 修改 `third_party/cccl`；
10. 把旧 v2 invalid timing 重新标 valid；
11. 因协议修复而重新洗牌 1044；
12. 因 alias 发现而提前删 official nominal candidates；
13. 把 requested boundary 当作 resolved execution boundary；
14. 为了过 gate 任意放宽 A/A / correctness；
15. 用 mixed workload power stability 替代 fixed anchor timing control。

---

# 18. 给 Codex 的最终提醒

上一轮的停止是正确的。

但这次不要把问题理解成：

> “GPU 功耗必须在随机 tiny/large workload 混跑时维持 3% 内，否则机器不稳定。”

本轮真正要修正的是测量逻辑：

> **固定负载负责判断 thermal ready；相同 fixed Default workload 的前后 timing anchor 负责判断 performance period 是否漂移；mixed workload 的功耗变化用于解释，而不是把 workload 本身的变化误判成环境故障。**

同时，不要忽略上一轮暴露出的 requested → resolved policy scaling。

Official 1044 必须继续完整跑，但后续决定 Extended 边界时要看：

> **真实 resolved policy space，而不是只看 nominal label frequency。**

完成本 decision 后必须停止。