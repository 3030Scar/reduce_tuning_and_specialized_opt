# GPU Reduce 统一评估框架设计思路

> **文档定位**：本文件只负责记录 GPU Reduce 课题在“研究方法、评估逻辑、实验原则、关键技术决策”层面的讨论结论与拍板结果。  
> **不负责**：具体代码目录、类/模块实现、构建命令、部署步骤、某一轮实验的临时执行命令。工程实现请见《GPU_Reduce_工程框架设计.md》，阶段推进请见《GPU_Reduce_多阶段实验与决策工作流.md》。  
> **重要原则**：本文件中的“已拍板”内容默认持续有效；只有后续真实实验数据、上游依赖版本变化或新的研究证据足以推翻时才修改。对于必须依赖 Pilot/前序实验才能决定的数值，本文件明确标记为“待实验拍板”，不提前拍脑袋固定。

## 0. 最高优先级研究目标：Device/Workload-Specific CUB Optimization（2026-09-01 纠偏）

> **本节是对项目目标的澄清，不删除后文既有研究细节。若后文某些历史表述与本节冲突，应按本节重新解释或在对应位置修正；历史实验事实本身继续保留。**

本项目当前首先要优化的不是“一条能够在所有 GPU、所有 N、所有 workload 上普适超过 CUB Default 的统一策略”，而是：

> **在当前 RTX 4060 Laptop GPU 与预先冻结的 workload suite 上，充分利用 CUB 官方/公开 tuning 能力、扩展 policy search、per-workload selection 与 runtime dispatch，使 CUB 在这台设备和这些 workload 上达到尽可能强的 Best Observed Performance。**

因此：

- 允许不同 workload 使用不同 CUB policy；
- 在当前 Primary FP32 SUM V1 中，workload 的主要变化轴是 `N`，因此允许 exact per-N policy dispatch；
- 极端情况下，Core-11 的 11 个 N 可以对应 11 个不同 policy；
- 某个 policy 在 workload A 上快、在 workload B 上慢，不应因此整体否定；正确做法是 A 选该 policy、B 选 Default 或 B 自己的更优 policy；
- CUB Default 永远是安全候选；未知或尚未确认的 workload 默认回退 CUB Default；
- `Project Global Score` 与“Best Single Global Policy”继续保留，但它们是重要的辅助评价，不再是唯一或最高级最终优化目标；
- 任何 correctness、环境有效性和公平 benchmark 前提下真实可重复的正收益，无论 `+0.5%`、`+1%`、`+2%` 或更高，都应按实际幅度作为优化成果记录，不再设置统一的 3%/5% 门槛决定“算不算优化”。

### 0.1 Current per-N primary objective and selection contract (B/index6)

`WorkloadKey = exact N` is frozen for Primary FP32 SUM V1. For each known Core N, ranking is based only on the valid performance observed at that N. The eligible set is CUB Default, Best Single Global, all relevant retained evidence, and new per-N candidates. The final selector is exactly:

```text
SelectedPolicy(N) = fastest valid independently confirmed policy observed at N
if no tuned policy is faster than Default at N: CUB Default
unknown, unsearched, or unconfirmed N: CUB Default
```

Best Single Global is a candidate at every N, not a global veto or universal replacement. Other-N regressions, global GM/rank, worst-case single-policy behavior, and a historical contiguous-range selector result are analysis fields only; they cannot affect the current N's candidate ranking or winner.

### 0.2 Aggressive optimization and evidence economy (B/index6)

Search must actively explore each N's local region and continue a positive boundary direction. Any correct, valid discovery candidate observed faster than Default remains in that N's finalist pool regardless of gain size, global aggregate, historical rejection, or other-N behavior. Do not introduce a uniform 3%/5% threshold, a retrospective 7/9-style gate, or repeated confirmation loops. Discovery locates candidates; only Default, Best Single, and the small per-N finalist set receive the 5-round (up to 9-round only when still indistinguishable) final comparison.

Legacy material-gain, no-regression, contiguous-range, weak-regime, Oracle, and structural profiling gates remain preserved as **HISTORICAL OBJECTIVE / HISTORICAL GATE** records. They do not constrain the current workload-aware selection unless a current decision explicitly says so.

本项目要证明的“可推广性”也不是：

> 把 RTX 4060 上找到的一组具体 policy 参数原样搬到所有 GPU。

而是：

> **证明一套 Hardware/Workload-Aware Autotuning → Per-Workload Selection → Independent Confirmation → Runtime Dispatch 的优化方法。换 GPU 或换 workload 后，重新运行同一套方法，生成适合新设备/新 workload 的 policy map。**

因此，**可迁移的是优化思路与工作流，不是具体 policy 参数。**

同时，原有的 Nsight Compute、External Research Baseline / SOTA、Specialized Reduce Kernel / Path 路线继续保留。它们的正确定位调整为：

1. 当前优先把 CUB tuning + workload-aware dispatch 做到目标设备/目标 suite 的最好；
2. 若之后仍存在有价值的性能现象、时间允许或答辩需要进一步结构性成果，再进入 profiling；
3. 根据 profiling 现象定向寻找 SOTA / 强实现；
4. 必要时设计 Specialized Kernel / Path，并对新结构重新 tuning；
5. Specialized 可以进一步成为 workload-aware dispatch 的一个分支。

也就是说，**Specialization 是后续可继续深入的第二层优化，不再是证明 CUB tuning 成果成立的必要条件，也绝不会从项目文档中删除。**

---

## 1. 研究主线与课题定位

本课题研究：

> **Hardware- and Workload-Aware GPU Reduce Performance Optimization**  
> **面向硬件与工作负载特征的 GPU Reduce 性能优化。**

核心研究问题不是“从零重新实现一个教学版 Reduce，然后逐步加入 shared memory / warp shuffle”，而是：

1. 以 NVIDIA CUB DeviceReduce 作为工业级强基线；
2. 先通过 CUB 官方/公开 policy tuning 能力尽可能排除 **default policy mismatch**；
3. 不再强制所有 workload 共用一条 tuned policy：对冻结 workload suite 做 per-workload / per-N candidate selection 与 independent confirmation，并实现 runtime dispatch，构建当前目标 GPU + workload suite 上的 **Workload-Aware Tuned CUB**；
4. 同时保留 Best Single Global Policy 作为重要辅助 baseline，用于量化“统一策略折中”与“workload-aware selection”之间的差距；
5. 在 workload-aware tuned CUB 基础上继续寻找 **tuning / dispatch 后仍稳定存在的 weak regime**；
6. 通过 Nsight Compute 等工具判断该 weak regime 是 policy 选择问题、runtime regime mismatch，还是现有 CUB kernel structure 无法解决的结构性瓶颈；
7. weak regime 明确后再定向调研同类论文 / SOTA / 强实现；
8. 在外部强基线与 profiling 证据基础上形成自己的 optimization hypothesis；
9. 实现独立的 Specialized Reduce Kernel / Path，并在结构改变后重新 tuning；
10. 最终将收益拆分为 default、global-policy tuning、per-workload selection/dispatch、pass-aware tuning、structural specialization 等不同来源。

