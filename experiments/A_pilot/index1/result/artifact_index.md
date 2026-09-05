# Artifact index

All paths are relative to the repository root. Runtime evidence under `results/` is local, append-only and intentionally gitignored.

## Official CCCL smoke

- `results/p0_official_20260828T214436/cub_reduce_sum_official.jsonbin` — NVBench JSON manifest; 35,267 bytes; SHA-256 `640f7bad08bf234979d8d692a17cac35f589901ed9bec72bf35e9dddee3d2be7`.
- `results/p0_official_20260828T214436/cub_reduce_sum_official.jsonbin-bin/` — two little-endian float32 sample-time sidecars.
- `results/p0_official_20260828T214436/cub_reduce_sum_official.jsonbin-freqs-bin/` — two little-endian float32 sample-frequency sidecars.
- `results/p0_official_20260828T214436/stdout.txt` — full official run log/warnings; SHA-256 `f2b76e8d5bdb387bfcd21823876a92051bccecb72cc2c835b503db41c6e52f97`.

## Project Harness successful attempt

Root: `results/experiments/exp_38b3568890a6183a_attempt_20260828T215812/`

- `manifest.json` — resolved workload/semantics/protocol/binary manifest; SHA-256 `0598dbd729b1d71f19bf4ee18c3d7178b5f7906a135150e37b0dfea159241228`.
- `environment.json` — environment fingerprint captured by the attempt.
- `smoke_summary.json` — parsed latest result; SHA-256 `e2168242f415ef9398a3520f1b1bcf9939b8991e60e918de3783911badde3ddb`.
- `raw/correctness.json` — observed/reference/error/PASS for all three N.
- `raw/telemetry_pre.json`, `raw/telemetry_post.json` — raw nvidia-smi snapshots.
- `raw/nvbench/cub_default_fp32_sum.jsonbin` — JSON manifest; SHA-256 `2a965fe68216cbf265d8b053a26c1e4839130d27d75f47358e83a8535db723de`.
- `raw/nvbench/cub_default_fp32_sum.jsonbin-bin/` — three raw sample-time sidecars.
- `raw/nvbench/cub_default_fp32_sum.jsonbin-freqs-bin/` — three raw frequency sidecars.
- `logs/nvbench.stdout.txt`, `logs/nvbench.stderr.txt`, `logs/correctness.stderr.txt` — subprocess logs.

The earlier `results/experiments/exp_38b3568890a6183a/` attempt is intentionally preserved. Its raw data are valid, but its original parser summary recorded sample count 0 before the tag fix; the successful attempt above is the canonical P0 result.

## Database and build/test evidence

- `results/results.sqlite` — SQLite V1 canonical index; 106,496 bytes; SHA-256 at audit time `459f47bb0da3896411f6e5e0ed55283df6af0acdd5d1fa7827ebb6535de5dbc9`.
- `results/p0_build_20260828T214530/configure.txt` — failed obsolete-compiler configure evidence.
- `results/p0_build_20260828T214530/configure_vs2022.txt` — failed moving RAPIDS dependency evidence.
- `results/p0_build_20260828T214530/configure_rapids_override.txt` — successful configure; SHA-256 `02695efdbb2d915b9cb5f95997e9ef0a0b9d14387fe7d293c4968b44f4c782ab`.
- `results/p0_build_20260828T214530/build.txt` — complete 5.8 MB build/warning log; SHA-256 `af070c47e28289d83d08494d7d776cb4bf287d22e5e399e4d88c358567d7a020`.
- `results/p0_build_20260828T214530/tests_with_gpu.txt` — 9/9 unittest result; SHA-256 `c2f69a6d8acec4d53e6877820b163ac713e5f17b950520e6f53116d9cd02518a`.
- `results/p0_build_20260828T214530/ctest.txt` — 1/1 CTest result.
- `results/p0_build_20260828T214530/analysis_smoke.json` — Analysis readable output; SHA-256 `6abd5130fbf4bfe3226f33606fc0130511b0ca97fd952f20fca5f146225b6228`.
- `results/p0_build_20260828T214530/configure_cccl_entrypoint_final.txt` — final configure proving use of CCCL's NVBench entrypoint.
- `results/p0_build_20260828T214530/build_cccl_entrypoint_final.txt` and `build_cccl_entrypoint_resume.txt` — interrupted build evidence and successful incremental completion.
- `results/p0_build_20260828T214530/reduce_smoke_cccl_entrypoint.txt` — post-change GPU smoke PASS.

SQLite contains 22 artifact records from the two Harness attempts. The final audit recomputed every registered path and found zero SHA-256 mismatch.
