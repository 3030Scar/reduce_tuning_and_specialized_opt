# G_optional_extension/index1 — Same-Protocol Cross-Backend Validation + Algorithm-Aware Dispatch

## 0. 本轮定位

F_final_validation/index1 暴露了一个会直接改变最终课题结论的新现象：

- CPU Serial 在 tiny workload 上显著快于 GPU 路径；
- 多个 classic GPU implementation 在部分中/大 N 上，按 F/index1 fresh CUDA-event 与 B/index10 historical NVBench 的跨实验展示值看，可能快于 CUB Default / Tuned CUB；
- 但 F/index1 自身已经明确：fresh classic CUDA-event 与 historical CUB NVBench 不是 same-run direct comparator，因此这些“classic > CUB”目前只能视为 **discovery signal**，不能直接冻结为最终算法 winner。

本轮的目标不是重开 CUB tuning，也不是继续 Stage C weak-regime/profile/SOTA，而是：

> **用与历史 CUB 尽可能一致的正式测量语义，把 CPU + G0–G9 重新做 selection-grade/final-grade 验证；默认复用 B/index10 已有 CUB canonical evidence，仅对真正接近、可能受跨批次波动影响的 N 做最小 fresh CUB tie-break；最后在 Core-11 上构建 Backend/Algorithm-Aware Reduce Dispatch。**

最终研究目标明确调整为：

> **在冻结 workload suite 下选择实际最快的 Reduce 执行路径，不限制 winner 必须来自 CPU 还是 GPU，也不限制必须属于 CUB。**

但必须清楚区分：

- CPU branch：host-resident input → host scalar；
- GPU branch：device-resident input → device scalar；
- 主结果比较的是 **resident-input Reduce compute time**；
- 本轮不把 PCIe H2D/D2H 传输纳入主 timed region，也不得把结果包装成 transfer-inclusive end-to-end heterogeneous runtime。

---

# 1. 最高执行原则

```text
REUSE HISTORICAL CUB FIRST
RERUN CLASSIC UNDER CUB-COMPATIBLE PROTOCOL
INCLUDE CPU AS A REAL FINAL CANDIDATE
NO CUB SEARCH
NO NEW ALGORITHM TUNING
FRESH CUB ONLY FOR AMBIGUOUS TIE-BREAK STATES
BUILD/MEASURE THE FINAL DISPATCH ONLY AFTER WINNERS ARE FROZEN
FAST FINALIZATION
```

本轮不得因为 F/index1 出现异常结果，就从头重跑 B/C 阶段。

---

# 2. 研究问题

本轮只回答以下问题：

1. 当 G0–G9 改用与 B/index10 尽量一致的 NVBench cold/no_batch protocol 后，F/index1 中 classic GPU > CUB 的现象是否仍存在？
2. CPU Serial 在 tiny N 上是否仍是整个候选集合中的最快路径？
3. 每个 Core-11 N 的真正最快候选是：
   - CPU Serial；
   - 某个 classic/manual GPU Reduce；
   - CUB Default；
   - Best Single Global Tuned CUB；
   - Workload-Aware Tuned CUB V4；
   - 或已有 B/index10 same-run 中可零成本复用的其他 frozen selector（只作为额外候选，不要求新跑）？
4. 能否由这些 per-N winner 构建真实的 `N -> backend/implementation` selector，并获得相对 CUB Default / Tuned CUB 更强的最终 Core-11 结果？

本轮不回答：

```text
为什么 G7/G8 比 CUB 快（NCU）
如何继续调 classic kernel
如何写新的 specialized kernel
如何扩展新 workload semantic
跨 GPU portability
PCIe transfer-aware scheduling
```

这些全部禁止扩张。

---

# 3. Frozen workload / semantics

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

GPU 主语义保持：

```text
Operator: SUM
Input: FP32
Accumulator/output: FP32
Layout: contiguous 1D
Input: device resident
Output: device scalar
Init: 0.0f
```

GPU timed region：

```text
device-resident input
→ complete Reduce implementation
→ device-resident scalar output
```

必须包含该 implementation 为得到最终 scalar 所需的所有 GPU pass/kernel。

CPU 主语义：

```text
Operator: SUM
Input: FP32
Accumulator/output: FP32
Layout: contiguous 1D
Input: host resident
Output: host scalar
Implementation: existing C0 serial implementation
```

CPU timed region：