因此，正确叙事是：

```text
CUB Default
    ↓
CUB Policy Tuning
    ↓
Per-Workload Candidate Selection
    ↓
Independent Confirmation
    ↓
Workload-Aware Tuned CUB Dispatch
    ↓
Best Single Global Policy（辅助对照）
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
必要时纳入 Workload-Aware Dispatch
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

Core-11 使用固定 logarithmic sweep。它继续用于 Best Single Global Policy 的 Project Global Score，同时也是 Workload-Aware Tuned CUB 的固定 per-workload optimization/evaluation suite：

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
- 用于 Project Global Score（评价单一 global policy）；
- 同时用于逐 N 的 candidate ranking、independent confirmation 与最终 workload-aware dispatch；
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
4. **CUB Tuned / Pass-Aware**；
5. **Best Single Global CUB Tuned** —— 一条 policy 覆盖完整 Core-11 的辅助强基线；
6. **CUB Per-N Oracle / Per-Workload Oracle** —— discovery/selection 候选来源；若仅由同一批 search data 计算，则不是 final deployable result；
7. **Confirmed Workload-Aware CUB Tuned / Dispatch** —— 每个 workload winner 经独立确认后实际实现 runtime dispatch；这是当前目标 GPU + 冻结 workload suite 上的 primary optimized CUB。

解释逻辑：

- Global policy 弱、Per-N Oracle 快：优先怀疑 **policy-selection / runtime-regime mismatch**，并优先把 Oracle 候选通过独立确认转化为 workload-aware dispatch；
- 某个 policy 只在部分 workload 快：保留其局部价值，只让这些 workload 选择它；
- Workload-Aware Tuned CUB 之后某些 workload 仍弱，且 NCU 支持：结构性 weakness 证据才变强。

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

对于 Best Single Global CUB Tuned，Pass-Aware 搜索必须允许：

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

> **CUB Tuned / Pass-Aware — Best Single Global Strong CUB Candidate**

目标纠偏后，这一候选不再自动等于最终 primary optimized CUB；最终 primary optimized CUB 可以是多个 Official / Extended / Pass-Aware per-workload winner 组合成的 Workload-Aware Dispatch。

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


### 9.0 Primary Workload-Aware Objective（2026-09-01 目标纠偏）

从本次目标纠偏起，最终 primary optimized CUB 的目标函数定义为：

```text
SelectedPolicy(w)
=
fastest independently confirmed valid CUB policy for workload w
```

```text
WorkloadAwareScore
=
geometric mean [
  T_CUB_Default(w) / T_SelectedPolicy(w)
]
for w in frozen Core-11
```

当前 Primary FP32 SUM V1 中 workload 的主要变化轴是 `N`，因此允许：

```text
SelectedPolicy(N)
```

以及 exact per-N runtime dispatch。

CUB Default 本身永远属于候选集合；若某个 workload 没有 confirmed positive tuned policy，则该 workload 选择 Default。

重要含义：

- 不要求某一条 tuned policy 在所有 N 上都获胜；
- 某 policy 在 A 上快、B 上慢，只影响 B 不选它，不会抹掉 A 上的优化；
- discovery Per-N Oracle 可以作为候选来源，但最终 selector 必须通过 independent same-protocol confirmation；
- Best Single Global Policy、Project Global Score、NVIDIA Native Score全部继续保留，用于辅助比较和历史兼容，但不再是唯一 primary objective。

### 9.1 Project Global Score（Best Single Global Policy 的辅助指标）

当评价“一条 policy 覆盖整个 Core-11”时，Primary Global Policy 仍以 Core Tuning Set 11 个 workload 的 **等权 geometric-mean speedup** 排序：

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

Best Single Global Winner 不只看 aggregate score，还必须通过：

- correctness；
- noise-aware regression guardrail。

**具体百分比不提前固定。**

最终判定依据 A/A Pilot 得到的 empirical noise band 与 independent-round evidence。

若某 Core workload 被可靠分类为真实 `SLOW`，则该 policy 不应作为 **Best Single Global Strong Baseline winner**。但这不否定该 policy 在其他 confirmed-positive workload 上的局部价值；Workload-Aware selector 可以只在受益 workload 选择它。

若仅 `AMBG`，需要增加验证，不自动判死刑。

### 9.7 Tie-break

若两个 candidate 的 global score 差异落在 measurement noise 内，优先 worst-case speedup 更好的 candidate。

### 9.8 Per-N Oracle

定义：

```text
Oracle(N) = fastest observed CUB policy at N
```

用途：诊断 global policy 与 per-N potential 的差距，并为最终 workload-aware selector 提供候选。

仅由 discovery/search 数据得到的 Oracle 本身不是 final deployable baseline；**但 Oracle 中的 per-N winner 一旦经过独立 same-protocol confirmation，并被显式实现为 runtime dispatch，就可以转化为本项目的 primary Workload-Aware CUB Tuned baseline。**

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

正式性能实验使用 Adaptive Thermal Protocol V2：最短 60 s、最长 180 s、约 1 Hz telemetry、10 s bin。最近 3 个完整 bin 必须同时满足 P0 占比不低于 90%、SM clock median spread 不超过 30 MHz、memory clock median spread 不超过 50 MHz、power median 相对 spread不超过 3%、temperature median spread不超过 1.0 C，且无明确 non-idle throttle reason。180 s 未满足则该 performance segment 为 `INVALID_ENVIRONMENT`。

`B_strong_cub/index1` 的真实阻塞确认了两类控制不能混用：Thermal V2 的固定 CUB Default 负载仍以 power spread ≤3% 判断 thermal readiness；但 randomized heterogeneous Core-11 的跨 workload power spread 仅作为诊断 telemetry。该 performance period 的有效性改由 `anchor_guard_v1` 判断：同一 fixed Default Core-11 在 segment 前后测量，只有 global anchor 越出 guard envelope，且至少 3 个同方向越界 N（其中至少一个 Medium/Large）同时成立时，才作废该 16-candidate segment。一次 invalid 最多重试两次；tiny-N 的量化 `[1,1]` 不单独作废 segment。

Official-Space 结果同时保留 nominal policy 与 resolved policy。nominal label 用于忠实复现 pinned 1044-space；实际执行的 TPB/IPT/Vec、algorithm、load 与 single/multi pass policy 用于解释 alias、boundary 与后续 Extended-Space 边界。不得把 requested boundary 或 nominal Vec 直接解释为实际执行边界或已发生 vectorization。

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

这是 `final_cold_v2` 的冻结默认值。影响 winner、regression 或 gate 的 `AMBG` 从 9 rounds 定向扩展到 15 rounds；15 rounds 后仍不明确则保留 `AMBG`。不得自动把该加码扩大到全部 candidate；任何其他改变都需要新的 protocol version。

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

### 10.11 短周期 selection-grade 执行约束（2026-08-31）

本项目当前服务于短周期超算队选拔展示，而不是论文投稿。探索/选择阶段可由网页端 decision 明确采用 **selection-grade** 方案：缩小声明搜索空间、限制 finalist 数、减少 independent rounds、使用 adaptive early stop，或在收益已明显不足时停止 refinement。它必须与 publication-grade final confirmation 明确区分，且不能放宽 correctness、baseline semantics、raw evidence retention、失败记录保留、性能真实性或 pinned/clean `third_party` 的底线；不稳定结果也不得宣传为稳定结论。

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

Primary FP32 SUM correctness V1 已冻结为：

```text
rtol = 1e-5
atol = 1e-4
```

该 tolerance 已由多 N、多 seed、多 distribution、CUB Default 与合法 alternate policy 的高精度 reference envelope 支持。后续新实现不得自动放宽。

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
→ Pass-Aware / Per-Workload Candidate Pool
→ Per-N Oracle / Per-Workload Selection
→ Independent Confirmation
→ Confirmed Workload-Aware CUB Dispatch
→ remaining weak-regime repeated measurement
→ Nsight Compute explanation
```

