# B_strong_cub/index1 — Official-Space Full Search Decision

## 0. 本轮决策

**决策：关闭 Stage A / P2，正式进入 `experiments/B_strong_cub/index1`。**

本轮执行：

> **CUB Official-Space Full Search：完整覆盖 pinned CCCL 当前 SUM official nominal space 的 1044 个 policy，并建立可供下一轮 Extended-Space 设计使用的完整性能面、官方兼容 score、Project Global Score 与 regime-aware shortlist。**

不再增加 `A_pilot/index4`。

P2 已经完成它的职责：证明 official tuner 路径可用、成本可接受、resume 行为已知、完整 Core A/A 已补齐、small-N 下探边界已有初步证据。P2 的两次 exploratory ranking 不稳定，因此 **不得把 P2 sampled policy 当 winner**；但这种不稳定并不构成继续 Pilot 的理由，而是说明 Stage B 必须完整覆盖搜索空间，并只对有竞争力的候选做额外独立 pass。

本轮完成后必须停止，等待网页端 GPT 决定是否进入 `B_strong_cub/index2`（Extended-Space）。

---

# 1. 上一轮正式验收结论

## 1.1 `A_pilot/index3` 状态

`A_pilot/index3`：**PASS，Stage A 关闭。**

已满足进入 Stage B 的关键条件：

- Adaptive Thermal Protocol V2 已真实触发，70 s ready；
- Core Set 所缺 7 个 N 的 A/A calibration 已补齐，因此完整 11-point Core 已有 empirical calibration；
- FP32 correctness V1 继续通过：
  - `rtol = 1e-5`
  - `atol = 1e-4`
- 24 个 official-space stratified candidates 已真实执行；
- 12 个 targeted small-N policies 已真实执行；
- pinned CCCL official tuner 的 compile/run/cache/resume 路径已真实验证；
- nominal 1044 variants 的工程成本已得到实测估算；
- `third_party/cccl` 保持 pinned + clean；
- 无 blocker；
- 未越权进入 Stage B。

## 1.2 P2 能够正式支持的结论

### A. full 1044 的工程成本不再是 blocker

P2 对官方四 workload native 路径估算：

- optimistic：约 6.05 h；
- central：约 6.29 h；
- conservative：约 7.81 h。

本轮使用完整 Core 11 点并增加 shortlist 的第二独立 pass，实际 wall time 可能高于上述 P2 estimate，但 compile 仍是主要成本。

因此：

> **没有必要为了节省几个小时而把 Official-Space 永久降级成 staged-only search。**

本轮直接完整覆盖 1044。

### B. 必须使用 project-side resume manifest，不能裸重启 upstream brute-force

P2 已证明：

- DB 会跳过已完成 benchmark measurement；
- 但裸 upstream restart 仍会先重编译已完成 variant；
- 完成 variant 的重复编译约 17 s/variant。

因此本轮冻结：

> **在 build 前先查 completion ledger / DB，只有 pending exact label 才允许进入 build。**

不允许依赖“upstream 自己会 resume”而重复编译全部已完成 policy。

### C. 64 variants/shard 合理，正式采用

本轮固定：

```text
shard_size = 64
```

1044 个 policy 约为：

```text
16 × 64 + 20
```

共 17 shards。

candidate 必须先由一个固定 seed 打乱后再分 shard，禁止按 TPB/IPT/Vec 排序后连续切 shard，避免时间/thermal drift 与 policy 参数产生系统性相关。

### D. P2 ranking 不能选 winner

P2 official subset：

- 两遍 top-3 set 不同；
- small-N probe 两遍 top-3 set 也不同。

因此：

- P2 candidate 不升级为 Official Tuned；
- 本轮 discovery 也不因为单次 entropy ranking 就宣布最终 winner；
- 本轮目标是完整性能面 + robust shortlist，而不是 Final Strong CUB。

### E. small-N 结论仅冻结为后续 search-boundary guidance