```text
host-resident input
→ complete CPU serial Reduce
→ host scalar
```

不得计入：

```text
allocation
input generation
H2D/D2H
correctness
benchmark setup
cache-eviction setup itself
```

最终报告必须显式写：

> CPU/GPU winner map 是 resident-input compute selector；数据迁移成本不在本轮 scope。

---

# 4. Candidate set

## 4.1 CPU

必须包含：

```text
C0 — CPU Serial
```

C0 不再只是 educational reference；在本轮它是正式最终 winner candidate。

要求：

- 复用现有 C0 算法，不新增 OpenMP、多线程、手写 AVX/AVX2/AVX-512 等 CPU tuning；
- Release/optimized build；
- 单线程；
- 保证结果不能被 compiler dead-code eliminate；
- 若编译器自动做普通优化/自动向量化，可如实记录，不为本轮额外搜索编译选项。

## 4.2 Classic GPU

必须包含：

```text
G0
G1
G2
G3
G4
G5
G6
G7
G8
G9
```

使用 F/index1 已经完成 correctness 的现有算法与固定 configuration：

```text
NO TPB SEARCH
NO IPT SEARCH
NO VECTOR WIDTH SEARCH
NO PER-N RETUNING
NO ALGORITHM MODIFICATION FOR PERFORMANCE
```

只允许为 NVBench adapter / measurement semantics 做必要工程修改，不得改变算法身份。

## 4.3 Historical CUB required candidates

必须至少复用：

```text
CUB Default
Best Single Global Tuned CUB
Workload-Aware Tuned CUB V4
```

Primary historical source：

```text
B_strong_cub/index10
raw/final_shootout_v2_frozen_v4/
9 independent rounds
100 cold/no_batch samples/state
Core-11
```

如果 B/index10 formal shootout 中 V2/V3 已经以完全相同 same-run evidence 存在，analysis 可以 **零额外 GPU 成本** 将 V2/V3 作为额外 CUB candidate 纳入 per-N winner ranking；这不是重新搜索，也不得因此要求额外 benchmark。

---

# 5. CUB REUSE RULE — HARD RULE

## 5.1 默认不重新运行 CUB

第一阶段必须：

```text
CUB full Core-11 rerun = 0
CUB tuning/search = 0
CUB policy-map modification = 0
```

先从 B/index10 canonical raw evidence 自动读取 historical CUB timing。

不得手抄 summary/PPT 数字。

必须记录：

```text
source experiment
raw phase
round records
artifact hash / metrics hash
implementation identity
policy/map identity
```

## 5.2 默认也不重新编译 CUB

优先顺序：

```text
1. historical binary 仍存在且 SHA-256/provenance 可核验 → 直接复用
2. tie-break 真正需要 fresh CUB，但 historical binary 缺失 → 只重建冻结 comparator
3. 不允许为了“顺便更新一下”重新生成 policy 或 search
```

如果最终没有任何 ambiguous N：

```text
CUB new build = 0
CUB fresh benchmark = 0
```

完全合法，且优先。

---

# 6. GPU Classic measurement protocol — 必须向 B/index10 对齐

F/index1 的 `3×20 CUDA-event` 只保留为 discovery / classic-history evidence。

本轮 G0–G9 的最终 cross-implementation ranking 必须使用项目 NVBench path，尽量复刻 B/index10 的 primary measurement semantics：

```text
Core-11
cold measurement
no_batch
100 samples/state/independent round
9 independent rounds
randomized/interleaved implementation and N order
FP32 SUM V1 correctness
allocation/setup outside timed region
all passes included
```

继续使用当前项目能够复用的：

```text
Adaptive Thermal V2
anchor_guard_v1
static environment capture
telemetry
append-only raw evidence
```

如果把 10 个 classic implementation 集成进一个 NVBench binary 最简单，优先：

```text
new classic NVBench binary <= 1
```

不得创建 10 套大 build tree。

### 6.1 GPU classic correctness

所有 G0–G9 在所有 Core-11 必须通过：

```text
rtol = 1e-5
atol = 1e-4
```

任何 `INCORRECT` implementation 不得进入 winner map。

### 6.2 F/index1 结果的角色

F/index1 fresh classic 数据用于：

- implementation identity audit；
- discovery sanity；
- 检查新 NVBench adapter 是否出现数量级错误；

