# B_strong_cub/index9 — Controlled-Environment Full Retained-Candidate Re-Ranking + Dispatch Re-Freeze

## 0. 本轮定位

本轮名称：

> **B_strong_cub/index9 — Controlled-Environment Full Retained-Candidate Re-Ranking + Dispatch Re-Freeze**

本轮不是新的 search-space expansion，也不是重新执行 Official 1044 / Extended / Pass-Aware / per-N tuning。

本轮研究动机来自 B/index5–index8 与 C/index6 暴露出的真实 cross-run variation：

- 同一 Best Single Global 在独立批次中的 Core-11 aggregate gain 有明显波动；
- B/index8 与 C/index6 的若干单点 residual direction 发生反转；
- 当前平台为 RTX 4060 Laptop，独显同时承担显示输出时可能存在额外 background/display load；
- 用户将在本轮正式测量前切换到 **Hybrid / 混合显卡模式**，使屏幕显示尽可能由核显负责，RTX 4060 尽可能只承担 CUDA 计算；
- 用户同时将降低室温，以改善散热条件。

因此本轮只回答：

> **在更稳定、更隔离的 GPU 运行环境下，历史已经生成的 CUB candidate 重新排名后，各 Core N 的局部最优 policy 是否发生变化？如果发生变化，能否据此重新冻结并验证一个更强、更稳定的 workload-aware dispatch？**

历史 B/C raw evidence 全部保留，不覆盖、不删除、不重标。

## 1. 本轮最高研究原则

继续服从当前 Primary objective：

```text
Device = 当前 RTX 4060 Laptop
WorkloadKey = exact N
Primary semantics = FP32 SUM V1
Evaluation suite = frozen Core-11
```

每个 Core N 独立选择：

```text
SelectedPolicy(N)
=
fastest valid independently confirmed policy observed at N
```

其中：

```text
CUB Default 永远是候选；
未知 / 未确认 N 永远 fallback Default；
Best Single Global 是每个 N 的候选；
其他 N 的 regression 不得否定当前 N 的 winner；
不设置统一 3% / 5% material threshold。
```

本轮的可迁移贡献仍然是：

```text
controlled environment
+
retained-candidate reranking
+
per-N independent confirmation
+
runtime dispatch
```

而不是把本轮 policy table 宣称为跨 GPU 通用参数。

## 2. 本轮明确不做什么

禁止：

- 扩大任何历史 search space；
- 重新完整生成 Official 1044；
- 重新完整生成 B/index6 Wave-1 960 candidates；
- 新 Extended search；
- 新 Pass-Aware search；
- 新 categorical knob；
- 新 datatype / operator / alignment / irregular workload；
- 修改 Core-11；
- 修改 FP32 SUM V1 semantics；
- 修改 correctness tolerance；
- 修改 CUB / CCCL upstream；
- Nsight Compute；
- External SOTA；
- Specialized Kernel；
- 为了得到更高收益 post-hoc 删除某些 Core N；
- 只重跑有利 candidate、忽略 Default；
- 用新环境数据覆盖历史环境数据；
- 把“冷机瞬时最高 Boost”直接当最终性能结果。

本轮允许：

```text
reuse existing binary
+
limited rebuild of historically competitive missing binary
+
reranking
+
independent confirmation
+
selector re-freeze
+
fresh final validation
```

## 3. 已知 Binary Inventory

本轮开始时应复核只读审计结果。

当前审计报告：

| 来源 | 现存唯一可执行 binary |
|---|---:|
| Official 1044-space retained | 64 |
| B/index3 Extended + Pass-Aware | 130 |
| B/index4 per-N recovery | 326 |
| B/index6 per-N Wave-1 retained | 509 |
| **历史 candidate pool 合计** | **1025** |

另有 B/index5 / B/index7 的 final direct / selector binaries。

已知缺失：

```text
Official historical binaries ≈ 980
B/index6 Wave-1 binaries ≈ 451
```

