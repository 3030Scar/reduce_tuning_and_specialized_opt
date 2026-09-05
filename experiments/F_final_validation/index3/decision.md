# F_final_validation/index3 — CPU FP32 Semantic Closure + Defense Artifact Finalization

## 0. 本轮定位

`G_optional_extension/index1` 已完成 Backend/Algorithm-Aware Final Selection，并确认：

- G0–G9 在与 CUB 对齐的 NVBench `cold/no_batch` 协议下没有成为 Core-11 最终 winner；
- resident-input 语义下，现有 CPU C0 在 `N=256/1024/4096` 获胜；
- 最终 selector 相对 CUB Default / CUB V4 的 resident-input Core-11 GM 分别约为 `1.7785x / 1.7665x`；
- 但当前 C0 使用 **FP64 accumulator + FP32 output**，与 Primary FP32 SUM V1 的 **FP32 accumulator/output** 语义不完全一致。

因此本轮不是新的优化探索，而是最终语义收口与答辩产物冻结：

> **仅把 CPU Serial 改成严格 FP32 accumulator，按既有 host-resident 协议重新测量 Core-11；复用所有已接受的 GPU/CUB canonical evidence，重新冻结最终 winner map / selector 指标；随后根据同目录 `images.md` 生成答辩所需的最终图和表。**

本轮完成后：

```text
Performance experimentation = COMPLETE
Final evidence = FROZEN
Next = PPT / report / defense preparation
```

禁止再自行开启任何新的性能优化阶段。

---

# 1. 最高执行原则

```text
CPU FP32 SEMANTIC CLOSURE ONLY
REUSE ALL ACCEPTED GPU/CUB EVIDENCE
NO GPU RERUN
NO CUB RERUN
NO CUB REBUILD
NO TUNING
NO NEW KERNEL
NO NCU / SOTA / SPECIALIZATION
FINALIZE FIGURES/TABLES STRICTLY FROM images.md
FREEZE FINAL PRESENTATION DATA
```

本轮的目标是**消除最后一个语义不一致点**，不是继续寻找更高性能数字。

---

# 2. Required inputs

执行前必须阅读：

```text
docs/研究方向.md
docs/GPU_Reduce_统一评估框架设计思路.md
docs/GPU_Reduce_工程框架设计.md
docs/GPU_Reduce_多阶段实验与决策工作流.md

experiments/F_final_validation/index2/decision.md
experiments/F_final_validation/index2/result/summary.md
experiments/F_final_validation/index2/result/metrics.json
experiments/F_final_validation/index2/result/final_cross_backend_results.csv
experiments/F_final_validation/index2/result/final_winner_map.csv
```

并核验 G/index1 canonical evidence：

```text
results/experiments/exp_620044c32a35799f/
```

## 2.1 `images.md` companion specification

本轮答辩图表的**具体内容、数量、布局、标题、标注、配色、输出文件名、数据来源与是否需要生成教育性示意图**，全部由与本 decision 同目录的：

```text
experiments/F_final_validation/index3/images.md
```

单独规定。

本 `decision.md` **不重复定义具体图表清单**。

规则：

1. `images.md` 存在时，Codex 必须逐项执行，不得自行增删主图/主表；
2. 图表必须使用本轮最终冻结后的数据，不得继续引用已被 CPU FP32 closure 替换的旧 CPU timing 作为最终数据；
3. 若 `images.md` 缺失或某项描述无法执行：
   - CPU FP32 closure 仍应正常完成；
   - 图表子任务标记为 `BLOCKED_MISSING_OR_AMBIGUOUS_IMAGES_SPEC`；
   - 不得自行猜测用户想要什么图；
4. `images.md` 只控制展示产物，不得授权新的 benchmark、tuning 或 search。

---

# 3. Frozen workload / Primary semantics

继续使用 Core-11：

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

Primary Reduce semantics：

```text
Operator: SUM
Input: FP32
Accumulator: FP32
Output: FP32
Layout: contiguous 1D
Init: 0.0f
```

GPU branch继续沿用已经冻结的：

```text
device-resident input
→ complete Reduce
→ device-resident scalar
```

CPU branch本轮正式改为：