不得将 F/index1 CUDA-event absolute timing 与 B/index10 CUB absolute timing继续当成最终 winner evidence。

---

# 7. CPU measurement protocol

CPU 无法使用 NVBench GPU timer，因此不能伪称“CPU 与 GPU 使用同一个 timer”。

但必须尽量对齐同一 **实验层级协议**：

```text
Core-11
9 independent rounds
100 timed reductions/state/round
correctness outside timed region
randomized N order
input preallocated
output consumed / anti-DCE
```

CPU 使用高精度 monotonic timer / platform-appropriate high-resolution timer。

## 7.1 CPU cold-cache analogue

因为 GPU primary 是 cold/no_batch，CPU tiny-N 不允许因为反复读取同一 4 KB buffer 而默认为 L1-hot benchmark。

每个 timed CPU sample 前，在 timed region 外执行 best-effort LLC-eviction/cache-thrash，使 input 不依赖上一 sample 的热缓存状态。

要求：

- cache-eviction 本身不计时；
- eviction buffer 明显大于可观测 LLC；
- 不修改 input；
- 记录方法与 buffer size；
- 若无法可靠实现/验证，必须在 summary 明确写 limitation，不得静默继续称为 cold-equivalent。

## 7.2 Tiny-N timer quantization

C0 在 `N=256/1024` 可能低至亚微秒。

若单次 host timer quantization 风险明显，允许使用 **measurement-only batching**：

```text
同一 input 连续执行 K 次 serial Reduce
总时间 / K
```

其中 K 仅用于解决 host timer resolution，并需满足：

- K 在看到 performance winner 前由 timer-resolution logic 自动决定；
- 总 timed interval 至少达到可稳定计时的量级（建议 >= 1 ms）；
- 保留实际 K；
- 该结果标记为 `CPU amortized per-call compute latency`；
- 不把 batching overhead 算成算法优化；
- 不能为了降低时间而改变 Reduce 逻辑。

若 batching 会导致 cache-hot 与 cold-cache目标冲突，优先采用可重复的 high-resolution single-call/cold-cache方案；无法兼顾时必须把 tiny CPU 结果的 cache/timer语义写清楚，并在 final interpretation 中保留 limitation。

---

# 8. Phase A — Historical CUB import

在跑任何 fresh CUB 前，先完成 B/index10 evidence import：

输出每个 Core N：

```text
CUB Default historical median
Best Single historical median
V4 historical median
(optional V2/V3 historical median)
round-level distribution where available
source hashes
```

验证：

```text
Core-11 complete
9 formal valid rounds
FP32 SUM V1
formal frozen-V4 phase
no placeholder/provenance-invalid shootout mixed in
```

若 canonical evidence 本身不完整/损坏：

```text
STOP AND REPORT
```

不要自行全量重跑。

---

# 9. Phase B — Fresh CPU + G0–G9 measurement

执行：

```text
CPU C0 × Core-11
G0–G9 × Core-11
```

GPU classic：使用第 6 节 NVBench protocol。

CPU：使用第 7 节 CPU protocol。

得到每个 N 的 fresh candidate ranking。

必须保留：

```text
median time
round-level times
spread
correctness
measurement source
backend
implementation
```

---

# 10. Phase C — Cross-batch provisional ranking

将：

```text
fresh C0
fresh G0–G9 NVBench
historical B/index10 CUB candidates
```

合并为 per-N candidate table。

这里明确区分两种 evidence：

```text
FRESH_SAME_SESSION_CPU_OR_CLASSIC
HISTORICAL_PROTOCOL_COMPATIBLE_CUB
```

不要写成 same-run。

每个 N 先找：

```text
best_non_cub(N)
best_historical_cub(N)
ratio = slower_time / faster_time
```

---

# 11. Ambiguous-N Fresh CUB Tie-Break Gate

历史 CUB 复用优先，但必须防止 1–3% 量级 winner 被 laptop cross-batch variation 改写。

## 11.1 Pre-registered ambiguity threshold

如果 `best_non_cub` 与 `best_historical_cub` 的时间差满足：

```text
max(timeA, timeB) / min(timeA, timeB) <= 1.05
```

即差距 **不超过 5%**，该 N 标记：

```text
AMBIGUOUS_CROSS_BATCH
```

需要 fresh same-session tie-break。

如果差距 > 5%：

```text
NO CUB RERUN REQUIRED
```

