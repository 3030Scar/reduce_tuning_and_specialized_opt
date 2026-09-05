# GPU Reduce 工程框架设计

> **文档定位**：本文件规定项目代码结构、模块职责、第三方依赖边界、配置规范、数据存储、实验目录、工程约束与 Codex Agent 的实现规则。  
> 研究思想与实验方法以《GPU_Reduce_统一评估框架设计思路.md》为准；多阶段推进与 `decision → result → next decision` 机制以《GPU_Reduce_多阶段实验与决策工作流.md》为准。

## 0.1 目标纠偏后的工程最高原则（2026-09-01）

工程框架继续完整保留原有 CMake、Runner、SQLite、NVBench、telemetry、External/Specialized adapter、C1–C5 历史 runner 与 reproducibility 设计。

新增的 primary engineering objective 是支持：

```text
Device + Workload
    ↓
Offline CUB Autotuning / Retained Evidence
    ↓
Per-Workload Candidate Selection
    ↓
Independent Confirmation
    ↓
Runtime Policy Dispatch
```

当前 Primary FP32 SUM V1 可先以 `N` 作为 selector key，允许每个 Core N 对应不同 CUB policy；未知/未确认 workload 必须 fallback CUB Default。

### 0.2 Exact-N selector contract and aggressive search boundary (B/index6)

The project-side selector must implement real exact-N dispatch, not a Python-only theoretical Oracle. For a known N it chooses the fastest valid independently confirmed policy observed at that N among Default, Best Single Global, retained candidates, and new per-N candidates. If no tuned policy beats Default at that N, it selects Default; unknown, unsearched, or unconfirmed N also select Default. A candidate's other-N regression, global GM, or single-policy ranking is never a selector input for a different N.

The runner must retain all valid positive discovery candidates per N, materialize only a small finalist set for final confirmation, and record policy identity, origin, binary hash, selected branch, correctness, raw timing, and the per-N candidate ranking. It must not enforce a uniform material gain threshold or historical global/range gate on workload-aware selection. Historical gates are retained as labelled historical evidence only.

重要：**工程上要可迁移的是 autotuning + dispatch pipeline，不是把当前 RTX 4060 的固定 policy table 写死为跨 GPU 通用表。**

原有 `external/`、`specialized/`、Nsight Compute 与 Specialized re-tuning 工程接口全部继续保留，作为 workload-aware CUB 之后可以继续扩展的优化层，不得删除。

---

## 1. 总体工程原则

### 1.1 复用官方基础设施，不重造底层轮子

直接复用：

- NVIDIA CCCL；
- CUB DeviceReduce；
- CUB official benchmark / nvbench_helper；
- CUB automated tuning infrastructure；
- CCCL 兼容的 NVBench；
- Nsight Compute。

项目重点自己实现：

- Experiment Runner；
- config / workload / policy / search-space abstraction；
- research benchmark adapters；
- Extended / Pass-Aware CUB policy selector；
- per-workload / per-N candidate ranking 与 runtime CUB policy dispatch；
- correctness；
- telemetry；
- randomization / interleaving；
- research SQLite；
- analysis；
- external / specialized implementations。

### 1.2 `third_party/` 只读

所有第三方上游源码必须放在：

```text
third_party/
```

其中至少：

```text
third_party/cccl/
```

工程规范：

1. 不把我们的研究代码写进 `third_party/cccl`；
2. 不为了“能编译”长期 patch upstream；
3. Codex 不得默认修改 `third_party/`；
4. 必须 pin commit；
5. 若确需实验性 patch，放项目侧 `patches/` 并明确标记 `Modified CUB Experimental`；
6. upstream 更新必须作为显式实验/工程决策，不允许自动漂移。

### 1.3 docs 是项目知识源

项目根目录必须预留：

```text
docs/
```

用户会将 Markdown 文档放入其中，并同步到网页端 GPT。

Codex 每轮开始前必须先阅读：

- `docs/研究方向.md`（若存在）；
- `docs/GPU_Reduce_统一评估框架设计思路.md`；
- `docs/GPU_Reduce_工程框架设计.md`；
- `docs/GPU_Reduce_多阶段实验与决策工作流.md`；
- 当前阶段/轮次的 `decision.md`。

当前轮 `decision.md` 优先级高于一般工程默认，但不得静默推翻研究核心原则；若冲突必须在结果中指出。

### 1.4 Raw evidence 不覆盖

- 原始 benchmark result append-only；
- failed / invalid run 也保留；
- derived figures/CSV 可重建；
- 不人工编辑 raw JSONBIN / raw telemetry。

### 1.5 配置驱动

Workload、Protocol、Search Space、Experiment 不应硬编码散落在代码中。

统一使用机器可读配置（推荐 YAML/JSON）+ resolved manifest。

---

## 2. 建议根目录结构

