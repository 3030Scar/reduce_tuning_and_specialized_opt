# A_pilot/index3 — P2 Tuning Feasibility Pilot Decision

## 0. 本轮决策

**决策：继续 `experiments/A_pilot/index3`，执行 P2 Tuning Feasibility Pilot；本轮禁止进入 `B_strong_cub`。**

`A_pilot/index2`（P1）判定为 **PASS**，无需重跑整轮 P1。P1 已经证明：

- measurement / paired A/A / correctness / telemetry 基础设施可用；
- 环境存在可重复的工作状态；
- 100 cold samples/state 本身不是 transition regime 跨轮波动的主要解决手段；
- A/A 噪声具有明显 workload-regime 依赖，不能冻结成单一全局 `±x%`；
- correctness envelope 足以将 FP32 tolerance 收紧并冻结一个 V1 标准。

但在正式进入 Stage B 的大规模 CUB tuning 之前，仍必须完成 P2：

1. 证明 pinned CCCL 的 official tuner 在当前机器/工具链上的真实 compile/run 路径与成本；
2. 验证 shard / cache / resume 行为；
3. 用小规模、分层抽样观察 official-space 的 score / regime sensitivity；
4. 初步确定 small-N single-tile TPB/IPT 下探范围；
5. 为“是否完整 exhaustive 1044 variants、如何分 shard、Stage B 如何组织”提供工程与数据依据。

本轮完成后必须停止，等待网页端 GPT 决定是否进入 `B_strong_cub/index1`。

---

# 1. 上一轮 P1 正式结论与本轮冻结项

## 1.1 P1 状态

`A_pilot/index2`：**PASS**。

不得因为下面仍有 protocol refinement 而重跑完整 P1。下一轮只做必要的 P1 closure + P2 feasibility。

---

## 1.2 System preconditioning：冻结为 Adaptive Thermal Protocol V2

P1 的 3 条 120 s trace 显示：

- SM clock / power 很早进入稳定区；
- 但 30 s 时温度仍明显上升；
- 部分 trace 在约 50–80 s 后出现 `2580 → 2565 MHz` 的轻微长期工作点迁移；
- 因此固定 30 s 预热不足以作为后续正式性能实验的 final validity rule。

从本轮开始创建新的 protocol version（名称可按现有配置命名规范落地，例如 `final_cold_v2`），采用：

### Precondition workload

继续使用：

- CUB Default；
- FP32 SUM；
- `N = 2^26`；
- device-resident input/output；
- 与主 benchmark 相同的 GPU 工作环境。

### Adaptive stop rule

1. **最短 preconditioning：60 s**。
2. telemetry 继续约 1 Hz 采样，并按 **10 s bin** 聚合。
3. 60 s 后，每 10 s 检查最近连续 **3 个完整 bin（30 s window）**。
4. 只有同时满足以下条件才视为 `THERMAL_READY`：
   - 每个 bin 中 P0 占比 `>= 90%`；
   - 3 个 bin 的 SM-clock median 跨 bin spread `<= 30 MHz`；
   - 3 个 bin 的 memory-clock median 跨 bin spread `<= 50 MHz`；
   - 3 个 bin 的 power median 相对 spread  
     `(max - min) / median <= 3%`；
   - 3 个 bin 的 temperature median 跨 bin spread `<= 1.0 °C`；
   - 不存在明确的 **非 idle 类** throttle reason。
5. **最长 preconditioning：180 s**。
6. 到 180 s 仍不满足时：
   - performance experiment 标记 `INVALID_ENVIRONMENT`；
   - 保存 telemetry/raw evidence；
   - 不允许继续生成 policy performance ranking；
   - 停止该 performance shard，并在结果中报告。

说明：

- `GPU Idle` 类状态若只发生在 benchmark 间隙，不应单独导致 invalid；若当前 telemetry decoder 无法可靠区分 throttle reason，保留 raw flag，并在 summary 中说明，不允许自行猜测含义。
- 编译阶段与性能测量阶段必须尽量分离。**不要一边编译 variant 一边测性能**，避免长 compile gap 让 GPU 冷却。
- 若性能 shard 中出现明显长空档（建议以 `>30 s` 为触发参考），重新检查 thermal-ready；不满足时重新 precondition。

### P2 对新 thermal rule 的最小验证

本轮不要再做 3×120 s 大型 thermal study。

只需在 P2 第一次正式 performance shard 前保存一次完整 adaptive preconditioning trace，并证明：

