# A_pilot/index2 — P1 Measurement / A-A / Thermal / Correctness Pilot

## 1. 本轮目标

本轮继续 Stage A Pilot，执行 **P1 Measurement / A-A / Thermal / Correctness Pilot**。

本轮只解决“正式性能实验能否可信地进行”这一问题，不执行任何 Strong CUB tuning，不进入 `B_strong_cub`。

需要通过真实实验，为下一轮网页端 GPT 拍板以下事项提供证据：

1. RTX 4060 Laptop GPU 的 system-level preconditioning 应如何进行；
2. 如何判断 temperature / clock / power / P-state 已进入可接受工作区间；
3. CUB Default A/A paired measurement 的 empirical noise 大小；
4. `100 cold samples × 9 independent rounds` 是否足够；
5. tiny / transition / medium / large regime 的噪声是否存在显著差异；
6. FP32 SUM correctness error envelope；
7. 当前 provisional `rtol=1e-4, atol=1e-3` 是否合理；
8. 当前环境是否具备进入后续 tuning pilot 的条件。

本轮完成后必须停止，等待下一份 decision。

---

## 2. 上一轮结论

`A_pilot/index1/P0` 已 PASS。

已经确认：

| 项目 | 结论 |
|---|---|
| Pinned CCCL | PASS |
| Official CUB Reduce SUM benchmark | PASS |
| CCCL-managed NVBench | PASS |
| Project FP32 SUM adapter | PASS |
| Correctness path | PASS |
| JSONBIN parser | PASS |
| SQLite | PASS |
| Telemetry | PASS |
| Raw artifact hashing | PASS |
| Unit / integration / GPU smoke | PASS |

但 P0 **不允许性能结论**。

P0 中存在以下关键现象：

- official smoke 出现 repeated GPU clock throttling / discarded trials；
- 某些 case 触发 noise/min-time timeout；
- project Harness 的 telemetry 从测试前 P8 / 低频状态变化到测试后的 P0 / 高 Boost 状态；
- FP32 tolerance 仍为 provisional；
- system preconditioning 尚未定义；
- valid / invalid environment rule 尚未定义。

因此不能跳过 P1 直接运行 Stage B policy search。

---

## 3. 本轮研究问题

本轮核心问题是：

> 在当前 RTX 4060 Laptop GPU 上，怎样建立一个足够稳定、可复现，并能够区分约百分之几级性能差异的 measurement protocol？

同时回答：

> 不同合法 CUB reduction policy 造成浮点归约树变化后，Primary FP32 SUM 应采用怎样的统一 correctness tolerance？

本轮不得尝试回答：

- 哪个 CUB policy 最快；
- official 1044-space 的 winner；
- Strong CUB 是什么；
- weak regime 在哪里；
- Specialized Kernel 应如何设计。

---

## 4. 必须完成的工程修改

### 4.1 System preconditioning 支持

在 Runner 中加入独立于 NVBench state warm-up 的 system-level preconditioning。

Preconditioning workload：

```text
Implementation: CUB Default
Datatype: FP32
Operator: SUM
N: 2^26
Mode: repeated execution
```

preconditioning 不进入 benchmark timed region。

运行期间以约 1 Hz 记录：

```text
temperature
SM clock
memory clock
power
P-state
throttle reason（若当前平台/API 可获得）
```

若某 telemetry 字段 Windows / 当前 driver 不支持：

```text
status = UNAVAILABLE
```

不得伪造。

---

### 4.2 Thermal trace

从 idle-like 状态开始进行 **3 次独立 thermal trace**。

每次 trace：

```text
最长 120 s
telemetry ≈ 1 Hz
workload = CUB Default FP32 SUM, N=2^26
```

两次 trace 之间应尽量恢复到相近 idle 状态。

建议等待：

```text
P8
+
temperature 接近该次 idle baseline
```

但这只是 Pilot 起点控制，不得把它写成最终实验有效性标准。

输出 10-second bins：

```text
SM clock median/range
memory clock median/range
power median/range
temperature median/range
temperature slope
P-state distribution
```

为了使后续 A/A 可以自动执行，本轮允许使用下面的 **P1 operational plateau rule**，但必须明确标记：