其 winner 可作为 `protocol-compatible cross-batch winner by margin`，但 summary 必须保留“非 same-run”说明。

5% 是本轮为节约时间设置的保守 ambiguity envelope，用于覆盖历史 laptop batch/round variation；不得在看到结果后改变。

## 11.2 Tie-break candidate set

只对 ambiguous N 运行最小 group：

```text
CUB Default
Workload-Aware Tuned CUB V4
Best Single Global（仅当 historical ranking 显示其有竞争力）
当前 N 的 fresh best classic GPU candidate
如第二名 classic 与第一名 <= 2%，可一并加入
```

若 CPU 与 GPU/CUB 在该 N 也 <= 5%，CPU 也必须在同一 session/round schedule 中近邻测量（CPU 自己的 host timer语义不变）。

禁止：

```text
因为一个 ambiguous N 就重跑完整 Core-11 CUB
重新跑所有 G0–G9
重新 tuning
```

## 11.3 Tie-break protocol

GPU side：

```text
100 cold/no_batch samples/state
randomized/interleaved
minimum 5 valid independent rounds
```

如果第 5 round 后 winner direction 清楚且差距 > observed round noise，可停止。

若仍不明确：

```text
整组扩到 9 valid rounds
```

9 round 后仍无法区分：

```text
TIE/AMBIGUOUS
```

不得无限追加。

同一 ambiguous N 的 CUB/classic GPU comparator 必须在同一 fresh round group 中运行。

---

# 12. Phase D — Freeze Final Per-N Winner Map

对于每个 Core N，最终 candidate pool 至少包括：

```text
C0 CPU Serial
G0–G9
CUB Default
Best Single Global Tuned CUB
Workload-Aware Tuned CUB V4
```

以及零成本纳入的 valid B/index10 same-run frozen CUB selector（若 Phase A 选择使用）。

Selection rule：

```text
FinalWinner(N) = fastest valid candidate with sufficient evidence at N
```

优先级：

1. fresh same-session tie-break winner（若该 N 触发 tie-break）；
2. 非 ambiguous 的 protocol-compatible cross-batch winner by >5% margin；
3. 若仍 `TIE/AMBIGUOUS`，优先选择更成熟/低风险 fallback：
   - GPU candidates tie：优先 CUB Default/V4；
   - CPU vs GPU tie：保留 `AMBIGUOUS`，不硬编一个 winner；最终 selector对该 N 采用项目预注册 fallback（建议 CUB Default），同时报告 CPU 接近。

不得：

```text
用 aggregate GM 否定某个 exact-N winner
因为该算法其他 N 很慢而否定当前 N
为了让 map 更整齐而合并区间
```

当前 selector key：

```text
exact N
```

---

# 13. Phase E — Backend/Algorithm-Aware Dispatch

如果 Final Winner Map 至少有两个不同 backend/implementation branch，则构建真实 selector artifact：

```text
N
→ backend
→ implementation
```

例如可能出现：

```text
N=256/1024/... → CPU C0
某些 N → G7/G8/G9
某些 N → CUB V4 / Default
```

但具体 map 必须由本轮数据决定，禁止预写。

## 13.1 Dispatch semantics

由于 CPU 与 GPU 数据驻留不同，本轮 selector benchmark 采用：

```text
selected backend already has its input resident
```

也就是说：

- CPU branch 使用 host copy；
- GPU branch 使用 device copy；
- 两份输入在 timed region 前准备好；
- selector overhead 可计入或单独测量，但 H2D/D2H 不计入 primary Reduce time。

必须明确：

> 这是 workload-aware backend/algorithm selection under resident-input semantics，不是 transfer-aware runtime scheduler。

## 13.2 Selector overhead

对于 GPU branch：

- selector 本身的 host-side branch overhead 如果可自然包含，应包含在实际 dispatch call path；
- 不允许只在 Python 里算 theoretical oracle 就称 deployable dispatch。

对于 CPU branch：

- 同样通过同一 selector API/adapter选择 C0；
- 不要求把 CPU/GPU 时间放进同一个 GPU event。

## 13.3 Unknown N fallback

为保持安全性：

```text
unknown / unconfirmed N → CUB Default
```

此 fallback 只定义工程行为，不主张它对 unknown N 最优。

---

# 14. Phase F — Final Dispatch Validation

冻结 map 后，不允许 final data 反向修改 map。

对 Core-11 做最终 selector validation。