- rule 能触发；
- 触发时间与 telemetry 摘要合理；
- 后续 benchmark 能在该状态下执行。

若该 rule 在 180 s 内连续失败，则视为 blocker，停止性能型 P2 子实验并报告。

---

## 1.3 A/A noise：冻结“方法”，不冻结单一全局百分比

P1 明确否定：

> 用一个全 N 通用的 `±x%` 作为 empirical noise band。

从现在开始：

### Empirical A/A envelope

对某个已校准 workload `N`，定义：

```text
AAEnvelope(N)
= 该 N 的 independent-round paired A/A log-speedup
  所得到的 95% bootstrap ratio interval
```

P1 已测得的 calibration points 保留为正式 empirical evidence：

| N | P1 A/A 95% bootstrap ratio interval |
|---:|---:|
| 256 | [1.000000, 1.000000] |
| 4095 | [0.941688, 1.002774] |
| 4096 | [1.000000, 1.005181] |
| 4097 | [0.944010, 1.000743] |
| 2^20 | [0.989407, 1.010469] |
| 2^26 | [0.999807, 1.000565] |

注意：

- `N=256` 的 interval 恰好为 `[1,1]` 不得解释成“真实噪声绝对为 0”；
- 4095/4097 是 transition/stress workload，噪声显著更大；
- 不允许把 4095/4097 的最坏单轮偏离直接推广成所有 N 的 guardrail。

### Candidate classification rule

后续对需要做可靠性能结论的同一 `N`：

- 仍以 **independent round** 为统计单位；
- 计算 candidate vs baseline 的 paired log-speedup 95% bootstrap CI；
- 若该 N 有本地 A/A calibration：
  - `FAST`：candidate CI 的 lower bound **高于** `max(1, AAEnvelope.upper)`；
  - `SLOW`：candidate CI 的 upper bound **低于** `min(1, AAEnvelope.lower)`；
  - 其他情况先记为 `AMBG` 或 `SAME`，不得强行下结论。
- `SAME` 只用于“结果完全落在当前 empirical noise envelope 内”的情况；
- 介于 noise envelope 与明确 FAST/SLOW 之间的情况优先记 `AMBG`。

对于没有本地 A/A calibration 的重要 N：

- discovery/tuning 阶段允许先用 paired CI 做筛选；
- **任何会影响 Strong CUB winner、regression guardrail、weak-regime claim 的 N，在最终拍板前必须补本地 A/A calibration，不能盲目从远处 N 外推。**

---

## 1.4 Regression guardrail：冻结统计规则

Strong CUB finalist 的 Core workload guardrail 从现在开始采用：

1. correctness 必须通过；
2. 对每个 Core N 做 paired independent-round confirmation；
3. 若某 Core N 被可靠分类为 `SLOW`，该 policy **不能**成为 Global Strong Baseline；
4. 若某 Core N 为 `AMBG`：
   - 不立即淘汰；
   - 按下文 adaptive round rule 补轮；
5. 若补轮后仍为 `AMBG`：
   - 保留 `AMBG`；
   - 由网页端 GPT 在该阶段 gate 决定，而不是 Codex 自行放宽规则。

P2 本轮不是 Strong CUB selection，因此 **不得把 P2 subset 的 exploratory ranking 当成正式 winner**。

---

## 1.5 Samples / rounds：冻结为“100 samples + adaptive rounds”

### State 内 sample count

保留：

```text
100 cold/no_batch samples per state
```

作为后续 **finalist/final confirmation** 默认值。

理由：

P1 在 transition case 中从 first 25 / 50 / 100 samples 并未表现出“单纯增加 state 内 sample 就能解决跨轮不稳定”的证据。

因此本轮：

- 不把 100 提高到 200/500；
- 不为 tiny-N 单独增加 sample count；
- tuning/discovery 仍使用既定 `entropy + no_batch`，不能用 100×9 跑所有 candidate。

### Independent rounds

默认 final confirmation：

```text
9 independent rounds
```

新增 adaptive extension：

- round 9 后，若某个结果仍为 `AMBG`，且它会影响 winner / regression / stage gate：
  - 只对受影响的 `(baseline, candidate, N)` pair 增加到 **15 rounds**；
- 不要为了少量无关差异给整个矩阵统一加轮；
- 15 rounds 后仍 `AMBG`，在正常 Stage B/C 决策中就报告 `AMBG`，不要无限采样；
- 真正 Final Validation 若某一极关键 claim 仍需要更高把握，可由后续 decision 再授权到 21 rounds，本轮不预先执行。

