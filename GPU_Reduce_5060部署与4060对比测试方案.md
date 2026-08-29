# GPU Reduce 5060 部署与 4060/5060 对比测试方案

> **文档定位**：本文件规定两台独立机器（4060 机 / 5060 机）的部署分工、5060 侧的独立推进流程，以及最终跨卡对比测试的数据互通规则与对比矩阵。
> 研究语义（Primary Semantics V1、Core 11 点、测量协议框架）以《GPU_Reduce_统一评估框架设计思路.md》为准；工程约束以《GPU_Reduce_工程框架设计.md》与 `AGENTS.md` 为准。
> **本方案不改任何已冻结的研究语义**，只增加：一个设备（RTX 5060, sm_120）、一台机器、一个对比阶段。

---

## 1. 基本原则

1. **两机隔离优先**：4060 机与 5060 机各自独立克隆仓库、独立构建、独立产出 `results/` 与 `experiments/`；P0–P2 及各阶段推进期**不交换任何性能数据**。
2. **代码同源**：两机使用**同一个仓库 commit + 同一个 CCCL pin**（`third_party/cccl` @ `592fafa3d5e579339318b0aeef0e138833eac2b6`）。代码/配置一致是可比性前提，不算"数据互通"。
3. **设备数据不可互相替代**：噪声带、thermal 判据、resolved policy 等 device 相关量必须各自在本机重测，禁止跨卡借用。
4. **互通只发生在对比阶段**：首次数据互通由 `experiments/G_optional_extension/` 的 `decision.md` 授权、只读合并、append-only，任何一方旧数据不被覆盖。
5. **4060 历史数据不因换卡作废**，它是对比测试的基线之一。

### 机子-设备映射

| 机子 | GPU | Compute Cap | 角色 |
|---|---|---|---|
| 4060 机 | RTX 4060 (Ada) | sm_89 | 已有 P0 进展与历史数据 |
| 5060 机 | RTX 5060 (Blackwell) | sm_120 | 新建，独立走全套阶段 |

---

## 2. 第一部分：5060 机子独立部署（不与 4060 互通）

### 2.1 环境前置（5060 机子一次性配置）

| 项 | 要求 |
|---|---|
| CUDA Toolkit | **≥ 12.8**（sm_120 最低支持版本），验证 `nvcc --version` |
| 驱动 | ≥ 570，验证 `nvidia-smi` |
| 编译器 | Visual Studio 2022 C++/CUDA workload |
| CMake | ≥ 3.25 + Ninja |
| Python | 3.11（与 4060 侧 P0 环境一致） |
| 电源 | AC 供电、固定厂商 performance mode |

### 2.2 仓库代码改动（改在一个机子上合并 master，两机同步 commit）

| 文件 | 改动 |
|---|---|
| `CMakePresets.json` | `configurePresets` 新增 `windows-sm120-release`：`CMAKE_CUDA_ARCHITECTURES: "120"`（纯 120，不编 89）；`buildPresets` / `testPresets` 各加同名项，targets 与旧 preset 相同。保留 `windows-sm89-release` 原样不动 |
| `CMakeLists.txt` | 不改（第 11-13 行 `if(NOT CMAKE_CUDA_ARCHITECTURES)` fallback 保持 89，4060 机默认行为不变；5060 由 preset 显式覆盖） |
| `README.md` | 保留 4060 段落，追加 5060 快速开始（preset `windows-sm120-release`、build-dir `build/windows-sm120-release`） |

改动合入后记录 commit SHA，作为两机共同的最小同步点。

### 2.3 5060 机子拉取

```powershell
git clone --recurse-submodules <repo-url>
# 校验：
git -C third_party/cccl log --oneline -1   # 必须 = 592fafa...
git -C third_party/cccl status --short     # 必须为空（干净）
```

### 2.4 5060 独立 P0（Toolchain / Official-Path Smoke）

清单与 4060 侧 P0 相同（统一评估框架 §16 P0），要点：

1. `cmake --preset windows-sm120-release` + build + unittest
2. **CCCL pin 对 sm_120 的兼容性验证**：CUB header-only 模板，编译通过即基本可用；若 nvcc 报 CUB 内核错误 → 停止并报 blocked，换 pin 必须走 `decision.md` 授权并记录新旧 commit
3. `run_smoke.py --build-dir build/windows-sm120-release`，产物落本机 `results/experiments/<experiment_id>/`
4. **重采 5060 的 default resolved policy**（TPB/IPT/Vec/Load/algorithm + single-tile nominal threshold）：docs §7.2 的 256×16=2^12 是 4060 观察值，5060 必须自采，写入 P0 result metadata
5. 本机 environment 静态指纹（GPU/SM 数/显存/驱动/CUDA/CCCL/NVBench/编译器）入本机 SQLite `environments`
6. 出 `experiments/A_pilot/indexN/result/` → 门控停止，等审阅