P2 支持：

- TPB 重点：`128, 256`；
- TPB `64`：保留为 single-tile boundary diagnostic，不作为当前 tied official-space 主区域；
- IPT 后续 targeted single-tile 必须保留：
  - `2, 4, 8, 16`
- `Vec=1` 后续 Extended / single-tile search 必须保留；
- requested Vec != confirmed effective vector instruction path。

这些结论用于 **下一轮 Extended / Pass-Aware 设计**，本轮 Official-Space 不越界加入这些非 official policy。

---

# 2. 本轮研究问题

本轮只回答：

1. pinned CCCL 当前 official SUM nominal 1044-space 在目标机器上的完整性能分布是什么？
2. 以固定 11-point Core Set 计算时，哪些 official policies 在 `ProjectGlobalScore` 上最有竞争力？
3. 以 official 4 anchors 按 NVIDIA 当前 scoring semantics 计算时，ranking 与 ProjectGlobalScore 的关系如何？
4. small / medium / large size buckets 的 best-observed region 是否不同？
5. top policies 在 TPB / IPT / Vec 上是否出现明确的：
   - interior concentration；
   - boundary hit；
   - 多峰结构；
6. 哪些 candidates 应进入下一轮 Extended-Space 的 seed/frontier？
7. P2 观察到的 ranking instability 在真正 top candidate pool 中有多严重？

本轮 **不回答**：

- 最终 Strong CUB 是谁；
- Extended-Space winner；
- Pass-Aware winner；
- CUB weak regime；
- structural weakness；
- External SOTA；
- Specialized Kernel。

---

# 3. 本轮冻结的实验语义与协议

## 3.1 Primary semantics

继续使用已冻结的 Primary FP32 SUM V1：

```text
FP32 input
FP32 accumulator/output
SUM
1D contiguous
device-resident input
device-resident scalar output
cub::DeviceReduce::Reduce
cuda::std::plus<>
init = 0.0f
run_to_run-compatible semantics
```

不得改变。

## 3.2 Correctness

继续冻结：

```text
rtol = 1e-5
atol = 1e-4
```

任何候选若 correctness fail：

- 标记 `INCORRECT`；
- 保留证据；
- 从 performance ranking 排除；
- 不允许自动放宽 tolerance。

## 3.3 Discovery measurement protocol

创建版本化 protocol，例如：

```text
tuning_entropy_v2
```

至少显式记录：

```text
NVBench stopping criterion = entropy
no_batch
throttle_threshold = 0
thermal_validity = Adaptive Thermal Protocol V2
```

说明：

P2 已发现 pinned NVBench 默认 75% clock filter 会对 sub-5 us tiny kernel 产生错误 throttle 判断，因此 discovery 阶段允许 `--throttle-threshold 0`。

但必须满足：

- 这是 **Discovery Protocol** 的显式版本化组成部分；
- 不能作为临时隐藏 CLI override；
- thermal/environment validity 由 Adaptive Thermal Protocol V2 + telemetry 独立负责；
- 本 decision **不修改** `final_cold_v2` 的 100×9 Final Confirmation 规则；
- 若之后 Final Confirmation 也需要改变 throttle handling，必须由新的 decision 单独授权。

## 3.4 Thermal

继续使用 Adaptive Thermal Protocol V2。

每个 performance shard：

1. 所有可预编译 candidate 先完成 compile；
2. performance measurement 前执行 Thermal V2；
3. ready 后再开始 benchmark；
4. performance 期间保留连续 telemetry；
5. 若出现持续 30 s 明显不满足 V2 稳定窗口的状态：
   - 暂停该 shard 的后续 performance；
   - 重新 precondition；
   - 已受影响 measurement 标为 `INVALID_ENVIRONMENT` 并重跑；
6. compile 与 performance 不得交错成：
   - compile 一个；
   - measure 一个；
   - compile 下一个；
   - measure 下一个。