---

## 1.6 FP32 correctness tolerance：冻结 V1

P1 共 189 个 policy-case，测试过的更严格候选中：

```text
rtol = 1e-5
atol = 1e-4
```

仍覆盖全部 case。

因此从本轮开始 Primary FP32 SUM correctness V1 冻结为：

```text
rtol = 1e-5
atol = 1e-4
```

规则：

- 所有 CUB policy、External baseline、未来 Specialized implementation 使用同一 criterion；
- 不允许因为某个新实现失败就自动放宽 tolerance；
- 若未来新 workload/distribution 暴露该 tolerance 不合理，停止并交由网页端 GPT 决定 protocol V2/V3，而不是 Codex 自行修改。

---

# 2. 本轮研究问题

本轮只回答以下问题：

1. pinned CCCL 当前 official SUM tuner 在本机 Windows/CUDA 工具链上，实际的 variant compile/run granularity 是什么？
2. compile cost、benchmark run cost、import/analysis cost 分别有多大？
3. official tuner 的 cache / DB / resume 能否可靠复用？
4. 若完整运行 nominal 1044 variants，工程时间大致处于什么量级？
5. official-space 的少量 stratified variants 是否已显示明显 small / transition / medium / large regime sensitivity？
6. small-N single-tile policy 是否值得把 TPB/IPT 下探到 official range 以下？
7. Stage B 应：
   - 完整 exhaustive 1044；
   - 分 shard exhaustive；
   - 还是先 staged coverage 再补全？
8. Stage B 的 shard size、resume strategy 和 timeout 应如何设置？

本轮 **不回答**：

- 哪个 policy 是最终 Strong CUB；
- CUB 是否存在 weak regime；
- 是否存在 structural weakness；
- 应选哪篇 SOTA；
- 应如何设计 Specialized Kernel。

---

# 3. 必须完成的代码 / 配置 / 文档修改

## 3.1 实现/补齐 P2 runner 能力

只补当前 P2 所需能力：

- official tuner 的可控 subset / shard wrapper；
- compile/run/import wall-clock 计时；
- cache/resume detection；
- P2 stratified variant manifest；
- exploratory score summary；
- small-N policy probe；
- adaptive thermal-ready gate；
- compact stage handoff 生成。

禁止为了未来 Stage B/C 一次性过度实现所有 tuner/selector。

---

## 3.2 新建版本化 P2 config

按当前项目 schema 新建明确版本号，不覆盖旧配置。

至少要有：

- P2 official stratified subset config；
- P2 workload probe config；
- P2 small-N policy probe config；
- Adaptive Thermal Protocol V2 / 对应 protocol config。

具体文件名可遵循现有命名风格，但 resolved manifest 中必须能看出版本。

---

## 3.3 更新研究文档：冻结 P1 决策

更新：

1. `docs/GPU_Reduce_统一评估框架设计思路.md`
2. `docs/GPU_Reduce_多阶段实验与决策工作流.md`
3. `docs/GPU_Reduce_工程框架设计.md`

只同步本 decision 已拍板的内容：

- Adaptive Thermal Protocol V2；
- regime/per-N A/A envelope 方法；
- regression classification rule；
- 100 samples + 9→15 adaptive rounds；
- FP32 `rtol=1e-5, atol=1e-4`；
- P2 的正式定位。

不要顺便改写整个研究规划。

---

## 3.4 修正 stage handoff 规范，进一步压缩 metrics

上一轮 `summary.md` 的信息量合适，继续保持。

但上一轮 stage `metrics.json` 约 299 KB，嵌入了大量：

- per-round records；
- per-state records；
- raw path/hash 重复信息；
- 完整 thermal bins；

这些属于 canonical evidence，不需要全部复制给网页端 GPT。

因此修改 docs，使 stage handoff 明确遵循：

```text
result/
├── summary.md
├── metrics.json
└── issues.md   # only if important blocker exists
```

其中 `result/metrics.json` 必须是 **decision-facing compact metrics**：

允许：

- aggregate metrics；
- variant/candidate 一行级摘要；
- top/bottom / distribution statistics；
- compile/run cost summary；
- cache/resume status；
- Stage B cost estimate；
- small-N sensitivity summary；
- 必要的 canonical evidence root/path 引用。

禁止默认嵌入：