若只是：

- Default 弱，Tuned 快：是 default mismatch；
- Global Tuned 弱，Oracle 快：优先把对应 workload 的 Oracle candidate 做 independent confirmation，并转化为 per-workload / exact-N dispatch；这属于可正式采用的 tuning 优化路径，而不仅是 diagnostic；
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
| `N=2^20` 是否能升级为 structural-weakness candidate | C/index2 Oracle conflict 已 `ORACLE_CONFLICT_UNRESOLVED`；C/index3 已据此转向 dispatch recovery，当前不进入 NCU |
| 是否需要 workload-aware dispatch | C/index4 只否定了冻结的 D2/D3 **粗粒度 contiguous-range selector**，不能外推为 per-workload / exact-N dispatch 无效；B/index9 已在 controlled protocol 下独立确认并冻结 exact-N Selector V3（unknown/unconfirmed N fallback Default）。是否扩展到新 search-space、workload 或 implementation 仍须新 decision |
| NCU profiling protocol、metrics 与执行范围 | C/index5 alignment fallback 未产生 profiling candidate；当前 Primary V1 不进入 NCU |
| External SOTA | 当前未授权；仅能由新的网页端 decision 在接受 negative closure 或版本化扩展语义后决定 |
| Specialized Kernel 结构 | 当前未授权；不得从 Primary V1 negative closure 自动推导 |
| Specialized tuning space | 当前未授权；Kernel 实现后才可由新 decision 定义 |
| portability 是否开展 | 主线完成且时间允许后 |

B/index3 已关闭 Extended/Pass-Aware tuning、categorical knob、small-N single-tile 与 search-boundary 继续外扩等旧待定项；C/index1 已冻结 selection-oriented classification threshold。C/index2 已完成 same-protocol Oracle gate，但结果为 `ORACLE_CONFLICT_UNRESOLVED`；C/index3 随后完成 analysis-only dispatch recovery，C/index4 独立验证的 D2/D3 都未通过 gate。C/index5 已执行预注册 alignment fallback，唯一确认候选未通过 material slowdown 与 policy-resistant gate，正式形成 `PRIMARY_V1_NO_ACTIONABLE_WEAK_REGIME`。不得自动重启 tuning、运行 NCU、重设 dispatch、扩展 alignment、external SOTA 或 specialization。

**2026-09-01 目标纠偏解释**：上述关闭/禁止项仍对“旧 global-policy refinement、D2/D3 range dispatch、structural weak-regime 自动推进”有效；但用户已显式更正 primary objective，因此新的网页端 decision 可以有控制地重开 **per-workload candidate re-mining、targeted recovery tuning 与 exact per-N dispatch**。这不是删除历史 negative result，而是更换最终优化目标函数。External SOTA、NCU、Specialized 仍保留为后续研究层，不得自动执行，但也不得从文档中删除或宣告永久取消。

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

截至 2026-08-31：

- 研究主线已冻结；
- Primary Reduce Semantics V1 已冻结；
- Core / Official / Stress workload 分层已冻结；
- CUB Stage A/B/C tuning 结构已冻结；
- Global score / NVIDIA native score 已冻结；
- Measurement / noise protocol 框架已冻结；
- Experiment identity / result architecture 已冻结；
- 第三方 CCCL 只读复用原则已冻结；
- Pilot 采用 staged pilot 已冻结；
- P0/P1/P2 已完成并关闭；Stage A 与旧目标下的 Stage B 已完成并保留 canonical evidence。2026-09-01 用户目标纠偏后，允许通过新的显式 decision 重开 per-workload evidence re-mining / targeted recovery，而不是从零重跑旧 Stage B；
- `B_strong_cub/index1` 的旧 mixed-workload power blocker 保留为历史 evidence；index2 Official-Space 与 index3 bounded Extended/Pass-Aware closure 均已 `PASS`；
- `B_strong_cub/index6` 已 `PASS`（`results/experiments/exp_b501662c9d897e1e/`）：10 个非 1024 Core N 各完成 96 个 Wave-1 新 candidate、每个 N 完成 finalist H2H，真实 exact-N map 为 Default 4 / Best Single 1 / per-N tuned 6。其 9-round fresh selector GM 为 `1.0038245339x` vs Default、`0.9987459676x` vs Best Single；这不反向改变由 finalist H2H 预注册选择的 map，也不授权后续 CUB 搜索。

