# GPU Reduce 统一评估框架设计思路

> **文档定位**：本文件只负责记录 GPU Reduce 课题在“研究方法、评估逻辑、实验原则、关键技术决策”层面的讨论结论与拍板结果。  
> **不负责**：具体代码目录、类/模块实现、构建命令、部署步骤、某一轮实验的临时执行命令。工程实现请见《GPU_Reduce_工程框架设计.md》，阶段推进请见《GPU_Reduce_多阶段实验与决策工作流.md》。  
> **重要原则**：本文件中的“已拍板”内容默认持续有效；只有后续真实实验数据、上游依赖版本变化或新的研究证据足以推翻时才修改。对于必须依赖 Pilot/前序实验才能决定的数值，本文件明确标记为“待实验拍板”，不提前拍脑袋固定。

---

## 1. 研究主线与课题定位

本课题研究：

> **Hardware- and Workload-Aware GPU Reduce Performance Optimization**  
> **面向硬件与工作负载特征的 GPU Reduce 性能优化。**

核心研究问题不是“从零重新实现一个教学版 Reduce，然后逐步加入 shared memory / warp shuffle”，而是：

1. 以 NVIDIA CUB DeviceReduce 作为工业级强基线；
2. 先通过 CUB 官方/公开 policy tuning 能力尽可能排除 **default policy mismatch**；
3. 在统一 workload suite 上寻找 **CUB Tuned 仍稳定存在的 weak regime**；
4. 通过 Nsight Compute 等工具判断该 weak regime 是 policy 选择问题、runtime regime mismatch，还是现有 CUB kernel structure 无法解决的结构性瓶颈；
5. weak regime 明确后再定向调研同类论文 / SOTA / 强实现；
6. 在外部强基线与 profiling 证据基础上形成自己的 optimization hypothesis；
7. 实现独立的 Specialized Reduce Kernel / Path，并在结构改变后重新 tuning；
8. 最终将收益拆分为 default、policy tuning、pass-aware tuning、structural specialization 等不同来源。

因此，正确叙事是：

```text
CUB Default
    ↓
CUB Policy Tuning
    ↓
Strong CUB Baseline
    ↓
Workload Sweep
    ↓
Weak-Regime Discovery
    ↓
Profiling / Structural Diagnosis
    ↓
Targeted Literature / External SOTA
    ↓
Our Optimization Hypothesis
    ↓
Specialized Kernel / Path
    ↓
Specialized Re-Tuning
    ↓
Final Fair Comparison
```

不允许反过来：先挑一个容易赢 CUB 的算法或 workload，再为结论服务。

---

## 2. 基础设施复用原则：不全程自己造轮子

### 2.1 已拍板

项目底层尽量复用 NVIDIA 已有基础设施：

- **CCCL**：作为官方 CUDA Core Compute Libraries 上游依赖；
- **CUB**：提供 DeviceReduce 与公开 policy interface；
- **CUB Official Benchmark / nvbench_helper**：提供官方 benchmark 语义与实现参考；
- **CUB Automated Tuning Infrastructure**：用于官方兼容 CUB policy 搜索；
- **NVBench**：作为统一 GPU benchmark / measurement engine；
- **Nsight Compute**：只用于少量关键 case 的 profiling 与瓶颈解释。

我们自己重点实现的是：

- Experiment Runner；
- workload / search-space / protocol 配置层；
- official / extended / pass-aware tuning 的编排；
- correctness；
- telemetry；
- randomized / interleaved independent-round scheduling；
- research SQLite metadata；
- 统计分析、weak-regime detection、Oracle；
- External Research Baseline adapter；
- 最终 Specialized Kernel / Path。

### 2.2 第三方源码边界

CCCL 必须作为 **pinned third-party dependency** 放在项目独立第三方目录中，原则上只读：

```text
third_party/cccl/
```

不应为了方便直接进入 CCCL 内部源码长期“魔改”。