```text
P1_ONLY
NOT_FINAL_PROTOCOL
```

候选 plateau：

连续三个 10 s bin 满足：

```text
SM-clock median 均位于三者 combined median ±2%
power median 均位于 combined median ±5%
30 s temperature slope <= 0.15 °C/s
无 P-state transition
```

P1 operational preconditioning duration：

```text
max(三个 trace 的 plateau onset) + 10 s
向上取整到 10 s
限制在 [30 s, 120 s]
```

若三次 trace 中有任何一次 120 s 内无法找到该候选 plateau：

不要伪造稳定状态。

后续 A/A 可以以 120 s 做 diagnostic run，但必须标记：

```text
ENVIRONMENT_STABILITY_UNRESOLVED
```

并禁止据此产生正式性能结论。

最终 thermal rule 仍由网页端 GPT 在 P1 result 后决定。

---

## 5. A/A Noise Pilot

### 5.1 A 与 A'

A 和 A' 必须是完全相同的：

```text
CUB Default
FP32 SUM
run_to_run semantics
```

仅使用两个独立 experiment labels：

```text
A
A_prime
```

不得故意制造 policy 差异。

---

### 5.2 Workload

固定使用：

| Regime | N |
|---|---:|
| tiny | 2^8 = 256 |
| transition - 1 | 4095 |
| transition | 4096 |
| transition + 1 | 4097 |
| medium | 2^20 |
| large streaming | 2^26 |

4095 / 4096 / 4097 用于检查当前 default nominal single-tile threshold 附近的 measurement behavior。

---

### 5.3 Sampling

在 pinned NVBench 支持的前提下使用：

```text
cold measurement
no_batch
sample-count
100 samples / state
```

先通过当前 binary 的 CLI/help 或 API 确认 pinned NVBench 是否支持 sample-count。

如果当前 pinned NVBench 不支持：

- 不升级 NVBench；
- 不改变 CCCL pin；
- 不自行换 measurement engine；
- 停止该子实验并在结果中报告。

---

### 5.4 Independent rounds

执行：

```text
9 independent rounds
```

每轮开始前执行上一节得到的 **P1 operational preconditioning**。

每轮：

1. 随机化 N 顺序；
2. 对每个 N 随机化 `A → A'` 或 `A' → A`；
3. A/A pair 尽量时间相邻；
4. 保存 random seed；
5. 保存 pair 前后 telemetry；
6. 保存 raw NVBench samples。

不得执行：

```text
全部 A
然后全部 A'
```

---

## 6. A/A Analysis

统计单位必须是 independent round，而不是把同一 NVBench state 内 100 samples 当作 100 个系统独立实验。

每个 N 输出：

```text
T_A(round)
T_A_prime(round)

speedup_AA(round)
    = T_A / T_A_prime

log_speedup_AA(round)
```

必须至少分析：

```text
geometric mean A/A ratio
median A/A ratio
min / max
worst absolute deviation from 1
round-to-round dispersion
bootstrap interval of independent-round log-speedup
```

### Sample adequacy

直接利用同一次 100-sample raw evidence，比较：

```text
first 25 samples
first 50 samples
all 100 samples
```

的 median 稳定程度。

这只是 adequacy diagnosis，不得把这些 prefix 当成独立实验。

### Round adequacy

利用 9 个 independent rounds，比较：

```text
first 3 rounds
first 5 rounds
first 7 rounds
all 9 rounds
```

得到的 aggregate A/A estimate 与 interval。

目的是让网页端 GPT 判断以后是否保留：

```text
100 × 9
```

或增加 sampling effort。

Agent 不得自行修改 Final Protocol。

---

## 7. Correctness Pilot

### 7.1 Reference

FP32 输入。

Host reference 使用至少 FP64，并采用 compensated summation（例如 Neumaier/Kahan 等等价方法）。

记录：

```text
reference
observed
abs_error
relative_error
sum_abs_input
normalized_error = abs_error / sum_abs_input
```

对于 reference 接近 0 的情况，不得只依据 relative error 做判断。

---

### 7.2 Policies

只测试固定合法 policy，不进行 tuning。

至少：

```text
P0: CUB Default
```

以及两个固定 custom policy：

