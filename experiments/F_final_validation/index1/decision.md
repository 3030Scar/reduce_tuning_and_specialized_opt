# F_final_validation/index1 — Classic Reduce Baselines & Final Result Consolidation

## 0. 本轮定位

本轮正式结束探索性研究阶段，进入：

> **Classic Reduce Baseline Reconstruction + Final Result Consolidation**

本轮不是新的 optimization search、weak-regime search 或 profiling stage。

研究主线已经完成：

```text
CUB Default
→ Official / Extended Tuning
→ Per-N / Workload-Aware Tuning
→ Runtime Dispatch
→ Pass-Aware
→ Scaling / Weak-Regime Analysis
→ Memory-Bandwidth Calibration
→ Research Closure
```

当前不进入：

```text
D_profile_sota
E_specialization
new CUB tuning
new weak-regime search
NCU / Nsight profiling
external SOTA attack
```

本轮目的只有两个：

1. 复现 GPU Reduce 历史上具有代表性的经典优化版本；
2. 将这些经典版本与已有的 CUB Default / Tuned CUB canonical evidence 合并，形成最终答辩所需的完整性能演进图，注意语言要使用中文。

核心叙事：

> 从 CPU 串行 Reduce 出发，逐步经历 GPU 并行化、Shared Memory、减少 Warp Divergence、消除 Shared-Memory Bank Conflict、加载阶段预归约、循环展开、每线程多元素、Warp Shuffle、向量化加载等经典优化，最终进入工业级 CUB；本项目不重新重复这些成熟优化作为研究贡献，而是以 CUB 为强基线，在目标 RTX 4060 Laptop + workload suite 上进一步进行 hardware/workload-aware tuning 与 dispatch。

---

# 1. 最高执行原则

```text
REUSE OLD CUB EVIDENCE
BUILD ONLY NEW CLASSIC IMPLEMENTATIONS
RUN ONLY NEW CLASSIC IMPLEMENTATIONS
NO NEW SEARCH
FAST FINALIZATION
```

---

# 2. CUB 历史数据复用规则 — HARD RULE

## 2.1 禁止重新跑 CUB

默认必须：

```text
CUB benchmark rerun = 0
CUB policy search = 0
CUB candidate build = 0
CUB selector rebuild = 0
```

本轮不得因为需要画新图而：

```text
重新编译 CUB Default
重新编译 Best Single
重新编译 Selector V4
重新运行 Core-11 CUB benchmark
重新 tuning
重新生成 policy map
```

历史 CUB canonical evidence 已经足够。

---

## 2.2 Primary CUB comparison source

优先复用：

```text
B_strong_cub/index10
formal frozen-V4 final shootout
raw/final_shootout_v2_frozen_v4/
```

原因：

- 完整 Core-11；
- Default / Best Single / V3 / V4 为 same-run comparison；
- V4 是最终 Pass-Aware workload-aware policy map；
- 9 independent rounds；
- FP32 SUM V1 correctness 已确认；
- provenance 已完整记录。

主最终性能图至少保留：

```text
CUB Default
Best Single Global Tuned CUB
Workload-Aware Tuned CUB V4
```

其中：

```text
CUB Default
```

是工业默认基线；

```text
Best Single Global Tuned CUB
```

用于说明“一条统一 policy”经过 tuning 后的能力；

```text
Workload-Aware Tuned CUB V4
```

是本项目最终 device/workload-specific tuned CUB。

---

## 2.3 历史 headline evidence 继续单独保留

不要因为使用 B/index10 final shootout 就覆盖历史已经确认的更强证据。

最终研究总结仍必须保留至少：

```text
N=1024 confirmed workload-specific gain ≈ +25%
```

来自 B/index5；

以及 Best Single / workload-aware / Pass-Aware 等已经确认的历史结果。

这些历史 headline：

```text
不重新测
不手工录入
```

必须从 canonical evidence 自动读取，并记录：

```text
source experiment
source artifact
source metric
SHA-256 / provenance if available
```

禁止为了得到一个“统一数字”混淆：

```text
best confirmed historical
latest same-run
per-N peak
suite-wide aggregate
```

---

# 3. Historical-CUB compatibility rule

新的经典 GPU Reduce benchmark 必须尽量适配已有 CUB measurement semantics。

方向只能是：