- `B_strong_cub/index7` 已 `PASS`（`results/experiments/exp_acb52bb49b06df25/`）：它在不新增 policy search 的条件下，对 index6 selector 进行 11 个 Core N 的 static identity/fallback audit 及 direct-vs-selector parity audit。所有 expected/actual branch/policy identity 匹配，unknown `N=257` fallback Default；3-round、仅边界 N 扩至 5-round 的 selection-grade parity 未发现持续 selector slowdown，故未确认可复现 selector defect。由 Phase-B direct comparator 预注册并冻结的 V2 map 为 Default 7 / Best Single 2 / per-N tuned 2。全新 same-run `9 rounds × 100 cold/no_batch samples/state × {Default, Best Single, Selector V2}` 的 Core-11 GM 为 V2 `1.0144306990x` vs Default、`1.0047019300x` vs Best Single，Best Single `1.0096832391x` vs Default；FP32 SUM V1 correctness 全通过。最终数据未用于改写 V2 map，逐 N regression 同样保留。该结果完成当前 CUB workload-aware optimization 的证据收口，但不授权下一阶段。
- `C_weak_regime/index2` 已 `PASS`：已直接复测 C/index1 遗漏的 B/index3/E1 FullObservedOracle exact policy；9 个有效 round 后为 `ORACLE_CONFLICT_UNRESOLVED`，不得将 `N=2^20` 称为 tuning-resistant 或 structural weakness。
- `C_weak_regime/index5` 已 `PASS`：预注册 alignment fallback 完成 `24/24` discovery states 和一个 `3×50` confirmation；未出现 `ALIGNMENT_PROFILING_CANDIDATE`，Stage C 正式为 `PRIMARY_V1_NO_ACTIONABLE_WEAK_REGIME`。
- `C_weak_regime/index6` 已 `PASS`（`results/experiments/exp_732d4038683f41a3/`）：这是 final workload-aware residual refresh，不重开旧 CUB search。它重建 B/index5/index7/index8 与 C/index1–index5 canonical evidence，并仅对 retained evidence 无法判别的 N=65536、N=4194304 执行冻结 `{Default, Best Single, Selector V2}` 三实现组 confirmation。两者在第 6 个有效 round 均为 Selector V2 正向（`1.022209×`、`1.021140×` vs Default），没有 policy-resistant structural residual；`N=2^20` 保持 `ORACLE_CONFLICT_UNRESOLVED` historical diagnostic，N=1024 保留 positive control。故 Primary V1 现正式为 `PRIMARY_V1_FINAL_NO_ACTIONABLE_PROFILING_TARGET`，D-stage 只有在新网页端 decision 令其成为 exploratory mechanism study 或更改研究目标时才可执行。

当前 Fast-Track policy 只能称 B/index3 声明空间内的 best observed **single-policy** candidate；C/index3 已按后续 historical decision 完成 dispatch recovery 和 raw timing audit，且没有因为 Oracle 冲突继续扩 `N=2^20` 证据或运行 NCU。目标纠偏后，最终 primary optimized CUB 不再要求由 Fast-Track 一条 policy 覆盖全部 workload，而允许从 retained/new candidate 中为每个 workload独立选择。

---

## 20. P1 冻结项与 P2 定位（2026-08-30）

P1 已通过，后续正式性能实验采用 Adaptive Thermal Protocol V2：CUB Default、FP32 SUM、`N=2^26`，最短 60 s、最长 180 s、约 1 Hz telemetry、10 s bin；最近 3 个完整 bin 同时满足 P0 占比不低于 90%、SM clock median spread 不超过 30 MHz、memory clock median spread 不超过 50 MHz、power median 相对 spread 不超过 3%、temperature median spread 不超过 1.0 C，且无明确非 idle throttle reason 时才进入测量。180 s 未满足则该性能 shard 为 `INVALID_ENVIRONMENT`。

A/A 噪声不再使用全局百分比。每个已校准 N 使用 independent-round paired log-speedup 的 95% bootstrap ratio interval 作为 `AAEnvelope(N)`。候选 CI 下界高于 `max(1, AAEnvelope.upper)` 才是 `FAST`；上界低于 `min(1, AAEnvelope.lower)` 才是 `SLOW`；完全落在经验噪声区间内才是 `SAME`，其余为 `AMBG`。影响 winner、regression 或 gate 的 `AMBG` 从 9 rounds 定向扩展到 15 rounds，15 rounds 后仍不明确则如实保留。

Final confirmation 保留每个 state 100 个 cold/no_batch samples，以 9 independent rounds 为默认统计单位。Primary FP32 SUM correctness V1 冻结为 `rtol=1e-5, atol=1e-4`，不得针对新实现自动放宽。

P2 只验证 official tuner 的 compile/run/cache/resume 可行性与成本、少量 official-space regime sensitivity、small-N TPB/IPT 下探边界及 Vec eligibility 可观测性。P2 sampled ranking 不是 Strong CUB winner，不触发 weak-regime、profiling、SOTA 或 specialization 结论。

---

## 21. B_strong_cub/index1/index2 Official-Space 状态（2026-08-31）

网页端 decision 已拍板：Official-Space 必须完整覆盖 pinned SUM nominal 1044-space，使用固定 seed、64 candidates/shard、compile-before-measure、Adaptive Thermal V2、Core-11 Project Global Score、official-4 NVIDIA-compatible score，以及 deterministic competitive-pool second pass。

工程侧已从 pinned source 生成并确认 1044 labels，三组低/中/高 representative 的 native exact path 与 project exact-policy path preflight 通过；其中 nominal `ipt_24.tpb_1024.ipv_2` 正确解析为 FP32 effective TPB 512，说明 requested 与 resolved policy 已分开记录。

`B_strong_cub/index1` 的历史正式状态仍为 `BLOCKED: REPEATED_INVALID_ENVIRONMENT_SHARD_1`：连续三个 segment 虽通过 fixed-load Thermal V2 ready，但旧协议把 mixed Core-11 的 workload-induced power spread 错作环境失效；这些 v2 timing 永不导入后续 ranking。

`B_strong_cub/index2` 已把 fixed-load thermal readiness 与 performance validity 分离：Thermal V2 保持不变，随机 mixed period 采用同一 Default workload 的前后 timing `anchor_guard_v1`。在继承的 immutable 1044 nominal manifest 上，9-round guard calibration、1044 个有效 pass1、86-label competitive pass2 与 ranking stability 均已完成，正式 handoff 状态为 `PASS`。resolved-policy audit 得到 804 个 unique resolved policy；alias equivalence 未获支持，故 pass2 仍按 nominal labels 独立执行，resolved view 仅作解释而不作 collapse。

这只允许报告 Official-Space 的 best-observed/competitive-pool evidence，仍不等于 Final Strong CUB。网页端 GPT 随后以 `B_strong_cub/index3/decision.md` 授权 bounded selection-grade Fast-Track：指定 E1 categorical screen、有限 E2 与小型 Pass-Aware closure。