```text
GPU-Reduce-Optimization/
│
├── README.md
├── AGENTS.md
├── CMakeLists.txt
├── CMakePresets.json
├── .gitignore
│
├── docs/
│   ├── 研究方向.md
│   ├── GPU_Reduce_统一评估框架设计思路.md
│   ├── GPU_Reduce_工程框架设计.md
│   ├── GPU_Reduce_项目构建与部署指南.md
│   └── GPU_Reduce_多阶段实验与决策工作流.md
│
├── third_party/
│   └── cccl/                     # pinned upstream, read-only
│
├── cmake/
│   ├── Dependencies.cmake
│   ├── CompilerOptions.cmake
│   └── CudaArch.cmake
│
├── src/
│   ├── common/
│   │   ├── cuda_check.cuh
│   │   ├── types.cuh
│   │   └── benchmark_common.cuh
│   │
│   ├── implementations/
│   │   ├── cub/
│   │   │   ├── cub_reduce_adapter.cuh
│   │   │   └── cub_policy_selector.cuh
│   │   ├── external/
│   │   │   └── README.md
│   │   └── specialized/
│   │       └── README.md
│   │
│   └── benchmarks/
│       ├── cub_reduce_project_bench.cu
│       ├── correctness_probe.cu
│       └── smoke_reduce.cu
│
├── runner/
│   └── reduce_harness/
│       ├── __init__.py
│       ├── cli.py
│       ├── config.py
│       ├── identity.py
│       ├── workload.py
│       ├── policy.py
│       ├── search_space.py
│       ├── scheduler.py
│       ├── nvbench.py
│       ├── cub_tuner.py
│       ├── telemetry.py
│       ├── correctness.py
│       ├── storage.py
│       ├── artifacts.py
│       └── environment.py
│
├── configs/
│   ├── workloads/
│   │   ├── core_v1.yaml
│   │   ├── official_v1.yaml
│   │   └── stress_v1.yaml
│   ├── protocols/
│   │   ├── tuning_entropy_v1.yaml
│   │   ├── final_cold_v1.yaml
│   │   └── pilot_v1.yaml
│   ├── search_spaces/
│   │   ├── cub_official_v1.yaml
│   │   ├── cub_extended_v1.yaml
│   │   └── cub_pass_aware_v1.yaml
│   └── experiments/
│       └── examples/
│
├── analysis/
│   ├── load_results.py
│   ├── scoring.py
│   ├── statistics.py
│   ├── oracle.py
│   ├── weak_regime.py
│   ├── plots.py
│   └── generated/                # gitignored/rebuildable
│
├── scripts/
│   ├── setup_dependencies.py
│   ├── capture_environment.py
│   ├── run_smoke.py
│   └── verify_third_party_clean.py
│
├── tests/
│   ├── unit/
│   ├── integration/
│   └── gpu_smoke/
│
├── results/                      # raw/canonical runtime output, gitignored
│   ├── results.sqlite
│   └── experiments/
│
├── experiments/
│   ├── A_pilot/
│   ├── B_strong_cub/
│   ├── C_weak_regime/
│   ├── D_profile_sota/
│   ├── E_specialization/
│   ├── F_final_validation/
│   └── G_optional_extension/
```

说明：

- `/experiments/A_pilot` 等阶段目录统一位于 `/experiments` 下，服务人与 Agent 多轮交互；
- `results/` 存机器产生的 canonical raw evidence，不与阶段交互文件混为一谈；
- `analysis/generated/` 全部可重建；
- `external/` 与 `specialized/` 初期留空或 README 占位，等阶段 gate 后再真正实现。

---

## 3. 阶段交互目录规范

以任意当前轮次为例：

```text
/experiments/A_pilot/
└── indexN/
    ├── decision.md
    └── result/
        ├── summary.md
        ├── metrics.json
        └── issues.md        # optional，仅有重要 blocker 时
```

规则：

- `indexN` 的数字越大，表示该阶段越新的 GPT ↔ Codex 交互轮次；
- 当前轮 Codex 只执行当前 `decision.md`；
- 完成后必须写入 `result/` 并停止；
- 不自动创建下一轮 `decision.md`；
- 下一轮由网页端 GPT 根据结果决定。
- `result/` 默认只保存网页端科研决策所需的 compact handoff：`summary.md + metrics.json`；
- stage-specific CSV/plot 仅在直接影响下一步 decision 时增加；
- 网页端 GPT 可读性不等于把每个 canonical artifact 复制到 `result/`。

完整 raw/canonical evidence 仍保存在：

```text
results/
```

精简 handoff 不得减少 raw retention、SQLite、resolved manifest、telemetry raw data、dependency/reproducibility metadata、binary/log/hash records 或失败 attempt。精简的只是 GPT ↔ Agent 交接文件，不是科研证据本身。

详细机制见多阶段实验文档。

---

## 4. 第三方依赖管理

### 4.1 CCCL

推荐优先使用 Git submodule 或等价的 pinned checkout：

```text
third_party/cccl
```

必须记录：

- upstream URL；
- commit SHA；
- branch/tag 仅作说明，不作为 reproducibility identity；
- dirty state 必须 false。

### 4.2 NVBench

优先复用 CCCL 自己的 dependency mechanism，让 CCCL 拉取它声明的兼容 NVBench SHA。

项目记录：

- CCCL commit；
- CCCL 中声明的 NVBench SHA；
- 实际构建出来的 NVBench version / git SHA。

不要默认另加一个顶层 NVBench submodule。

### 4.3 CUDA / Compiler

构建时自动探测并记录：

- CUDA Toolkit；
- nvcc；
- host compiler；
- target compute capability；
- generator / CMake version；
- build type；
- relevant flags。

### 4.4 Windows / Linux

工程代码尽量跨平台。

- 不在核心逻辑硬编码 `/bin/bash`；
- subprocess 命令通过 Python list 形式执行；
- 路径使用 `pathlib`；
- telemetry command 封装；
- 若 CCCL 某 official tuning script 在当前平台存在真实限制，应在 P0 结果中报告，不允许为绕过限制而静默修改 upstream。

---

## 5. CMake 设计

### 5.1 目标

项目 CMake 只做：

- 项目侧 benchmark / adapter / specialized code；
- 引用 pinned CCCL；
- 统一 CUDA arch；
- 统一 compiler flags；
- 为 project benchmark 链接 NVBench / CCCL 相关 target。

### 5.2 不复制 upstream build logic

官方 CUB benchmark/tuner 的构建尽量调用 CCCL 自己的 CMake preset/target。

项目侧 benchmark 才由顶层 CMake 管理。

### 5.3 批量 Compile-Time Policy 搜索的隔离并行构建（B/index6 固化）