- raw samples；
- 每个 state 的详细记录；
- 每轮完整 telemetry；
- 每个 artifact 的 SHA-256 列表；
- 巨大的 nested per-round object；
- 可以从 canonical `results/` 重建的明细。

建议目标：

- `summary.md` 保持几 KB 到十几 KB；
- `metrics.json` 尽量控制在 **100 KiB 内**；
- 若确有必要超过，必须在 summary 解释“为什么这些字段直接影响下一步 decision”。

完整科研证据仍必须保存在 canonical `results/`，**只精简 handoff，不精简 evidence retention**。

本轮不要额外交付 `changes.md / environment.json / artifact_index.md / git_status.txt / tree.txt` 等常规副产物；除非出现 blocker，网页端 GPT 不需要它们。

---

# 4. 必须运行的实验

## 4.1 P1 closure：补齐 Core A/A calibration

为了 Stage B 后续能对 Core workload 做 noise-aware guardrail，本轮先补齐 P1 尚未覆盖的 Core N：

```text
2^10
2^14
2^16
2^18
2^22
2^24
2^28
```

已在 P1 覆盖的 Core 点不重跑：

```text
2^8
2^12
2^20
2^26
```

并保留 P1 stress：

```text
4095
4097
```

### Protocol

对上述 7 个新增 Core N：

- A = CUB Default；
- A' = 同一个 CUB Default；
- randomized paired/interleaved；
- 100 cold/no_batch samples/state；
- 9 independent rounds；
- 使用 Adaptive Thermal Protocol V2；
- 不做 15 rounds 自动扩展：这是 calibration 数据，先固定 9 rounds，后续只有真正影响决策时再补。

输出每个 N：

- GM A/A；
- 95% bootstrap ratio interval；
- round-to-round log stdev；
- worst single-round deviation；
- 25/50/100 sample prefix 只保留 aggregate adequacy summary，不在 handoff 中嵌完整 round 数据。

目的：

> 建立完整 Core Set 的 empirical A/A calibration table，供 Stage B/C 使用。

---

## 4.2 Official tuner capability / cost probe

先阅读 pinned CCCL 当前 official tuner 实现，确认：

- variant 是如何生成/编译/运行的；
- DB/cache 在哪里；
- 是否支持自然 shard；
- resume 的真实语义。

**优先调用 upstream 原生能力，不复制/重写 official tuner。**

### Stratified official-space subset

若 upstream 支持精确 subset，测试以下 24 个 official-space policy：

```text
TPB ∈ {128, 256, 512, 1024}
IPT ∈ {8, 16, 24}
Vec ∈ {2, 4}

Algorithm = WARP_REDUCTIONS
Load      = LOAD_DEFAULT
multi_tile == single_tile
```

共：

```text
4 × 3 × 2 = 24 variants
```

若 official tuner 的原生机制无法精确枚举这 24 个而只能通过其他合法 shard/filter 表达：

- 使用最接近、仍属于 official-space 的可复现 stratified subset；
- 在结果中列出**实际运行的 candidate set**；
- 不允许为了强行得到 24 个而 patch `third_party/cccl`。

### Workload probe set

每个 sampled variant 至少覆盖：

```text
2^8
4095
4096
4097
2^16
2^20
2^24
2^28
```

这些结果只生成：

- `p2_probe_gm`；
- small / transition / medium / large regime summaries；

**不得称为 `ProjectGlobalScore`**，因为它不是完整 Core Tuning Set。

### Sampling

P2 tuning/discovery 使用既定：

```text
NVBench stopping criterion = entropy
no_batch
```

不要对 24 个 exploratory candidate 使用 100×9 final protocol。

### Order

- 所有可预编译 candidate 尽量先完成 compile；
- performance measurement 前执行 Adaptive Thermal Protocol V2；
- candidate / workload order 随机化并保存 seed；
- 至少进行 **2 个独立 exploratory performance passes**，用于判断明显的 ranking/regime instability；
- 这 2 passes 仍只是 P2 diagnostic，不做正式性能 winner claim。

---

## 4.3 Compile / run / cache / resume 成本测量

至少记录：

### Compile side

- clean/cold build 总 wall time；
- per-variant compile granularity（若可观测）；
- median / p90 compile cost（若 granularity 支持）；
- peak/typical build artifact size；
- 是否发生重复编译。

### Run side

- 每个 variant 跑完整 P2 probe workload 的 wall time；
- median / p90；
- output import / parsing 时间。

