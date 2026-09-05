# Pinned upstream audit

## Identity

- CCCL remote: `https://github.com/NVIDIA/cccl.git`
- CCCL commit: `592fafa3d5e579339318b0aeef0e138833eac2b6`
- CCCL package version: `3.6.0.0`
- NVBench SHA declared by CCCL: `d4ccbc05a8f1974ee6374ec24b9b065ae76b77e1`
- Actual NVBench checkout: same SHA

## Current source locations

- Official SUM benchmark: `third_party/cccl/cub/benchmarks/bench/reduce/sum.cu`
- Shared Reduce benchmark body/policy selector: `third_party/cccl/cub/benchmarks/bench/reduce/base.cuh`
- Tuning infrastructure documentation: `third_party/cccl/docs/cub/tuning_infra.rst`
- Public `ReducePolicy` / `ReducePassPolicy`: `third_party/cccl/cub/cub/device/dispatch/tuning/tuning_reduce.cuh:24`
- Default policy selector implementation: `third_party/cccl/cub/cub/device/dispatch/tuning/tuning_reduce.cuh:349`
- Public DeviceReduce tuning hook documentation: `third_party/cccl/cub/cub/device/device_reduce.cuh:101`
- NVBench dependency declaration: `third_party/cccl/cmake/CCCLGetDependencies.cmake:78`

Official minimum target was confirmed as `cub.bench.reduce.sum.base`.

## Official SUM search space

Pinned `sum.cu:9-11` declares:

- IPT: 7 through 24, step 1 = 18 values
- TPB: 128 through 1024, step 32 = 29 values
- vector-load exponent: 1 through 2 = Vec 2 or 4
- block reduce: `BLOCK_REDUCE_WARP_REDUCTIONS`
- load modifier in tuner policy: `LOAD_DEFAULT`
- tuner returns the same pass policy for multi-tile and single-tile
- nominal variants: 18 x 29 x 2 = **1044**

No tuning variants were executed in P0.

## SM89 FP32 SUM run-to-run default

Pinned source analysis gives the following resolved run-to-run policy for FP32 SUM with I32 offsets on SM89:

- TPB 256
- IPT 16
- Vec 4
- `BLOCK_REDUCE_WARP_REDUCTIONS`
- `LOAD_LDG`
- multi-tile equals single-tile
- nominal one-tile capacity/threshold: 256 x 16 = 4096 items

The source selects the two-phase/run-to-run branch unless determinism is `gpu_to_gpu`; the `gpu_to_gpu` branch uses a distinct deterministic tuning (`BLOCK_REDUCE_RAKING` for this case). These two semantics must not be reported as the same default.

Vector loading is conditional, not guaranteed solely by Vec: `agent_reduce.cuh:216-264` additionally checks effective vector width, IPT divisibility, iterator/type suitability and runtime pointer alignment.

## Difference from the official tuner

The current default uses `LOAD_LDG`, while the official SUM tuner variants use `LOAD_DEFAULT`. The official 1044-space is therefore a declared upstream tuner space, not an exhaustive search over every field of the current default policy.