P2 已证明单 variant compile 约 17 s，因此必须避免 compile gap 持续改变 GPU 工作点。

---

# 4. Official 1044 candidate manifest

## 4.1 Search space

必须从 pinned CCCL 当前 official SUM search definition 生成，而不是手写 1044 个 label。

预期 nominal space：

```text
TPB = 128..1024 step 32
IPT = 7..24 step 1
Vec = {2, 4}

Algorithm = WARP_REDUCTIONS
Load = LOAD_DEFAULT
multi_tile == single_tile
```

预期：

```text
29 × 18 × 2 = 1044
```

启动 full run 前必须验证：

```text
generated_candidate_count == 1044
```

并保存：

- pinned CCCL commit；
- search definition source/path；
- canonical candidate manifest hash；
- exact variant labels。

若实际 pinned source 生成数量不是 1044：

> **停止。不得为了匹配文档数字手工补/删候选。**

报告真实 upstream space，等待网页端 GPT。

## 4.2 Shard manifest

用固定 random seed 对 1044 candidate labels 做一次 deterministic shuffle，然后：

```text
shard_size = 64
```

得到 17 个 shard。

必须保存：

- shuffle seed；
- candidate → shard mapping；
- shard order；
- per-shard completion state。

resume 时必须沿用同一 manifest，不重新洗牌。

---

# 5. Build / binary-cache / resume 机制

## 5.1 优先使用 pinned upstream 原生能力

优先顺序：

1. pinned CCCL official/exact-variant capability；
2. 项目侧只做 orchestration、pending detection、binary snapshot/cache；
3. 不复制 official search semantics；
4. 不 patch `third_party/cccl`。

## 5.2 Compile-before-measure

每个 shard 的标准流程：

```text
pending labels
    ↓
build exact variants
    ↓
保存 shard 内可运行 binary snapshot/cache
    ↓
correctness
    ↓
Thermal V2
    ↓
performance
    ↓
ingest canonical evidence
    ↓
确认 measurement durable
    ↓
允许清理临时 binary snapshot
```

binary snapshot 可以是 temporary working artifact，不要求作为长期 canonical evidence 全量保留。

但必须保证：

- 同一 shard 的 performance 阶段不需要重新编译 candidate；
- 中途崩溃时，若 snapshot 仍存在，可直接继续 pending measurement；
- completed candidate 在下一次启动时 build 前就被 skip。

如果当前 exact-variant upstream build 产物无法安全 snapshot/replay：

- 允许在项目侧做最小 build integration；
- 不允许修改 CUB policy/search semantics；
- 若仍不能实现 compile/measure separation，则停止并报告 blocker，不得悄悄退回 compile→measure 交错模式。

## 5.3 Timeout

冻结：

```text
compile timeout / exact variant = 180 s
benchmark timeout / candidate pass = 180 s
```

若某 candidate 超时：

- 记录完整 stdout/stderr；
- 允许一次干净 retry；
- retry 仍失败则标记失败；
- 不静默删除。

---

# 6. 本轮必须运行的实验

## 6.1 Preflight cross-path validation

目的：

> 防止 full 1044 跑完后才发现 project benchmark path 与 pinned native exact-policy path 的 scientific semantics 不一致。

如果完整 Core 11 能直接通过 pinned official exact-variant path运行，则优先直接使用，无需额外 project/native timing equivalence test。

如果必须使用 project-side public-policy adapter承担 11-point Core：

至少选 3 个 exact official policies：

```text
低边界 representative
中部 representative
高边界 representative
```

在 official anchors：

```text
2^16, 2^20, 2^24, 2^28
```

上做 native path vs project path 的一致性验证。

必须确认：

- requested/resolved policy 一致；
- CUB semantics 一致；
- correctness 一致；
- timed region 一致；
- 时间结果没有明显系统性偏移。

这里不是要证明 bitwise identical timing；目的是排除 adapter scope/temporary allocation/额外同步等错误。

若出现明显系统性差异：

