# GPU Reduce 项目构建与部署指南

> **文档定位**：这是项目正式开工时交给 Codex Agent 的第一份执行命令/部署指南。  
> 建议将本文件内容作为 `/experiments/A_pilot/index1/decision.md` 的主体，或让 `decision.md` 明确要求“完整执行本指南”。  
> **本轮目标不是跑完整 Pilot 或大规模 tuning，而是建立可靠工程地基并跑通 P0 Smoke 闭环。完成后必须停止并向网页端 GPT 交付结果，等待下一轮 decision。**

---

# 0. 执行原则

你是本项目的工程执行 Agent。开始任何代码修改前：

1. 阅读根目录 `docs/` 中所有与 GPU Reduce 项目相关的 Markdown；
2. 重点理解：
   - 研究主线；
   - Primary FP32 SUM semantics；
   - CUB Default / Official / Extended / Pass-Aware 分层；
   - NVBench measurement semantics；
   - third_party 只读原则；
   - staged `decision → result` 工作流；
3. 不擅自跳到下一研究阶段；
4. 不修改 `third_party/cccl` 解决项目侧问题；
5. 遇到官方工具链真实阻塞时，先报告证据，不通过改变研究语义偷偷绕过；
6. 本轮最终必须生成网页端 GPT 可直接阅读的 Markdown / JSON / TXT 结果。

---

# 1. 本轮任务目标

本轮只完成：

> **项目骨架 + pinned CCCL + 官方 CUB Reduce/NVBench 链路验证 + 项目 Harness V1 最小闭环。**

最终应证明：

```text
Official CCCL
→ Official CUB Reduce benchmark can build/run
→ CCCL obtains compatible NVBench
→ Project-side FP32 SUM benchmark can build/run
→ NVBench JSONBIN can be generated
→ Runner can parse it
→ Correctness can be checked
→ Telemetry can be captured
→ SQLite can ingest one experiment
→ Result package can be returned to GPT
```

本轮**禁止**：

- 跑完整 1044 official tuning；
- 决定 weak regime；
- 找 SOTA；
- 实现 specialized kernel；
- 做最终性能结论；
- 为追求性能魔改 CCCL。

---

# 2. 建立项目目录

按照 `docs/GPU_Reduce_工程框架设计.md` 创建工程骨架。

至少创建：

```text
docs/
third_party/
cmake/
src/common/
src/implementations/cub/
src/implementations/external/
src/implementations/specialized/
src/benchmarks/
runner/reduce_harness/
configs/workloads/
configs/protocols/
configs/search_spaces/
configs/experiments/
analysis/
scripts/
tests/unit/
tests/integration/
tests/gpu_smoke/
results/
/experiments/
├── A_pilot/
├── B_strong_cub/
├── C_weak_regime/
├── D_profile_sota/
├── E_specialization/
├── F_final_validation/
└── G_optional_extension/
```

不要覆盖用户已经手工放入 `docs/` 和 `/experiments/A_pilot/index1/decision.md` 的文件。

补充：

- `.gitignore`；
- `README.md`；
- `AGENTS.md`；
- `CMakeLists.txt`；
- `CMakePresets.json`（若当前环境适用）。

---

# 3. 初始化/检查 Git

如果当前目录尚未初始化为 Git repository：

- 初始化 Git；
- 不擅自推送远端；
- 不创建不必要的 release/tag。

记录：

- 当前 project commit（若已有）；
- dirty state；
- branch。

如果用户已有 Git 设置，不覆盖。

---

# 4. 获取 NVIDIA CCCL

优先方式：

> **Git submodule：`third_party/cccl`**

如果当前工程环境不适合 submodule，可用 pinned checkout，但必须解释原因。

要求：

1. 从 NVIDIA 官方 GitHub `NVIDIA/cccl` 获取；
2. 初次可获取当前稳定/主分支版本，但**随后立即固定到实际 commit SHA**；
3. 后续实验不自动 pull 最新；
4. `third_party/cccl` 必须保持 clean；
5. 记录 upstream URL + commit SHA。

不要选择一个版本后不记录 SHA。

---

# 5. 核验 CCCL 当前真实结构，不靠旧记忆硬编码

