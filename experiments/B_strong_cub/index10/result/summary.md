# B_strong_cub/index10 result

Status: `PASS_AWARE_WORKLOAD_AWARE_V4_CONFIRMED`.

## Direct answers

- Historical B/index3 was a limited Pass-Aware screen; this round systematically reused B/index9 retained evidence, ran multi-coordinate (`192`), single-coordinate (`264`), and interaction (`151`) discovery states.
- Actual multi+single Core N: `[16384, 65536, 262144, 1048576, 4194304, 16777216, 67108864, 268435456]`; `256/1024/4096` were single-dominated under the pinned dispatch condition.
- Confirmed multi != single winners: `[268435456]`. Largest confirmed incremental gain vs V3: `1.0003450797272035`; largest gain vs Default: `1.026853501097165`.
- V4 map changes only at N=`[268435456]`; unknown/unsearched/unconfirmed N falls back to CUB Default.
- Fresh frozen-V4 9-round shootout: V4/Default `1.0074968008793828`, V4/Best Single `1.0035962352379968`, V4/V3 `1.0023993042906447`, V4/V2 `0.9984204298412129`.
- Aggregate headline improvement is confirmed: `False`. Workload-specific Pass-Aware optimization is confirmed: `True`.

CUB policy search is formally closed by this decision. All speedups are derived analysis over append-only NVBench raw timing; no next stage is authorized.