> 停止 full 1044，先修 adapter，不允许带着已知 scope mismatch 跑完整搜索。

## 6.2 Full official-space exhaustive coverage

对全部 1044 candidates 跑：

### Core Tuning Set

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

共 11 点。

说明：

- Official anchors 已包含在 Core 中，不另重复；
- 不为 1044 全体额外跑 4095/4097 或 candidate-specific threshold±1；
- candidate-specific stress/boundary 只留给后续 shortlist/finalist 阶段。

### Discovery pass

所有 1044 candidate 至少完成：

```text
1 个完整 independent discovery pass
```

每个 candidate 内部仍由 NVBench entropy stopping criterion 采样。

performance order：

- shard 内 candidate 顺序随机化；
- candidate 内 workload 顺序随机化；
- 保存 seed；
- CUB Default 作为 shard-level reference anchor。

## 6.3 CUB Default reference anchor

每个 shard 的 performance pass 至少在：

```text
shard start
shard end
```

各运行一次完整 11-point CUB Default reference。

用途：

- 计算 candidate speedup；
- 检查该 shard 内明显 temporal drift；
- 不把跨数小时的一次单独 Default measurement 当作所有 1044 candidate 的唯一分母。

若 start/end Default 在某 N 上出现超出该 N empirical A/A calibration 的明显矛盾：

- 该 shard 标记需要环境审查；
- 不直接将其 candidate ranking 写入最终 aggregate；
- 重新 Thermal V2 后重跑受影响 shard performance；
- 不需要重编译 candidate，只要 binary snapshot 仍可用。

---

# 7. Scoring 与完整性能面

## 7.1 Project Global Score

对所有成功、correct candidate 计算：

```text
speedup(N) = T_Default(N) / T_candidate(N)
```

```text
ProjectGlobalScore
= GM(speedup(N))
  for N in 11-point Core Set
```

Core 11 点等权。

不得因为 large N 运行时间更长而提高权重。

## 7.2 NVIDIA-compatible score

对 official 4 anchors：

```text
2^16
2^20
2^24
2^28
```

按 pinned CCCL 当前 native scoring semantics 计算并单独记录：

```text
score_nvidia_native
```

必须与：

```text
score_project_global
```

分开命名。

若 score 是根据 exact-policy measurement 重建，而不是直接由 upstream search.py 输出：

- 字段中明确标记 `reconstructed_from_exact_measurements = true`；
- scoring formula 必须与 pinned upstream 版本一致；
- 不允许混称成“upstream search.py 已直接跑出的结果”。

## 7.3 Fixed size-bucket diagnostics

为了决定 Extended-Space 区域，固定三个 size bucket：

### Small

```text
2^8
2^10
2^12
2^14
```

### Medium

```text
2^16
2^18
2^20
2^22
```

### Large

```text
2^24
2^26
2^28
```

分别计算 equal-weight GM speedup。

这些只是 fixed workload-size diagnostics，不等同于“真实 single-tile / multi-tile execution classification”。

禁止根据每个 candidate 自己的 threshold 动态改变 bucket 后再比较 aggregate。

---

# 8. 第二独立 pass：只对 competitive pool 执行

P2 已证明 top ranking 有独立 pass instability。

因此 full 1044 的第一 pass 完成后，不直接按一次 entropy ranking 生成下一阶段 region。

构造 deterministic `competitive_pool`：

```text
A. ProjectGlobalScore Top 32
B. Small bucket Top 12
C. Medium bucket Top 12
D. Large bucket Top 12
E. 每个 Core N 的 per-N Top 5
F. 所有 first-pass ProjectGlobalScore 距 first-pass leader <= 1.0% 的 candidate
```

全部去重。

若 F 导致 pool 非常大：

- 不裁剪 A–E；
- F 最多保留按 ProjectGlobalScore 排序的前 256 个候选；
- summary 中报告原始 `within_1pct_count` 和实际 pool size。

对 `competitive_pool`：