由于 CCCL 目录结构会演进，本轮必须在 pinned commit 上实际查找并记录：

- CUB Reduce SUM official benchmark 源文件位置；
- CUB tuning infrastructure 文档/脚本位置；
- official SUM search-space 声明；
- `ReducePolicy` / policy selector public interface；
- CCCL 的 NVBench dependency declaration；
- CCCL 当前声明的 NVBench SHA。

如果实际路径与文档历史观察不同，以 pinned commit 为准，并在 `result/upstream_audit.md` 记录。

严禁为了让旧路径成立而移动/修改 upstream。

---

# 6. 让 CCCL 使用自己的 NVBench 依赖机制

目标：

- 不额外手工维护第二个 NVBench 版本；
- 使用 CCCL 当前 CMake/CPM 定义的兼容 NVBench；
- 记录实际 NVBench version / git SHA。

如果依赖下载失败：

- 保存完整 build/download error；
- 检查网络/证书/CMake/代理问题；
- 只做项目侧或环境侧修复；
- 不改 CCCL dependency SHA，除非本轮 decision 明确授权。

---

# 7. 验证官方 CUB Reduce SUM Benchmark

找到当前 pinned CCCL 对应的 official benchmark target / build 方法。

至少完成：

1. 配置 CCCL 官方 benchmark 构建；
2. 只构建/运行 Reduce SUM 所需最小 target（避免无意义全库编译）；
3. 在本机 GPU 上运行少量 N；
4. 优先至少测试：
   - 一个 tiny/medium 可支持点；
   - 一个 official anchor（例如 `2^16` 或当前 upstream 支持的最小官方点）；
5. 导出官方 NVBench JSON/JSONBIN；
6. 不运行完整 tuning search。

记录：

- exact command；
- target；
- build time；
- runtime；
- benchmark name；
- NVBench output path；
- GPU / CC；
- 任何 warning。

---

# 8. 核验当前 CUB Default / Official Search Facts

在 pinned commit 上核实并以 readable 形式记录：

1. 当前 FP32 SUM / run_to_run default policy 如何解析；
2. multi_tile / single_tile 是否相同；
3. nominal single-tile threshold；
4. official SUM tuner TPB/IPT/Vec range；
5. block-reduce algorithm；
6. load modifier；
7. official nominal variant count；
8. vectorization 生效条件（能定位时）；
9. 任何与我们之前观察不同的地方。

如果难以通过 public runtime API 自动打印 resolved default policy，可用 pinned source analysis + 文件/行号说明；不要为了打印它而修改 CUB 内部实现。

---

# 9. 实现 Harness V1 最小代码

按照工程文档实现最小可运行版本。

## 9.1 C++ / CUDA

至少：

### `cub_reduce_adapter`

- 封装 CUB DeviceReduce FP32 SUM；
- input/output device-resident；
- setup 与 timed region 分离；
- correctness 可在 timing 后检查。

### `cub_reduce_project_bench.cu`

- NVBench 驱动；
- Primary FP32 SUM；
- 支持传入至少 N axis；
- `no_batch`；
- 输出 JSON/JSONBIN；
- 此轮仅需 CUB Default；
- policy selector 扩展接口可以预留，但不要先实现完整 Stage B/C。

### `correctness_probe`

- 高精度 host/reference path；
- 输出 observed/reference/error；
- tolerance 配置暂允许 provisional，明确标记 P1 待拍板。

## 9.2 Python Runner

至少实现：

- config load；
- resolved manifest；
- environment capture；
- ID generation；
- subprocess wrapper；
- NVBench JSONBIN parse；
- telemetry pre/post；
- SQLite V1 schema；
- artifact registration + SHA-256；
- simple smoke experiment command。

不要在本轮实现复杂 autotuning search engine。

---

# 10. 配置文件

创建最小：

### `configs/workloads/core_v1.yaml`

写入完整 11-point Core Set，但 smoke command 允许子集 override。

### `configs/workloads/official_v1.yaml`

写入四个 official anchor。

### `configs/protocols/tuning_entropy_v1.yaml`

表达 entropy + no_batch 等主原则。

### `configs/protocols/final_cold_v1.yaml`

表达：