- CUB policy tuning 优先使用 public policy selector / `cuda::execution::tune` 等官方接口；
- Stage A 尽量直接运行 NVIDIA 官方 benchmark/tuner；
- Stage B/C 用项目侧 adapter 扩展 policy，而不是篡改 upstream；
- 若未来为了机制研究不得不 patch 上游，必须单独标记为 `Modified CUB Experimental`，不能继续冒充 `CUB Tuned`；
- `third_party/` 下的任何改动都应被工程规范禁止或显式审查。

### 2.3 NVBench 依赖

当前 CCCL 自身 CMake 已具备拉取固定 NVBench SHA 的机制。因此项目优先让 **CCCL 自己获取其兼容 NVBench**，不额外维护另一套随意版本的 NVBench，除非后续明确有必要。

---

## 3. 评估模型中的核心概念

统一采用：

```text
Device
+
Workload
+
Implementation
+
Policy
+
Measurement Protocol
    ↓
Observed Performance
```

### 3.1 Device

硬件本身，例如：RTX 4060 Laptop GPU、Compute Capability、SM 数、显存、L2 等。

GPU 型号不属于 workload。

### 3.2 Workload

描述“要做什么 Reduce”：

- N；
- datatype；
- operator；
- init；
- layout；
- alignment / input offset；
- input distribution / input seed；
- tail / boundary 特征。

### 3.3 Implementation

描述“用哪种算法/Kernel 结构做”：

- CUB DeviceReduce；
- External Research Kernel；
- Our Specialized Kernel。

### 3.4 Policy

描述“给定 Implementation 内用什么执行策略”：

- threads_per_block；
- items_per_thread；
- vec_size；
- reduce_algorithm；
- load_modifier；
- single_tile / multi_tile policy 等。

**CUB Default、CUB Official Tuned、CUB Pass-Aware Tuned 都属于同一个 Implementation（CUB DeviceReduce），只是 Policy 不同。**

### 3.5 Search Space

Search Space 不等于 Policy。

- **Policy**：一个具体点；
- **SearchSpaceSpec**：如何生成候选 policy，包括 range / enum / tied relationship / constraints / stage。

所有“最佳”必须写成：

> **Best Observed Policy within the Declared Search Space**

不宣称理论全局最优。

---

## 4. Primary Reduce Semantics V1

第一阶段主研究语义已经冻结：

| 项目 | Primary V1 |
|---|---|
| Operator | SUM |
| Input type | FP32 (`float`) |
| Accumulator / output | FP32 |
| Layout | 1D contiguous |
| Input residence | device-resident |
| Output | device-resident scalar |
| CUB API | `cub::DeviceReduce::Reduce` |
| Operator object | `cuda::std::plus<>` |
| Init | `0.0f` |
| OffsetT | 主轨 32-bit |
| Determinism | 主轨对齐 CUB `run_to_run` |

计时语义：

> **device-resident input → device-resident scalar output**

主计时区域只包含 Reduce execution，不包含：

- allocation；
- input generation；
- H2D；
- temporary-storage cold allocation；
- D2H；
- correctness checking。

INT32 可作为 secondary exact-check / sanity track；FP64、MAX、MIN 等不进入 V1 主线，除非后续实验需要扩展。

---

## 5. Evaluation Workload Suite V1

### 5.1 Core Tuning Set：固定 11 个点

主 Global tuning objective 使用固定 logarithmic sweep：

```text
2^8, 2^10, 2^12, 2^14, 2^16, 2^18,
2^20, 2^22, 2^24, 2^26, 2^28
```

共 11 个 N。

特点：

- 在 tuning 前固定；
- 不依赖 candidate policy；
- 从 tiny latency regime 覆盖到 large streaming regime；
- 相邻点规模 4×；
- 用于 Project Global Score；
- 不因为某一区域多放 probe 就提高其无意权重。

### 5.2 Official Anchor Set

保留 NVIDIA 当前 CUB Reduce benchmark 常见官方 anchor：

```text
2^16, 2^20, 2^24, 2^28
```

用于 NVIDIA-compatible score / reproduction。

### 5.3 Static Tail / Boundary Probes