已知 invalid / superseded attempt 不得进入 ranking。

Phase A 必须重新自动扫描磁盘并生成最终 inventory，不能只相信人工统计。

## 4. Phase A — Binary / Provenance Audit

本阶段不运行 GPU performance benchmark。

对所有现存 candidate：

1. SHA-256 去重；
2. 验证文件存在且可执行；
3. 恢复 / 关联：
   - policy identity；
   - exact-N applicability；
   - origin experiment；
   - CCCL commit；
   - target SM；
   - build flags / build-tree identity（若 retained evidence 可得）；
4. 标记：
   - `ELIGIBLE_RETAINED`
   - `PROVENANCE_PARTIAL`
   - `INVALID_OR_SUPERSEDED`
   - `NOT_APPLICABLE`
5. `PROVENANCE_PARTIAL` candidate 可以进入 fast reranking，但若最终进入 finalist，必须在 confirmation 前完成逐 binary provenance/hash 核验。

必须保证：

```text
third_party/cccl commit
=
592fafa3d5e579339318b0aeef0e138833eac2b6
```

且工作树 clean；否则停止并报告。

输出 canonical：

```text
binary_inventory.json
```

compact handoff 不必复制全表。

## 5. Phase B — Controlled Environment Preflight

### 5.1 人工环境前提

本轮正式性能测试前，用户将完成：

```text
Hybrid / 混合显卡模式
屏幕输出尽可能由 iGPU 承担
RTX 4060 主要用于 CUDA
AC 供电
厂商 Performance mode 固定
低室温 / 强散热环境
```

Codex 不得假装能够自动验证无法程序化读取的 Laptop MUX / manufacturer mode。

必须记录：

```text
operator_attested_hybrid_mode
operator_attested_low_room_temperature
programmatically_verified_fields
not_programmatically_verified_fields
```

若系统能读取 display / GPU-engine / background-compute 状态，应记录，但不得把不可验证项写成 verified。

### 5.2 Versioned protocol

新环境必须使用新的 protocol identity，例如：

```text
controlled_hybrid_rerank_v1
```

不得把新数据塞进旧 `final_cold_v4_reproducibility` identity。

### 5.3 Idle / background sanity

正式 reranking 前：

- 检查明显后台 dGPU compute；
- 记录 GPU utilization / clock / power / temperature / P-state；
- 若存在持续异常 dGPU background compute，先停止本轮 performance phase 并报告。

### 5.4 Thermal stabilization

正式测量不是追求“尽可能冷的瞬时 Boost”，而是追求可重复的稳定工作区间。

继续使用：

```text
Adaptive Thermal V2
+
anchor_guard_v1
```

但本轮额外保存：

```text
initial_idle_temperature
preconditioned_temperature
temperature_range
SM clock range
power range
```

用于和历史批次解释性对照。

## 6. Phase C — Full Retained-Candidate Fast Re-Ranking

### 6.1 范围

对 Phase A 得到的 **全部 eligible retained candidate** 进行重新快速排名。

目标规模约：

```text
~1025 unique candidate binaries
~2970 candidate × applicable-N states
```

注意：

> per-N candidate 只运行其适用 N，不得机械跑全部 11 N。

CUB Default 必须作为每个 N 的 baseline。

Best Single Global 必须作为每个 N 的 common comparator。

### 6.2 Fast reranking protocol

这是 selection-grade discovery，不是 final confirmation。

推荐：

```text
cold / no_batch
50 samples / state
randomized order
interleave Default anchors
FP32 SUM V1 correctness
Adaptive Thermal V2
anchor_guard_v1
```

允许沿用历史 runner 中已经验证过的等价 selection-grade discovery protocol，但必须在 manifest 中明确记录。

不得为了省时间：

- 取消 correctness；
- 取消 Default；
- 先跑完所有 Default 再跑 candidate；
- 只测旧 winner；
- 只测旧 finalist。