```text
P1_ALT_WARP
TPB = 128
IPT = 8
Vec = 1
Algorithm = BLOCK_REDUCE_WARP_REDUCTIONS
Load = LOAD_DEFAULT
multi_tile == single_tile
```

```text
P1_ALT_RAKING
TPB = 256
IPT = 8
Vec = 1
Algorithm = BLOCK_REDUCE_RAKING_COMMUTATIVE_ONLY
Load = LOAD_DEFAULT
multi_tile == single_tile
```

使用 CUB public tuning / policy-selector interface。

这些 policy 仅用于制造合法不同 reduction tree，从而观察 FP32 error envelope。

**禁止根据它们的性能做任何排名。**

---

### 7.3 Correctness workload

至少：

```text
N =
2^8
4095
4096
4097
2^16
2^20
2^24
```

输入 seed：

```text
3 个固定 deterministic seeds
```

输入 distribution 至少：

```text
uniform_positive
uniform_signed
signed_mixed_magnitude
```

同一输入必须复用于所有 policy，避免 reference 不一致。

---

### 7.4 Tolerance analysis

保留当前 provisional：

```text
rtol = 1e-4
atol = 1e-3
```

但不要在本轮把它正式冻结。

结果至少报告：

```text
max abs error
max relative error（排除 near-zero reference 的误导）
max normalized error
per-distribution envelope
per-N envelope
per-policy envelope
```

并明确：

```text
provisional tolerance 是否覆盖全部测试 case
```

可以额外输出若干更严格 tolerance candidate 的 pass/fail table，但 Agent 不得自行宣布最终 tolerance。

最终值由网页端 GPT 根据 P1 数据拍板。

---

## 8. Dependency / reproducibility cleanup

不得修改：

```text
CCCL commit
NVBench commit
third_party/cccl
Primary Reduce Semantics
```

本轮应检查 P0 中 RAPIDS-CMake movable transitive dependency 的问题。

优先目标：

> 为当前实际使用的 RAPIDS-CMake source snapshot 建立可复核 identity / lock，而不是升级 CCCL 或随意切换依赖。

如果能够从现有 source/cache 中恢复：

```text
upstream
commit/tag
content hash
```

则记录到 canonical dependency metadata。

如果无法可靠恢复 commit：

保留已有 content hash/source identity，并明确标记：

```text
TRANSITIVE_SOURCE_COMMIT_UNKNOWN
CONTENT_LOCK_AVAILABLE
```

不得为了“看起来更干净”而升级 CMake、CCCL 或 NVBench。

这一工程问题不得静默改变 scientific environment。

---

## 9. 本轮禁止事项

本轮明确禁止：

```text
official 1044 tuning
Extended-Space search
Pass-Aware search
policy performance ranking
Strong CUB selection
weak-regime detection
Nsight Compute profiling
External SOTA selection
Specialized Kernel implementation
修改 third_party/cccl
升级 CCCL / NVBench
修改 Primary Reduce Semantics
```

固定 alternate policy 的 correctness 测试不属于 tuning。

---

## 10. 精简 result / 网页端交付

P0 的 `result/` 交付文件过多。

从本轮开始采用：

> Raw / canonical evidence 留在 `results/`；`experiments/.../result/` 只保存用于网页端科研决策的 compact handoff。

### 默认必需文件只有两个

```text
result/
├── summary.md
└── metrics.json
```

### `summary.md`

合并过去分散在多个 Markdown/TXT 中的信息，只保留：

```text
本轮是否 PASS
做了什么
核心实验发现
environment 是否有效
A/A 结论
thermal 结论
correctness 结论
仍待 GPT 决定的问题
重要代码/配置修改的一段简述
关键 raw artifact 路径
```

不要再默认单独生成：

```text
changes.md
build_report.md
git_status.txt
tree.txt
upstream_audit.md
artifact_index.md
```

这些信息若只是辅助，应：

- 简要合并到 `summary.md`；
- 或留在 canonical `results/` / SQLite / manifest；
- 不作为网页端默认上传产物。

### `metrics.json`

结构化保存本轮所有真正影响下一步 decision 的数字：

```text
environment fingerprint
dependency identity
thermal traces summary
operational preconditioning duration
A/A per-round metrics
A/A aggregate metrics
25/50/100 sample adequacy
3/5/7/9 round adequacy
correctness envelope
provisional tolerance results
raw artifact root/path/hash pointers
```