基础 evaluation 中加入官方 anchor 附近：

```text
2^k - 1, 2^k, 2^k + 1
k ∈ {16, 20, 24, 28}
```

与 Core 去重后构成基础 evaluation set。

### 5.4 Dynamic Stress / Diagnostic Workloads

后续动态生成：

- single-tile threshold `T-1 / T / T+1`；
- tile boundary；
- GPU wave / block filling boundary；
- vectorization eligibility boundary；
- irregular / tail-heavy N；
- alignment / input offset；
- 其他 profiling 驱动的 stress case。

**这些点用于 validation / diagnosis，不默认进入 Global tuning score。**

### 5.5 Evaluation Set 与 Tuning Objective Set 严格分离

这是已冻结的重要原则：

> **Evaluation Workload Set ≠ Tuning Objective Workload Set。**

不能因为 stress probe 更密就让该区域在 global score 中获得更大权重。

---

## 6. CUB Baseline 层级

最终至少区分：

1. **CUB Default**；
2. **CUB Tuned / Official-Space**；
3. **CUB Tuned / Extended-Space**；
4. **CUB Tuned / Pass-Aware** —— 最终 Strong CUB Baseline；
5. **CUB Per-N Oracle** —— 仅诊断，不是 deployable baseline；
6. 可选 **CUB Tuned / Regime-Aware Dispatch** —— 如果 Oracle 明显优于单一 global policy，且实现 runtime dispatch。

解释逻辑：

- Global policy 弱、Per-N Oracle 快：优先怀疑 **policy-selection / runtime-regime mismatch**；
- Global 与 Oracle 都弱，且 NCU 支持：结构性 weakness 证据才变强。

---

## 7. 当前已核实的 CUB 上游事实（Pin 后必须复核）

这些是前期对 CCCL 当前主分支的源码观察，**用于设计，但不是永久假设**。正式工程 pin 下 CCCL commit 后，Codex 必须重新核验，并把实际结果写入 experiment metadata。

### 7.1 当前官方 SUM tuner 搜索空间

观察到当前官方 SUM tuning benchmark 搜索：

- IPT：7..24 step 1 → 18 values；
- TPB：128..1024 step 32 → 29 values；
- vector load：2 / 4 → 2 values；
- BlockReduce algorithm：固定 `WARP_REDUCTIONS`；
- load modifier：固定 `LOAD_DEFAULT`；
- `multi_tile == single_tile`。

名义 variant 数：

```text
18 × 29 × 2 = 1044
```

### 7.2 当前 SM89 default 观察

前期源码观察显示，在当前 `run_to_run` 默认路径、CC >= 6 的 generic fallback 中，RTX 4060（SM89）会解析出近似：

```text
TPB = 256
IPT = 16
Vec = 4
Algorithm = WARP_REDUCTIONS
Load = LOAD_LDG
multi_tile == single_tile
```

因此当前 default single-tile nominal threshold 为：

```text
256 × 16 = 4096 = 2^12
```

这也是为什么 Core Set 保留 `2^12`，并在后续 stress 中重点检查 4095 / 4096 / 4097。

### 7.3 官方 tuner 与 default 并非完全同一空间

当前官方 SUM tuner variant 固定 `LOAD_DEFAULT`，而当前 observed default 使用 `LOAD_LDG`。所以 official 1044-space 并不是“严格包含 default 的全能力超集”。

因此 Stage A 只能叫 **Official-Space**，不能叫“全 CUB 最优搜索”。

### 7.4 Vectorization 有有效性条件

当前 CUB AgentReduce 中向量路径受：

- vec_size；
- `IPT % vec_size == 0`；
- pointer / alignment；
- datatype 条件；

等限制。名义 `vec=2/4` 不等于运行时一定走 vector path。

因此 Extended Search：

- 应记录 requested policy 与 effective path（若可得）；
- 可裁剪明显语义重复/无效 vector candidate；
- 不应把 nominal vector 参数直接当成“实际向量化已经发生”。

---

## 8. CUB Policy Search Protocol