当一个 policy 必须通过 build-tree generated header 在编译期物化、且候选量很大时，`cmake --build <one-build-tree> --parallel N` 只能并行**单一 target 内部**的编译，不能安全地并行多个 policy：它们会竞争同一份 generated header。因此项目后续任何同类批量搜索应优先采用 **isolated worker build trees**：

```text
candidate queue
    -> worker 01: independent Ninja/CMake build tree + its own generated header
    -> worker 02: independent Ninja/CMake build tree + its own generated header
    -> ... bounded workers, each serially materializes its assigned policies
    -> SHA-256 snapshot of every completed binary
    -> serialized GPU measurement under the frozen benchmark protocol
```

当前 RTX 4060 Laptop 的已验证默认并发形态是 `2` 个 worker、每 worker `cmake --build ... --parallel 2`。这不是跨机器固定最优值；worker 数与每 worker job 数必须依据 CPU、内存、NVCC 资源和实际吞吐选择，并在实验 manifest 中记录。首次 worker build 会分别构建本地依赖，属于一次性启动成本；后续 candidate 只重编译相应 policy target。

实施规则：

1. 每个 worker 必须使用独立 CMake binary directory 与独立 generated policy header；**绝不**让两个 worker 同时修改同一 build tree/header。
2. worker 可复用已经核验的、pinned CCCL/NVBench/fmt/nlohmann-json 源目录以避免重复下载；不得修改 `third_party/`，并应在 worker identity/provenance 中记录依赖来源、CCCL pin、generator、flags、SM arch、worker/job 配置和 binary SHA-256。
3. compile queue 可以并发，GPU performance measurement、thermal precondition、anchor 和 final comparison 仍按已冻结 protocol 串行/随机交错执行；构建加速不得改变 workload、timed region、样本数、correctness 或 ranking 语义。
4. build/configure failure、被暂停的实例和因**仅构建机械优化**产生的 superseded experiment 都是 append-only evidence；新 revision 必须说明 supersession 仅涉及 build mechanics，不能覆盖或重标旧 raw result。
5. 跨 N 的 exact policy/binary 复用应先检查完整 policy identity、依赖/flags/SM compatibility 与 SHA-256；同一 policy 可以只编译一次并服务多个 N。

该模式是后续 Official/Extended/per-N/Pass-Aware 等 compile-time policy search 的通用工程加速手段，不是新的研究搜索空间、测量协议或性能结论。

### 5.4 Target 建议

V1 至少：

```text
reduce_smoke
reduce_project_bench
reduce_correctness_probe
```

后续：

```text
reduce_external_<name>
reduce_specialized_<name>
```

---

## 6. Benchmark Adapter 设计

### 6.1 Official Benchmark

Official-Space Stage A 优先直接使用 upstream official CUB SUM benchmark。

### 6.2 Project Benchmark Adapter

项目自己的 `cub_reduce_project_bench.cu` 负责：

- 与 Primary FP32 SUM semantics 对齐；
- 接受项目侧 policy selector；
- 支持 multi/single 分离；
- 使用 NVBench；
- 支持 Core / Stress N axis；
- 输出可解析 metadata；
- 不自己实现 timing loop。

### 6.3 External/Specialized Adapter

未来所有 external / specialized implementation 必须适配同一：

```text
device input
→ reduce execution
→ device scalar output
```

measurement scope。

若外部工作无法对齐，则只能作为辅助研究，不进入主公平性能图。

---

## 7. Runner 模块职责

### `config.py`

- 读取 YAML/JSON；
- merge defaults + CLI override；
- 生成 resolved config；
- canonical serialization。

### `identity.py`

生成：

- experiment_id；
- environment_id；
- workload_id；
- implementation_id；
- policy_id；
- case_id；
- run_id；
- measurement_id。

ID 使用 canonical content hash，不用人工 label 作为唯一标识。

### `workload.py`

- 构造 Core / Official / Stress workload；
- 固定 input seed；
- dynamic boundary generator；
- suite tags。

### `policy.py`

表达完整：

- requested policy；
- resolved policy；
- multi_tile；
- single_tile；
- origin。

### `search_space.py`

表达：

- range；
- enum；
- tied relationships；
- constraints；
- stage；
- boundary expansion。

### `scheduler.py`

- independent rounds；
- randomized N order；
- randomized implementation order；
- paired/interleaved execution；
- seed persistence；
- stop / resume。

### `nvbench.py`

只负责：

- 调用 benchmark binary；
- 传 NVBench 参数；
- 收集 JSON/JSONBIN；
- parse summary；
- 不重写 NVBench 的 sampling logic。

### `cub_tuner.py`

- 调 official CCCL tuner；
- 提供 shard/resume wrapper；
- import official tuner result；
- 不复制 upstream tuner 算法。

### `telemetry.py`

至少支持：

- pre snapshot；
- post snapshot；
- temperature；
- clocks；
- power；
- P-state；
- throttle signals（若可得）。

### `correctness.py`

- CPU / high-precision reference；
- exact / tolerance validation；
- correctness status；
- 不进入 timed region。

### `storage.py`

维护 project `results.sqlite`。

### `artifacts.py`

- raw file registration；
- SHA-256；
- immutable artifact index；
- project relative paths。

### `environment.py`

捕获 static software/hardware fingerprint。

---

## 8. Result Storage 设计

### 8.1 Raw Evidence

```text
results/experiments/<experiment_id>/
├── manifest.json
├── raw/
│   ├── nvbench/
│   ├── tuner/
│   ├── telemetry/
│   └── profiler/
├── logs/
└── artifacts.json
```

### 8.2 SQLite V1 核心表

只做必要的 9 张：

```text
experiments
environments
workloads
implementations
search_spaces
policies
runs
measurements
artifacts
```

