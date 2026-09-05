# A_pilot/index2 P1 结果摘要

## 结论

本轮状态：**PASS**。本轮只执行了 measurement / A-A / thermal / correctness pilot；没有运行 tuning、policy 性能排名、weak-regime 检测、profiling、SOTA 选择或 specialized kernel。

## 做了什么

- 完成 3 次独立 120 s CUB Default FP32 SUM（N=2^26）thermal trace，并按 10 s bin 输出时钟、功耗、温度与 P-state。
- 使用 P1 operational preconditioning 后，完成 6 个 N × 9 independent rounds 的 randomized paired/interleaved A/A；每个 state 使用 100 个 NVBench cold/no_batch samples。
- 对 3 个固定 policy、7 个 N、3 个 seed、3 类 distribution 完成 FP32 correctness envelope；alternate policy 仅用于改变合法 reduction tree，没有做性能排名。
- 为实际使用的 RAPIDS-CMake snapshot 建立 content lock；未修改或升级 CCCL/NVBench。

## 核心发现

- Thermal plateau onset（秒）：`[10.0, 10.0, 10.0]`；P1 operational preconditioning duration：`30 s`；环境稳定性：`P1_OPERATIONAL_PLATEAU_FOUND`。该规则明确为 **P1_ONLY / NOT_FINAL_PROTOCOL**。
- A/A 显示明显 regime 差异：tiny N=256 的 9 轮 ratio 均为 1；4095/4097 的最坏单轮偏离分别为 `16.6667%` / `12.8906%`；N=2^20 为 `3.2258%`；N=2^26 仅 `0.0870%`。这些是 empirical evidence，不在本轮冻结 noise band 或 regression guardrail。
- Sample adequacy：4097 的 aggregate A/A ratio 在 first 25 / 50 / 100 samples 下分别为 `0.950743` / `0.932728` / `0.976219`。Round adequacy：4095 在 first 3 / 5 / 7 / 9 rounds 下为 `1.001041` / `0.964794` / `0.976028` / `0.981305`。是否足够仍留给网页端 GPT 拍板。
- Correctness 共 `189` 个 policy-case；provisional `rtol=1e-4, atol=1e-3` 覆盖全部 case：`True`；max abs error=`0.810191734`，max normalized error=`1.20430186e-07`。

### Thermal trace 摘要

| Trace | onset | plateau SM median | plateau power median | 30 s temp slope | first/last 10 s temp median |
|---:|---:|---:|---:|---:|---:|
| 1 | 10 s | 2580.0 MHz | 54.09 W | 0.1199 C/s | 53.0/61.0 C |
| 2 | 10 s | 2580.0 MHz | 53.97 W | 0.1175 C/s | 56.0/64.0 C |
| 3 | 10 s | 2580.0 MHz | 54.08 W | 0.1099 C/s | 55.5/63.0 C |

三次候选窗口均为 P0，时钟/功耗满足 P1 条件；但 first-to-last 10 s 温度中位数仍上升，因此 30 秒只能作为本轮 operational 候选，不能直接写成 final thermal validity rule。

### A/A independent-round 摘要

| N | GM A/A | 95% bootstrap CI | 最坏单轮偏离 |
|---:|---:|---:|---:|
| 256 | 1.000000 | [1.000000, 1.000000] | 0.0000% |
| 4095 | 0.981305 | [0.941688, 1.002774] | 16.6667% |
| 4096 | 1.001724 | [1.000000, 1.005181] | 1.5625% |
| 4097 | 0.976219 | [0.944010, 1.000743] | 12.8906% |
| 1048576 | 1.000165 | [0.989407, 1.010469] | 3.2258% |
| 67108864 | 1.000186 | [0.999807, 1.000565] | 0.0870% |

`speedup_AA = T_A / T_A_prime`；区间与 speedup 均为 derived analysis，统计单位是 independent round，不是 state 内的 100 个 samples。

## Environment / evidence

- Canonical experiment root：`results/experiments/exp_707971e0ee918720`
- Raw NVBench manifests/sidecars、thermal telemetry、preconditioning traces、correctness report、logs、manifest、dependency metadata 与 SHA-256 index 均保留在 canonical `results/`。
- `third_party/cccl` 最终保持 pinned 且 clean。

## 仍待网页端 GPT 决定

Final system preconditioning protocol、valid/invalid environment rule、empirical A/A noise band、regression guardrail、FP32 rtol/atol、100 samples 是否足够、9 rounds 是否足够、tiny-N 是否需要额外 sampling，以及是否进入下一轮 tuning feasibility pilot。

## 重要工程修改

新增独立 precondition workload、约 1 Hz telemetry trace/10 s bin/plateau 分析、NVBench raw sidecar 读取、paired A/A scheduler 与 bootstrap 分析、固定 alternate policy correctness probe，并将 stage handoff 精简为默认 `summary.md + metrics.json`。完整科研证据仍在 canonical `results/`。