```text
NEW CLASSIC IMPLEMENTATIONS
        ↓
adapt to existing Primary FP32 SUM V1 protocol
```

而不是：

```text
old CUB evidence
        ↓
全部重跑去迁就新实现
```

如果出现兼容问题：

1. 优先修改新 classic adapter；
2. 再检查是否可以从已有 CUB canonical evidence 找到协议兼容数据；
3. 仍无法兼容时，如实标记该 comparison limitation；
4. 不得自动重新 benchmark CUB。

只有发生真正阻塞、且没有任何已有 compatible CUB evidence 时：

```text
STOP
REPORT TO WEB GPT
```

不得自行授权重跑。

---

# 4. Primary GPU semantics

所有新增 GPU classic implementation 继续冻结：

```text
Operator: SUM
Input: FP32
Accumulator/output: FP32
Layout: contiguous 1D
Input: device resident
Output: device scalar
Init: 0.0f
Primary workload key: N
```

Primary timed region：

```text
device-resident input
→ complete Reduce algorithm
→ device-resident scalar output
```

必须包含一个 implementation 完成 device-wide reduction 所需的所有 kernel execution。

不得包含：

```text
allocation
initialization
H2D
D2H
correctness
temporary-storage allocation
benchmark setup
```

若某 classic algorithm 需要多个 kernel/pass 才能得到最终 scalar：

> 所有必要 pass 均计入该 implementation 的 Reduce GPU time。

不得只测第一阶段 kernel。

---

# 5. Workload

严格复用冻结 Core-11：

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

不得为 classic implementation 重新设计一套更有利的 workload。

最终 comparison 必须以相同 Core-11 为横轴。

---

# 6. Classic Reduce implementation set

本轮目标不是创造新的 specialized kernel。

目标是：

> 复现 CUDA Reduce 发展历史中有明确教学价值、且能够形成连续优化逻辑的代表版本。

主要依据：

- Mark Harris, **Optimizing Parallel Reduction in CUDA**
- NVIDIA CUDA Samples reduction example
- NVIDIA, **Faster Parallel Reductions on Kepler**
- CUDA/CUB documentation

知乎等教程可作为辅助理解来源，但经典算法定义应优先以 NVIDIA 原始资料 / sample 为准。

---

## 6.1 C0 — CPU Serial

实现最普通：

```text
for i = 0 ... N-1:
    sum += input[i]
```

用途：

> 作为 Reduce 最初始教学起点。

注意：

CPU 数据为：

```text
host-resident input
→ host scalar
```

因此 CPU 与 GPU 的 memory-residence semantics 不相同。

CPU Serial：

```text
可以进入教学性能图
```

但必须显式标记：

```text
HOST-RESIDENT EDUCATIONAL REFERENCE
```

不得将它纳入：

```text
GPU fair-comparison GM
CUB tuning speedup claim
GPU logical-bandwidth ceiling analysis
```

---

# 7. GPU classic sequence

## G0 — Naive Global-Memory Parallel Reduction

目标：

> 表达“第一次把串行 Reduce 搬到 GPU”这一阶段。

特点：

- parallel tree reduction；
- intermediate reduction 主要通过 global memory；
- 必要时多 kernel/pass；
- 不提前使用 Shared Memory、Warp Shuffle 或 vector load。

这是教学 baseline，不要求高性能。

---

## G1 — Harris Reduction #1  
### Interleaved Addressing + Shared Memory

加入：

```text
global memory load
→ shared memory
→ block-local tree reduction
```

使用经典 interleaved addressing。

保留其：

```text
warp divergence
```

等历史问题。

目的：

> 展示 Shared Memory 已经明显改善数据复用，但线程执行方式仍不理想。

---

## G2 — Harris Reduction #2  
### Improved Interleaved Addressing / Remove Divergent Modulo Pattern

按 Harris 教程对应版本实现。

核心变化：

> 重新组织 active thread/index 关系，减少早期版本严重的 warp divergence / expensive addressing。

这一版本只应体现 Harris #1 → #2 的主要变化，不得提前加入后面版本的优化。

---

## G3 — Harris Reduction #3  
### Sequential Addressing / Conflict-Reduced Shared-Memory Reduction

核心思想：

```text
sdata[tid] += sdata[tid + stride]
stride >>= 1
```

让：