### Cache / resume

至少做一次真实验证：

1. 完成一个 subset/shard；
2. 在不删除 cache/DB 的情况下重新执行同一 shard；
3. 记录：
   - 是否跳过已完成 variant；
   - 是否重复编译；
   - 是否重复 benchmark；
   - 是否会产生重复 canonical measurement；
   - 如何从中断点继续。

如果 upstream 的 resume 不是“自动跳过”而是其他语义，忠实记录实际行为，不做假设。

---

## 4.4 Full 1044 cost estimate

基于实际测得的 compile/run 数据，输出：

```text
estimated_wall_time_1044
```

必须给：

- optimistic；
- central；
- conservative；

三个估计，说明估计方法。

若 compile/cache 并非简单线性，不得只做：

```text
单 variant 时间 × 1044
```

而必须根据实际 build granularity 修正。

这只是 **engineering estimate**，不得写成“已完成 1044 exhaustive”。

---

## 4.5 Small-N single-tile sensitivity probe

目的：

> 决定 Stage C/Pass-Aware single-tile search 是否需要把 TPB/IPT 明显下探到 official range 以下。

不要做 full search，只跑一个小型诊断 grid。

### Fixed knobs

优先固定：

```text
Algorithm = WARP_REDUCTIONS
Load      = LOAD_DEFAULT
Vec       = 1
```

并保留：

- CUB Default resolved policy；
- 一个 official-space representative policy；

作为 reference。

### Probe grid

若当前 public selector / project adapter 能合法表达，测试：

```text
TPB ∈ {64, 128, 256}
IPT ∈ {2, 4, 8, 16}
```

共 12 个 targeted policies。

若某组合因 CUB public policy constraints 无法合法实例化：

- 标记 `ILLEGAL/UNAVAILABLE`；
- 不 patch upstream；
- 不用其他不同语义实现替代。

### Workloads

至少：

```text
256
1024
4095
4096
4097
16384
65536
```

Sampling：

```text
entropy + no_batch
```

做 2 个 randomized exploratory passes 即可。

输出的重点不是“谁赢”，而是：

- small N 是否明显偏好 TPB<128；
- 是否明显偏好 IPT<7；
- threshold / transition 对 policy product `TPB×IPT` 是否敏感；
- Stage B/C 的下探范围应保留哪些值。

---

## 4.6 Vec effective-path / eligibility probe

P2 只需要回答：

> requested Vec 与实际合法 vector path 之间，当前工程能可靠知道多少？

优先使用：

- CUB public/static eligibility conditions；
- project-side resolved metadata；
- 非侵入式编译期/运行期 metadata。

禁止：

- 修改 `third_party/cccl` 来强行打日志；
- 使用 Nsight Compute 做本轮 profiling；
- 把 nominal `Vec=2/4` 直接写成“实际已经 vectorized”。

若无法可靠观测 effective path：

- 输出 `requested_vec`；
- 输出 `eligibility_known/unknown`；
- 输出可验证的 eligibility constraints；
- 将真正 effective-path 验证留到后续需要时处理。

---

# 5. P2 必须输出的决策指标

`result/metrics.json` 至少包含以下 compact sections：

```text
status
blockers

thermal_v2_validation
  ready
  ready_time_s
  last_30s_summary

core_aa_calibration
  per_n:
    gm
    ci95
    log_stdev
    worst_round_deviation

official_tuner_feasibility
  actual_subset
  compile_cost
  run_cost
  cache_behavior
  resume_behavior
  estimated_1044_wall_time
  estimated_1044_storage

official_subset_diagnostics
  p2_probe_gm_per_variant
  regime_best_observed
  ranking_stability_between_two_passes
  boundary_hits

small_n_probe
  actual_policy_grid
  per_n_best_observed
  sensitivity_summary
  recommended_tpb_range
  recommended_ipt_range

vec_probe
  eligibility_observability
  findings

stage_b_recommendation_inputs
```

允许对 24+12 个 candidate 各保留一行 compact aggregate。

禁止把 raw samples / every-round nested state 全塞进 handoff metrics。

---

# 6. 明确禁止做的事情

本轮禁止：

