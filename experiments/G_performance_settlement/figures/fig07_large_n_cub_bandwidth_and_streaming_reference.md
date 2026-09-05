# Figure 07 — Large-N CUB Throughput and Empirical Device-Memory Streaming Reference

## Scope and provenance

This is a **presentation-only derived artifact**. It read existing canonical evidence and generated a PNG, PDF, and audit CSVs. It performed **0 GPU benchmarks, 0 CUB reruns, 0 builds, 0 policy searches, 0 NCU runs, and 0 external/specialized runs**.

| Source | Canonical artifact used | Role in the figure |
|---|---|---|
| C/index7 existing-evidence scaling audit | `results/experiments/exp_4fc69748855ef7d9/analysis/scaling_curves.json` | 7 fixed CUB policy curves, each at 26 N; 3 independent round medians per point |
| C/index7 bandwidth audit | `results/experiments/exp_4fc69748855ef7d9/analysis/bandwidth_ceiling.json` | CUB Default large-N (`N >= 2^24`) logical-throughput median |
| C/index8 D2D calibration | `results/experiments/exp_23b0103ef2c7549a/analysis/metrics.json` | Formal two-size empirical D2D reference and protocol values |
| C/index8 raw timing | `results/experiments/exp_23b0103ef2c7549a/raw/measurements/buffer_256MiB/attempt_01/measurement.json` and `buffer_512MiB/attempt_01/measurement.json` | All 50 timed CUDA-event samples shown in the inset |

## Data coverage

- CUB curves: **7 policies × 26 N = 182 policy-by-N median points**.
- CUB Default 3-round range: **78 round-derived points**, shown as the blue range band. Each source round is a valid 50-sample cold/no-batch state; the band is not a 150-sample raw-time distribution.
- D2D inset: **25 timed repetitions × 256 MiB + 25 timed repetitions × 512 MiB = 50 real bandwidth samples**. Each size used 5 warm-ups before the timed repetitions.

## Headline values (automatically checked against canonical evidence)

| Quantity | Value |
|---|---:|
| CUB Default large-N logical-throughput median (`N >= 2^24`) | 233.656438 GB/s |
| CUB Default at `N = 2^28` | 244.451795 GB/s |
| D2D aggregate median, 256 MiB | 219.919464 GB/s |
| D2D aggregate median, 512 MiB | 216.112112 GB/s |
| Two-size empirical D2D reference | 218.015788 GB/s |
| 256/512 MiB median max/min | 1.017617× |
| `N=2^28` logical throughput / D2D reference | 1.121257× |
| D2D payload-only median (secondary; not the main reference line) | 109.007894 GB/s |

## Metric semantic caveat

CUB curves report **logical input bytes / Reduce GPU time** from the C/index7 scaling audit. The D2D reference reports **aggregate device-memory read+write traffic / CUDA-event D2D-copy time** from C/index8. These data paths and byte-accounting semantics are not identical. Therefore, the figure supports only this bounded interpretation:

> On this RTX 4060 Laptop under the existing measurement environments, large-N CUB logical throughput has reached the same empirical device-memory streaming performance scale. This makes large additional gains from ordinary Reduce-structure changes look relatively limited in this region.

It does **not** claim a theoretical DRAM bandwidth, a hardware limit, 100% bandwidth utilization, theoretical optimality, or zero remaining optimization space. The `N=2^28` / D2D ratio is explicitly labelled as a different-byte-accounting, performance-scale comparison.

## Reproducibility hashes

| Artifact | SHA-256 |
|---|---|
| `scaling_curves.json` | `463009fdebd20c2c6133844efd423609e847b6e4963382d738a1bf4fa6ba0141` |
| `bandwidth_ceiling.json` | `94421a47a9e4b613425bbab80005f09acbc9109ee99a915608a97dbc18b39db0` |
| `C/index8 metrics.json` | `69f591500b4f22868914ad605aaeef099446b0cff1db8f6ab16af397d34243d6` |
| `256 MiB measurement.json` | `ee79b375e754eb57df39d04bbe3e7fa8ec4536254ecc2104b422e76680851624` |
| `512 MiB measurement.json` | `c12fa763f4d72f7479c8e0f57eeaccb7401482d55b1d83d37a6c2bd537e4a84f` |