不采用一个巨大的无脑 Cartesian search，而采用三阶段 protocol。

### 8.1 Stage A — `CUB Tuned / Official-Space`

**目的**：原样复现 NVIDIA 当前 SUM tuner 的公开搜索能力。

搜索空间：

```text
TPB: 128..1024 step 32
IPT: 7..24 step 1
Vec: 2,4
Algorithm: WARP_REDUCTIONS
Load: LOAD_DEFAULT
multi_tile == single_tile
```

名义 1044 variants。

这一层优先直接使用 NVIDIA CCCL 官方 benchmark + auto tuning infrastructure。

### 8.2 Stage B — `CUB Tuned / Extended-Space`

扩展 public CUB policy knob，但不盲目全量组合：

```text
Vec: 1,2,4
Algorithm:
  - WARP_REDUCTIONS
  - RAKING_COMMUTATIVE_ONLY
Load:
  - LOAD_DEFAULT
  - LOAD_LDG
multi_tile == single_tile（本阶段暂时）
```

TPB/IPT 候选区域由：

- Stage A global best；
- small-regime best；
- medium-regime best；
- large-regime best；
- CUB default neighborhood；

的并集决定。

不首轮纳入：

- generic RAKING（SUM 为 commutative，优先 commutative-only）；
- NONDETERMINISTIC algorithm（改变 primary determinism semantics）；
- 其他 cache modifier（除非 profiler 后有明确 cache hypothesis）。

若对原始 TPB/IPT 全笛卡尔扩展，理论会有 6264 variants，但**不计划盲目全部编译**。

### 8.3 Stage C — `CUB Tuned / Pass-Aware`

最终 Strong CUB Baseline 必须允许：

```text
multi_tile != single_tile
```

理由：CUB public `ReducePolicy` 本身暴露两套 pass policy，dispatch 也实际分别使用；如果仍强制 tied policy，就可能把 small-N weakness 误诊为 structural weakness。

禁止对两套 pass 做完整平方笛卡尔积：

```text
6264^2 ≈ 39,237,696 policy pairs
```

采用 coordinate / staged tuning：

1. 固定 single，调 multi（中大 N）；
2. 固定 best multi，调 single（小 N + transition + 大 N validation）；
3. 合并 best multi + single，在完整 Core Set 重测；
4. 若交互仍明显，再做一次 Multi → Single → Multi refinement；
5. 否则停止。

最终名称：

> **CUB Tuned / Pass-Aware — Strong CUB Baseline**

### 8.4 Search boundary expansion rule

若最优候选落在声明范围边缘，例如：

- IPT = max；
- TPB = min；

且方向继续可合法扩展，则必须向外 probe，避免“搜索边界假最优”。

若 optimum 位于内部且邻居已明显变差，则无须机械扩展。

### 8.5 Small-N single_tile search

不强制把 official `TPB>=128 / IPT>=7` 当作 small-N 真理。

原则已拍板：

> **Stage C 的 targeted single-tile search 可以扩到更小 TPB/IPT。**

但具体下探到多少由 Pilot / small-N data 决定，见后文。

---

## 9. Tuning Objective / Scoring Protocol

### 9.1 Project Global Score

Primary Global Policy 以 Core Tuning Set 11 个 workload 的 **等权 geometric-mean speedup** 排序：

```text
speedup(N) = T_CUB_Default(N) / T_policy(N)
```

```text
ProjectGlobalScore
= geometric mean of speedup(N), N ∈ CoreTuningSet
```

采用几何平均而非简单算术平均，是为了：

- 对 multiplicative speedup 更自然；
- 让 2× 与 0.5× 在 log-space 中对称；
- 降低少数 heroic win 掩盖严重 regression 的风险。

### 9.2 NVIDIA Native Score

为了复现 NVIDIA 自身 tuning 逻辑，另保留：

- 官方四个 anchor；
- importance-ordered `{io}`；
- NVIDIA 当前 weighted arithmetic speedup。

数据库与分析中必须明确区分：

```text
score_nvidia_native
score_project_global
```