**P0 不产生任何性能结论，也不读 4060 的 `results/`。**

### 2.5 5060 独立 P1（Measurement / Noise / Correctness）

与 4060 侧 P1 相同清单，**参数全部本机重测**（§16 P1）：

- A/A noise band；thermal preconditioning 时长/稳定判据；
- `100 冷样本 × 9 独立轮` 在本机是否足够；
- FP32 rtol/atol 由本机 error envelope 拍板；
- stress probes（`T-1/T/T+1`）按 5060 自采的 policy threshold 生成。

拍板结果若与 4060 侧数值不同，记录为 **device-specific protocol 参数**（同一 protocol version、device 相关字段分开存），不许静默沿用 4060 的值。

### 2.6 5060 后续阶段

P2（tuning 可行性）→ Stage A/B/C tuning → Strong CUB Baseline → Weak-regime 发现，全部独立推进，节奏由 5060 机自己数据驱动，**不等待 4060 侧**。两机唯一的共同要求是在对比阶段启动时到达**同一层**。

---

## 3. 第二部分：数据互通与跨卡对比（仅对比阶段执行）

### 3.1 归位与授权

- 阶段目录：`experiments/G_optional_extension/index1/`（对应研究方向 §8：portability/cross-device 扩展分析）
- 进入本阶段的唯一授权：该目录下的 `decision.md`，必须写明互通范围（见 3.3）
- 此前两机的 `results/`、`experiments/` 保持隔离，互不读写

### 3.2 触发条件（同时满足）

1. 两机各自至少到达**同一阶段层**：最低 P0+P1（双方都有可信 noise band）；理想为双方都有 Strong CUB Baseline（Stage C Pass-Aware 完成）
2. 双方 P1 判定数据有效（非 INVALID_ENVIRONMENT / 非 INCORRECT）
3. 两机仓库 commit 一致、CCCL pin 一致（若不一致，先同步代码并在 `changes.md` 记录）

### 3.3 互通方式（最小化、只读、append-only）

允许的互通内容，且**仅以下三类**：

| 互通物 | 方向 | 用途 |
|---|---|---|
| ① policy 配置描述（JSON：TPB/IPT/Vec/Algo/Load，multi+single 两套） | 双向 | L2 交叉调参：把 A 卡的 best policy 在 B 卡上实测 |
| ② protocol version + device-specific 参数快照 | 双向 | 可比性校验（3.4） |
| ③ 汇总级结果（per-N median/summary + noise band） | 汇合到对比阶段目录 | L1/L3 分析用 |

规则：

- **原始 raw evidence（NVBench JSONBIN、telemetry）不强制合并**；分析阶段按 artifact index（path + SHA-256）指向源机目录读取，保证单一真相源
- SQLite 若需并库：两库各为独立文件，按 9 表 schema 只读 join（键：`environment_id` / `workload_id` / `policy_id`），**不做双向写合并**；确需单库视图时，导出为对比阶段目录下的只读副本
- 任何合并产物带 `source_machine`、`source_db_path`、`sha256` 标注
- 4060 侧在 L2 中只是"被测卡"，其 DB 只读

### 3.4 可比性校验清单（互通前逐条打勾）

- [ ] 同一仓库 commit / 同一 CCCL pin / 同一 NVBench identity
- [ ] 同一 Primary Reduce Semantics V1（FP32 SUM, run_to_run, device-resident）
- [ ] workload 集合一致：Core 11 点（`2^8…2^28`）；stress 点仅诊断，不进 score
- [ ] 同一 protocol version（或明确写出差异及影响）
- [ ] 双方 preconditioning 达标记录存在
- [ ] 双方 A/A noise band 各自有效，作为各卡速度分类误差棒
- [ ] NCU 数据与 NVBench 数据分库存、分图（协议 §10.10）

### 3.5 对比矩阵（L1→L4，逐层推进）

**L1 原始硬件差距（CUB Default 跨卡）**

- per-N time、Elem/s、时间 GM 比（5060 vs 4060）
- 回答：同默认策略下硬件本身差多少
- 数据来源：③，无跨机执行