```text
host-resident FP32 input
→ serial FP32 accumulation
→ host FP32 scalar
```

主结果仍为：

> **resident-input Reduce compute time**

明确不计入：

```text
H2D
D2H
allocation
input generation
correctness
cache-eviction setup
benchmark setup
```

最终所有跨 backend 图表必须继续标注：

> CPU = host-resident input；GPU = device-resident input；transfer excluded。

---

# 4. Phase A — Existing evidence audit

在任何新运行前：

1. 核验 G/index1 accepted GPU/CUB evidence 与 binary/data provenance；
2. 确认本轮将直接复用：
   - G0–G9 final NVBench results；
   - CUB Default；
   - Best Single Global Tuned CUB；
   - Workload-Aware Tuned CUB V4；
   - G/index1 N=`2^28` fresh CUB tie-break；
3. 记录 source experiment / artifact hash；
4. 确认：

```text
GPU fresh benchmark count = 0
CUB fresh benchmark count = 0
CUB new build count = 0
CUB policy search count = 0
```

若 accepted G/index1 canonical evidence损坏或不可读取：

```text
STOP AND REPORT
```

不得用重新跑 GPU 来绕过 provenance 问题。

---

# 5. Phase B — CPU FP32 Semantic Closure

## 5.1 Algorithm identity

新 CPU candidate 是现有 C0 的**语义修正版**，建议标记为：

```text
C0-FP32
```

或等价清晰名称。

唯一允许的算法变化：

```text
accumulator: FP64 → FP32
output: FP32 保持
```

必须保持 CPU Serial 的教学/基础算法身份。

严格禁止：

```text
OpenMP
多线程
手写 SIMD / AVX
intrinsics
Kahan / Neumaier compensated summation
pairwise/tree CPU reduction
loop blocking search
unroll search
编译 flag tuning
不同 N 使用不同 CPU 实现
```

普通 Release 编译器优化与既有工程默认 optimization flags 可以保留，但不得为本轮额外搜索。

## 5.2 CPU timed region

```text
host-resident input
→ complete serial FP32 Reduce
→ host FP32 scalar
```

计时之外：

```text
allocation
input generation
cache eviction
correctness
result logging
```

必须保证输出被真实消费，禁止 dead-code elimination。

## 5.3 CPU protocol

保持 G/index1 已使用的 CPU formal protocol：

```text
Core-11
9 independent rounds
100 reductions / state / round
randomized N order
high-resolution monotonic host timer
best-effort 64 MiB cache eviction outside timed region
same input generation / seed semantics as accepted final benchmark
```

除 accumulator datatype 外，尽量复用现有 G/index1 CPU harness 与测量逻辑。

不得为了让 FP32 CPU 更快而改变 cache policy、timer、round 数或输入。

## 5.4 Tiny-N timing

优先复用 G/index1 已验证的计时方法。

若现有 host timer 对亚微秒 single-call 存在 quantization 问题，允许使用自动决定的 measurement-only batching，但必须：

- batching logic 在看到 winner 前固定；
- 保留 K；
- 报告 amortized per-call time；
- 不改变 Reduce 算法；
- 不把 batching 本身视为优化；
- 若 batching 与 cold-cache 语义冲突，优先保持现有 G/index1 validated method，不自行更换语义。

---

# 6. Correctness — HARD GATE

CPU C0-FP32 必须按 Primary FP32 SUM V1 的 correctness 要求验证：

```text
rtol = 1e-5
atol = 1e-4
```

correctness 不计入 timed region。

## 6.1 Important rule

如果纯串行 FP32 accumulation 在某个 N 上无法通过 frozen correctness：

```text
该 N 的 C0-FP32 = INCORRECT
不得进入 winner map
不得通过更换输入、放宽 tolerance、Kahan、pairwise reduction 或其他算法修改“救回来”
```

这是本轮最重要的语义收口规则。

允许保留旧 C0 FP64 数据作为：

```text
historical / educational CPU reference
```

但它不能继续作为 Primary FP32 SUM V1 最终 selector winner evidence。

---

# 7. Phase C — Rebuild Final Cross-Backend Ranking

合并：

```text
fresh C0-FP32
+
accepted G/index1 G0–G9 evidence
+
accepted G/index1/B(index10) CUB evidence
```