由于 CPU/GPU mixed backend 无法共享同一 timer，最终 validation 分两层：

### Layer 1 — Branch identity / correctness

全部 Core-11：

```text
expected backend == actual backend
expected implementation == actual implementation
correctness PASS
unknown-N fallback PASS
```

至少增加一个 unknown N，例如：

```text
N=257
```

### Layer 2 — Performance reconstruction / validation

对每个 N 使用该 branch 的 **final accepted evidence** 生成 selector compute time；如果工程上可以低成本做 fresh selector branch measurement，则只对 GPU branches验证 dispatch overhead/parity，不要求为了 mixed backend 重跑整个研究。

最终报告：

```text
Final Algorithm-Aware Selector vs CUB Default
Final Algorithm-Aware Selector vs CUB V4
```

Core-11 aggregate 使用 geometric mean speedup，同时必须给出逐 N winner map；aggregate 不能掩盖 per-N branch provenance。

如果 final selector 中存在 CPU branch，aggregate 必须标记：

```text
resident-input cross-backend aggregate
```

---

# 15. Interpretation rules

## 15.1 若 classic GPU 在 same-protocol 后仍明显胜 CUB

可以正式结论：

> 在目标 RTX 4060 Laptop + Core-11 的部分 workload 上，存在 CUB policy-level tuning 之外的 implementation-level performance headroom；Stage C 的结论只关闭 CUB policy/structural-gate 路线，并未证明 CUB 是所有 Reduce implementation 的绝对最优。

不得写：

```text
Stage C was wrong
CUB is bad
our classic kernel universally beats CUB
```

## 15.2 若 CPU 在 tiny N 胜出

可以正式结论：

> 对 resident-input tiny Reduce，GPU kernel launch / parallel execution fixed overhead 可能大于 CPU serial compute cost，因此 CPU 成为当前 workload 的最快 backend。

不得写：

```text
CPU universally faster than GPU
```

## 15.3 若 F/index1 classic>CUB 优势消失

结论：

> F/index1 的 CUDA-event fresh classic 与 historical NVBench CUB 跨协议绝对时间不可用于直接 winner claim；统一 NVBench protocol 后 CUB 仍更强/接近。

此结果不视为失败。

## 15.4 若不同 N 由不同算法获胜

这就是本轮最重要的最终成果：

> **Backend/Algorithm-Aware Reduce Dispatch**

说明最佳 Reduce 并不是单一固定实现，而是 workload-specific algorithm/backend selection 问题。

---

# 16. No-New-Tuning Rule

严格禁止：

```text
为 G7/G8/G9 搜 TPB/IPT
改变 Vec width 试更快
给 CPU 加 OpenMP/多线程
为 CPU 搜编译 flags
重新搜索 CUB
修改 V4 policy map
设计 G10 specialized kernel
因为某个算法差 1% 就手工“救性能”
```

本轮只验证现有候选 + 选择/dispatch。

明显 correctness/adapter bug 允许修复，但必须保持 implementation identity。

---

# 17. Build budget

优先：

```text
1 classic NVBench binary (G0–G9)
1 CPU benchmark binary or same executable CPU mode
1 final heterogeneous selector artifact
```

CUB：

```text
0 new binaries preferred
```

只有 ambiguous tie-break 且旧 binary 不可核验/不可执行时，才允许为冻结 comparator 重新 build。

不得因为 build 很快就默认把全部 CUB 重编。

---

# 18. Time-saving rules

1. CUB historical evidence import 必须先于任何 CUB run；
2. Classic GPU 全 Core-11 fresh protocol alignment 是本轮主要新测量；
3. CPU 全 Core-11 是本轮主要新测量；
4. CUB 只对 <=5% ambiguous N 做 fresh tie-break；
5. tie-break 只跑当前 N 的少量 finalist；
6. 5 rounds 能清楚判断就不扩 9；
7. 不做 NCU；
8. 不做新的 literature/SOTA；
9. 不新增 workload；
10. 完成 winner map + final selector 后立即停止。

---

# 19. Required final tables

## Table A — Same-Protocol / Cross-Backend Core-11

至少：

```text
N
backend
implementation
time_ms
correctness
rounds
samples_per_round
protocol
data_source
comparison_class
```

`comparison_class` 至少区分：

```text
fresh_cpu
fresh_classic_nvbench
historical_b10_cub
fresh_tiebreak
```