不要第一版过度范式化。

### 8.3 Measurement summary

DB 中可保存 query-friendly：

- sample_count；
- median；
- q1/q3；
- min/max；
- mean/stdev；
- Elem/s；
- logical bandwidth；
- correctness status；
- NVBench clock summary；
- raw artifact path/hash。

### 8.4 Derived analysis

不写死在 raw measurement：

- speedup；
- GM；
- bootstrap CI；
- Oracle Gap；
- regression class；
- weak-regime label。

---

## 9. Resolved Manifest

每个 experiment 启动时生成：

```text
manifest.json
```

必须包含：

- 所有 default；
- 所有 CLI override；
- actual workloads；
- actual policies；
- protocol；
- software version；
- static device info；
- random seed strategy；
- output paths。

`experiment_id` 应由 canonical resolved manifest（排除时间戳等非语义字段）计算。

---

## 10. AGENTS.md 必须包含的约束

至少写入：

```text
1. Read docs before changing code.
2. Never modify third_party/ unless decision.md explicitly authorizes an experimental patch.
3. Do not run the next experimental stage without a new decision.md.
4. Preserve raw evidence; never overwrite previous runs.
5. Do not change workload/protocol/search-space definitions silently.
6. Do not rename CUB Tuned as global/theoretical optimum; do not assume one global policy is the final project objective. Per-workload / exact-N dispatch is explicitly allowed when independently confirmed.
7. Do not mix profiler timing with NVBench timing.
8. Do not treat derived speedup as raw measurement.
9. Every experiment must emit readable result summaries for web GPT review.
10. If blocked, stop and report the blocker instead of inventing a workaround that violates research semantics.
11. Do not discard a real positive result only because the same policy regresses on another workload; let each workload select its own confirmed policy or fall back to CUB Default.
12. The primary generality claim is method portability (re-run tuning/selection/dispatch on a new GPU), not portability of the current GPU's exact policy table.
```

---

## 11. 配置版本规范

任何会影响 scientific meaning 的配置都版本化：

```text
core_v1
final_cold_v1
cub_official_v1
...
```

若 P1/P2 后修改：

```text
final_cold_v2
cub_extended_v2
```

旧配置不覆盖。

---

## 12. 测试要求

### 12.1 Unit

至少：

- canonical hash stable；
- ID determinism；
- workload generation；
- policy serialization；
- search-space constraints；
- DB round-trip；
- score calculation；
- Oracle calculation。

### 12.2 Integration

- Runner 调 NVBench；
- JSONBIN parse；
- SQLite ingestion；
- telemetry capture；
- correctness probe。

### 12.3 GPU smoke

- FP32 SUM 一个 tiny N；
- 一个 medium N；
- CUB Default；
- result artifact 完整。

---

## 13. Logging / Failure 规范

Measurement status 至少：

```text
SUCCESS
FAILED
SKIPPED
INVALID_ENVIRONMENT
INCORRECT
```

原则：

> 排除数据不等于删除数据。

任何失败：

- 保存 stdout/stderr；
- 保存 environment snapshot；
- 保存 attempt；
- 不覆盖旧 attempt。

---

## 14. Coding 规范

### C++ / CUDA

- 不写自定义 timing engine；
- CUDA error 必须检查；
- RAII 管理资源；
- timed region 与 setup/correctness 明确分离；
- 不在 benchmark hot path 打印日志；
- policy 显式可序列化；
- kernel semantics 与 Primary Reduce Semantics 一致。

### Python

- `pathlib`；
- type hints；
- dataclass / pydantic 类似清晰 schema（具体库可由 agent 评估，避免引入重依赖）；
- subprocess 不使用拼接 shell 字符串；
- SQLite migration/schema version；
- reproducible random seed。

---

## 15. 分析模块规范

分析必须从 raw/normalized data 自动生成，不手工录入性能数字。

V1 支持：

- per-N time；
- per-N speedup；
- project global GM（Best Single Global Policy 辅助指标）；
- per-N / per-workload Top-K；
- Workload-Aware GM；
- confirmed policy map / dispatch gain；
- NVIDIA native score；
- worst / median speedup；
- per-N Oracle；
- Oracle Gap；
- independent-round log-speedup；
- bootstrap interval；
- A/A noise analysis。

弱点检测已在 Strong CUB 数据后由 `C_weak_regime/index1` 实现 selection-oriented 版本；后续若 profiling evidence 改变研究 gate，必须用新的 analysis/protocol version，不能覆盖本轮定义。

`C_weak_regime/index1` 已增加 `runner/reduce_harness/c1.py` 与 `scripts/run_c1.py`：只读取 B/index2/B/index3 retained evidence 构造 Core-11 `FullObservedOracle`，验证并复用 inherited exact-policy binary，然后执行冻结的 26-workload、最多 8-policy diagnostic protocol。完整 per-policy matrix、guard calibration、失败/invalid attempt 与 binary provenance 留在 canonical `results/experiments/<experiment_id>/`；`experiments/C_weak_regime/index1/result/` 只保留 compact `summary.md + metrics.json`。该 runner 不具备 tuning、NCU、external 或 specialized 实现入口。

`C_weak_regime/index2` 增加 `runner/reduce_harness/c2.py` 与 `scripts/run_c2.py`：仅从 retained C/index1/B/index3 evidence 验证并复用 Default、冻结 Fast-Track 与一个 exact FullObservedOracle binary，执行 `N=2^20` / `2^20+1` 的 same-protocol Oracle gate。它固定每 state 100 cold/no_batch samples、先 5 后最多 9 个有效 round、Adaptive Thermal V2、anchor_guard_v1 与 inherited A/A envelope；所有 raw state、thermal/anchor record、invalid attempt、binary SHA-256 与 compact gate analysis 仍分别留在 canonical `results/` 和当前 `index/result/`。该 runner 不具备 tuning、policy generation、NCU、external、dispatch 或 specialized 实现入口。

