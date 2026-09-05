# C_weak_regime/index8 result

## Status

`PASS`. This is a minimal calibration only: CUB benchmarks rerun `0`, policy search `0`, NCU runs `0`, and specialized/external work `0`.

## Direct answers

1. The empirical GPU device-memory streaming result is `218.016 GB/s` as **D2D-copy aggregate read+write traffic bandwidth** (median of the per-size medians). The corresponding D2D payload-only rate is `109.008 GB/s`; it is retained for transparency but is not the primary cross-operation reference because it counts only one of the copy's two device-memory traffic directions.
2. Two cache-exceeding sizes were measured: `[256, 512]` MiB, each after `5` warm-ups with `25` CUDA-event timed repetitions. Per-size aggregate traffic medians are `[219.91946381, 216.112111664]` GB/s; `max/min=1.0176`, so stable-large-buffer behavior is `True` under the declared 10% spread check.
3. C/index7 canonical evidence supplies CUB Default `N=2^28` logical throughput `244.451795 GB/s` (read automatically from `results/experiments/exp_4fc69748855ef7d9/analysis/scaling_curves.json`, SHA-256 `463009fdebd20c2c6133844efd423609e847b6e4963382d738a1bf4fa6ba0141`).
4. `CUB_to_empirical_ratio = 244.451795 / 218.015788 = 1.121257`. This comparison intentionally retains its semantics: CUB uses logical input bytes / Reduce GPU time, while the calibration uses D2D-copy **aggregate read+write** bytes / CUDA-event copy time. It is an empirical reference, not a theoretical DRAM specification or a proof of exact data-path equivalence.
5. 在该 D2D-copy aggregate traffic 指标下，CUB 的 large-N logical throughput 已接近实测 streaming 值；普通 Reduce specialization 的大幅额外收益空间看起来有限。
6. The benchmark timed only the GPU D2D copy. Allocation, initialization, CUDA-event creation, output probes, host transfers, and correctness checks were outside the timed region. Copy output probes passed for every size.

## Integrity

Raw per-repetition CUDA-event times, build command/log, environment snapshot, and the source-evidence SHA-256 remain append-only under `results/experiments/exp_23b0103ef2c7549a`. Derived medians and ratios are analysis, not raw measurements. This result does **not** claim CUB is theoretically optimal or that optimization space is zero. Any next research action remains `WEB_GPT_DECISION_REQUIRED`.