`B_strong_cub/index3` 已在 retained canonical evidence `results/experiments/exp_b1e903c028bdf21d_attempt_20260831T170000` 上正式 `PASS`：120 个 E1 candidate、10 个 E2 finalist、15 个 Pass-Aware screen candidate、4 个 Pass-Aware finalist 与 3×50 selection/demo confirmation 均完成，correctness 无 unresolved failure。两遍 Extended best 为 `IPT=8, TPB=512, Vec=1, RAKING_COMMUTATIVE_ONLY, LOAD_DEFAULT` 的 tied policy，Project Global score 为 `1.022014`，仅比 Official leader 高约 `0.190` percentage point，未触发 material Extended/regime gain；Pass-Aware 相对最佳 tied policy 反而低约 `0.147` percentage point，故不保留。该 policy 成为本 decision 声明范围内的 Fast-Track Strong CUB；selection/demo confirmation 的 Global speedup 为 `1.011013`。这不是 publication-grade 结论，也不授权继续 CUB tuning 或自动进入 weak-regime/profiling；下一步仍由网页端 GPT 决定。

---

## 22. C_weak_regime/index1–index5 状态（2026-09-01）

在当时“寻找单一 global Strong CUB 并进入 structural weak-regime”的 historical objective 下，Stage B 已正式关闭，禁止无目标地继续扩大 CUB tuning。`C_weak_regime/index1` 已在 `results/experiments/exp_5c14c62bf38fd6e0/` 完成 Existing-Evidence Oracle Audit 与 fixed-policy diagnostic sweep：复用 B/index2 + B/index3 valid evidence 构造 Core-11 `FullObservedOracle`，并对 26 个冻结 diagnostic workload、7 个去重 inherited fixed policy 执行 `3×50` cold/no_batch、Adaptive Thermal V2、`anchor_guard_v1` 的 randomized/interleaved measurement。9-pair guard calibration 与 3/3 diagnostic rounds 均有效，correctness 0 unresolved failure，6 个 inherited exact-policy binary 加 Default 全部复用，0 rebuild。

本轮 selection-oriented 分类得到：10 个 `POLICY_SENSITIVE`、1 个 `TUNING_RESISTANT_CANDIDATE`（`N=2^20`）与 15 个 `ALREADY_GOOD_OR_LOW_PRIORITY`。`N=2^20` 的 Fast-Track speedup 三轮均低于 1，fixed-policy Diagnostic Oracle 仍约为 1.0；`N=2^20+1` 作为 low-priority paired boundary control 被选入下一轮候选。Large workload 没有出现三轮一致的 tuning-resistant regression，整体当前较低优先级；个别 large tail 的收益属于 policy-sensitive，不是 structural evidence。

`C_weak_regime/index2` 随后在 `results/experiments/exp_15b9c493f331effa/` 完成 same-protocol Oracle verification gate：只测 `N=2^20` 与 `2^20+1`，只比较 CUB Default、冻结 Fast-Track 与 C/index1 遗漏的 B/index3/E1 exact FullObservedOracle policy（`IPT=8, TPB=512, Vec=2, WARP_REDUCTIONS, LOAD_LDG` tied）。该 exact policy、E1 raw source 和已物化 binary SHA-256 均已核验；C/index1 fixed-policy set 确认未包含它。9 个有效 round（另有 1 个 append-only invalid attempt）均通过 correctness 与环境 gate，0 rebuild。

center `N=2^20` 的 same-protocol Oracle geometric-mean speedup 为 `1.012677`，95% ratio interval 为 `[0.997688, 1.025831]`，按 inherited per-N A/A envelope 属于 `AMBG`；Fast-Track 为 `0.998467`，同样 `AMBG`。`N=2^20+1` control 的两种 policy 均为约 `0.999851`，只作方向报告。故正式 outcome 为 `ORACLE_CONFLICT_UNRESOLVED`：不能继续称 `N=2^20` 为 tuning-resistant candidate、policy-sensitive confirmed 或 structural weakness；未具备自动进入 NCU 的条件。C/index3 随后按新 decision 完成 dispatch recovery；external SOTA 与 specialization 仍未拍板。

`C_weak_regime/index3` 已在 retained canonical analysis `results/experiments/exp_cf629fe8bd04a482/` 完成 Stage-C closure。C/index1 没有既有 dispatch artifact，故只从其完整 same-protocol `26 N × 7 policy × 3 round` matrix 重建 2-policy 与 3-policy contiguous-N selector；未重跑 benchmark、未新增 policy 或 build。最佳 2-policy selector 为 `N<=2^10 -> Extended_large_best`、`N>2^10 -> CUB_Default`，Core-11 相对 Fast-Track GM `1.021895×`、排除 `2^10` 后 `1.016521×`；`N=2^16` 的 aggregated worst 值虽为 `0.928318×`，但 round ratios 为 `1.0, 0.8, 1.0`，不是三轮稳定 regression。它满足冻结 material gate，故优先于更高 GM 的 3-policy selector，正式 outcome 是 `DISPATCH_PATH_PREFERRED`。

同轮直接审计 C/index2 `N=2^20` 的 27 个成功 state、2700 个 raw NVBench samples：56 个 raw timing level、minimum positive delta `3.19978426e-08 s`；历史 `1.033333×` 与同协议 `1.012677×` effect 分别约为 31.7 与 12.3 个 raw step，`timing_granularity_status=OK`、`two_p20_precision_limited=false`。但 dispatch material gate 已成立，按 decision 必须 early-stop：没有 alignment fallback、runtime dispatch、NCU、external SOTA 或 specialization。后续是否实现并独立验证 minimal dispatch，仍只能由新的网页端 `decision.md` 决定。

`C_weak_regime/index4` 随后在 `results/experiments/exp_b37d421f45727523/` 对 C/index3 的冻结 D2/D3 做了真正的 project-side N-only runtime dispatch independent validation。它从 C/index1/B/index3 provenance 精确核验 Default、Fast-Track、Extended_large_best 与 Official_leader，使用 Core-11 + `1023/1025/2048/4095/4097/8192` transition probes、Adaptive Thermal V2、`anchor_guard_v1`、randomized/interleaved `9×50` cold/no_batch measurement；correctness 无 unresolved failure，CCCL pin clean。D2 Core-11 GM 相对 Fast-Track 为 `0.998450×`（排除 `2^10` 为 `1.004253×`），D3 分别为 `0.993931×` 与 `0.993412×`，均未达到 material gate。D2 在 `N=1025` 相对 Fast-Track 出现 `9/9` 的稳定 >1% regression cliff，D3 另在 `N=2048` 出现 `7/9` 稳定回归；两者均未通过 transition robustness。故正式 outcome 为 `DISPATCH_POTENTIAL_NOT_CONFIRMED`：C/index3 仅保留 diagnostic selection value，不保留 deployable dispatch interpretation；不得在本轮后自行调 boundary、追加 policy、运行 NCU、external SOTA 或 specialization。

