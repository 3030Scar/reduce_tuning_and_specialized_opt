# Issues

## REPEATED_INVALID_ENVIRONMENT_SHARD_1

三次 precondition 均在 180 s 内满足 Adaptive Thermal Protocol V2 ready；但切换到 randomized mixed Core-11 workload 后，连续 performance telemetry 的完整 30 s power median relative spread 分别为 6.03%、6.89%、5.83%，超过 frozen 3% 条件。

Codex 已执行：

- 每次 invalid 后停止后续 measurement；
- 重新执行 Thermal V2；
- 保留受影响 raw NVBench、telemetry、schedule 与 logs；
- 不把 14 个环境无效 candidate attempts 写入 ranking；
- 不重编译已缓存的 64 个 shard binaries；
- 第三次重复后停止，没有放宽阈值或改变 workload order。

证据入口：

- `results/experiments/exp_8af767071430ad16/raw/pass1/shard_01/segment_01/`
- `results/experiments/exp_8af767071430ad16/raw/pass1/shard_01/segment_02/`
- `results/experiments/exp_8af767071430ad16/raw/pass1/shard_01/segment_03/`
- `results/experiments/exp_8af767071430ad16/state/completion.sqlite`

该问题需要新的 decision 明确 protocol 解释或外部环境变化；当前轮不得自行继续。