1. 使用新的 independent random seed；
2. 再跑完整 11-point Core；
3. 使用同一 `tuning_entropy_v2`；
4. 重新 Thermal V2；
5. 与 first pass 分开保存。

不对全部 1044 机械做第二 pass。

## 8.1 competitive pool 的排名稳定性指标

至少输出：

- Spearman rank correlation；
- Kendall tau（若当前分析依赖已有支持，否则至少一个 rank correlation）；
- Top-5 Jaccard；
- Top-10 Jaccard；
- Top-20 Jaccard；
- top candidates 的 pass1/pass2 score delta；
- aggregate two-pass ranking。

aggregate 以 independent pass 为单位在 log-space 聚合，不把 NVBench state 内 samples 当 independent rounds。

---

# 9. 本轮只能形成的 candidate 结论

本轮完成后可以称：

```text
Official-Space Discovery Leader
Official-Space Competitive Pool
Official-Space Best Observed per Regime
Official-Space Best Observed per N
```

不得称：

```text
Final Strong CUB
Global Optimal CUB
Theoretical Best CUB
Structural Weakness Proven
```

即使某 candidate 在两遍都第一，也只是在当前 Official-Space + Discovery Protocol 下的 best observed candidate。

最终 Strong CUB 仍需 Extended + Pass-Aware + final paired confirmation。

---

# 10. Search-space shape / boundary analysis

对完整 1044 ranking，必须输出 compact aggregate：

## 10.1 Score distribution

至少：

- min；
- p1；
- p5；
- p10；
- median；
- p90；
- p95；
- p99；
- max；
- Default-relative win/loss count。

## 10.2 Parameter concentration

对：

```text
Top 1%
Top 5%
Top 10%
```

统计：

- TPB frequency；
- IPT frequency；
- Vec frequency；
- TPB×IPT product distribution。

## 10.3 Boundary hits

重点检查：

```text
TPB = 128
TPB = 1024
IPT = 7
IPT = 24
Vec = 2 / 4
```

分别在：

- Global；
- Small；
- Medium；
- Large；

top candidates 中的出现频率。

目的：

> 为下一轮 Extended-Space 决定“往哪里扩”提供数据，而不是现在机械扩边界。

## 10.4 Per-N Oracle within Official-Space

对 11 个 Core N 记录：

```text
best observed official-space candidate
best time
speedup vs CUB Default
```

只称：

> **Official-Space Per-N Oracle Diagnostic**

不是 deployable baseline。

---

# 11. P1 A/A calibration 在本轮的使用方式

完整 11 Core 已有 A/A calibration。

本轮 discovery ranking：

- 允许使用 entropy timing 做全空间筛选；
- 不要求 1044 candidates 全部走 100×9。

但对 summary 中任何“明显快/明显慢”的描述：

- 必须参考该 N 已有 AAEnvelope；
- exact `[1,1]` 的 tiny-N calibration 不得解释成真实 noise = 0；
- 如果差异只是离散 timer/tiny-kernel 小台阶且没有 independent-pass 支持，写 `AMBG/UNRESOLVED`，不要过度解释。

本轮不修改 P1 的 frozen classification rule。

---

# 12. 文档同步 closure

本轮开始时先检查 repo 当前 docs。

本次网页端拿到的来源快照仍可见若干旧表述，例如：

- P1 参数仍写“待 Pilot 拍板”；
- workflow 仍存在旧的“大 result package”建议；
- engineering doc 已采用 compact handoff，文档之间可能存在版本不同步。

因此：

### 如果 repo 当前 docs 已在 P2 中正确更新

只验证，不重复改写。

### 如果 repo 当前 docs 仍保留旧状态

按已拍板事实做最小同步：

1. `GPU_Reduce_统一评估框架设计思路.md`
   - Thermal V2；
   - per-N/regime A/A envelope 方法；
   - `100 samples + 9→15 adaptive rounds`；
   - FP32 `rtol=1e-5, atol=1e-4`；
   - Stage A/P2 已关闭；
   - P2 frozen search-engineering conclusions。