> 连续线程访问连续 Shared Memory。

历史目标：

- 避免旧 interleaved pattern；
- 改善 Shared Memory access pattern；
- 消除/减少经典 bank-conflict 问题。

---

## G4 — Harris Reduction #4  
### First Add During Global Load

加载时：

```text
input[i] + input[i + blockSize]
```

先在寄存器进行第一层归约，再写入 Shared Memory。

意义：

> 每个 block 在一次加载阶段就消费更多输入，使第一轮不再浪费大量线程。

---

## G5 — Harris Reduction #5  
### Unroll Last Warp

当 block reduction 缩小到一个 Warp：

> 不再继续使用完整 block-level loop + `__syncthreads()`。

按经典方法展开最后一个 Warp 的 reduction。

不得使用现代 `__shfl_down_sync`。

本版本仍应体现 Harris 年代的 shared-memory warp unrolling。

---

## G6 — Harris Reduction #6  
### Complete Unrolling

通过 compile-time/template-style reduction：

> 将 block 内 reduction tree 尽量完全展开。

减少：

```text
loop control
branch
runtime stride update
unnecessary synchronization
```

使用一个预先固定、合理、经典的 block-size configuration。

---

## G7 — Harris Reduction #7  
### Multiple Elements Per Thread

实现 Harris 最终经典思想：

> 每个线程在进入 block-level reduction 前先处理多个输入元素。

允许：

```text
grid-stride / multiple sequential element accumulation
```

核心概念应明确：

```text
IPT = Items Per Thread
```

即：

> 每线程处理多个元素。

不得对 IPT 进行新搜索。

使用一个预声明、固定、合理的教学 configuration。

---

# 8. Post-Harris modern GPU versions

## G8 — Warp Shuffle Reduction

在 G7 基础思想上进入 Kepler+ 时代。

Warp 内归约使用：

```text
__shfl_down_sync
```

主要思想：

> Warp 中线程直接交换寄存器数据，而不是反复通过 Shared Memory 通信。

Block 级实现可采用：

```text
thread local accumulation
→ warp shuffle
→ warp partial sums
→ final warp shuffle
```

禁止将 CUB WarpReduce 直接作为这个经典 kernel 的实现主体。

必须是真正独立的教学实现。

---

## G9 — Vectorized + IPT + Warp Shuffle

作为最终手写 modern Reduce。

至少组合：

```text
multiple elements per thread
+
warp shuffle
+
vectorized global load
```

例如：

```text
float4
```

或等价 128-bit vectorized FP32 load。

必须正确处理：

```text
alignment
tail
N not divisible by vector width
```

对于 Primary Core-11 的 aligned contiguous input，应能合法走 vectorized path。

若实现中存在 scalar fallback：

> 必须记录 effective path。

不得把 nominal `float4` 写在源码里就直接声称所有 load 都已经 vectorized。

---

# 9. Explicitly excluded classic variants

本轮不扩展为算法百科全书。

以下只允许在文档/PPT中作为旁支提及，不进入本轮正式 benchmark：

```text
atomic FP32 nondeterministic Reduce
cooperative-groups single-pass experimental Reduce
multi-GPU AllReduce
segmented reduction
tensor-core based reduction
application fusion
architecture-specific research kernel
external SOTA
```

理由：

> 防止从“经典基础知识补全”重新扩张成新的研究阶段。

---

# 10. Fixed configuration / No Tuning Rule

所有经典 implementation：

```text
NO PARAMETER SEARCH
NO PER-N TUNING
NO AUTOTUNER
```

目标是复现算法思想，不是为每一个教学 kernel 重新做一轮性能研究。

推荐采用统一、经典、简单的配置：

```text
TPB = 256
```

作为主要 shared-memory / Harris / modern manual baseline。

若某一经典算法由于其原始结构需要：

```text
compile-time block-size specialization
```

允许使用对应 canonical template configuration。

但：

```text
不得枚举多个 TPB 再挑最快
不得搜索 IPT
不得搜索 vector width
不得为不同 N 选择不同 launch policy
```

G7/G8/G9 中所需 IPT / Vec 必须在 benchmark 前固定，并记录在 implementation manifest。

例如可采用一个合理、非搜索得到的：