### 6.3 每 N 输出 ranking

对 Core-11 每个 N 输出至少：

```text
rank
policy id
origin
binary SHA
current rerank performance vs Default
historical best known performance
old Selector V2 policy
old winner rank under new environment
```

每个 N 至少保留：

```text
Top-8 current retained candidates
+
Default
+
Best Single
+
old Selector V2 branch
```

用于后续 recovery / confirmation。

## 7. Phase D — Limited Recovery of Missing Historical Near-Winners

本阶段允许重新编译，但只允许补回**历史上真正有竞争力、当前 binary 已丢失的 candidate**。

禁止完整重建约 1431 个 missing binaries。

### 7.1 Missing recovery set

对每个 Core N，从 valid historical evidence 中构造：

```text
MissingRecoverySet(N)
```

优先包含：

1. 历史上曾成为该 N rank #1 的 missing candidate；
2. 历史上曾进入该 N finalist 的 missing candidate；
3. 历史 valid pass / round 中进入该 N Top-8 的 missing candidate；
4. 历史性能区间与当时 winner 明显重叠、且有现实可能改变 winner 的 missing candidate。

为了控制时间：

```text
每个 N 默认最多补编译 8 个 missing candidate
```

但历史 exact winner / finalist 不受该 8 个 cap 排除；若因此超过 8 个，保留全部 exact winner/finalist，再按历史竞争力补足。

### 7.2 Rebuild identity

所有 rebuild：

- 独立 build tree；
- 不修改 `third_party/`；
- 使用与历史兼容的 pinned CCCL；
- target SM89；
- 记录 full policy identity；
- 记录 build flags；
- 记录 SHA-256；
- 若无法确认原 policy semantics，则不得进入 finalist。

### 7.3 Recovery rerank

补回 candidate 后，只在其适用 N 使用与 Phase C 相同的 fast reranking protocol。

然后重新合并：

```text
Retained candidates
+
Recovered missing near-winners
+
Default
+
Best Single
```

形成 final discovery ranking。

## 8. Phase E — Per-N Finalist Construction

对每个 N，从新环境 discovery ranking 构造小型 finalist set。

至少包含：

```text
CUB Default
old Selector V2 selected policy
Best Single Global
new current rank #1
new current rank #2
```

完全重复 policy 去重。

如果 recovered missing candidate 进入 current Top-2，则自然进入 finalist。

禁止因为 candidate 来源不同而给予优先级。

## 9. Phase F — Independent Per-N Confirmation

### 9.1 目的

回答：

> 新环境下局部 winner 是否真的改变？

以及：

> 新 candidate 是否足以替换旧 Selector V2 branch？

### 9.2 Protocol

对每个 N 的完整 finalist group：

```text
100 cold/no_batch samples/state
randomized + interleaved
minimum 5 valid independent rounds
maximum 9 valid rounds only if winner remains ambiguous
Adaptive Thermal V2
anchor_guard_v1
FP32 SUM V1 correctness
```

如果扩 round，必须扩完整 finalist group，不得只给某一个候选追加。

### 9.3 Winner rule

最终 per-N selection：

```text
Default 永远 eligible
```

新 tuned candidate 替换 Default 的前提：

```text
correctness valid
environment valid
independent confirmation supports real positive performance vs Default
```

如果 tuned candidate 与 Default 仍无法区分：

```text
fallback Default
```

如果 old winner 与 new winner 都 confirmed positive，但两者 pairwise 仍无法区分：

```text
优先保留 old confirmed winner
```

除非 new candidate 对 old winner 的 independent paired evidence明确支持更快。

这样避免因为新环境中的微小噪声造成无意义 map churn。

### 9.4 不设置统一 material threshold

不得使用：

```text
3%
5%
7/9
```

作为“优化才算成立”的统一门槛。

真实 confirmed positive gain 无论大小都如实记录。

## 10. Phase G — Freeze New Selector Map

Phase F 完成后：