## Table B — Per-N Winner Map

至少：

```text
N
winner_backend
winner_implementation
winner_time_ms
runner_up
runner_up_time_ms
margin
fresh_same_run_tiebreak_used
evidence_type
fallback_status
```

## Table C — Final headline

至少：

```text
Metric
Value
Evidence
Interpretation
```

覆盖：

- CPU winner N 数量；
- classic GPU winner N 数量；
- CUB winner N 数量；
- Final Selector GM vs CUB Default；
- Final Selector GM vs CUB V4；
- 最大 workload-specific gain vs CUB Default；
- 发生 fresh CUB tie-break 的 N 数量；
- CUB rerun state count；
- CUB new build count。

---

# 20. Required figures

最多保留 3 张主图：

## Figure 1 — Final Reduce Runtime Scaling

横轴：

```text
N (log2/log)
```

纵轴：

```text
resident-input Reduce compute time
```

建议只画主要路径，避免 14 条线不可读：

```text
CPU C0
best/manual classic representative(s)
CUB Default
CUB V4
Final Algorithm-Aware Selector
```

需要在图注标记：

```text
CPU = host-resident
GPU = device-resident
transfer excluded
```

## Figure 2 — Per-N Winner / Backend Map

直接展示 Core-11 每个 N：

```text
CPU / Gx / CUB
```

这是最终答辩最重要的选择图之一。

## Figure 3 — Final Selector Speedup vs CUB

逐 N 展示：

```text
Final Selector / CUB Default
Final Selector / CUB V4
```

标记哪些点来自 fresh tie-break，哪些来自 >5% protocol-compatible cross-batch margin。

---

# 21. Documentation update

如果本轮确认至少一个 CPU/classic branch 成为 final winner，允许更新：

```text
docs/研究方向.md
docs/GPU_Reduce_统一评估框架设计思路.md
docs/GPU_Reduce_工程框架设计.md
docs/GPU_Reduce_多阶段实验与决策工作流.md
```

只做最终状态/叙事增量更新。

必须明确：

1. Stage C 原结论并未被删除；它关闭的是 CUB policy/weak-regime 路线；
2. F/index1 classic reconstruction 触发了 implementation-level discovery；
3. G/index1 用 protocol alignment + minimal tie-break 验证；
4. 最终贡献扩展为：

```text
CUB policy tuning
+
workload-aware CUB dispatch
+
backend/algorithm-aware final selection
```

不得把 classic G0–G9 的历史优化包装成本项目原创。

---

# 22. Canonical evidence / compact handoff

Canonical raw evidence继续 append-only 位于：

```text
results/experiments/<experiment_id>/
```

网页端 handoff 只交付：

```text
summary.md
metrics.json
final_cross_backend_results.csv
final_winner_map.csv
```

以及最多 3 张图：

```text
final_runtime_scaling.png
final_winner_map.png
final_selector_speedup.png
```

不要把 raw NVBench/CPU sample/log/telemetry 全塞进 result/。

---

# 23. summary.md 必须直接回答

1. CUB 是否全 Core-11 重跑？fresh CUB 实际只跑了哪些 N？
2. CUB 是否重新编译？若有，为什么、编译了哪些冻结 comparator？
3. G0–G9 是否已经改用 B/index10-compatible NVBench protocol？
4. F/index1 中 classic > CUB 的异常是否在新协议下保留？
5. 哪些 N 最终由 CPU 获胜？
6. 哪些 N 最终由 classic GPU 获胜？分别是哪一个 Gx？
7. 哪些 N 仍由 CUB 获胜？
8. 哪些 N 触发 <=5% fresh CUB tie-break？结果如何？
9. Final Algorithm-Aware Selector 相对 CUB Default 的 Core-11 GM 是多少？
10. 相对 CUB V4 的 GM 是多少？
11. 最大 workload-specific gain 出现在哪里、是多少？
12. CPU/GPU 的 resident-input semantics limitation 是什么？
13. Stage C 是否被推翻？应给出正确解释。
14. 项目现在是否可以彻底停止 GPU/CPU performance experiment，进入 PPT/report？

---

# 24. metrics.json 最低字段