`C_weak_regime/index3` 增加 `runner/reduce_harness/c3.py` 与 `scripts/run_c3.py`：它是 analysis-only closure runner，只验证 C/index1 fixed-policy matrix 完整性，再枚举 2-policy/3-policy contiguous-N partition，并从 C/index2 JSONBIN raw sidecar 审计 timing granularity。它不调用 GPU、不创建 binary、不新增 policy，也不实现 runtime dispatch；material gate 成立时只写 canonical derived analysis 与 compact handoff 并 early-stop。这样连续 selector、round-level stable-regression 检查与 raw-timing-step audit 可复验，同时不把 derived dispatch speedup 混入 raw NVBench measurement。

`C_weak_regime/index4` 增加 `runner/reduce_harness/c4.py`、`scripts/run_c4.py` 与 `c4_dispatch_bench`：runner 只能从 C/index1/B/index3 canonical provenance 解析冻结 tuple，再构建 Default、Fast-Track、D2、D3 四个 project-side exact dispatch binary；D2/D3 的 selector 只依赖 `N`，每个 raw state 记录 requested implementation、selected policy 与 selected branch。它按 Core-11 加六个冻结 transition probe 执行 Adaptive Thermal V2、`anchor_guard_v1`、randomized/interleaved independent rounds，5 round 后只在 decision 的灰区规则满足时扩至 9；不会生成 policy、重设 threshold、运行 profiler 或实现 external/specialized path。D2/D3 任一未通过时只保留 append-only evidence 和 `DISPATCH_POTENTIAL_NOT_CONFIRMED` handoff，不自动补救。

`C_weak_regime/index5` 增加 `runner/reduce_harness/c5.py`、`scripts/run_c5.py` 与 `c5_alignment_bench`：它提供最小可复用的 input-offset benchmark capability，分配 `N+3` 个 FP32 element，固定 logical Reduce length 为 `N`，仅将 device input pointer 按 `0..3` 个 FP32 element 偏移；allocation、pointer setup、传输和正确性检查均在 timed region 外。runner 只构建 Default 与冻结 Fast-Track 的 exact project-side adapter binary，执行固定 alignment matrix、confirmation 与 raw-timing granularity audit；不提供 tuning、dispatch retuning、NCU、external 或 specialized 实现入口。

---

## 16. P0 工程最小闭环

第一版不要一次实现所有未来能力。

P0 必须先跑通：

```text
Pinned CCCL
    ↓
Official CUB Reduce SUM smoke
    ↓
CCCL-managed NVBench
    ↓
Project FP32 SUM adapter
    ↓
Core N subset
    ↓
JSONBIN
    ↓
Parser
    ↓
SQLite
    ↓
Correctness
    ↓
Telemetry
    ↓
Readable result package
```

以下在 P0 只留接口/占位，不需要真做：

- External SOTA；
- Specialized kernel；
- NCU automation；
- Full 1044 tuning；
- Pass-aware exhaustive search；
- final weak-regime detector。

---

## 17. 工程修改边界

如果某轮 experiment 需要修改：

- workload；
- protocol；
- search space；
- schema；
- project directory；
- upstream dependency；

必须由 `decision.md` 明确授权，并在 compact `result/summary.md` 中说明；结构化配置与状态写入 `metrics.json`，完整 diff/config identity 留在 canonical `results/`。

Codex 可以在当前 decision 范围内自行 debug 和完善代码，但不得自行改变研究问题。

---

## 18. P2 runner 最小能力

P2 runner 只增加当前 feasibility pilot 所需能力：official tuner subset/shard 包装与能力审计、compile/run/import wall-clock、cache/resume 实测、版本化 stratified manifest、两次 exploratory pass、small-N public-policy probe、Adaptive Thermal Protocol V2 gate，以及 compact handoff。不得借此提前实现 Stage B/C 全搜索或 specialized path。

P2 candidate 应在性能测量前完成预编译；运行时将 NVBench/CUPTI 所需 DLL 路径显式加入 runner 环境。项目侧 policy adapter 必须通过公开 `cuda::execution::tune` 接口表达，输入初始化和 correctness 在 timed region 外。请求的 Vec 与实际 vector memory instruction path必须分开记录；没有静态/公开证据时只写 `eligibility_unknown`，不得把 nominal Vec 当成已发生 vectorization。

Stage handoff 继续只交付 `summary.md + metrics.json`（重要 blocker 时才增加 `issues.md`）；完整 NVBench manifests/sidecars、telemetry、失败日志、resolved manifest、dependency identity、binary identity 和 hash index 留在 append-only canonical `results/experiments/<experiment_id>/`。

---

## 19. Official-Space full-search orchestration

`B_strong_cub/index1` / `index2` 新增的工程能力只服务于已授权的 official 1044-space：

- 从 pinned SUM source / generated `cccl_meta_bench.csv` 读取 exact nominal labels并验证 count/hash；
- 固定 seed shuffle，64 candidates/shard，resume 时复用同一 manifest；
- completion SQLite 在 build 前跳过 terminal label，build/measurement attempts 追加保存；
- build-tree generated policy header 驱动单 exact-policy target，按 shard snapshot binaries，先编译全部 pending policy 再测量；
- official FP32 selector复用 pinned `cub::detail::scale_mem_bound`，同时保存 requested/resolved TPB/IPT/Vec；
- 每个 16-candidate performance segment 使用 Default before/after anchors 与 `anchor_guard_v1`；Thermal V2 只在 shard 首段、compile/interruption 后或 invalid recovery 前执行；
- mixed-workload power spread 继续保存为 diagnostic telemetry，不单独作废 segment；
- shard-1 parent binary snapshot 仅在 label、resolved policy、source/CCCL、build flags、SM arch、binary SHA-256 与 benchmark semantics 均有 provenance 时跨 experiment 复用；
- correctness validity 与 performance-environment validity 分别存储，旧协议的 invalid timing 绝不重标为 valid；
- 只有 environment valid 且 correctness 通过的 Core-11 measurement 才允许进入 ranking；
- pass1 完整后按 decision 的 A–F union 生成 competitive pool，pass2 使用独立 seed。