重新生成 Core-11 per-N candidate ranking。

## 7.1 Selection rule

```text
FinalWinner(N) = fastest correct valid candidate under frozen evidence
```

candidate至少包括：

```text
CPU C0-FP32
G0–G9
CUB Default
Best Single Global Tuned CUB
Workload-Aware Tuned CUB V4
```

不得使用旧 C0-FP64 继续竞争 Primary winner。

## 7.2 Cross-backend near-tie handling

本轮**禁止新增 GPU/CUB rerun**。

若新的 C0-FP32 与当前 accepted GPU winner 在某 N 的差距：

```text
<= 5%
```

则标记：

```text
AMBIGUOUS_CROSS_BACKEND
```

并采用保守 fallback：

```text
CUB Default
```

同时在表格中保留 CPU 接近的事实。

不得因为 CPU closure 出现 near-tie 又开启新的 GPU benchmark。

## 7.3 Expected but not pre-assumed

旧结果为：

```text
256/1024/4096 -> CPU
262144 -> CUB V4
others -> CUB Default
```

本轮不得预写新 winner map。

CPU FP32 closure 后：

- 若 map 不变，则正式冻结；
- 若 CPU winner 数增加/减少，按新数据更新；
- 若 CPU FP32 correctness 失败导致 branch 消失，必须如实更新；
- 不得为了保持旧 headline 而保留旧 C0-FP64 winner。

---

# 8. Phase D — Freeze Final Selector + Metrics

根据新 winner map 重新生成真实 exact-N selector configuration / artifact。

要求：

```text
known Core N -> final frozen winner
unknown/unconfirmed N -> CUB Default
```

至少重新完成：

```text
branch identity audit
expected implementation == actual implementation
unknown N=257 fallback PASS
```

不要求重新 benchmark GPU performance。

重新计算：

```text
Final Selector vs CUB Default Core-11 GM
Final Selector vs CUB V4 Core-11 GM
max per-N speedup vs CUB Default
CPU winner count
classic GPU winner count
CUB winner count
```

如果 selector 包含 CPU branch，aggregate 继续命名：

```text
resident-input cross-backend aggregate
```

禁止简称为“GPU speedup”。

---

# 9. Phase E — Defense Figure/Table Production

只有在 Phase B–D 完成、最终数据冻结后，才能生成答辩图表。

执行规范：

```text
READ images.md
→ resolve every requested figure/table against frozen final data
→ generate artifacts
→ validate labels/numbers/source consistency
```

所有**具体图与表**以 `images.md` 为唯一展示规范。

本 decision 只规定以下通用底线：

1. 性能数字必须来自 canonical / final derived data，禁止手工编造；
2. old C0-FP64 timing 不得冒充 final Primary CPU result；
3. 若图中展示旧历史 C0，必须显式标为 historical/educational FP64-accumulator reference；
4. fresh / historical / derived evidence 若同图出现，图注必须区分；
5. resident-input semantics / transfer excluded 在涉及 CPU-vs-GPU 的主图中必须可见；
6. speedup 定义与分子/分母方向必须一致；
7. 图表中的最终数字必须与 `metrics.json` / final CSV 自动交叉校验；
8. 不得为了视觉效果隐藏 regression、fallback、ambiguity 或 correctness failure；
9. 可以为答辩可读性做视觉简化，但不能改变数据语义；
10. 图表生成本身不得触发新的 benchmark。

---

# 10. Documentation update

本轮只允许做最终状态增量更新。

若 C0-FP32 closure 改变最终 winner map / GM，需要同步更新：

```text
docs/研究方向.md
docs/GPU_Reduce_统一评估框架设计思路.md
docs/GPU_Reduce_工程框架设计.md
docs/GPU_Reduce_多阶段实验与决策工作流.md
```

至少明确：

1. 旧 G/index1 CPU C0 使用 FP64 accumulator，是历史 provisional cross-backend finalization；
2. F/index3 使用严格 FP32 accumulator完成 Primary V1 语义收口；
3. 最终 selector / GM 以 F/index3 为最高优先级；
4. G0–G9 unified NVBench conclusion 保持不变，除非本轮数据处理发现 provenance bug；
5. performance experimentation 已最终关闭。