2. `GPU_Reduce_多阶段实验与决策工作流.md`
   - stage handoff 默认：
     ```text
     summary.md
     metrics.json
     issues.md # only if blocker
     ```
   - 不再要求每轮把 environment/tree/git_status/artifact_index 等常规副产物复制到 handoff；
   - canonical evidence 继续完整保留在 `results/`。

3. `GPU_Reduce_工程框架设计.md`
   - 与上述 compact handoff 规范一致；
   - official full-search resume manifest / shard orchestration 的新增能力仅记录为工程事实，不重写全文件。

不要为了“文档更新”大改研究主线。

---

# 13. 本轮 result / handoff 规范

默认只交付：

```text
result/
├── summary.md
├── metrics.json
└── issues.md       # only if important blocker/partial
```

`metrics.json` 仍尽量控制在约 100 KiB。

完整 1044 行 ranking 不默认塞进 handoff JSON。

canonical evidence 中必须保存：

```text
full_official_ranking.csv/json
candidate_manifest
shard_manifest
per-pass measurements
telemetry
build/run logs
DB/cache state
resolved configs
```

面向网页端的 compact metrics 只保留：

- distribution；
- top candidates；
- competitive_pool；
- per-regime top；
- per-N oracle；
- boundary statistics；
- rank stability；
- failure summary；
- canonical path。

如果网页端真正需要看一张候选表，可额外交付：

```text
decision_frontier.csv
```

但只包含 competitive/frontier union，不上传 1044×大量字段的大表。

---

# 14. `metrics.json` 至少包含

```text
status
blockers

protocol
  official_space_count
  candidate_manifest_hash
  shard_size
  shard_count
  discovery_protocol_version
  thermal_protocol_version
  correctness

completion
  compiled
  correct
  pass1_valid
  competitive_pool_size
  pass2_valid
  failed_labels
  invalid_environment_retries

cost
  actual_total_wall_time
  compile_wall_time
  benchmark_wall_time
  thermal_wall_time
  resume_savings
  storage_peak

score_distribution
  project_global
  nvidia_native

top_global
  pass1_top
  two_pass_competitive_top

regime_rankings
  small
  medium
  large

per_n_oracle

ranking_stability
  spearman_or_kendall
  top5_jaccard
  top10_jaccard
  top20_jaccard
  pass_score_deltas

parameter_concentration
  top1pct
  top5pct
  top10pct

boundary_hits

stage_b_index2_inputs
  competitive_pool
  promising_tpb_region
  promising_ipt_region
  vec_findings
  score_disagreement_native_vs_project
  suggested_extended_seeds

third_party_cccl
  commit
  dirty
```

---

# 15. 异常与 blocker 处理

## 15.1 Candidate count != 1044

立即停止 full search。

不要修 upstream，不要手工凑数。

## 15.2 Cross-path semantics mismatch

若 native/project adapter 出现：

- extra allocation in timed region；
- extra sync；
- policy mismatch；
- correctness mismatch；
- 明显系统性 timing scope difference；

先修项目侧 adapter。

无法修复则 `BLOCKED`，不跑 full 1044。

## 15.3 Thermal V2 180 s 不 ready

与 P2 相同：

- `INVALID_ENVIRONMENT`；
- 保留 raw evidence；
- 不继续产生 policy ranking；
- 可保留已完成 compile；
- 等下一轮 decision。

## 15.4 单个 official candidate build/run failure

允许一次 retry。

若仍失败：

- 记录 label / policy / error；
- 其他 shard 可以继续，前提是失败不是系统性；
- 最终本轮状态不得写 full `PASS`；
- 写 `PARTIAL`，由网页端决定是否补失败项。

若同类错误连续出现或 failure rate 明显上升：

> 提前停止，避免浪费数小时。

## 15.5 Resume 后重复 canonical measurement