`C_weak_regime/index5` 随后在 `results/experiments/exp_01e00ff04b0a3184/` 完成 C/index3 预注册、此前因 dispatch early-stop 未执行的 alignment fallback。adapter 分配 `N+3` 个 FP32 element、逻辑 Reduce 长度固定为 `N`，只改变 device input pointer 的 element offset；`N=2^20/2^24/2^28`、offset `0/1/2/3` 与 Default/Fast-Track 完成 `24/24` discovery states。唯一确认候选为 `N=2^28, offset=1`，在 3 个有效 independent round、每 state 50 个 cold/no_batch samples 下，Default/Fast-Track alignment slowdown GM 为 `1.001088×` / `1.003148×`，correctness 0 unresolved failure、environment valid。它满足 policy-sensitive diagnostic，却未满足 >=3% material slowdown 或 policy-resistant gate；raw NVBench audit 的 106 个 timing levels、最小正 delta `3.166496753692627e-08 s` 给出 LOW quantization risk。故没有 `ALIGNMENT_PROFILING_CANDIDATE`，Stage C 正式关闭为 `PRIMARY_V1_NO_ACTIONABLE_WEAK_REGIME`，`D_profile_sota` 继续 `NOT AUTHORIZED`。

---

## 23. B_strong_cub/index5 Final Confirmation（2026-09-01）

`results/experiments/exp_ce067c562294027c/` 用版本化 `final_cold_v3_evidence_closure` 完成 B/index5，且没有新增 policy search。每个 state 使用 100 cold/no_batch samples，统计单位是 9 个有效 independent round，保持 Adaptive Thermal V2、`anchor_guard_v1`、FP32 SUM V1 correctness 与 randomized/interleaved paired design。此前 `exp_b2e7ab2b44433622/` 的 Phase-A 并非 Default-vs-Default A/A，保留 raw evidence 但不进入本轮 derived analysis。

N=1024 的 current A/A envelope GM 为 `0.996835×`，95% interval `[0.990536, 1.000000]`。冻结 policy 的 direct adapter 和实际 exact-N dispatch 都为 `1.250000× FAST`，95% interval `[1.250000, 1.250000]`；policy identity、resolved policy、correctness、timed region 与 selector parity 均通过，raw-timer risk 为 LOW。因此 `N1024_DISPATCH_OPTIMIZATION_CONFIRMED`。

冻结 Fast-Track single policy 的 fresh Core-11 round-level aggregate GM 为 `1.020638×`，95% interval `[1.015669, 1.025495]`，故 `BEST_SINGLE_GLOBAL_AGGREGATE_OPTIMIZATION_CONFIRMED`。这不构成无回归 claim：本 closure 只有 N=1024 有 current protocol-compatible A/A envelope，其余 N 无 compatible envelope 时一律保守分类 `AMBG`，不能声称 confirmed SLOW 或 no-regression。

Phase D 的 fresh selector map 只在 N=1024 选择 tuned policy，其余 Core N / unknown N fallback Default；Core-11 GM `1.013947×`，95% interval `[1.004892, 1.025241]`，为 `WORKLOAD_AWARE_CUB_OPTIMIZATION_CONFIRMED`。这是 confirmed exact-N CUB optimization，却比 Best Single Global aggregate 低（incremental `0.993444×`）；两条结果应并列陈述，不能以 selector 的局部部署确认抹去 aggregate comparison。

---

## 24. B_strong_cub/index8 Final Evidence Consolidation（2026-09-02）

`results/experiments/exp_076b92be10f3d929/` 以版本化 `final_cold_v4_reproducibility` 完成最终 freeze-only shootout。输入严格限于 B/index7 已冻结的 CUB Default、Best Single Global 与 Selector V2：current binary SHA-256 必须与 B/index7 canonical provenance 一致；没有新的 policy search、candidate generation、policy-map rewrite、NCU、External SOTA 或 Specialized。

每个 round 使用完整 Core-11、三 implementation、100 cold/no_batch samples/state、randomized/interleaved、Adaptive Thermal V2 和 `anchor_guard_v1`。minimum 5 valid rounds 后，Best Single 的 aggregate direction 不稳定且处于 `1.00x–1.02x` 的 observed range，故按 decision 对整个 freeze-only shootout 一起扩至 9 valid rounds；不得只给任意候选追加轮次。最终 Best Single / Default GM 为 `1.0045246518×`，Selector V2 / Default 为 `1.0091472803×`，Selector V2 / Best Single 为 `1.0046018069×`，FP32 SUM V1 correctness unresolved failure 为 0。

该轮确定以下正式结果表达规则：满足当时冻结 protocol、correctness、environment validity 与 provenance 的 independent confirmed result，不因后续批次较低而自动失效。报告必须并列 **best confirmed observed**、**latest same-run** 与 **observed cross-run range**；当前 Best Single 的 B/index5/B/index7/B/index8 range 是 `1.004525×–1.020638×`。项目 headline 应按层级呈现：B/index5 `N=1024 +25.00%` peak confirmed workload-specific direct/dispatch gain、B/index5 `+2.0638%` best independently confirmed Core-11 single-policy gain，以及 B/index8 latest Selector V2 `+0.9147%` vs Default / `+0.4602%` vs same-run Best Single。B/index8 未发现 benchmark 或 binary-provenance defect；CUB tuning/dispatch 阶段由此正式关闭，但此结论不授权任何下一研究阶段。

---

## 25. C_weak_regime/index6 Final Workload-Aware Residual Refresh（2026-09-02）

本轮的正式 primary baseline 是 B/index7 Frozen Selector V2，Best Single Global 只保留为 comparator；不重跑 C/index1–index5 的 global-policy / structural-gate objective，也不修改 Core-11、Primary FP32 SUM V1、correctness、Selector map 或 CUB search-space。Phase A/B 从 canonical artifacts 对每一个 Core N 输出 Selector V2/Default、Selector V2/Best Single、round stability、historical C evidence 与 residual classification。