若 map/GM 不变，也应写明：

> CPU FP32 semantic closure confirmed the same final branch structure.

---

# 11. Build / Run budget

允许：

```text
CPU benchmark build <= 1
selector/config regeneration <= 1
presentation artifact generation as required by images.md
```

禁止：

```text
GPU benchmark build
GPU benchmark run
CUB rebuild
CUB rerun
CUB tuning
classic G0–G9 rerun
NCU
External SOTA
Specialized kernel
new workload
new CPU optimization
```

如果纯数据分析/绘图需要 Python 脚本，可以新增或修改分析脚本，不计为性能实验。

---

# 12. Canonical evidence

新 CPU raw evidence append-only 保存到：

```text
results/experiments/<new_experiment_id>/
```

至少保留：

```text
resolved manifest
CPU binary hash
build log
round-level timings
correctness records
cache-eviction method
timer metadata
input/seed provenance
derived analysis
selector identity audit
```

不得覆盖 G/index1 raw evidence。

---

# 13. Compact result deliverables

`experiments/F_final_validation/index3/result/` 至少交付：

```text
summary.md
metrics.json
cpu_fp32_results.csv
final_cross_backend_results.csv
final_winner_map.csv
```

以及：

```text
images.md 要求生成的全部最终图/表文件
```

如果 `images.md` 规定额外子目录，可按其要求组织。

网页端 handoff 不要塞 raw sample、telemetry、build log。

---

# 14. summary.md 必须直接回答

1. CPU C0 是否已经从 FP64 accumulator 改为严格 FP32 accumulator？
2. Core-11 C0-FP32 correctness 是否全部通过？若不是，哪些 N 失败？
3. CPU Core-11 是否按 9×100、host-resident、cache-eviction protocol 完成？
4. 本轮是否运行或重编译任何 GPU/CUB？答案应明确。
5. CPU FP32 closure 后，最终 CPU winner 是哪些 N？
6. classic GPU winner 是否仍为 0？如果变化，只能因为重新分析/eligibility变化，而非新 benchmark。
7. 最终 CUB winner 是哪些 N？
8. Final Selector vs CUB Default GM 是多少？
9. Final Selector vs CUB V4 GM 是多少？
10. 最大 workload-specific gain 是多少、发生在哪里？
11. 与 G/index1 相比，winner map / aggregate 是否发生变化？为什么？
12. resident-input / transfer-excluded limitation 是什么？
13. `images.md` 中要求的答辩图表是否全部生成并通过数字一致性检查？
14. 项目 performance experiment 是否可以最终冻结？应回答 `YES`，除非出现真实 blocker / correctness failure 使 final result无法定义。

---

# 15. metrics.json minimum schema

至少：

```json
{
  "stage": "F_final_validation/index3",
  "status": "...",
  "objective": "CPU_FP32_SEMANTIC_CLOSURE_AND_DEFENSE_ARTIFACT_FREEZE",

  "core11": [
    256, 1024, 4096, 16384, 65536, 262144,
    1048576, 4194304, 16777216, 67108864, 268435456
  ],

  "cpu_final_candidate": {
    "name": "C0-FP32",
    "input": "FP32",
    "accumulator": "FP32",
    "output": "FP32",
    "resident_input": "host",
    "rounds": 9,
    "samples_per_round": 100,
    "cache_policy": "best_effort_64MiB_eviction_outside_timer"
  },

  "cpu_correctness_failed_N": [],
  "cpu_winner_N": [],

  "gpu_evidence_reused": true,
  "gpu_fresh_benchmark_count": 0,
  "cub_fresh_benchmark_count": 0,
  "cub_new_binaries_built": 0,
  "cub_policy_search_runs": 0,
  "classic_gpu_fresh_benchmark_count": 0,

  "previous_g_index1_selector_vs_cub_default_gm": 1.778504270573638,
  "previous_g_index1_selector_vs_cub_v4_gm": 1.7665242062509856,

  "final_winner_map": [],
  "winner_counts": {
    "CPU": 0,
    "classic_GPU": 0,
    "CUB": 0
  },

  "final_selector_vs_cub_default_gm": null,
  "final_selector_vs_cub_v4_gm": null,
  "max_workload_specific_speedup_vs_cub_default": null,

  "resident_input_limitation": "CPU host-resident and GPU device-resident; H2D/D2H excluded.",

  "images_spec_path": "experiments/F_final_validation/index3/images.md",
  "images_spec_status": "...",
  "generated_defense_artifacts": [],

  "performance_experiment_state": "COMPLETE_AND_FROZEN",
  "recommended_next_action": "PPT_REPORT_AND_DEFENSE_PREPARATION"
}
```