```text
freeze final_policy_map_v3
```

若与 V2 完全相同：

```text
MAP_UNCHANGED
```

若任意 N branch 改变：

```text
MAP_UPDATED
```

V3 map 至少记录：

```text
N
selected policy
selected branch
origin
binary SHA
confirmation experiment
speedup vs Default
speedup vs old V2 branch
fallback status
```

unknown N 继续：

```text
CUB Default
```

不得使用后续 Phase I final shootout 结果再次反向修改 V3 map。

## 11. Phase H — Cool-Down + Final Selector Build

大量 reranking / confirmation 完成后，不立即在持续高热状态下做 final headline benchmark。

执行：

```text
停止大规模 GPU workload
→ 进入 idle cool-down
→ telemetry 观察 GPU temperature / power / clocks 回落
→ 接近本轮初始 idle baseline 后
→ 再执行固定 preconditioning
→ 进入 final validation
```

### 11.1 Cool-down gate

优先采用 telemetry gate，而不是只使用固定等待时间。

建议满足：

```text
GPU utilization 接近 idle
无明显 background compute
temperature 进入稳定低平台
并接近 initial idle temperature（允许小幅偏差）
```

如果平台控制无法使温度完全回到 initial baseline，应记录实际状态，不得无限等待。

### 11.2 Selector build

只编译 / materialize：

```text
Final Selector V3
```

以及 final shootout 所需、当前磁盘缺失的 direct comparator。

不得借机编译新的 search candidate。

## 12. Phase I — Fresh Final Validation

### 12.1 必测

完整 Core-11：

```text
CUB Default
Best Single Global
Final Selector V3
```

如果 V3 map 与 V2 不同，再加入：

```text
Frozen Selector V2
```

用于量化 controlled-environment reranking 的 incremental value。

如果 V3 == V2，则无需重复 V2 comparator。

### 12.2 Protocol

```text
100 cold/no_batch samples/state
randomized + interleaved
minimum 5 valid rounds
expand entire implementation group to maximum 9 only if
aggregate or key per-N direction remains ambiguous
Adaptive Thermal V2
anchor_guard_v1
FP32 SUM V1 correctness
```

所有 implementation 必须在同一 round 组内公平运行。

### 12.3 Final metrics

至少报告：

```text
V3 / Default Core-11 GM
Best Single / Default Core-11 GM
V3 / Best Single
if V3 != V2:
    V3 / V2
per-N V3 / Default
round-level variability
cross-round log stdev
temperature / clock / power stability
```

并与历史 B/index5/index7/index8 只做解释性 comparison：

```text
historical environment
vs
controlled hybrid environment
```

不得把不同环境批次伪装为 same-run direct comparison。

## 13. 本轮关键科研问题

summary 必须直接回答：

1. Hybrid + low-temperature controlled environment 下，round-to-round variability 是否明显下降？
2. 1025 retained candidate 重新排名后，各 N 的局部 winner 是否改变？
3. 哪些 N 的 winner 改变？
4. 改变来自 retained binary 还是 recovered missing binary？
5. 旧 Selector V2 在新环境下排名如何？
6. Final Selector V3 map 是否与 V2 不同？
7. V3 是否在 fresh same-run validation 中稳定超过 Default？
8. V3 是否超过 same-run Best Single？
9. 若 V3 != V2，V3 是否稳定超过 V2？
10. controlled environment 是否使 aggregate claim 更稳定？
11. 是否仍存在 >1% 级跨 round / cross-batch variation？
12. 这轮是否提高了最终可用于答辩的 performance headline？
13. 是否还有理由继续重开 CUB policy search？
14. 下一步是否应正式进入 final validation / presentation，还是另有明确研究问题？

## 14. Outcome Labels

本轮最终必须明确输出一个 primary outcome。

### 14.1 Map updated + validated

```text
CONTROLLED_ENV_FINAL_SELECTOR_V3_CONFIRMED
```