不能混称“score”。

### 9.3 Multi-Tile tuning objective

固定：

```text
2^16, 2^18, 2^20, 2^22, 2^24, 2^26, 2^28
```

等权 geometric mean。

### 9.4 Single-Tile tuning objective

固定：

```text
2^8, 2^10, 2^12, 2^14, 2^16
```

等权 geometric mean。

### 9.5 Candidate-dependent boundary 不进入候选排名

禁止：

```text
Policy A 在 A 自己的 threshold±1 上打分
Policy B 在 B 自己的 threshold±1 上打分
```

然后比较 aggregate score。

候选排名 workload 必须固定；candidate-specific boundary 只用于 finalist validation / diagnosis。

### 9.6 Regression Guardrail

Global Winner 不只看 aggregate score，还必须通过：

- correctness；
- noise-aware regression guardrail。

**具体百分比不提前固定。**

最终判定依据 A/A Pilot 得到的 empirical noise band 与 independent-round evidence。

若某 Core workload 被可靠分类为真实 `SLOW`，则该 policy 不应作为 global Strong Baseline winner。

若仅 `AMBG`，需要增加验证，不自动判死刑。

### 9.7 Tie-break

若两个 candidate 的 global score 差异落在 measurement noise 内，优先 worst-case speedup 更好的 candidate。

### 9.8 Per-N Oracle

定义：

```text
Oracle(N) = fastest observed CUB policy at N
```

用途：诊断 global policy 与 per-N potential 的差距。

它不是 deployable baseline，除非我们显式实现 runtime dispatch。

---

## 10. Primary Measurement Protocol

### 10.1 主语义：Cold single-call GPU time

Primary benchmark 使用：

- NVBench GPU timing；
- cold measurement；
- `no_batch`；
- 每个 sample 一次 Reduce call；
- NVBench 控制 clean L2 starting condition；
- allocation / transfer / correctness 不计时。

不把 batch repeated-hot execution 混入主结果。

### 10.2 两种 warm-up 必须分开

1. **NVBench state warm-up**：处理首次执行、lazy init 等短期瞬态；
2. **System thermal/clock preconditioning**：让 Laptop GPU 进入稳定温度/功耗/Boost 区间。

两者不可混为一谈。

### 10.3 System preconditioning

规则已冻结：

> 正式 run 前持续执行代表性 GPU workload，直到 temperature / clock / power 进入稳定工作区间。

但以下具体值必须由 Pilot 决定：

- 预热时长；
- 稳定判据；
- 温度允许漂移；
- clock / power 允许漂移。

### 10.4 Laptop 环境控制

至少：

- AC 供电；
- 固定厂商 performance mode；
- 固定 MUX/GPU mode（如适用）；
- 关闭明显后台 GPU workload；
- 固定 driver / CUDA / CCCL / NVBench；
- preconditioning；
- telemetry；
- randomized / interleaved order；
- independent rounds。

若可可靠锁频，可使用；**实验成立不依赖必须锁频**。

### 10.5 Tuning / discovery sampling

使用 NVBench：

```text
stopping criterion = entropy
no_batch
```

用于大量 candidate 的快速筛选。

### 10.6 Final confirmation sampling

V1 默认：

```text
stopping criterion = sample-count
100 cold samples / state / independent round
9 independent rounds
```

这是 Final Results Protocol 的初始冻结值。

但如果 Pilot 证明 tiny-N 等区域在该设置下仍无法可靠分类，可增加 samples / rounds；**只允许向更可靠方向调整，调整必须写入新的 protocol version。**

### 10.7 Randomized + interleaved paired design

Final Benchmark 不允许：

```text
先全部 Default
再全部 Tuned
再全部 Ours
```

而应在 round 内随机 N 与 implementation 顺序，并让同一 N 的 baseline/candidate 尽量时间相邻。

每轮计算 paired speedup：

```text
s(round,N) = T_Default(round,N) / T_Candidate(round,N)
```

### 10.8 统计单位