可增加必要字段。

---

# 16. Acceptance Criteria

本轮 PASS 至少满足：

## A. CPU semantic closure

- C0-FP32 使用 FP32 input / accumulator / output；
- Core-11 完成正式 CPU measurement；
- correctness按 frozen Primary V1 gate判定；
- 不通过 correctness 的 N 不进入 selector。

## B. Evidence economy

- G0–G9 不重跑；
- CUB 不重跑；
- CUB 不重编；
- 无新 tuning/search；
- 所有 GPU数据来自已核验 canonical evidence。

## C. Final winner map

- Core-11 每个 N 有 final winner 或明确 ambiguity/fallback；
- old C0-FP64 不再作为 Primary winner candidate；
- unknown N fallback CUB Default。

## D. Final metrics

必须得到新的：

```text
Final Selector vs CUB Default GM
Final Selector vs CUB V4 GM
max workload-specific gain
winner counts
```

并明确与 G/index1 是否变化。

## E. Defense artifacts

若 `images.md` 存在：

- 所有要求图/表完成；
- 数字与 final CSV / metrics 自动一致；
- 无旧 CPU 数据误用；
- 无未标注的跨协议/跨 resident semantics 混淆。

若 `images.md` 缺失：

- CPU closure 可以 PASS；
- Defense artifact subtask 必须显式 BLOCKED，不得自行生成猜测版图表。

## F. Final stop

完成后必须：

```text
CPU/GPU performance experimentation = FINAL CLOSED
CUB search = CLOSED
Classic benchmark = CLOSED
Stage C = CLOSED
D/E = NOT ENTERED
Next = PPT / report / defense
```

不得自行创建下一 performance index。

---

# 17. Final interpretation rules

如果 FP32 CPU 仍在 tiny-N 获胜：

> 在严格 Primary FP32 SUM V1 语义下，resident-input tiny Reduce 的最优 backend 可以是 CPU Serial；随着 N 增大，CUB GPU 路径接管优势。

如果 FP32 CPU winner 数减少：

> 旧 G/index1 的 FP64-accumulator CPU reference 在性能上提供了 discovery signal；严格 FP32 accumulator closure 后，以本轮新 map 为最终结论。

如果 FP32 CPU correctness 在某些大 N 失败：

> 纯 serial FP32 accumulation 在冻结 tolerance 下不具备该 workload 的 Primary candidate资格；不得通过改变算法或 tolerance 保留 winner。

如果最终 map 与 G/index1 完全一致：

> F/index3 关闭了最后的 accumulator-semantic discrepancy，并确认原 backend/algorithm-aware selector 主结论在严格 FP32 Primary V1 下成立。

---

# 18. Final narrative target

若本轮数据支持，答辩最终主线可冻结为：

> **从 CPU 串行 Reduce 到经典 GPU 并行优化，再到 NVIDIA CUB 的工业级实现，我们首先复现并验证 Reduce 的典型优化演进；随后针对 RTX 4060 Laptop + Core-11 对 CUB 进行 Official / Extended / Workload-Aware / Pass-Aware policy optimization。最终，在严格 FP32 SUM 语义下进一步比较 host-resident CPU Serial 与 device-resident GPU Reduce，发现 tiny-N 的最佳路径仍可能是 CPU，而更大 workload 由 CUB 接管，因此最终优化对象不再只是某一个 kernel，而是 exact-N Backend/Algorithm-Aware Reduce Selection。所有跨 backend 主结果仅统计 resident-input Reduce compute time，不包含 H2D/D2H。**

本轮完成后，实验结果与答辩图表全部冻结。
