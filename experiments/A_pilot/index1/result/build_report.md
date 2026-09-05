# Build and run report

## Toolchain

- Windows 11 build 22631
- GPU: NVIDIA GeForce RTX 4060 Laptop GPU, CC 8.9
- Driver: 561.09
- CUDA/nvcc: 12.6 / 12.6.77
- Host compiler: MSVC 19.44.35228 x64
- CMake: 3.31.2
- Generator: Ninja
- Architecture: SM89
- Project language level: C++17 / CUDA17

## Required process environment

The working shell must use VS 2022 x64 Developer environment. Runtime also needs:

```powershell
$env:PATH = "D:\ProgressFiles\CUDA\extras\CUPTI\lib64;D:\ProgressFiles\CUDA\bin;$env:PATH"
```

CMake dependency downloads required the reachable local proxy in the configure process:

```powershell
$env:HTTP_PROXY = 'http://127.0.0.1:7897'
$env:HTTPS_PROXY = 'http://127.0.0.1:7897'
```

## Official CCCL benchmark

The successful cache records `CCCL_ENABLE_BENCHMARKS=ON`, `CCCL_ENABLE_TESTING=OFF`, Release, SM89, and these environment-side CUDA flags:

```text
-allow-unsupported-compiler
-Xcompiler=/utf-8
-Xcompiler=/wd4244
-Xcompiler=/wd4267
-Xcompiler=/wd4457
```

The warning suppressions were needed because pinned CCCL/NVBench helper code plus MSVC 19.44 promotes C4244/C4267/C4457 through upstream `/WX`. No upstream file was modified.

Minimum target build/recheck command:

```powershell
cmake --build build/cccl-sm89-release --target cub.bench.reduce.sum.base --parallel 4
```

Result: PASS. Final recheck took 0.53 s (incremental).

Official smoke command:

```powershell
build/cccl-sm89-release/bin/cub.bench.reduce.sum.base.exe `
  --axis 'T{ct}=F32' `
  --axis 'OffsetT{ct}=I32' `
  --axis 'Elements{io}[pow2]=[16,20]' `
  --no-batch `
  --jsonbin results/p0_official_20260828T214436/cub_reduce_sum_official.jsonbin
```

Result: PASS in 23.27 s. NVBench emitted a JSON manifest and sample/frequency float32 sidecars.

## Project configure/build

Successful configure command (after importing VS 2022 x64 environment):

```powershell
cmake --preset windows-sm89-release --fresh `
  "-DFETCHCONTENT_SOURCE_DIR_RAPIDS-CMAKE=<official CCCL build cache>/rapids-cmake-src"
```

Result: PASS in 91.11 s. Capability checks: CXX17 TRUE, CUDA17 TRUE, CXX20 FALSE, CUDA20 FALSE.

Build command:

```powershell
cmake --build --preset windows-sm89-release --parallel 4
```

Result: PASS in 36.82 s. Built:

- `reduce_project_bench.exe`
- `reduce_correctness_probe.exe`
- `reduce_smoke.exe`

The final dependency audit replaced the duplicate top-level NVBench declaration with the pinned CCCL helper `cccl_get_nvbench()`. Incremental configure completed in 5.0 s; the resumed incremental build and `reduce_smoke` both returned 0 after the user interruption.

## Failed attempts preserved

1. A non-Developer PowerShell selected an obsolete MSVC 12.00 x86 earlier in PATH. CUDA compiler identification failed with `Host compiler targets unsupported OS`. Switching to VS 2022 x64 fixed it.
2. A fresh direct NVBench transitive fetch populated a RAPIDS CMake source requiring CMake 4.0. The official CCCL build had already populated a compatible source snapshot. Passing that snapshot through `FETCHCONTENT_SOURCE_DIR_RAPIDS-CMAKE` fixed configuration without modifying CCCL or changing NVBench SHA.

## Important warnings

- Official smoke repeatedly reported clocks below 75% of default and discarded trials; one case hit the 15 s noise/min-time limit.
- NVBench/MSVC produced a very large volume of C4514/C4710/C4820 and related third-party warnings. They did not fail the project build.
- CPM warned that a dependency used CPM 0.42.0 while the including project had 0.40.2.
- These warnings make the smoke unsuitable for performance conclusions, but do not block the P0 engineering gate.