NVBench 一轮内部的 100 samples 不是 100 个独立系统实验。

- state 内：用 median 等 robust summary；
- 系统层：以 independent round 为统计单位。

speedup 使用 log-space 聚合；最终可对 independent-round log-speedup 做 bootstrap interval。

### 10.9 A/A Noise Pilot

用相同 CUB Default 作为 A 与 A，完整走 randomized/interleaved protocol。

理论 speedup = 1；观察到的偏离用于估计 empirical noise floor。

最终 FAST / SAME / SLOW / AMBG 判定应结合：

- empirical A/A noise band；
- independent-round interval；
- NVBench robust compare 可作为 secondary sanity check。

### 10.10 Profiler 与 benchmark 分离

- 正常性能数字：NVBench normal measurement；
- Nsight Compute：少量 representative case；
- profiling 结果不能与正常 NVBench time 混作同一性能图。

原则：

> **NVBench 找现象，Nsight Compute 解释现象。**

---

## 11. Correctness 与 Determinism

### 11.1 Integer

Exact check。

### 11.2 FP32 SUM

不同 reduction tree 允许合法浮点顺序差异，因此：

- 不默认 bitwise equality；
- 使用统一 tolerance；
- 所有实现相同 correctness requirement；
- correctness 不计入性能 timing。

**FP32 `rtol/atol` 具体值待 Pilot 数据拍板。**

Pilot 需覆盖：

- 多个 N；
- 多个输入 seed / distribution；
- 至少 CUB Default 与若干合法不同 policy；
- 高精度 host/reference result；
- 记录 abs/rel error envelope。

### 11.3 Determinism

Primary track 采用与 CUB default 相容的 `run_to_run` 语义。

NONDETERMINISTIC / atomic-based variant 若后续研究，必须作为不同语义 track，不与 primary 直接混排。

---

## 12. Result / Experiment Data Model

### 12.1 三层核心架构

```text
Raw Evidence
    ↓
Normalized Research Database
    ↓
Derived Analysis / Figures
```

- **NVBench JSONBIN + sidecar**：原始测量事实；
- **Our SQLite**：科研语义、索引、统一 metadata；
- **Analysis**：speedup / GM / CI / Oracle / weak-regime 等可重建结果。

CUB tuner 自己的 SQLite 仅作为 tuning 中间产物/cache，不作为全项目 canonical DB。

### 12.2 Experiment / Case / Run / Measurement 分层

- `experiment_id`：一次完整 resolved experiment configuration；
- `case_id`：Device + Workload + Implementation + Policy + Protocol；
- `run_id`：一个 independent round；
- `measurement_id`：case × run × attempt。

Round 不进入 case identity。

失败重试不得覆盖历史 attempt；raw experiment data append-only。

### 12.3 Policy schema

从第一天支持：

```text
multi_tile:
  TPB
  IPT
  Vec
  Algorithm
  LoadModifier

single_tile:
  TPB
  IPT
  Vec
  Algorithm
  LoadModifier
```

并保留：

```text
requested_policy
resolved_policy
search_space_id
origin
```

### 12.4 Workload schema

至少：

```text
N
datatype
operator
init
layout
alignment
input_offset
input_distribution
input_seed
suite_tags[]
```

同一个 workload 可同时属于多个 suite tag，例如：

```text
["core", "official_anchor"]
```

### 12.5 Static environment 与 dynamic telemetry 分离

Static：

- GPU properties；
- driver；
- CUDA；
- CCCL commit；
- NVBench version/commit；
- compiler；
- OS；
- compiler flags；
- target arch；
- power/performance mode。

Dynamic：

- temperature；
- SM clock；
- memory clock；
- power；
- P-state；
- throttle indicators。

### 12.6 Raw samples 不重复作为 SQLite 的第二真相源

NVBench JSONBIN 已有 raw sample sidecar，因此 Our SQLite 只保存：

```text
raw_samples_path
sha256
sample_count
```

以及 query 友好的 summary statistics。

### 12.7 Derived metrics 不属于 raw measurement

以下均为可重建分析：