- cold；
- no_batch；
- target 100 samples；
- 9 rounds；
- randomized/interleaved；
- preconditioning fields 先标 `P1_PENDING` 或 nullable config，不要编造秒数。

### `configs/search_spaces/cub_official_v1.yaml`

根据 **pinned CCCL 实际源代码** 生成，不从旧文档手抄后不核验。

---

# 11. SQLite V1

实现工程文档规定的核心表：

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

本轮只需要支持最小字段闭环，但 schema 要给未来扩展 multi/single policy 留空间。

不要把 raw sample binary 再复制成项目 SQLite 的第二份真相源。

---

# 12. 实现最小 Analysis Smoke

至少支持读取一个 experiment 并输出：

- per-N median GPU time；
- sample count；
- correctness status；
- telemetry pre/post；
- raw artifact path；
- environment fingerprint。

本轮不需要正式 bootstrap / weak-regime detector，但可以建立模块接口和单元测试。

---

# 13. 执行 P0 Smoke

只运行一个非常小的 smoke matrix，例如：

```text
Implementation: CUB Default
Datatype: FP32
Operator: SUM
N: 2^12, 2^16, 2^20（若资源/官方入口允许）
Protocol: smoke/cold/no_batch
Round: 1
```

目的：验证工程闭环，不做性能结论。

要求：

- correctness PASS；
- JSONBIN 存在；
- SQLite 可查；
- telemetry 可读；
- manifest 可复现；
- artifacts hash 正常。

---

# 14. 添加基础测试

至少：

- workload config parse；
- ID deterministic hash；
- SQLite schema/insert/query；
- JSONBIN summary parse；
- artifact hash；
- one GPU smoke（可手工标记需要 GPU）。

---

# 15. 检查 third_party clean

本轮结束前必须检查：

```text
third_party/cccl
```

无本地修改。

如果 dirty：

- 不提交；
- 查明原因；
- 恢复 upstream；
- 把必要适配移回项目代码。

---

# 16. 本轮必须交付的 readable result

将以下文件放到当前轮：

```text
/experiments/A_pilot/index1/result/
```

至少包括：

### `summary.md`

必须清楚回答：

- P0 是否成功；
- 哪些里程碑 PASS/FAIL；
- 是否可以进入 P1；
- 是否存在 blocker。

### `tree.txt`

项目目录树（排除大体积 build/results/third_party 内部细节）。

### `environment.json`

至少：

- GPU；
- CC；
- driver；
- CUDA；
- nvcc；
- compiler；
- OS；
- CMake。

### `dependency_lock.json`

至少：

- CCCL URL；
- CCCL commit；
- CCCL dirty；
- CCCL declared NVBench SHA；
- actual NVBench version/git SHA（若可得）。

### `upstream_audit.md`

记录 pinned CCCL 当前：

- official Reduce SUM benchmark path；
- tuner path；
- official search range；
- default policy observation；
- single/multi behavior；
- 与设计文档历史观察是否一致。

### `build_report.md`

- configure/build commands；
- target；
- success/failure；
- important warnings；
- build time 概览。

### `smoke_results.json`

结构化输出每个 smoke N：

- N；
- status；
- median time；
- sample count；
- correctness；
- telemetry pre/post 摘要；
- raw artifact paths。

### `changes.md`

说明本轮新增/修改了哪些项目侧文件以及原因。

### `artifact_index.md`

列出：

- NVBench JSON/JSONBIN；
- logs；
- DB；
- manifests；
- 其他 raw evidence；

并说明路径与用途。

### `issues.md`

- 当前 blocker；
- 未解决 warning；
- 需要网页端 GPT 决定的问题；
- 若无问题写 `None`，不能省略。

### `git_status.txt`

项目与 `third_party/cccl` 的最终 git status 摘要。

---

# 17. 结束条件

当上述交付完成后：

> **立即停止。不要自行进入 P1、不要开始 A/A Pilot、不要跑完整 CUB tuning。**

等待用户把 `/experiments/A_pilot/index1/result/` 的 readable 文件交给网页端 GPT。

下一步由网页端 GPT 基于真实结果生成：

```text
/experiments/A_pilot/index2/decision.md
```