```text
G7: TPB=256, canonical multi-element/thread implementation
G8: TPB=256, same local-accumulation concept + shuffle
G9: TPB=256, fixed IPT + Vec4 + shuffle
```

具体 correctness-safe launch mechanics 由 Agent 实现。

---

# 11. Historical Fidelity Rule

经典版本必须体现：

```text
one major optimization step at a time
```

不能出现：

```text
G2 偷偷用了 G7 的 IPT
G3 偷偷加入 warp shuffle
G5 偷偷使用 vectorized loads
```

否则性能演进失去教学意义。

每个 implementation 必须在 manifest / summary 中记录：

```text
name
historical source
major optimization added
major optimizations intentionally absent
fixed launch configuration
```

---

# 12. Modern-GPU Reality Rule

这些算法最初来自老 GPU。

在 RTX 4060 Laptop 上：

> 不保证 Harris #1 → #7 每一步都仍然严格单调加速。

现代：

```text
compiler
scheduler
shared-memory architecture
cache
warp execution
memory system
```

均已变化。

因此：

```text
真实测到 regression / SAME
必须保留
```

禁止为了做出漂亮的“历史阶梯”：

```text
改 benchmark
删掉 regression
挑最快 sample
偷偷改变配置
```

若某个经典优化在 Ada GPU 上收益已经缩小：

> 这本身就是有价值的答辩结论。

可解释为：

> 某些当年决定性的微优化已经被现代架构弱化，但优化思想仍然构成现代高性能库的基础。

---

# 13. Build Rule

优先不要为十个 kernel 创建十套独立 executable。

推荐：

```text
classic_reduce_gpu_bench
```

一个 binary 内包含：

```text
G0 ... G9
```

并通过 implementation selector 运行。

CPU 可：

```text
同一 binary
```

或单独：

```text
classic_reduce_cpu_bench
```

目标：

```text
new GPU benchmark binaries <= 1 preferred
total new binaries <= 2 preferred
```

禁止为每个 implementation 建立大规模独立 build tree。

CUB binary：

```text
0 new builds
```

---

# 14. Benchmark engine

优先复用项目现有：

```text
NVBench
runner
correctness
telemetry
artifact
analysis
```

基础设施。

不要再写一套新的完整 benchmark framework。

若 CPU timing 无法自然进入 NVBench：

> 可使用简单 steady-clock CPU benchmark，但必须与 GPU result 明确区分。

GPU measurement 不得改成随意的 host wall-clock timing。

---

# 15. GPU measurement protocol

这是答辩 baseline reconstruction，不是新的 1% winner confirmation。

因此不需要复制：

```text
9 rounds × 100 samples
```

的最终 CUB protocol。

采用精简的：

```text
3 independent rounds
×
20 cold/no_batch samples/state
```

对：

```text
G0 ... G9
×
Core-11
```

执行。

每个 state 记录：

```text
median GPU time
logical input throughput
round spread
correctness
```

其中：

```text
logical throughput
=
N * sizeof(float) / Reduce GPU time
```

注意：

> 这是 logical input throughput，不是 physical DRAM traffic。

与历史 CUB logical bandwidth 使用一致表达。

---

# 16. Adaptive minimal repeat

只有出现以下情况才允许额外测量：

1. 某 state round-level max/min > 1.10；
2. correctness 偶发失败；
3. 相邻经典版本出现极大反常结果，疑似 implementation/measurement bug；
4. timer resolution 明显无法区分结果。

此时只针对问题 state：

```text
最多增加到 5 independent rounds
```

不得因此整套升级到 9×100。

若性能反常但数据稳定、correctness 正确：

> 接受真实结果，不追加实验直到“符合预期”。

---

# 17. CPU measurement

CPU Serial 对全部 Core-11 运行。

建议：

```text
warm-up
+
10 timed repetitions/N
```

报告 median。

CPU measurement：

```text
host input already resident
```

不得把 GPU transfer 混进去。

CPU 与 GPU 对比仅作为：

```text
algorithm-history / parallelism teaching figure
```

不得包装成严格 heterogeneous-system benchmark。

---

# 18. Correctness

所有 GPU classic implementation 对所有 Core-11 必须通过：

```text
FP32 SUM V1
rtol = 1e-5
atol = 1e-4
```

使用项目已有 reference/correctness infrastructure。

不得：