1. 跑完整 official 1044 exhaustive；
2. 宣布任何 P2 sampled policy 为 Strong CUB；
3. 创建 `B_strong_cub/index1`；
4. 做 Extended-Space 大搜索；
5. 做 Pass-Aware full tuning；
6. 做 weak-regime detection；
7. 做 Nsight Compute profiling；
8. 搜索/选择 External SOTA；
9. 写 Specialized Kernel；
10. 修改 `third_party/cccl`；
11. 改变 Primary FP32 SUM semantics；
12. 自动放宽 correctness tolerance；
13. 因 P2 某个 sampled policy 快就提前改变研究主线；
14. 为“完整交付”制造大量 stage result 副产物。

---

# 7. 停止条件

完成以下内容后必须停止：

- Adaptive Thermal Protocol V2 最小验证完成；
- 7 个剩余 Core N 的 A/A calibration 完成；
- official tuner capability + stratified subset probe 完成；
- compile/run/cache/resume 成本得到；
- 1044 exhaustive 成本估计得到；
- small-N sensitivity probe 完成；
- vec eligibility observability 得到；
- docs 已按本 decision 更新；
- compact `summary.md + metrics.json` 已生成。

然后等待下一轮网页端 GPT decision。

---

# 8. 异常与 blocker 处理

## 8.1 Adaptive thermal 180 s 不通过

- 标记 `INVALID_ENVIRONMENT`；
- 保存 evidence；
- 不继续 policy performance ranking；
- 可以完成不依赖性能数字的纯 compile/cache 工程验证；
- 最终状态写 `PARTIAL/BLOCKED`。

## 8.2 Official tuner Windows/toolchain 阻塞

先确认是：

- build target 不存在；
- Python/tuning dependency；
- generator；
- path；
- upstream platform limitation；
- 还是项目 wrapper bug。

允许修项目侧 wrapper / build integration。

不允许：

- patch CCCL；
- 改 official search semantics；
- 自己仿写一个“official tuner”冒充官方流程。

若仍阻塞：

- 停止该子任务；
- 输出最小可复现 blocker；
- 给出 1–2 个下一轮可选方案，但不自行执行。

## 8.3 某个 P2 policy 编译失败

- 保留失败记录；
- 统计 legality / failure rate；
- 其他合法 candidates 可继续；
- 不静默删除失败 candidate。

## 8.4 P2 sampled ranking 两次 pass 明显互相矛盾

不要增加到 9 rounds 全矩阵重测。

只需：

- 标记 ranking instability；
- 指出哪些 regime/candidate 受影响；
- 把“Stage B 需要更强 finalist confirmation”作为结论之一。

---

# 9. 验收标准

本轮 PASS 至少要求：

1. 新 thermal V2 rule 可以自动执行并产生明确 ready/invalid 状态；
2. Core Set 的 A/A calibration 已补齐；
3. official tuner 的实际 compile/run/caching 路径被真实跑通；
4. 至少一个合法 stratified official subset 被执行；
5. cache/resume 被实际验证，而不是只读代码猜测；
6. 给出可解释的 1044 cost range；
7. small-N probe 能支持一个明确的 TPB/IPT 下探建议；
8. correctness 继续使用 `rtol=1e-5, atol=1e-4`；
9. `third_party/cccl` 最终保持 pinned + clean；
10. stage handoff 保持 compact；
11. 不越权进入 Stage B。

---

# 10. 本轮完成后需要网页端 GPT 拍板的问题

Codex 在 `summary.md` 最后明确列出：

1. 是否进入 `B_strong_cub/index1`；
2. official 1044 是否：
   - full exhaustive；
   - sharded exhaustive；
   - staged coverage；
3. 推荐 shard size；
4. 推荐 timeout / resume protocol；
5. Stage B 是否直接使用完整 Core + official anchors，还是先 official-native score 后 project score；
6. Extended-Space 的 TPB/IPT candidate region 如何围绕 P2 regime results 构造；
7. targeted small-N single-tile：
   - TPB 最小值；
   - IPT 最小值；
   - 是否保留 `Vec=1`；
8. 是否需要在 Stage B finalist confirmation 前补任何特定 N 的 A/A rounds；
9. 是否需要额外 Pilot，还是 P2 已足以关闭 Stage A。

---

# 11. 给 Codex 的最终提醒

本轮的价值不是“尽可能多跑 tuning”，而是：

> **用最小但有代表性的真实实验，把 Stage B 的搜索成本、执行方式、恢复能力和 small-N 搜索边界搞清楚。**

P2 的 sampled ranking 只用于设计下一阶段，不是论文结果，也不是 Strong CUB winner。

完成本 decision 后必须停止。