条件：

- reranking 完成；
- missing near-winner recovery 完成；
- map changed；
- V3 fresh validation valid；
- correctness 0 unresolved failure。

### 14.2 Map unchanged + validated

```text
CONTROLLED_ENV_V2_RECONFIRMED
```

说明：

> 环境改善后 historical winner 基本稳定，原 V2 map 得到更强 reproducibility 支持。

### 14.3 Environment still unstable

```text
CONTROLLED_ENVIRONMENT_STILL_UNSTABLE
```

仅在：

- background dGPU load 无法排除；
- thermal/anchor repeatedly invalid；
- final result 仍无法形成可信 same-run conclusion；

时使用。

不得因为收益小就使用 failure outcome。

## 15. 环境改进效果的解释边界

允许结论：

```text
在本机 controlled hybrid environment 下，
GPU performance state / measurement variability 比历史批次更稳定
```

仅当 telemetry + round evidence 支持。

禁止直接外推：

```text
Hybrid mode 普遍让所有 Laptop GPU 更快
```

也不得声称：

```text
历史实验无效
```

历史实验仍是当时环境下的真实 evidence。

新环境只是提供：

> 更强的 target-device controlled measurement condition。

## 16. 时间与执行经济性

本轮应优先复用 binary，避免重新搜索。

预期执行量：

```text
Full retained rerank: ~1025 unique candidates
Missing near-winner rebuild: bounded / targeted
Finalist confirmation: small sets only
Final selector build: one selector
Final shootout: 3 or 4 implementations
```

不应因为机械流程把总成本重新扩展到完整 1044 + 960 rebuild。

如果 Phase D 发现 missing recovery set 异常膨胀，导致需要重建数百个 binary，应停止自动扩张并在 summary 报告；不得自行演化为 full recompile experiment。

## 17. Data Validity

本轮所有进入 ranking / final claim 的 measurement 必须：

```text
correctness = PASS
environment validity = PASS
binary provenance sufficient
workload semantics = Primary FP32 SUM V1
CCCL pin = expected
third_party clean
```

correctness：

```text
rtol = 1e-5
atol = 1e-4
```

不得修改。

## 18. Append-Only / Historical Evidence

本轮必须创建新的 canonical experiment evidence。

不得：

- 覆盖 B/index2/B3/B4/B5/B6/B7/B8；
- 覆盖 C/index1–index6；
- 修改旧 raw NVBench；
- 修改旧 binary hash record；
- 把旧 V2 数据改写成 V3 数据。

如果 V3 成为新 primary deployable baseline：

```text
V2 = historical frozen baseline
V3 = current controlled-environment final selector
```

两者同时保留。

## 19. 项目文档更新

只有本轮完成并有有效结果后，更新：

```text
docs/研究方向.md
docs/GPU_Reduce_统一评估框架设计思路.md
docs/GPU_Reduce_工程框架设计.md
docs/GPU_Reduce_多阶段实验与决策工作流.md
```

至少记录：

1. controlled hybrid environment 的新 measurement condition；
2. V2 是否被 V3 supersede；
3. final per-N map；
4. controlled-environment fresh aggregate；
5. historical B/C evidence 继续保留；
6. C/index6 `PRIMARY_V1_FINAL_NO_ACTIONABLE_PROFILING_TARGET` 不因本轮 reranking 被自动删除；
7. D_profile_sota 仍不自动授权；
8. 下一阶段必须再次由网页端 GPT 决策。

## 20. Compact Handoff

网页端交付：

```text
summary.md
metrics.json
final_policy_map_v3.md
rerank_topk.md
```

如果 V3 == V2：

```text
final_policy_map_v3.md
```

仍可输出，但明确 `MAP_UNCHANGED`。

不要复制：

- 1025 个 raw timing 表；
- full logs；
- telemetry raw；
- build logs；
- binary files；
- JSONBIN；
- SQLite dump。

