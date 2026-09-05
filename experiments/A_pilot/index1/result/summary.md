# P0 结果摘要

## 结论

P0 **PASS**。项目骨架、pinned CCCL、官方 CUB Reduce SUM/NVBench 链路、项目侧 FP32 SUM benchmark、correctness、telemetry、JSONBIN parser、SQLite 和 Analysis smoke 均已闭环。

工程条件允许进入 P1，但按 staged workflow，**在收到 `experiments/A_pilot/index2/decision.md` 前不得执行 P1**。本轮没有运行 1044 点 tuning、没有选择 weak regime/SOTA，也没有实现 specialized kernel。

## 里程碑

| 里程碑 | 状态 | 证据 |
|---|---|---|
| Git 与项目骨架 | PASS | `main` at `ad58f625abd519fe0b6a4470c8eccf9701072afb`；目录与配置已建立 |
| 官方 CCCL pinned | PASS | `592fafa3d5e579339318b0aeef0e138833eac2b6`，结束时 clean |
| 官方 Reduce SUM target 构建 | PASS | `cub.bench.reduce.sum.base` |
| 官方 NVBench 运行与 JSONBIN | PASS | FP32/I32，N=65536、1048576，JSON 主文件和 binary sidecars 完整 |
| 项目三个 CUDA target | PASS | `reduce_project_bench`、`reduce_correctness_probe`、`reduce_smoke` |
| P0 3 点 correctness | PASS | N=4096、65536、1048576，三点均 PASS |
| Runner JSONBIN parse | PASS | median 与 sample count 均解析成功 |
| Telemetry pre/post | PASS | 两次均为 `READABLE` |
| SQLite V1 | PASS | 9 张核心表存在；最新 attempt 有 3 条完整 measurement |
| Artifact SHA-256 | PASS | 22 个已登记 artifact 复算无 mismatch |
| Analysis smoke | PASS | 最新 attempt 每 N 一条记录，可读 median、样本数、正确性、telemetry、raw path、environment |
| 自动测试 | PASS | unittest 9/9（含 GPU smoke）；CTest 1/1 |

## P0 smoke（仅用于闭环验证）

| N | median GPU time | samples | correctness |
|---:|---:|---:|---|
| 4096 | 4.096 us | 43372 | PASS |
| 65536 | 8.192 us | 39241 | PASS |
| 1048576 | 30.720 us | 16000 | PASS |

这些数据不是正式性能结论。官方 smoke 中出现大量低频丢样和 noise threshold timeout；项目 attempt 的 pre/post P-state 也不同。它们只证明 P0 链路可运行和证据可保存。

## Blocker

P0 无 blocker。进入 P1 前需要新 decision，并处理 `issues.md` 中的 tolerance、preconditioning 与 RAPIDS CMake 传递依赖漂移问题。
