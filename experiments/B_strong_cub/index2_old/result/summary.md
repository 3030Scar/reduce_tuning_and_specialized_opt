# B_strong_cub/index2 — Official-Space Protocol Repair + Resume

## Status

`PASS`。本轮只完成 `decision.md` 授权的 Official-Space protocol repair + resume；没有启动 Extended-Space、Pass-Aware、weak-regime、NCU、external SOTA 或 specialized kernel。

Canonical evidence: `results/experiments/exp_3ddcd44ce15a0dc7/`。

## Protocol and completion

- Parent: `results/experiments/exp_8af767071430ad16/`；1044 nominal candidates 与 17-shard manifest 原样继承。
- Discovery protocol: `tuning_entropy_v3`；fixed-load readiness: `adaptive_thermal_v2`；performance validity: `anchor_guard_v1`。
- 9-round / 3-epoch Default A/A guard calibration: `PASS`。
- Gate B 与完整执行完成：1044/1044 valid pass1，86/86 valid competitive pass2，0 correctness failures，0 hard failures。
- 72 个 valid performance segment；2 个历史 invalid segment retained；0 invalid recovery retry。72 个 valid segment 出现 mixed-workload power-only exceedance，按本轮协议作为 diagnostic，而非单独 invalidation。
- CCCL: `592fafa3d5e579339318b0aeef0e138833eac2b6`，clean。

## Best observed results

所有下列数值都是从 raw NVBench timing 派生的分析量，不是新的 raw measurement；仅限本轮 declared Official-Space。

- 当前 two-pass aggregate Project Global leader：`ipt_8.tpb_512.ipv_1`，score `1.020114`。pass1 `1.023640`，pass2 `1.016600`。
- 第二名：`ipt_18.tpb_448.ipv_2`，aggregate score `1.019774`。两者差距很小，且 leader 的 pass-to-pass delta 为 `-0.6878%`；因此它只是当前 Official-Space best observed aggregate leader，不是 Final Strong CUB 或全局最优结论。
- pass1 Project Global leader 与 NVIDIA-compatible native-score leader 均为 `ipt_8.tpb_512.ipv_1`；native score `1.008767`。
- pass1 的 regime best observed：Small `ipt_10.tpb_448.ipv_2` (`1.057371`)；Medium `ipt_20.tpb_192.ipv_1` (`1.010793`)；Large `ipt_12.tpb_896.ipv_2` (`1.010581`)。
- Competitive-pool stability：Spearman `0.896335`，Kendall tau `0.743365`；Top-5/10/20 Jaccard 分别为 `0.428571` / `0.428571` / `0.538462`。这些指标支持有序关系但也显示 finalist 集合存在不可忽略的 pass-to-pass 变动。

## Resolved-policy and next-decision evidence

- 1044 nominal labels 映射到 804 unique resolved policy，存在 24 个 alias class，最大 alias multiplicity 为 17。
- 三组 alias sanity check 均未在 discovery allowance 内一致：`alias_equivalence_status = NOT_SUPPORTED`。因此 second pass 没有 collapse alias；resolved-space frequencies 只用于解释、不得当作独立 resolved-policy ranking。
- pass1 top-10% 的 resolved TPB 频率最高为 448 (18)、608 (17)、768 (13)；resolved IPT 最高为 21 (17)、16 (14)、8 (11)。这是网页端评估 Extended-Space 的输入，不是本地批准新的搜索范围。
- Official 1044-space 不含 Vec=1；本轮不能据此判断是否应将 Vec=1、`LOAD_LDG` 或 `RAKING_COMMUTATIVE_ONLY` 加入 Extended-Space。

## Handoff boundary

网页端 GPT 应基于 `metrics.json` 和 canonical raw evidence 决定是否创建 `B_strong_cub/index3/decision.md`，尤其需判断：是否先对极少数 finalists 做更强确认、Extended TPB/IPT 范围，以及 Vec=1 / `LOAD_LDG` / `RAKING_COMMUTATIVE_ONLY` 的取舍。本轮到此停止。

## Files

- `metrics.json` — machine-readable full compact handoff, including guard, completion, ranking, nominal/resolved views and Extended decision inputs.
- `build_cost_analysis.md` — evidence-backed explanation of the compilation-dominated cost and explicit future build-acceleration decision questions.
- Canonical raw/SQLite evidence remains under `results/experiments/exp_3ddcd44ce15a0dc7/`; it is intentionally not copied here.