```text
因为旧教学 kernel 数值顺序不同而放宽 tolerance
```

若某 implementation 无法在现有 tolerance 下正确：

```text
INCORRECT
```

不得进入最终性能比较。

CPU Serial 也应记录结果正确性。

---

# 19. Memory / temporary-storage rule

所有 implementation：

- allocation 在 timed region 外；
- temporary storage 预分配；
- repeated sample 不得持续重新 malloc/free；
- final scalar 必须真正产生；
- kernel launch asynchronous timing 必须正确同步/由 NVBench 管理。

对于 destructive/in-place teaching implementation：

> 可以在 timed region 外恢复其输入/working buffer。

恢复成本不得算入 Reduce time，但必须保持所有 candidate 得到同样有效的输入。

---

# 20. Final comparison hierarchy

最终数据分析必须形成三层结果。

---

## 20.1 Layer A — Historical Optimization Evolution

完整保留：

```text
CPU Serial
G0 Naive GPU
G1 Harris #1
G2 Harris #2
G3 Harris #3
G4 Harris #4
G5 Harris #5
G6 Harris #6
G7 Harris #7
G8 Warp Shuffle
G9 Vectorized Modern Manual
```

用途：

> 展示 Reduce 性能优化历史。

---

## 20.2 Layer B — Industrial Baseline

加入：

```text
CUB Default
```

必须来自 canonical historical evidence。

用途：

> 展示经过长期工业级工程优化的现代 CUDA Reduce 与教学实现之间的差距。

推荐叙事：

> CUB 是通用 CUDA Reduce 优化路线的工业级集大成者，而不是“数学意义上的绝对性能终点”。

禁止：

```text
CUB contains every optimization ever invented
CUB is theoretically optimal
CUB is unbeatable
```

---

## 20.3 Layer C — Our Research

最终加入：

```text
Best Single Global Tuned CUB
Workload-Aware Tuned CUB V4
```

以及已有 confirmed per-N peak evidence。

形成：

```text
Classic CUDA optimization
        ↓
Modern manual Reduce
        ↓
CUB Default
        ↓
Our Hardware/Workload-Aware Tuned CUB
```

核心研究表达：

> 我们不是重新用 Shared Memory / Warp Shuffle 去挑战 CUB；这些优化早已成为现代库的一部分。我们的研究以 CUB 为起点，通过 target-device / target-workload policy tuning、per-workload selection、runtime dispatch 与 Pass-Aware tuning 继续挖掘通用默认策略没有利用的局部性能空间。

---

# 21. Pre-registered representative historical point

为了制作“经典优化一步步提升”的单点 waterfall/bar chart：

固定使用：

```text
N = 2^24
```

理由：

- 属于 Core-11；
- 属于 NVIDIA official anchor；
- 已进入明显的大规模 GPU workload；
- 不根据本轮结果事后挑点。

若某 implementation 在 `N=2^24` correctness 失败：

> 该 implementation 标记 invalid，不允许更换 N 以获得更漂亮结果。

---

# 22. Required final figures

Canonical analysis 至少自动生成以下图。

## Figure 1 — Full Runtime Scaling

横轴：

```text
N
log scale
```

纵轴：

```text
Reduce time
log scale
```

包含主要里程碑：

```text
CPU Serial
Naive GPU
Shared-Memory representative
Harris final
Warp Shuffle
Vectorized Modern Manual
CUB Default
Workload-Aware Tuned CUB V4
```

不要强行塞全部 13 条线导致不可读。

完整 G0-G9 数据另保留。

---

## Figure 2 — Classic GPU Reduce Evolution @ N=2^24

固定：

```text
G0 → G1 → ... → G9 → CUB Default
```

可使用：

```text
runtime
```

或：

```text
speedup vs G0
```

形成清楚的经典优化演进。

---

## Figure 3 — CUB Research Result

只聚焦：

```text
CUB Default
Best Single Global
Workload-Aware Tuned CUB V4
```

Core-11 per-N speedup。

同时标注历史 confirmed：

```text
N=1024 ≈ +25%
```

等关键 workload-specific result。

不要把不同实验批次的 headline 当作同一次 shootout。

---

# 23. Optional figure

若无需额外 GPU benchmark 即可生成，可增加：

```text
logical throughput vs N
```

展示：

```text
Modern Manual
CUB Default
Tuned CUB
```