视为工程 bug。

必须先修 resume/dedup，再继续。

不能用后处理“随便删重复行”掩盖。

## 15.6 competitive_pool 第二 pass ranking 仍明显不稳定

不要自动升级到 9 rounds 全 pool。

只报告：

- instability magnitude；
- affected candidates/regimes；
- score gap。

是否需要 100×9 finalist confirmation，由下一轮网页端 GPT 决定。

---

# 16. 明确禁止做的事情

本轮禁止：

1. 创建或执行 `B_strong_cub/index2`；
2. 加入非 official-space policy 进入 1044 ranking；
3. 把 `Vec=1` 混入 Official-Space；
4. 把 `LOAD_LDG` 当 official candidate；它只可作为 CUB Default baseline 的 resolved behavior；
5. Extended-Space search；
6. Pass-Aware search；
7. candidate-specific threshold±1 大矩阵；
8. 100×9 跑全部 1044；
9. 宣布 Final Strong CUB；
10. weak-regime detection；
11. Nsight Compute；
12. External SOTA 搜索；
13. Specialized Kernel；
14. 修改 `third_party/cccl`；
15. 自动放宽 correctness；
16. 因一次 pass 第一名就缩小后续研究主线；
17. 为交付完整性制造大量无决策价值附件。

---

# 17. 本轮验收标准

本轮写 `PASS` 至少要求：

1. pinned upstream 生成的 official candidate manifest == 1044；
2. 所有 1044 candidate 均完成至少一个 valid Core-11 discovery pass；
3. 所有进入 ranking 的 candidate correctness 通过；
4. full search 期间 environment 有效；
5. full ranking 可从 canonical evidence 重建；
6. ProjectGlobalScore 与 NVIDIA-compatible score 分开记录；
7. fixed small/medium/large ranking 已生成；
8. competitive_pool 按本 decision 的 deterministic rule 构造；
9. competitive_pool 完成第二 independent pass；
10. ranking stability 指标已生成；
11. resume 真正做到 completed label build 前跳过；
12. `third_party/cccl` 最终 clean；
13. handoff compact；
14. 未进入 Extended/Pass-Aware。

若 1044 中存在未解决 build/run failure：

- 本轮为 `PARTIAL`；
- 不得为了“按时 PASS”静默删掉失败 candidate。

---

# 18. 本轮完成后需要网页端 GPT 拍板的问题

`summary.md` 最后明确回答并把证据准备好：

1. 是否进入 `B_strong_cub/index2 — Extended-Space`；
2. Extended-Space 的 TPB candidate region；
3. Extended-Space 的 IPT candidate region；
4. 是否加入：
   - `Vec=1`
   - `LOAD_LDG`
   - `RAKING_COMMUTATIVE_ONLY`
5. official ranking 是否出现明显 boundary hit，需要向某一方向扩；
6. Project Global 与 NVIDIA native ranking 是否明显冲突；
7. small/medium/large 是否表现出不同 policy mode；
8. competitive_pool 的两 pass 稳定性是否足以直接用于 Extended seed；
9. 是否需要先对极少数 Official-Space finalists 做 100×9 confirmation，再进入 Extended；
10. P2 的 small-N：
    - `TPB=64` boundary diagnostic；
    - `IPT={2,4,8,16}`；
    - `Vec=1`
    应在下一轮如何落入 Extended / Pass-Aware 设计。

---

# 19. 给 Codex 的最终提醒

本轮不是“找一个看起来最快的 policy”。

本轮真正要完成的是：

> **把 CUB official 1044 search space 在统一 Core objective 下完整铺开，并用可恢复、热状态有效、可复现的方式得到性能面；再用第二独立 pass 验证真正有竞争力的候选池，为 Extended-Space 提供数据驱动的搜索边界。**

P2 已经结束。不要回到 Pilot，也不要跳到 weak-regime / NCU / SOTA。

完成本 decision 后必须停止。