B/index8 的 N=65536 `0.975300×` 和 N=4194304 `0.990663×` vs Default 均存在跨 round direction ambiguity。依最小确认协议，只对这两个 N 运行完整三 implementation group、100 cold/no_batch samples/state、randomized/interleaved、Adaptive Thermal V2、`anchor_guard_v1` 和 FP32 SUM V1 correctness；5 个有效 round 后仍未能排除方向不确定，故按已声明规则整组扩至第 6 个有效 round。最终 N=65536 Selector V2/Default 为 `1.022209×`，95% `[1.001162, 1.059442]`；它是 Default fallback branch，故重新分类为 `DEFAULT_EQUIVALENT` 而非 structural residual。N=4194304 为 `1.021140×`，95% `[1.000080, 1.064431]`，冻结 Best Single branch 重新分类为 `OPTIMIZED`；旧 C/index1 的 policy-sensitive 标签不再是 weakness claim。

`N=2^20` 的 C/index2 `ORACLE_CONFLICT_UNRESOLVED` 保留为 historical diagnostic，不因目录存在而重启 Oracle、NCU 或 search；N=1024 继续是 confirmed tuning-success positive control。最终 outcome 为 `PRIMARY_V1_FINAL_NO_ACTIONABLE_PROFILING_TARGET`，Primary target 和 secondary targets 均为空。`D_profile_sota` 的授权规则现为：只有未来 decision 在新的明确研究目标下令其成为 exploratory profiling，或出现新的 `D_PROFILE_TARGET_READY` evidence，才可执行；不得仅因为 D 目录存在或为了制造研究故事自动进入。

---

## 26. B_strong_cub/index9 Controlled-Environment Full Retained Re-Ranking（2026-09-02）

本轮采用新 protocol identity `controlled_hybrid_rerank_v1`；Hybrid/低室温是 operator attestation，不将不可读取的 MUX、厂商性能档或房间温度伪装成程序验证。CCCL pin/clean、GPU telemetry、background-compute query、Adaptive Thermal V2、`anchor_guard_v1`、FP32 SUM V1 correctness 与 source/runtime SHA-256 provenance 均保留在 canonical evidence。616 个 retained policies 的 1,965 个 applicable candidate-N state 全部进入 discovery；10 个 historical near-winner 在 cap 边界内单独 build/re-rank。77 个 Phase-C segment、每 N 9 个 finalist confirmation round、9 个 final-shootout round 都成功，correctness unresolved failure 为 0。

Finalist winner rule 继续严格按 exact N：没有 tuned finalist 独立确认正向时回退 Default；不因另一个 N 回归、global score 或统一 material threshold 否定当前 N 的正向结果。V3 相比 V2 的正式 map change 是 N=262144 tuned→Default、N=4194304 Best Single→Default、N=268435456 Default→retained E1 policy `1525d40f...`；其余 V2 branch 按本轮 pairwise/Default evidence保留。V3 composition 是 Default 8、Best Single 1、per-N tuned 2，unknown/unsearched/unconfirmed N 仍 fallback Default。

冻结后 final shootout 的 Core-11 GM 为 V3/Default `1.0070302266x`、Best Single/Default `1.0042841282x`、V3/Best Single `1.0027343840x`、V3/V2 `0.9957513040x`。因此只能称 V3 为本轮完整 retained-pool、controlled-condition、exact-N confirmed map；不得把它称为 aggregate 超过 V2 或新的项目 performance headline。final shootout 按预注册规则不反向修改 V3 map。受控条件下 V3/Default cross-round log stdev 仍 `3.090976%`，Best Single/Default `2.446121%`，故环境有效但“变异显著下降”未获支持；历史 B/index5/index7/index8 与 C/index6 evidence 继续并列保留。

本轮完成了 dispatch 的当前语义问题，不重开 CUB search，也不改变 C/index6 `PRIMARY_V1_FINAL_NO_ACTIONABLE_PROFILING_TARGET`。NCU、External SOTA、Specialized、workload/search-space 扩展及任何下一阶段仍必须由网页端 GPT 新建 decision。

---

## 27. B_strong_cub/index10 Final Per-N Pass-Aware Closure（2026-09-03）

`B/index3` 的 Pass-Aware 结果只表示当时的有限 screen，不构成对 per-N multi/single separation 的系统否定。`B/index10` 在冻结 Primary FP32 SUM V1/Core-11、CCCL pin、Adaptive Thermal V2、`anchor_guard_v1`、100 cold/no_batch finalist/shotout protocol 下，完成 multi-coordinate 192 state、single-coordinate 264 state 与 interaction 151 state；`N=256/1024/4096` 根据 pinned dispatch 的 `N <= single.TPB*single.IPT` 条件归为 single-dominated，其余 8 N 为 multi+single。

最终 V4 仅将 `N=268435456` 从 V3 的 tied branch 改为 Pass-Aware pair：multi `TPB=768, IPT=12, Vec=4, RAKING_COMMUTATIVE_ONLY, LOAD_DEFAULT`，single `TPB=128, IPT=4, Vec=2, WARP_REDUCTIONS, LOAD_DEFAULT`。该 pair 对前一 V3 branch 的 direct 5-round GM 是 `1.0003450797×`，95% `[1.0001787203, 1.0005310112]`，5/5 正向；对 Default 是 `1.0268535011×`。这满足 workload-specific `PASS_AWARE_INCREMENTAL_OPTIMIZATION`，不因其他 N 或 global score 否定。

V4 map 冻结后，正式采用正确 runtime-selection provenance 的 fresh 9-round shootout：V4/Default `1.0074968009×`、V4/Best Single `1.0035962352×`、V4/V3 `1.0023993043×`、V4/V2 `0.9984204298×`。V4/V3 95% interval `[0.9904291500, 1.0151816900]` 跨 1，故 aggregate headline improvement `NOT_CONFIRMED`，但局部 Pass-Aware win 不受影响。V4 unknown/unsearched/unconfirmed fallback 仍为 CUB Default。此 decision 完成后 CUB policy search 正式关闭；D/E 或任何新 search 均未获自动授权。

---

## 28. C_weak_regime/index7 Existing-Evidence Scaling / Bandwidth Audit（2026-09-03）

本轮以 `existing_evidence_scaling_bandwidth_audit_v1` 复用 C/index1 dense fixed-policy matrix 的 raw round records（26 N × 7 policy × 3 valid round × 50 cold/no_batch samples/state）。每条 policy 单独重建 time-vs-N、logical bandwidth 与 adjacent ratio；local residual 仅在相邻 log-span 近对称时使用 log-log interpolation。C/index2、B/index5/7/8/9/10 和 C/index6 只用于独立方向/确认复核，绝不把不同 batch 的 absolute timing 拼接成一条曲线。

