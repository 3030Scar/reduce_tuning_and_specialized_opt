# B_strong_cub/index5 result

## Status

`PASS`. This is an evidence-closure round: no new policy search was run (`new_policy_search_count=0`). The prior attempt `exp_b2e7ab2b44433622` is retained but excluded because its Phase-A comparison was not A/A.

## N=1024

- New Default-vs-Default A/A: 9 valid rounds, GM `0.996835x`, interval `[0.9905357051713568, 1.0]`; raw-timer risk `LOW`.
- Frozen direct policy: `1.250000x`, `FAST`. Actual exact-N dispatch: `1.250000x`, `FAST`.
- Direct/dispatch policy, semantics, correctness and timed region parity all pass; the only implementation difference is the selector branch. Outcome: `N1024_DISPATCH_OPTIMIZATION_CONFIRMED`.

## Best Single Global

The exact B/index3 Fast-Track policy is confirmed as a **single-policy aggregate** optimization: Core-11 GM `1.020638x`, interval `[1.0156685419320703, 1.025494905950294]`. There is no confirmed per-N `SLOW`: only N=1024 has a current compatible A/A envelope; other N classifications are conservatively `AMBG` because no compatible per-N A/A envelope is available in this closure protocol. Thus this result must not be described as a no-regression universal replacement.

## Conditional workload-aware selector

Phase D ran with fresh 9-round evidence because N=1024 dispatch was confirmed. Map: `N=1024 -> frozen tuned policy`; all other/unknown N -> CUB Default. Core-11 GM `1.013947x`, interval `[1.004891521424008, 1.025241171912433]`, outcome `WORKLOAD_AWARE_CUB_OPTIMIZATION_CONFIRMED`. It confirms an exact-N deployable gain, but is `0.993444x` versus Best Single Global, so it is not claimed to be a stronger aggregate selector.

All speedups, intervals and classifications are derived analysis over append-only NVBench raw timing. FP32 SUM V1 correctness (`rtol=1e-5`, `atol=1e-4`), timed region, Adaptive Thermal V2, anchor guard and the clean pinned CCCL commit remain unchanged.