当前实现已通过 candidate-count 1044 与三-policy cross-path preflight。`index1` 的混合工作负载功耗误判已由 `index2` 的版本化协议修复；full-search 结论仍必须等待当前新实验的 valid pass1 与 independent pass2。

---

## 20. Workload-Aware CUB Autotuning / Dispatch 工程扩展（2026-09-01）

本节是在原工程框架上新增能力，**不替换**前述任何模块。

### 20.1 Per-Workload Candidate Mining

应允许从已有 canonical evidence：

```text
B/index2 Official 1044-space
B/index3 Extended / Pass-Aware
C/index1 FullObservedOracle
C/index2 exact Oracle verification
```

重新按 workload 查询候选。

建议新增或等价实现：

```text
analysis/per_workload_topk.py
analysis/workload_aware_score.py
runner/reduce_harness/dispatch_builder.py
```

历史 derived analysis 不覆盖；新分析必须带新的 analysis version。

### 20.2 Policy Map

最终 selector artifact 至少表达：

```text
WorkloadKey
requested_policy
resolved_policy
origin_experiment
confirmation_experiment
confirmed_speedup_vs_default
fallback
```

当前 V1：

```text
WorkloadKey = N
```

未来如扩展 datatype / operator / alignment，可扩展 key schema，而不需要推翻 dispatch abstraction。

### 20.3 Runtime Dispatch

必须真实实现并 benchmark selector，而不是只在 Python 中计算 theoretical Oracle。

每个 raw state 至少记录：

```text
requested implementation
workload key
selected policy
selected branch
fallback_used
```

未知 workload：

```text
CUB Default
```

### 20.4 Search 与 Confirmation 分离

历史 search evidence 用于选择候选；最终 per-workload winner 必须通过 same-protocol independent confirmation。

这条规则保留实验真实性，但不设置统一的“至少 3%/5% 才值得采用”门槛。

### 20.5 与 External / Specialized 的衔接

若之后进入 Specialized：

- Specialized implementation 继续放 `src/implementations/specialized/`；
- Specialized 自己重新 tuning；
- 若只在某些 workload 获胜，它同样可以作为 workload-aware selector 的一个分支；
- 因此最终 selector 将来可以从“CUB policy dispatch”自然扩展为“implementation + policy dispatch”。

这保持了原工程中 External/Specialized Adapter 的全部价值。

### 20.6 B/index5 Final Evidence Closure 实现状态（2026-09-01）

项目侧 `b5_final_bench` 与 `runner/reduce_harness/b5.py` 只表达本轮两个冻结候选：B/index4 的 exact N=1024 policy 和 B/index3 Fast-Track Best Single Global policy；不存在 policy generator、search loop 或新 candidate 入口。它分别构建 Default、N=1024 direct、N=1024 exact dispatch 和 Best Single Global binary，记录 requested implementation、selected policy、branch、fallback、binary SHA-256、CCCL commit 与 raw NVBench artifacts。实际 dispatch 只在 exact `N=1024` 选择冻结 policy，其他/unknown N fallback Default。

同一 runner 对 A/A 使用两个逻辑标签但同一个 CUB Default binary，防止将 dispatch 误当 A/A；此前错误的 append-only attempt 被保留但不导入 analysis。最终 raw evidence 是 `results/experiments/exp_ce067c562294027c/`，紧凑 handoff 是 `experiments/B_strong_cub/index5/result/`。timer quantization、speedup、interval 与 classification 均是由 raw samples 派生的分析字段。

### 20.7 B/index7 Selector Parity + Frozen V2 实现状态（2026-09-02）

`runner/reduce_harness/b7.py` 只读取 index6 已确认候选及其 canonical provenance；它不提供 policy generator、扩大 search-space、NCU、external 或 specialized 入口。它首先构建/复用可 SHA-256 核验的 Default direct、Best Single direct、selected-policy direct 与 selector binaries，对全部 Core-11 做 expected/actual branch、policy identity、fallback、CCCL commit 与 unknown-N fallback audit。随后执行 randomized/interleaved direct-vs-selector parity；对于接近边界的 N，最多从 3 个有效 round 扩到 5 个，而不机械扩展全部 workload。

通过 parity 后，runner 仅使用 Phase-B direct comparator 数据生成并冻结 `final_policy_map_v2.json`；进入 Phase-F 后不允许用最终比较数据改图。Phase-F 固定同一 round 内的 Default、Best Single、Selector V2 三 implementation，Core-11、100 cold/no_batch samples/state、Adaptive Thermal V2、`anchor_guard_v1` 和 FP32 SUM V1 correctness；derived speedup 与 raw NVBench artifacts 严格分离。`scripts/monitor_b7.py` 可直接以 `py -3 scripts/monitor_b7.py` 运行，并通过 project-root `sys.path` 设置及实际 B7 runner 进程检查避免旧 `metrics.json` 的 terminal 状态误报。

### 20.8 B/index8 Reproducibility Closure 实现状态（2026-09-02）