C/index1 Default 在 `N >= 2^24` 的 logical-throughput median 是 `233.656 GB/s`。其 large-N points 仍有明显增长，未通过本轮描述性 plateau check；因此这是 provisional observed-throughput reference，不是 theoretical memory bandwidth、empirical DRAM-copy ceiling 或“已无优化空间”的证据。tiny/transition points 不以 bandwidth efficiency 单独判定 headroom。

本轮连续报告 local residual，没有用统一 3%/5% 阈值删除正信号。`N=1024` 是 B/index5 exact-N dispatch `1.25×` 的 policy-sensitive positive control；`N=2^20` 保持 C/index2 `ORACLE_CONFLICT_UNRESOLVED` 并列为 P2/insufficient evidence；`N=2^22` 已由 C/index6 positive frozen-branch confirmation 关闭为 policy-sensitive；B/index10 对 `N=2^28` 的 Pass-Aware exact-N gain 亦排除了将该点包装成 structural residual。没有 N 同时展示可行动的 multi-policy persistence、cross-experiment support、bandwidth/scaling performance gap 与会改变网页端决策的 unresolved ambiguity，因此没有触发 fresh benchmark，正式为 `SCALING_AND_BANDWIDTH_AUDIT_NO_ACTIONABLE_WEAK_REGIME`，`D_PROFILE_TARGET_READY=false`。本结论不授权 NCU、External SOTA、Specialized 或另一个 policy search；后续仍需网页端 GPT 新建 decision。

---

## 29. C_weak_regime/index8 Minimal GPU Memory Bandwidth Calibration（2026-09-03）

`results/experiments/exp_23b0103ef2c7549a/` 完成 `minimal_d2d_streaming_bandwidth_calibration_v1`。本轮不是 CUB benchmark：只使用 standalone CUDA Event `cudaMemcpyDeviceToDevice`，对 256 MiB 和 512 MiB 连续 device buffer 各 warm-up 5 次、计时 25 次，计时区仅含 GPU copy；allocation、initialization、host probe 和 correctness 不计入。每个 size 的 final-copy 首尾 byte 均正确，two-size aggregate traffic medians 为 `219.919464 GB/s`、`216.112112 GB/s`，`max/min=1.017617`，因此在本轮预声明的 10% spread check 下已进入基本稳定 large-buffer regime。

正式 empirical reference 是 D2D copy 的 **aggregate device-memory read+write traffic** median `218.015788 GB/s`；payload-only median `109.007894 GB/s` 也保留，但不作为跨操作主比较，因为 D2D copy 对每个 payload byte 同时读、写 device memory。C/index7 canonical `scaling_curves.json` 自动提供 CUB Default `N=2^28` logical throughput `244.451795 GB/s`（source SHA-256 `463009fdebd20c2c6133844efd423609e847b6e4963382d738a1bf4fa6ba0141`），故 `CUB_to_empirical_ratio = 1.121257`。两者数据路径和 byte-accounting 不完全同构，不能称为 theoretical peak 或 CUB theoretical optimality；但在当前 RTX 4060 Laptop / 本环境的 D2D aggregate streaming reference 下，large-N CUB 已接近实测量级，普通 Reduce specialization 的大幅额外收益空间看起来有限。

本轮新 binary `1`，CUB benchmark rerun、policy search、NCU、External SOTA 与 Specialized 均为 `0`。该校准不会改变 C/index7 的 `SCALING_AND_BANDWIDTH_AUDIT_NO_ACTIONABLE_WEAK_REGIME`，也不授权 D/NCU、External、Specialized 或下一轮；任何后续研究仍为 `WEB_GPT_DECISION_REQUIRED`。

## 30. F_final_validation/index1 Final Baseline Consolidation（2026-09-03）

F/index1 是 final presentation baseline reconstruction，不是新 search：它对 C0/G0–G9 使用固定 TPB=256（G7/G8 fixed IPT=8；G9 fixed Vec4/IPT=8），Core-11 GPU measurement 为 `3 independent rounds × 20 cold/no_batch CUDA-event samples`。所有 GPU state 通过既有 FP32 SUM V1 tolerance；C0 与 GPU fair-comparison/GM 分离。F/index1 自动合并 B/index10 formal frozen-V4 historical canonical rows，并把 B/index5 exact-N peak、C/index8 calibration 作为 separately sourced headline。所有 final time、throughput、speedup、round spread 与 source provenance 可在 `results/experiments/exp_242468a2709d0259/analysis/` 重建；CUB 未因本轮图表被重新 benchmark。

### G/index1 final cross-backend protocol update

F/index2/G/index1 将最终跨 backend 比较提升为：classic GPU 使用 pinned NVBench cold/no_batch `9×100`，C0 使用 nine independent host-timer rounds with cache eviction；两类 timer 不伪称为同一计时器。B/index10 CUB 只复用 formal raw evidence；<=5% cross-batch state 才进入最小 fresh CUB tie-break。最终 selector GM 标记为 **resident-input cross-backend aggregate**，并且 C0 的既有 FP64 accumulation/FP32 output 限制、transfer exclusion 与 unknown-N CUB Default fallback 均是报告的强制字段。

## 31. F_final_validation/index3 Final CPU FP32 Semantic Closure（2026-09-03）

F/index3 supersedes G/index1 as the final cross-backend presentation source. It rebuilt only the CPU serial branch as `C0-FP32` (FP32 input/accumulator/output, one serial left-to-right host loop) and executed Core-11 in randomized `9×100` host-timer rounds with the same best-effort 64 MiB cache eviction outside timing. Accepted G/index1 GPU/CUB evidence was SHA-256 recorded and reused; fresh GPU/CUB measurement, CUB rebuild, and policy search are all zero.

The frozen FP32 correctness gate (`rtol=1e-5`, `atol=1e-4`) passes through N=262144 and fails at N=1048576 and above, so failed CPU states are excluded without changing input, tolerance, or algorithm. The final exact-N map is C0-FP32 at 256/1024/4096, CUB V4 at 262144, CUB Default otherwise, with unknown N=257 falling back to CUB Default. Final resident-input cross-backend GM is `1.7747874435×` vs Default and `1.7628324159×` vs V4; CPU/classic-GPU/CUB winner counts are `3/0/8`; max local speedup is `33.1070135888×` at N=256. It remains a host-resident CPU vs device-resident GPU compute comparison with transfer excluded, not a GPU-only claim.

Performance experimentation is `COMPLETE_AND_FROZEN`. The decision-required `images.md` was executed: the frozen defense package contains 10 PNG/PDF figure pairs and 8 CSV/Markdown/PNG table sets, with `defense_artifact_validation.json` recording automatic final-data consistency checks. Historical CUB/classic evidence and final frozen selector data remain explicitly distinguished; this documentation state does not authorize another benchmark or research stage.
