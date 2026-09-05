# P0 changes

## Repository and dependency foundation

- Initialized Git on `main`. During final verification, an external action created and pushed commit `ad58f625abd519fe0b6a4470c8eccf9701072afb`; this agent did not issue that commit or push.
- Added official NVIDIA CCCL as `third_party/cccl` submodule and pinned its commit.
- Wired project NVBench acquisition through the pinned CCCL `cccl_get_nvbench()` entrypoint.
- Added root `.gitignore`, `README.md`, `AGENTS.md`, `CMakeLists.txt`, and `CMakePresets.json`.
- Kept every file under `third_party/cccl` unchanged.
- Preserved the externally updated `.gitignore`; its new `experiments/` rule means this local result package is currently ignored by Git.

## CUDA/C++ implementation

- Added common CUDA error/types/input/reference helpers.
- Added project-side CUB DeviceReduce FP32 SUM adapter with device-resident input/output and reusable temporary storage.
- Added NVBench project benchmark with setup outside the timed region and `gpu | no_batch` timing.
- Added standalone correctness and smoke probes.
- Added a policy-selector data model but did not implement later-stage tuning/specialized policies.

## Runner and storage

- Added config loading, deterministic IDs, environment capture, telemetry, workload/policy models and scheduling interfaces.
- Added NVBench list-axis invocation and parser for the pinned JSON manifest + float32 sidecar format.
- Added parser support for string-encoded numeric summaries, median GPU time and `nv/cold/sample_size`.
- Added SQLite V1 schema for all 9 required core tables.
- Added append-only attempt handling so reruns do not overwrite evidence.
- Added artifact registration for all experiment files and raw JSONBIN SHA on measurements.

## Analysis and configuration

- Added latest-attempt Analysis smoke loader and placeholder interfaces for later statistics/plots/oracle/weak-regime work.
- Added verified Core/Official workloads, tuning/final protocol skeletons, P0 smoke config and official 1044-space declaration.
- Left tolerance and final preconditioning values explicitly pending P1.

## Tests and scripts

- Added unit tests for config, ID, SQLite, JSONBIN parsing/axis formatting and artifact hashing.
- Added integration Analysis test and opt-in GPU smoke test.
- Added dependency, environment, smoke and third-party-clean scripts.

## Build compatibility adjustments

- Selected C++17/CUDA17 after NVBench capability checks reported C++20/CUDA20 unsupported.
- Added `/utf-8` through project CUDA flags for MSVC code-page compatibility.
- Made subprocess environment capture robust to Windows output encoding.

No P1 tuning, weak-regime selection, SOTA profiling or specialized kernel work was performed.
