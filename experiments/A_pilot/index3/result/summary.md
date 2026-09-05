# A_pilot index3 / P2 结果

## 状态

本轮 `PASS`。P2 decision 要求的 thermal V2、Core A/A、correctness、24 项 official-space 分层采样、12 项 small-N probe、native tuner compile/run/cache/resume 验证和 1044 工程成本估算均已完成。未进入 Stage B，未实现 specialized kernel，未修改 `third_party/cccl`。

完整证据位于：`results/experiments/exp_eda55fd325a35adb/`。面向决策的结构化数据见同目录 `analysis/metrics.json` 和本目录 `metrics.json`。

## 环境与评估协议

- Adaptive Thermal Protocol V2 在 70.0 s 判定 ready；末段 telemetry 满足冻结的稳定条件。
- correctness V1 使用 `rtol=1e-5, atol=1e-4`，FP32 probe 通过。
- project-side exploratory NVBench 使用 `entropy + no_batch + --throttle-threshold 0`。原因是 pinned NVBench 的默认 75% clock filter 会把 sub-5 us tiny kernel 误判为 throttle；热状态有效性由 Thermal V2 gate 独立保证。
- 初版 policy adapter 把自动临时存储分配带入 timed region，tiny-N 约 1 ms，该尝试已判 invalid 并保留。最终 adapter 使用 pinned CCCL 的 `caching_allocator_t` / `cub_bench_env`，典型时间恢复到微秒级。
- profiler timing 与本轮 NVBench timing 没有混用；本轮未运行 NCU。

## Core A/A calibration

9 rounds A/A 的方法已覆盖 7 个新增 Core N：

| N | GM(A/A) | 95% CI |
|---:|---:|---:|
| 1,024 | 1.000000 | [1.000000, 1.000000] |
| 16,384 | 1.000000 | [1.000000, 1.000000] |
| 65,536 | 1.000000 | [1.000000, 1.000000] |
| 262,144 | 1.000000 | [1.000000, 1.000000] |
| 4,194,304 | 0.998856 | [0.996729, 1.000000] |
| 16,777,216 | 0.999904 | [0.999134, 1.000512] |
| 268,435,456 | 0.998720 | [0.996882, 1.000644] |

结果支持按 workload regime 保存 empirical calibration，不支持冻结单一全局噪声百分比。

## Official-space exploratory subset

- 实际运行 24 个 project-side public-policy candidates：`TPB={128,256,512,1024} × IPT={8,16,24} × Vec={2,4}`。
- 每项覆盖 8 个 P2 workload，完成 2 个独立随机顺序 pass；所有最终有效候选成功。
- 两遍 top-3 集合不同，属于明显的 diagnostic ranking instability。因此本轮不选 winner，也不把任何 sampled policy 称为 Strong CUB。
- 各 N 的 best-observed candidate 有变化，说明下一阶段设计应继续保留 regime sensitivity；这些 derived ranking 不是 raw measurement。

## Native official tuner feasibility

pinned `search.py` 报告 SUM nominal space 为 1044 variants，但只支持 benchmark-level shard，不支持精确 variant subset/filter。本轮用项目侧 bounded wrapper 调用 pinned `cccl.bench` exact-variant API，真实跑通 `ipt_7.tpb_128.ipv_1`，没有复制或改写 official search semantics。

- 配置恢复后的 SUM base target build: 53.648 s。由于前面保留了依赖下载、环境和 Werror 失败尝试，这不是一次无污染的全依赖 clean-fetch 数字。
- 三次有效 native variant build: 16.991–17.143 s；median 17.008 s，observed p90 17.143 s。
- official 四 workload base/variant run: 3.263 s / 4.357 s。
- 首次 import + analysis 约 0.285 s。
- 同 DB 重跑后 measurement 仍为 8 条、run rows 不增加，benchmark 被 cache 跳过；但完成过的 variant 仍重编译约 17.09 s，cache lookup/analysis 约 0.17 s。

Windows 上需要三个项目侧 build integration 兼容措施：VS x64 环境、`CCCL_ENABLE_WERROR=OFF`、生成目录的 `.exe` alias 与等价 `--pre-include` 参数。它们没有改变 workload、policy、计时或搜索空间；失败和修复证据均在 canonical `raw/native_tuner/`。

## 1044 项工程估算

这是基于实测 compile/run/import 的 engineering estimate，不表示已执行 exhaustive：

- optimistic: 21,776 s，约 6.05 h
- central: 22,661 s，约 6.29 h
- conservative: 28,100 s，约 7.81 h

中心估算为 cold base 一次，加 1044 个 native compile + 四 workload run + import。保守估算增加 15% 编排余量和 17 次 64-variant shard thermal gate。live native working set 估计约 14–32 MiB；若每项额外保留 append-only JSON/sample snapshot，canonical 约 160–220 MiB。

## Small-N 与 Vec 边界

- 7 个 small-N 上的 per-N best observed 均来自 TPB 128 或 256；TPB 64 未显示稳定优势。建议将 128–256 作为重点，并只把 64 保留为边界诊断。
- IPT 2、4、16 分别在部分 N 成为 best observed；下一阶段候选应保留 `{2,4,8,16}`，不能把下界收回到 official IPT 7。
- small-N probe 的 Vec=1 应保留。
- 当前只能观察请求的 Vec 值与 public/static constraints，不能声称实际 vector memory instruction path 已被确认。

## 需要网页端 GPT 决定

1. 是否创建并进入 `B_strong_cub/index1`。
2. official 1044 采用 full exhaustive、sharded exhaustive，还是 staged coverage 后补全。
3. 是否采用建议的 64 variants/shard。
4. 是否采用 compile/benchmark 各 180 s 上限，以及“manifest 先查 DB completion、再构建 exact pending label”的 resume protocol。
5. Stage B 先用 official-native score，还是直接结合完整 Core + official anchors。
6. Extended-Space 是否围绕 TPB 128–256、IPT 2–16 构造，同时保留 TPB 64 边界诊断。
7. small-N 是否冻结 IPT 最小值 2、TPB 最小值 64（仅诊断）并保留 Vec=1。

本轮到此停止，不创建下一轮 decision 或实验目录。