并可在答辩中与 C/index8 的 empirical D2D streaming reference 分开展示。

必须保持：

```text
logical input throughput
!=
physical memory bandwidth
```

不得画一条 `218 GB/s theoretical ceiling`。

---

# 24. Required tables

## Table A — Classic implementation genealogy

至少：

| ID | Implementation | Added optimization | Historical meaning |
|---|---|---|---|

---

## Table B — Core-11 performance

至少：

```text
implementation
N
median time
logical throughput
correctness
round spread
data source
```

其中 CUB rows：

```text
data source = historical canonical evidence
```

Classic rows：

```text
data source = F/index1 fresh measurement
```

---

## Table C — Final project headline evidence

自动从历史 canonical evidence 汇总：

```text
Metric
Value
Evidence type
Experiment
Interpretation
```

至少覆盖：

- CUB Default；
- N=1024 workload-specific tuned gain；
- Best Single Global confirmed result；
- workload-aware selector result；
- final Pass-Aware workload-specific gain；
- latest/final V4 suite-wide comparison；
- C/index8 empirical streaming calibration。

禁止把多个 experiment 的数字伪装成一个 same-run experiment。

---

# 25. Analysis integrity

必须区分：

```text
Fresh F/index1 measurement
Historical canonical measurement
Derived presentation metric
```

任何图表数据必须可以追踪到：

```text
experiment_id
artifact
implementation
N
measurement
```

禁止：

```text
人工从旧 summary 抄数字
人工填 Excel
根据 PPT 需要修改性能数据
```

分析脚本自动读取 canonical evidence。

---

# 26. Documentation update

本轮允许对项目 docs 做一次**收尾状态更新**。

只修改状态/最终叙事，不重写历史事实。

至少明确：

```text
Exploratory research stage = CLOSED
CUB policy search = CLOSED
Stage C = CLOSED
D_profile_sota = NOT ENTERED
E_specialization = NOT ENTERED
F_final_validation = ACTIVE / FINAL CONSOLIDATION
```

并增加或更新一个适合后续答辩使用的章节：

```text
Classic Reduce Optimization History
```

内容覆盖：

```text
CPU serial
GPU tree reduction
Shared Memory
warp divergence
bank conflict / sequential addressing
first-add-during-load
loop/warp unrolling
IPT
warp shuffle
vectorized load
CUB
our tuning
```

不要把经典复现包装成本项目的原创贡献。

---

# 27. Engineering scope

允许：

```text
src/implementations/classic/
classic benchmark adapter
minimal runner extension
analysis script
final figure generation
documentation
```

优先复用现有工程结构。

禁止：

```text
修改 third_party/cccl
修改 CUB internals
重新打开 CUB search-space
创建 Specialized research kernel
引入 external SOTA
运行 NCU
修改 Primary workload
修改 correctness tolerance
```

---

# 28. Time-saving / Failure rule

本轮是收尾。

不要为了一个教学 kernel 无限 debug。

若某经典 implementation 出现工程问题：

1. 首先修复明显 correctness / launch bug；
2. 对照 NVIDIA reference implementation；
3. 保持算法语义；
4. 不通过大量 parameter experimentation“救性能”。

若仍失败：

```text
mark BLOCKED/INCORRECT
retain reason
continue remaining implementations
```

不得让单个历史版本阻塞整个 finalization。

---

# 29. Stop Rule

完成：

```text
classic implementations
+
Core-11 fresh classic measurements
+
historical CUB merge
+
final tables
+
final figures
+
docs status update
```

立即停止。

禁止出现：

```text
“既然经典 kernel 写好了，顺便调一下”
“G9 比 CUB 慢，再试几个 IPT”
“再研究一个 atomic kernel”
“顺便 NCU 看看为什么”
“重新跑 CUB 做 same-run”
“顺便做 Specialized”
```

这不是新的研究阶段。

---

# 30. Compact handoff

网页端交付：

```text
summary.md
metrics.json
classic_reduce_results.csv
final_comparison.csv
```

以及最多：

```text
3 张最终候选 figure
```

建议：

```text
runtime_scaling.png
classic_evolution_n2p24.png
cub_research_result.png
```

所有 raw timing / logs / build artifacts / intermediate plots：

```text
继续留在 canonical results/
```

