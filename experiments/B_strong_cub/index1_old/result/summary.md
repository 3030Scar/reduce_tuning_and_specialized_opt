# B_strong_cub/index1 结果摘要

## 状态

本轮状态：`BLOCKED`。

停止原因：`REPEATED_INVALID_ENVIRONMENT_SHARD_1`。本轮严格停在 Official-Space Full Search，没有创建或执行 `B_strong_cub/index2`，没有进入 Extended/Pass-Aware、weak-regime、NCU、SOTA 或 specialized kernel。

完整 canonical evidence：`results/experiments/exp_8af767071430ad16/`。

## 已完成且有效的工作

- 从 pinned CCCL SUM source 与 generated metadata 生成 nominal candidate manifest，实际 count 为 1044；manifest SHA-256 为 `eb4d0c9a16bbfdc9b4a98e16ea527a5883a1fea4400d6cbf7bfba682025bd9f7`。
- 使用固定 seed `2026083001` 完成 deterministic shuffle，64 candidates/shard，共 17 shards；shard manifest SHA-256 为 `6ff478de4c6f7e4807babc120fe50208a6dfd95171e0753b22937c69416216ea`。
- 建立 completion SQLite、build-before-measure、per-shard binary snapshot、build 前 resume skip、失败 attempt 追加保存和 continuous telemetry。
- official FP32 selector 复用 pinned `cub::detail::scale_mem_bound`，requested/resolved policy 分开记录。例如 nominal `ipt_24.tpb_1024.ipv_2` 实际解析为 TPB=512、IPT=24、Vec=4。
- 低/中/高三组 exact official policy 的 native path vs project path preflight 全部通过；四个 official anchors 的 aggregate project/native time ratio GM 为 `1.0000204`，correctness V1 通过。
- pass1 shard 1 的 64 个 policy 全部一次编译成功，0 retry、0 build failure；64 个 binary snapshots（200,991,744 bytes）已保留，未因 blocker 删除。
- `third_party/cccl` 最终仍为 pinned commit `592fafa3d5e579339318b0aeef0e138833eac2b6` 且 clean。

## Blocker 证据

shard 1 在开始 performance 前进行了三次独立 Thermal V2 precondition，分别在 80 s、60 s、60 s ready。进入 mixed Core-11 performance 后，continuous telemetry 的首个完整 30 s 审查窗口均明显超过 frozen power median relative spread 3%：

| Segment | Thermal ready | 30 s power medians (W) | relative spread | 受影响 candidate attempts |
|---:|---:|---|---:|---:|
| 1 | 80 s | 53.74, 53.11, 56.35 | 6.03% | 5 |
| 2 | 60 s | 50.94, 54.675, 54.245 | 6.89% | 4 |
| 3 | 60 s | 53.42, 55.185, 56.64 | 5.83% | 5 |

三个窗口的 SM clock、memory clock 与 P0 占比本身稳定；失败项是 performance 期间 power-window stability。14 个 candidate attempts 的 NVBench 运行与 FP32 correctness 均完成，但环境无效，因此全部只作为 raw evidence 保留，0 个进入 canonical ranking。

## 本轮不能形成的结论

- 没有 valid pass1 ranking；
- 没有 Project Global / NVIDIA-compatible score distribution；
- 没有 competitive pool 或 second pass；
- 没有 Official-Space Discovery Leader、per-regime best、boundary hit 或 Extended-Space region 建议；
- 更不能称 Final Strong CUB 或形成 weak-regime 结论。

## 重要工程与文档修改

- 新增 `tuning_entropy_v2`、official candidate/shard manifest、B1 exact-policy benchmark/runner、completion DB、cross-path preflight、continuous telemetry、Default drift review、competitive-pool 与 two-pass analysis代码和单元测试。
- 同步项目 docs 中已经由 P1/P2/B1 decision 拍板的 Thermal V2、A/A、100×9→15 adaptive、FP32 tolerance、compact handoff、Stage A closure 与 B1 gate 状态；未替网页端 GPT 决定新的搜索区域或研究方向。

## 需要网页端 GPT 决定

本轮 blocker 不能在不改变当前 protocol 解释或 measurement scheduling 的情况下由 Codex自行绕过。下一轮需要明确决定：

1. mixed Core-11 performance 期间的 V2 power-window 应如何区分 workload-induced power variation 与 environment instability；
2. 是否修改 performance telemetry validity/scheduling protocol，或要求在不同机器状态下重试同一 manifest；
3. 是否沿用已保留的 shard 1 binary snapshots 与同一 completion/shard manifest 继续。

本轮到此停止。