```json
{
  "stage": "G_optional_extension/index1",
  "status": "...",
  "objective": "BACKEND_ALGORITHM_AWARE_REDUCE_DISPATCH",

  "core11": [
    256, 1024, 4096, 16384, 65536, 262144,
    1048576, 4194304, 16777216, 67108864, 268435456
  ],

  "candidate_backends": ["CPU", "GPU"],
  "cpu_candidates": ["C0"],
  "classic_gpu_candidates": ["G0","G1","G2","G3","G4","G5","G6","G7","G8","G9"],
  "required_cub_candidates": ["CUB Default", "Best Single Global Tuned CUB", "Workload-Aware Tuned CUB V4"],

  "classic_gpu_protocol": {
    "engine": "NVBench",
    "cold_no_batch_samples_per_round": 100,
    "rounds": 9
  },

  "cpu_protocol": {
    "samples_per_round": 100,
    "rounds": 9,
    "resident_input": "host",
    "cache_policy": "best_effort_cold_cache"
  },

  "cub_historical_primary_source": "B/index10 formal frozen-V4 final shootout",
  "cub_full_core11_rerun": false,
  "cub_fresh_rerun_N": [],
  "cub_fresh_state_count": 0,
  "cub_new_binaries_built": 0,
  "cub_policy_search_runs": 0,

  "ambiguity_ratio_threshold": 1.05,
  "ambiguous_N": [],

  "final_winner_map": [],
  "winner_counts": {
    "CPU": 0,
    "classic_GPU": 0,
    "CUB": 0
  },

  "final_selector_vs_cub_default_gm": null,
  "final_selector_vs_cub_v4_gm": null,
  "max_workload_specific_speedup_vs_cub_default": null,

  "ncu_runs": 0,
  "external_sota_runs": 0,
  "new_specialized_kernel_count": 0,
  "new_tuning_runs": 0,

  "recommended_next_action": "PRESENTATION_AND_REPORT_AUTHORING"
}
```

可增加必要字段。

---

# 25. Acceptance Criteria

本轮 PASS 至少满足：

### A. Historical CUB reuse

- B/index10 formal CUB evidence完整导入并核验 provenance；
- 默认未全量重跑 CUB；
- 无 CUB search/policy map rewrite。

### B. Classic protocol alignment

- G0–G9 Core-11 全部使用 NVBench cold/no_batch compatible protocol完成；
- 进入 winner map 的 implementation correctness 全 PASS。

### C. CPU candidate

- C0 Core-11 完成正式 measurement；
- CPU 是最终 candidate，不再仅为 educational line；
- host-resident/cache/timer semantics完整记录。

### D. Minimal CUB tie-break

- 所有 `<=5%` cross-batch ambiguous N 都完成 fresh minimal tie-break，或明确记录无法执行的 blocker；
- 非 ambiguous N 不无意义重跑 CUB。

### E. Winner map

- Core-11 每个 N 都有 final winner 或显式 `AMBIGUOUS + fallback`；
- winner map 有 evidence provenance。

### F. Real selector

如果 map 包含多个 branch：

- 真实 exact-N backend/algorithm selector 已实现；
- branch identity/correctness audit通过；
- unknown N fallback通过。

### G. Final result

得到：

```text
Final Selector vs CUB Default GM
Final Selector vs CUB V4 GM
per-N winner map
max workload-specific gain
```

### H. Stop

完成后立即：

```text
Research experimentation = COMPLETE
Next = PPT / report / figure polishing / code cleanup / demo
```

不得自行进入 NCU、SOTA、Specialized、新 CPU optimization 或新 CUB search。

---

# 26. Final narrative target

若本轮数据支持，最终课题主线应收敛为：

> **Reduce 的最优执行路径具有明显 workload dependence。我们首先复现经典 CUDA Reduce 优化演进，并以 NVIDIA CUB 作为工业级强基线；随后在 RTX 4060 Laptop + Core-11 上通过 CUB policy tuning、per-workload selection、runtime dispatch 与 Pass-Aware tuning回收 CUB 内部 policy headroom。最终 classic baseline reconstruction 又暴露出 implementation/backend selection 的额外空间，因此进一步以统一/兼容测量协议验证 CPU Serial、classic/manual GPU Reduce 与 Tuned CUB，并构建 exact-N Backend/Algorithm-Aware Selector。最终优化不再要求某一个实现通吃所有 workload，而是在每个 workload 上选择实际最快的已确认路径。**

如果 classic/CPU 新信号最终不成立，则如实收敛为 CUB 主线，不人为保留 Algorithm-Aware headline。