不要全部复制进 result/。

---

# 31. summary.md 必须直接回答

1. 哪些经典 Reduce 版本成功复现？
2. 哪些版本 correctness 全部通过？
3. 在 RTX 4060 Laptop 上，经典优化整体呈现了什么性能演进？
4. 哪些历史优化在现代 Ada GPU 上仍有明显价值？
5. 是否出现某些经典优化在现代 GPU 上收益很小或回退？
6. 最终 modern manual Reduce 与 CUB Default 差多少？
7. CUB Default 相比经典手写版本体现出了什么工业级优势？
8. 我们的 Tuned CUB 相比 CUB Default 的已有优化结论是什么？
9. CUB 数据来自哪些旧 canonical evidence？
10. 本轮 CUB benchmark rerun 是否严格为 0？
11. 本轮是否发生任何新 tuning / profiler / specialized research？
12. 最终有哪些图最适合答辩主 PPT？

---

# 32. metrics.json 最低字段

```json
{
  "stage": "F_final_validation/index1",
  "status": "...",

  "research_exploration_closed": true,

  "core11": [
    256,
    1024,
    4096,
    16384,
    65536,
    262144,
    1048576,
    4194304,
    16777216,
    67108864,
    268435456
  ],

  "classic_gpu_implementations_requested": 10,
  "classic_gpu_implementations_completed": 0,
  "classic_gpu_correctness_passed": 0,

  "cpu_serial_completed": false,

  "fresh_classic_gpu_benchmarks_run": 0,

  "cub_benchmarks_rerun": 0,
  "cub_policy_search_runs": 0,
  "cub_new_binaries_built": 0,
  "ncu_runs": 0,
  "external_sota_runs": 0,
  "specialized_runs": 0,

  "cub_historical_sources": [],
  "headline_historical_evidence": [],

  "representative_history_N": 16777216,

  "figures": [],
  "tables": [],

  "recommended_next_action": "PRESENTATION_AND_REPORT_AUTHORING"
}
```

可增加必要字段。

---

# 33. Final Acceptance Criteria

本轮 PASS 必须满足：

### A. Classic history

至少：

```text
CPU Serial
G0 Naive GPU
Harris major sequence
Warp Shuffle
Vectorized Modern Manual
```

完成绝大部分复现。

个别 historical version 若明确 BLOCKED，可不阻止整体 PASS，但必须解释。

### B. Correctness

所有进入性能图的 GPU implementation：

```text
Core-11 correctness PASS
```

### C. New measurement

Classic GPU：

```text
Core-11
3 independent rounds
20 cold/no_batch samples/state
```

或按本 decision 的 limited adaptive rule 扩展。

### D. CUB reuse

必须：

```text
CUB rerun = 0
CUB new build = 0
CUB search = 0
```

除非发生 blocker 并已停止等待网页端 decision。

### E. Final analysis

历史 CUB 与新 classic measurements 自动合并并有 provenance。

### F. Final artifacts

得到：

```text
最终 runtime curve
经典优化演进图
CUB / Tuned CUB 研究结果图
```

### G. Research closure

不得启动任何新的：

```text
tuning
profiling
SOTA
specialization
weak-regime investigation
```

---

# 34. 本轮完成后的项目状态

若 PASS：

```text
Research experimentation: COMPLETE
Classic baseline reconstruction: COMPLETE
Final benchmark evidence: COMPLETE
```

下一步不再创建 GPU optimization experiment。

后续工作进入：

```text
答辩 PPT
研究报告
图表美化
研究叙事
代码整理
演示准备
```

最终研究主线应表达为：

> **从经典 CUDA Reduce 优化历史出发，Shared Memory、降低分支发散、改善 Shared-Memory access、加载阶段预归约、循环展开、多元素/线程、Warp Shuffle 与向量化加载逐渐形成现代高性能 Reduce。NVIDIA CUB 已将这些成熟思想进一步工程化、参数化并形成工业级通用实现。因此，本项目并未重新把这些成熟技术包装成原创优化，而是以 CUB 为强基线，在目标 RTX 4060 Laptop 与冻结 workload suite 上进一步开展 hardware/workload-aware policy tuning、per-workload selection、runtime dispatch 与 Pass-Aware optimization，并对剩余性能空间进行 scaling / bandwidth 分析。**