**L2 Policy 可迁移性（本阶段核心，需跨机执行）**

执行（每方向一次 **final protocol**：100×9 + randomized/interleaved）：

| 编号 | 执行 |
|---|---|
| C1 | 5060 卡跑 5060 自调 best policy（self-best，对照锚） |
| C2 | 5060 卡跑 4060 自调 best policy（policy 经 ① 传入） |
| C3 | 4060 卡跑 4060 自调 best policy（self-best，对照锚） |
| C4 | 4060 卡跑 5060 自调 best policy（policy 经 ① 传入） |

输出：

- `PolicyTransferLoss = 1 − speedup(cross) / speedup(self)`，per-N 与 GM 两个口径
- 参数级敏感性：TPB / IPT / Vec / Load 哪个跨卡衰减最大

**L3 Weak-regime 一致性**

- 4060 侧识别的 SLOW/AMBG 区间在 5060 是否复现（双卡各自用自己的 noise band 判定）
- 分类：双卡同弱 → 结构性弱点证据加强；单卡弱 → device-specific policy mismatch
- 直接回答：该弱点值不值得走 Specialization 主线

**L4 瓶颈解释（代表性 case NCU，各卡 2-3 个）**

- 选 L3 关键 case：occupancy / memory throughput / warp stall 解释
- 解释 Blackwell vs Ada 架构差异（SM 数、L2、调度器）在 Reduce 路径上的体现
- NCU 仅解释，不进性能主图

### 3.6 对比阶段交付物（`experiments/G_optional_extension/index1/result/`）

- `summary.md`：L1–L4 结论 + 主表
- `cross_device_matrix.json`：C1–C4 × Core 11 N 完整数据
- `policy_transfer_loss.json`
- `weak_regime_overlap.json`（交集 / 差集）
- `compliance_checklist.json`（3.4 清单打勾记录）
- NCU 原始 artifact（`raw/profiler/`，SHA-256 登记 artifact index）
- 图表（`analysis/generated/`，可重建，标注 analysis version）

### 3.7 结论表达边界

- 只可表述为"在 declared search space 内观测到的各卡 best policy 的对比"
- 不得脱离 protocol/device 上下文写"5060 比 4060 快 X%"
- 对比结论服务于主线：判断优化规律是 hardware-aware 可解释的，还是单卡过拟合

---

## 4. 执行顺序与门控点

```
[公共]  2.2 代码改动合入 master，记录 commit（两机共同同步点）
  ├─[4060 机] 按自身进度继续（P1/P2/…）      ← 独立，互不等待
  └─[5060 机] 2.1 环境 → 2.3 拉取 → 2.4 独立 P0 → 门控 G1
                                    ↓
                               2.5 独立 P1 → 门控 G2
                                    ↓
                               P2 / Stage A / B / C / Strong CUB → 门控 G3
  两机到达同一层（3.2 触发条件）
                                    ↓
[互通]  3.3 授权互通（G decision.md）→ 3.4 校验
                                    ↓
                               L1（纯分析）
                                    ↓
                               L2（双向跨机执行 final protocol）→ 门控 G4
                                    ↓
                               L3（弱区间对照）
                                    ↓
                               L4（NCU 代表 case）
                                    ↓
                               result/ 交付 → 门控 G5：是否影响主线 Specialization 立项
```

时间紧时的降级路径（由 G2 拍板）：先只做 L1 + L3 子集（用两台已有 P0/P1 数据），L2/L4 待 Strong CUB 完成后补跑；**L2 是四步中成本最高的（2 卡 × 11 N × final protocol 双向），不许在未拍板时默认全跑**。

---

## 5. 附：本方案涉及的全部文件改动清单

| 文件 | 改动 | 谁执行 |
|---|---|---|
| `CMakePresets.json` | 新增 `windows-sm120-release` preset × 3 组 | 4060 机改，合入 master |
| `README.md` | 追加 5060 快速开始段落 | 同上 |
| `CMakeLists.txt` | 不改 | — |
| `third_party/cccl` | 不动（pin 保持） | — |
| `experiments/G_optional_extension/index1/decision.md` | 对比阶段启动时新建 | 5060 侧 G 阶段 |

除上表外，本方案**不修改** `configs/` 任何冻结配置；如 5060 侧 P1 产生新的 protocol 数值，按配置版本规范新增 `*_v2` / device-specific 字段，旧配置保留。