这些全部保留在 canonical evidence。

## 21. metrics.json 最低字段

至少：

```json
{
  "status": "...",
  "stage": "B_strong_cub/index9",
  "protocol": "controlled_hybrid_rerank_v1",
  "environment": {
    "hybrid_mode_attested": true,
    "room_temperature_control_attested": true,
    "programmatically_verified": {},
    "not_programmatically_verified": []
  },
  "binary_inventory": {
    "eligible_retained_unique": 0,
    "invalid_or_superseded": 0,
    "missing_historical": 0,
    "recovered_missing": 0
  },
  "rerank": {
    "states_completed": 0,
    "core11_topk": {}
  },
  "old_selector_v2_map": {},
  "final_selector_v3_map": {},
  "map_changed_N": [],
  "confirmation": {
    "rounds_per_N": {},
    "correctness_unresolved_failures": 0
  },
  "final_validation": {
    "rounds": 0,
    "v3_vs_default_gm": null,
    "best_single_vs_default_gm": null,
    "v3_vs_best_single_gm": null,
    "v3_vs_v2_gm": null
  },
  "variability": {
    "historical_comparison": {},
    "controlled_environment": {}
  },
  "recommended_next_stage": "WEB_GPT_DECISION_REQUIRED"
}
```

## 22. Success Criteria

本轮 `PASS` 至少要求：

1. 新环境采用 versioned protocol；
2. 用户 Hybrid / low-room-temp 状态被明确记录；
3. 复核 retained binary inventory；
4. 全部 eligible retained candidate 进入 fast reranking；
5. invalid / superseded candidate 不进入 ranking；
6. Default 与 Best Single 全程保留；
7. missing binary 只做 near-winner targeted recovery，不完整重建；
8. Core-11 每 N 生成新 ranking；
9. 每 N 小型 finalist 独立确认；
10. winner selection 只依赖该 N 的 current valid evidence；
11. correctness unresolved failure = 0；
12. Final Selector V3 在 final shootout 前冻结；
13. final shootout 不反向改写 map；
14. final shootout 同轮包含 Default、Best Single、V3；
15. V3 != V2 时同轮加入 V2；
16. 新环境 round-level variability 被明确量化；
17. 不运行 NCU；
18. 不调研 External SOTA；
19. 不实现 Specialized Kernel；
20. 不修改 Primary FP32 SUM V1 / Core-11 / correctness；
21. raw evidence append-only；
22. 最终明确 V2 是否被 V3 supersede。

## 23. Stop Rule

完成本轮后立即停止。

不得自动：

- 重新扩大 CUB search；
- 创建下一轮 B index；
- 创建 D/index1；
- 运行 Nsight Compute；
- 搜 External SOTA；
- 写 Specialized Kernel；
- 开始 presentation/final validation 的下一阶段。

最终只能：

```text
CONTROLLED_ENV_FINAL_SELECTOR_V3_CONFIRMED
```

或：

```text
CONTROLLED_ENV_V2_RECONFIRMED
```

或：

```text
CONTROLLED_ENVIRONMENT_STILL_UNSTABLE
```

然后等待网页端 GPT 重新验收和决策。

## 24. 本轮理想研究闭环

```text
Historical CUB candidate pool
        ↓
Controlled Hybrid Environment
        ↓
Full Retained-Candidate Re-Ranking
        ↓
Limited Recovery of Missing Near-Winners
        ↓
Per-N Independent Confirmation
        ↓
Freeze Selector V3
        ↓
Cool-Down + Re-Stabilization
        ↓
Fresh Same-Run Final Validation
        ↓
Final Controlled-Environment CUB Baseline
```

本轮的目标不是人为制造更大的 speedup。

目标是：

> **尽可能排除 Laptop GPU 显示负载、温度和 performance-state variation 对局部 policy ranking 的干扰，在当前真实设备上得到更可信、更稳定、也尽可能强的最终 workload-aware CUB dispatch。**