`runner/reduce_harness/b8.py` 是 freeze-only evidence runner：只读取 B/index7 `final_policy_map_v2.json`、B/index7 `binary_provenance_v2` 与 B/index5/index7 canonical metrics。它在运行前核验 Default、Best Single、Selector V2 的当前 SHA-256，若任一 hash、CCCL pin 或 frozen map 不匹配则停止；不调用 policy builder、candidate generator 或 CMake build。每个 raw state 仍保留 implementation、workload key、selected policy/branch、fallback、thermal trace、anchor 和 NVBench artifact。

该 runner 为 `final_cold_v4_reproducibility` 额外记录静态环境、AC/power-plan query、GPU state/background-compute query 和平台未能程序化核验的 manufacturer performance mode / MUX 状态；无法查询的 laptop control 明确写为 `NOT_PROGRAMMATICALLY_VERIFIED`，不伪称锁频。它从 minimum 5 到 maximum 9 valid round 只能整组扩展三个冻结 implementation，所有 derived ratio、cross-run range 与 result hierarchy 均从 append-only raw round records 计算。`scripts/monitor_b8.py` 可用 `py -3 scripts/monitor_b8.py` 每 30 秒显示 progress，Ctrl+C 安全退出监视而不停止 runner。

### 20.9 C/index6 Final Residual Refresh 实现状态（2026-09-02）

`runner/reduce_harness/c6.py` 是 C/index6 的 evidence-reconstruction + minimal-confirmation runner。它直接读取 B/index5/index7/index8 与 C/index1–index5 的 canonical `results/experiments/*/analysis/metrics.json`，拒绝任何非 PASS 输入；首先生成 Core-11 的 final weak-regime matrix 和 profiling ranking。它没有 policy generator、CMake build、Selector map rewrite、NCU、external 或 specialized 入口。

只有 B/index8 区间仍跨 1、且被预声明为 residual 的 N=65536/4194304 才能进入 confirmation；每个 N 始终以 SHA-256 核验过的 `{CUB Default, Best Single, Selector V2}` 全组运行，100 cold/no_batch samples/state、randomized/interleaved、Adaptive Thermal V2、`anchor_guard_v1`、post-timed-region FP32 SUM V1 correctness。5 round 后仅当任一 target 方向仍 ambiguous 才扩到最多 9 round，恢复运行会先分析已存在 raw record，不重复测量已足以结束的实验。raw artifacts 保留于 append-only `results/experiments/exp_732d4038683f41a3/`；`experiments/C_weak_regime/index6/result/` 只交付 compact Markdown/JSON。`scripts/monitor_c6.py` 支持 `py -3 scripts/monitor_c6.py` 的 30 秒安全轮询，Ctrl+C 不会停止 runner。

### 20.10 B/index9 Controlled-Environment Re-Ranking + V3 实现状态（2026-09-02）

`runner/reduce_harness/b9.py` 没有 candidate generator：它扫描历史 retained executable，SHA-256 去重、合并同一完整 policy identity，并只按 provenance 声明的 exact N 运行。Windows 对深层历史 executable 的 `CreateProcess` 路径限制以本轮 `working/fast_rerank_binaries/` 短路径缓存处理；仅长路径文件被 `copy2`，复制前后 SHA-256 与 source/cache provenance 都写入本轮 canonical evidence，既不 rebuild policy 也不修改历史 binary。此前 error-206 invalid attempt 保留，不能被误标为真实环境不稳定。

Phase C 每段保留随机化、Default 前后 Core-11 anchors 与 `anchor_guard_v1`；Adaptive Thermal V2 只在首段和 invalid recovery 建立稳定窗口，避免把每 8 个候选重复预热的调度成本伪装成测量需求。Phase D 的 materialization 仅接受 historical Top-8/finalist/exact-winner near-winner，per-N 默认 cap 8；本轮实际补回 10 个，未进入完整历史重编译。Phase F 对每 N 的 `{Default, old V2, Best Single, current #1/#2}` 去重全组运行 100 cold/no_batch samples/state、5–9 independent rounds；Phase I 在 selector map 冻结后才构建 V3，final shootout 不允许反写 map。raw canonical evidence 为 `results/experiments/exp_0d87445c3a3ac6e1/`，compact handoff 为 `experiments/B_strong_cub/index9/result/`；`scripts/monitor_b9.py` 每 30 秒汇报全局 phase 进度，Ctrl+C 只退出 monitor。

### 20.11 B/index10 Final Per-N Pass-Aware V4（2026-09-03）

`runner/reduce_harness/b10.py` 复用 B9 的 SHA-256 inventory 与 retained rerank，按 exact N 构造 multi/single component pool；真正的 CUB path 依据 pinned `dispatch_reduce.cuh` 的 single-tile threshold 区分 `SINGLE_DOMINATED` 与 `MULTI_PLUS_SINGLE`。它按 Wave-1 multi、Wave-2 single、Top-4×Top-4 interaction、5–9 round finalist confirmation 和 frozen-map final shootout 执行，未知 N fallback Default。

实现修复：当同一 pair 在一个 discovery segment 对应多个 target N 时，segment 内先合并 target list，避免以 policy ID 为键的结果表覆盖记录并误报 benchmark failure；既有 invalid attempts 保留。首次 V4 shootout 的 binary 实际执行正确但 state provenance 使用了 placeholder label，保留在 `raw/final_shootout/` 并不进入 formal analysis；正式结果使用同一 frozen V4 map 的 `raw/final_shootout_v2_frozen_v4/` 九轮完整实现组。canonical evidence 为 `results/experiments/exp_03fffd1eeb2d3899/`，compact handoff 为 `experiments/B_strong_cub/index10/result/`。

### 20.12 C/index7 Existing-Evidence Scaling / Bandwidth Audit（2026-09-03）