- speedup；
- global GM；
- confidence interval；
- Oracle Gap；
- FAST / SAME / SLOW / AMBG；
- weak-regime classification。

如果 cache，必须带 analysis version / git commit / baseline definition。

### 12.8 Reproducibility

Final experiment 至少记录：

- project git commit / dirty state；
- dirty 时保存 git diff artifact；
- CCCL commit；
- NVBench commit/version；
- resolved config manifest；
- benchmark binary SHA-256；
- dependency lock；
- raw artifacts SHA-256。

---

## 13. Weak-Regime 与 Structural-Weakness Gate

只有经过以下链路仍存在稳定性能异常，才允许称“结构性 weakness 候选”：

```text
CUB Default
→ Official-Space Tuned
→ Extended-Space Tuned
→ Pass-Aware Strong CUB
→ Per-N Oracle Diagnostic
→ repeated measurement
→ Nsight Compute explanation
```

若只是：

- Default 弱，Tuned 快：是 default mismatch；
- Global Tuned 弱，Oracle 快：优先考虑 regime-aware policy / dispatch；
- Stress point 单点异常但不稳定：不直接 structural claim；
- 未超过 noise：不算 weak regime。

**weak-regime 的具体数值阈值不提前固定**，在 measurement noise 与 Strong CUB 实际数据出来后，由网页端 GPT 在阶段 gate 中拍板。

---

## 14. External SOTA 与 Specialization 的决策原则

### 14.1 External SOTA 不预选

只有 weak regime 明确后才：

1. 明确 workload / bottleneck；
2. 定向检索相关论文、实现、benchmark；
3. 判断语义是否可对齐；
4. 选择真正可复现的 External Research Baseline；
5. 再进入 specialization。

### 14.2 Specialized Kernel 独立实现

初期作为独立 implementation 放入 Harness，不直接改 CUB 内核。

### 14.3 Specialized 后必须 Re-Tuning

结构改变后，原 CUB policy 不再自动适用。

Specialized Search Space、tuning strategy 都必须在具体 kernel design 出来后再定。

---

## 15. Pilot 不采用“一次性 Pilot”，而采用分阶段 Pilot

这是正式拍板。

原因：不同参数依赖不同前序信息。比如：

- measurement noise 可以一开始测；
- tuned-policy threshold 必须先有 policy 才能生成；
- weak-regime threshold 必须先有 Strong CUB data；
- external SOTA 必须先知道 weak regime；
- specialized search space 必须先知道 kernel structure。

因此正确模式是：

> **阶段 Pilot → 拍板当前可决定的参数 → 再进入下一阶段。**

而不是先跑一个“大 Pilot”企图拍完所有未来参数。

---

## 16. Pilot 阶段规划

### P0 — Toolchain / Official-Path Smoke Pilot

目标：证明官方地基可用。

必须完成：

- 识别 GPU / CUDA / compiler / OS；
- pin CCCL commit；
- 不改 upstream；
- 构建至少一个官方 CUB Reduce SUM benchmark；
- 让 CCCL 按官方机制获取兼容 NVBench；
- 成功运行 CUB Default 的少量 N；
- 导出 NVBench JSON/JSONBIN；
- 验证项目侧 parser 能读取结果；
- 验证 telemetry 命令可用；
- 验证 correctness path 可运行。

P0 **不做正式性能结论**。

P0 后拍板：

- 当前 pinned CCCL / NVBench；
- 实际官方 benchmark/tuner 路径；
- 当前 default resolved policy（若能获取）；
- 是否存在 Windows/工具链阻塞；
- 工程 V1 是否具备进入 P1 的条件。

### P1 — Measurement / Noise / Correctness Pilot

选代表 workload：

- tiny；
- transition；
- medium；
- large streaming。

主要实验：

1. CUB Default A/A paired/interleaved repeats；
2. 多个 independent rounds；
3. 连续记录 pre/post telemetry；
4. 比较不同 preconditioning 长度/稳定判据；
5. 检查 100 samples × 9 rounds 是否足够稳定；
6. FP32 correctness error envelope。

