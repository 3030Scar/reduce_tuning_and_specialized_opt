# GPU Reduce 工程框架设计

> **文档定位**：本文件规定项目代码结构、模块职责、第三方依赖边界、配置规范、数据存储、实验目录、工程约束与 Codex Agent 的实现规则。  
> 研究思想与实验方法以《GPU_Reduce_统一评估框架设计思路.md》为准；多阶段推进与 `decision → result → next decision` 机制以《GPU_Reduce_多阶段实验与决策工作流.md》为准。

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

以：

```text
/experiments/A_pilot/index1/
```

为例：

```text
/experiments/A_pilot/
└── index1/
    ├── decision.md
    └── result/
        ├── summary.md
        ├── changes.md
        ├── environment.json
        ├── config_snapshot.json
        ├── metrics.json
        ├── artifact_index.md
        ├── issues.md
        └── ...
```

规则：

- `indexN` 的数字越大，表示该阶段越新的 GPT ↔ Codex 交互轮次；
- 当前轮 Codex 只执行当前 `decision.md`；
- 完成后必须写入 `result/` 并停止；
- 不自动创建下一轮 `decision.md`；
- 下一轮由网页端 GPT 根据结果决定。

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

### 5.3 Target 建议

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
6. Do not rename CUB Tuned as global/theoretical optimum.
7. Do not mix profiler timing with NVBench timing.
8. Do not treat derived speedup as raw measurement.
9. Every experiment must emit readable result summaries for web GPT review.
10. If blocked, stop and report the blocker instead of inventing a workaround that violates research semantics.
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
- project global GM；
- NVIDIA native score；
- worst / median speedup；
- per-N Oracle；
- Oracle Gap；
- independent-round log-speedup；
- bootstrap interval；
- A/A noise analysis。

弱点检测在 Strong CUB 数据后再实现最终规则，可先保留接口。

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

必须由 `decision.md` 明确授权，并在 `result/changes.md` 中说明。

Codex 可以在当前 decision 范围内自行 debug 和完善代码，但不得自行改变研究问题。