### Optional

只有存在无法在 summary 中简洁表达的重要 blocker 时才额外创建：

```text
issues.md
```

只有某个 stage-specific CSV / plot 对下一步 decision 确实必要时才能增加一个专用文件。

原则：

> 不为了“交付完整”而重复导出同一份信息。

---

## 11. 必须修改项目文档

本轮必须同步修改：

```text
docs/GPU_Reduce_多阶段实验与决策工作流.md
docs/GPU_Reduce_工程框架设计.md
```

### 修改《GPU_Reduce_多阶段实验与决策工作流》

更新 `result/ 标准结构` 与 `网页端 GPT 可读性要求`。

将旧的“默认上传很多文件”规则改成：

```text
默认 compact handoff：

summary.md
metrics.json

issues.md 仅在必要时增加。
stage-specific CSV/plot 仅在直接影响 decision 时增加。

Raw evidence、完整 environment、manifest、dependency、
logs、binary、SQLite、hash records 等留在 canonical results/，
通过 summary/metrics 提供必要索引。
```

同时明确：

> 网页端 GPT 可读性 ≠ 每个 canonical artifact 都必须复制一份到 stage result。

---

### 修改《GPU_Reduce_工程框架设计》

更新“阶段交互目录规范”的示例：

```text
experiments/A_pilot/indexN/
├── decision.md
└── result/
    ├── summary.md
    ├── metrics.json
    └── issues.md        # optional
```

并强调：

```text
results/
```

仍然保存完整 raw/canonical evidence。

不得因为精简 handoff 而减少：

- raw retention；
- SQLite；
- manifest；
- telemetry raw data；
- hash；
- reproducibility evidence。

精简的只是 **GPT ↔ Agent 交接文件**，不是科研证据本身。

---

## 12. 验收标准

本轮 PASS 至少需要满足：

| Gate | 要求 |
|---|---|
| Build | 当前 pinned environment 可正常构建 |
| Upstream | `third_party/cccl` clean |
| Thermal trace | 3 次独立 trace 完成 |
| Telemetry | 核心字段可读；不支持字段明确标 UNAVAILABLE |
| A/A | 6 个 N × 9 independent rounds 完成，或明确报告环境稳定性 blocker |
| Pairing | randomized + paired/interleaved |
| Sampling | 100 cold samples/state，若 pinned NVBench 支持 |
| Raw data | append-only，未覆盖历史数据 |
| Correctness | 所有 policy/case 均有 reference/error/status |
| Analysis | sample/round adequacy 可由 metrics.json 直接判断 |
| Handoff | 默认仅 `summary.md + metrics.json` |
| Docs | compact handoff 规则已同步更新 |

---

## 13. Stop conditions

出现以下情况不得自行进入下一阶段：

### Thermal / clock 无法稳定

如果 120 s 内仍持续出现明显：

```text
P-state transition
clock drift
power drift
thermal throttling
```

保留数据并报告：

```text
ENVIRONMENT_STABILITY_UNRESOLVED
```

不得通过挑选部分样本制造“稳定”。

### Correctness failure

若任一合法 policy 超出当前 provisional tolerance：

保留 case 与 raw output。

不得为了让测试通过而自行放宽 tolerance。

### NVBench capability mismatch

若 pinned NVBench 不支持本 decision 所需 sample-count 等能力：

不得升级 dependency。

报告 blocker，由网页端 GPT 决定。

### 其他异常

优先保留 evidence。

不得通过修改 workload、measurement semantics 或 upstream 来绕过问题。

---

## 14. 本轮完成后 GPT 需要决定的事项

P1 result 必须让网页端 GPT 可以直接拍板：

```text
Final system preconditioning protocol
valid / invalid environment rule
empirical A/A noise band
regression guardrail
FP32 rtol / atol
100 samples 是否足够
9 rounds 是否足够
tiny-N 是否需要额外 sampling
是否具备进入下一轮 tuning feasibility pilot 的条件
```

完成以上内容后：

> STOP。

不得创建或执行 `B_strong_cub`，也不得自行开始 official 1044 tuning。