P1 后拍板：

- thermal preconditioning protocol；
- valid/invalid environment rule；
- empirical noise band；
- regression guardrail 统计规则；
- FP32 tolerance；
- Final Protocol 是否保留 100×9 或上调；
- tiny-N 是否需要额外 sample effort。

### P2 — Tuning Feasibility / Search-Space Pilot

目的不是直接宣布 Strong CUB，而是估算搜索成本与边界。

至少测：

- official tuner 单 variant compile/run 成本；
- 代表性 variant 子集；
- CUB tuning DB / resume 行为；
- official 1044-space 在本机的预计总成本；
- Stage A score 分布与 regime ranking；
- small-N 对 TPB/IPT 下探的初步敏感性；
- vector candidate 的实际有效性/重复性（可获得时）。

P2 后拍板：

- Stage A 是否完整 exhaustive 1044；
- 若不完整，如何分 shard / staged coverage；
- Stage B 候选 region 与 Top-K / regime-union 数量；
- Stage C single-tile 的具体 TPB/IPT 下探范围；
- search boundary expansion 的首轮范围；
- tuner 并行度 / timeout / resume protocol。

### P3 以后不是“一次性 Pilot”，而是阶段内 adaptive validation

例如 Strong CUB policy 出现后才生成：

```text
threshold-1 / threshold / threshold+1
```

weak regime 出现后才决定：

- NCU cases；
- literature query；
- external SOTA；
- specialized hypothesis。

这些都属于后续阶段的 adaptive experiment，而非开工前可以一次性确定的 Pilot。

---

## 17. 当前仍明确待实验拍板的项目

| 项目 | 何时决定 |
|---|---|
| pinned CCCL / NVBench 实际版本 | P0 |
| 当前 commit 的 Default resolved policy | P0 |
| preconditioning 时长/稳定判据 | P1 |
| thermal / clock invalid threshold | P1 |
| empirical noise band | P1 |
| FP32 rtol / atol | P1 |
| 100 samples × 9 rounds 是否需要加码 | P1 |
| Stage A 是否完整 1044 exhaustive | P2 |
| Stage B regime-aware candidate 数量 | P2 |
| small-N single_tile TPB/IPT 下探数值 | P2 |
| search-space boundary 外扩具体范围 | P2/正式 tuning |
| weak-regime threshold | Strong CUB 数据后 |
| 是否需要 regime-aware dispatch | Global vs Oracle 后 |
| NCU representative cases | Weak-regime 后 |
| External SOTA | Profiling + 定向文献调研后 |
| Specialized Kernel 结构 | Profiling + SOTA 后 |
| Specialized tuning space | Kernel 实现后 |
| portability 是否开展 | 主线完成且时间允许后 |

---

## 18. 研究阶段的停止/决策 Gate

任何阶段结束都不能默认“自动进入下一阶段”。

至少要问：

1. 数据是否有效？
2. correctness 是否通过？
3. measurement noise 是否可接受？
4. 当前现象是否稳定跨 round？
5. 现有结论是否可能由 policy/search-space 限制解释？
6. 是否已经有足够证据进入 profiler / literature / specialization？
7. 是否需要修改 workload / protocol / search space？

网页端 GPT 在每个 gate 基于 Codex 返回的 readable result 做下一轮 decision。

具体交互机制见《GPU_Reduce_多阶段实验与决策工作流.md》。

---

## 19. 当前状态

截至本版：

- 研究主线已冻结；
- Primary Reduce Semantics V1 已冻结；
- Core / Official / Stress workload 分层已冻结；
- CUB Stage A/B/C tuning 结构已冻结；
- Global score / NVIDIA native score 已冻结；
- Measurement / noise protocol 框架已冻结；
- Experiment identity / result architecture 已冻结；
- 第三方 CCCL 只读复用原则已冻结；
- Pilot 采用 staged pilot 已冻结。

因此项目已经具备正式进入 **Harness V1 工程实现 + P0 Pilot** 的条件。