`runner/reduce_harness/c7.py` 是严格 analysis-only 的 canonical-evidence runner，不含 CUDA build、GPU measurement、policy generator、selector map rewrite、NCU、External 或 Specialized 入口。它只接受 C/index1、C/index2、B/index5/7/8/9/10 与 C/index6 的预期 canonical statuses；对每个 source metrics 记录路径与 SHA-256。C/index1 的 3 个 SUCCESS round record 按 round 去重，重建其 26 N × 7 inherited fixed-policy 的 median time、logical bytes/bandwidth、相邻 N ratio 和仅在 log-span 近对称时使用的 local log-log residual，避免跨不规则采样间隔制造异常。

`c7.py` 将 absolute scaling/bandwidth 限制在 C/index1 内；其它 experiment 仅补充 direction、policy sensitivity、confirmation state 和 final-map provenance，禁止拼接绝对 timing。它生成 `evidence_inventory.json`、`scaling_curves.json`、`bandwidth_ceiling.json`、`scaling_residuals.json`、`multi_policy_persistence.json`、`weakness_ranking.json`、`metrics.json` 到 `results/experiments/exp_4fc69748855ef7d9/analysis/`，并写 compact `summary.md` / `metrics.json` / ranking 至 `experiments/C_weak_regime/index7/result/`。logical-throughput reference 是分析派生值，不是 raw measurement、DRAM-copy calibration 或 theoretical ceiling。

### 20.13 C/index8 Minimal Device-Memory Bandwidth Calibration（2026-09-03）

`c8_memory_bandwidth` 与 `runner/reduce_harness/c8.py` 是一个与 CUB/NVBench 无关的最小 CUDA Event benchmark：只分配 source/destination 两个 device buffer，在 256 MiB、512 MiB 两个 cache-exceeding size 上分别 warm-up 5 次、计时 25 次 `cudaMemcpyDeviceToDevice`。计时区域严格仅是一条 D2D copy；allocation、initialization、event creation、host probe 与 correctness 都在外部。每个 size 在最终 copy 后检查首尾 byte，逐次 GPU-event time、build log、环境快照和 C/index7 source SHA-256 均 append-only 存于 `results/experiments/exp_23b0103ef2c7549a/`。

对 D2D copy，runner 同时报告 payload byte rate 与 primary 的 aggregate read+write device-memory traffic rate，避免把 copy 的一读一写只算成一个 direction 后与 large-N Reduce logical input throughput 作不透明比较。它从 C/index7 canonical `scaling_curves.json` 自动读取 CUB Default `N=2^28` 的 logical bandwidth，绝不重跑 CUB。原始样本足够时 runner 只重生成 derived analysis，不重新运行 GPU；`scripts/monitor_c8.py` 每 30 秒显示 `progress.json` 的 global percent，Ctrl+C 只停止 monitor。

### 20.14 F/index1 Classic Baseline / Final Consolidation（2026-09-03）

`classic_reduce_bench` 是 F/index1 唯一新增 GPU binary，包含 G0–G9 selector 而非十个独立 executable；它无 CUB dependency、policy generator、selector、NCU、external 或 specialized 入口。`runner/reduce_harness/f1.py` 为每个 Core-11 classic state 保存 append-only command/stdout/stderr/measurement JSON，并以 `state/progress.json` 写入 completed/total/global percent；`scripts/monitor_f1.py` 每 30 秒读取该文件且 Ctrl+C 不会停止 runner。`analysis/f1_final_consolidation.py` 只读取 F fresh JSON 与已有 B/index10/B/index5/C/index8 canonical JSON/raw record，自动生成 CSV、中文图与紧凑 handoff，明确区分 fresh classic、historical CUB 与 derived presentation metric。

### 20.15 G/index1 backend/algorithm selector（2026-09-03）

`classic_reduce_nvbench` 是唯一新增 classic GPU NVBench binary，包含固定 G0–G9 benchmark entry，不提供 TPB/IPT/Vec search。`runner/reduce_harness/g1.py` 先 hash-verified import B/index10 `raw/final_shootout_v2_frozen_v4`，再生成 append-only `exp_620044c32a35799f` fresh `9×100` CPU/classic evidence；`runner/reduce_harness/g1_selector.py` 是冻结 exact-N selector，N=257 audit returns CUB Default. Compact result lives in `experiments/F_final_validation/index2/result/`; raw tie-break and selector identity audit remain canonical.

### 20.16 F/index3 strict CPU FP32 closure（2026-09-03）

`c0_fp32_serial` is a standalone CPU-only target: no CUDA/CUB/NVBench/OpenMP/SIMD/policy-search dependency, and its only algorithmic distinction from the historical C0 reference is FP32 rather than FP64 accumulation. `runner/reduce_harness/f3.py` records one append-only state for every randomized Core-11 `9×100` CPU measurement, including the binary hash, monotonic timer, batch K, cache-eviction metadata, FP64 reference, FP32 output, frozen-tolerance correctness, command/stdout/stderr, and build log in `results/experiments/exp_d79b908684effaa5/`.

The runner imports G/index1 accepted CSV/JSON only after status and SHA-256 audit, substitutes C0-FP32 for the old CPU reference, and keeps failed FP32 states out of the final winner map. Its data-driven `f3_selector.py` emits the frozen exact-N configuration and audits all Core N plus unknown N=257 fallback. `analysis/f3_defense_artifacts.py` is presentation-only: it reads the frozen handoff plus accepted historical CUB/classic evidence and emits the `images.md`-required 10 PNG/PDF figure pairs and 8 CSV/Markdown/PNG table sets with a machine-readable consistency report; it never builds or runs a benchmark. The compact final handoff is `experiments/F_final_validation/index3/result/`; only its CPU-derived data is fresh. `scripts/monitor_f3.py` reports a Ctrl+C-safe 30-second global `completed/99` progress indicator. No GPU/CUB path is built or run by this closure.
