# C_weak_regime/index4 — Minimal Regime-Aware Dispatch Independent Validation

## Status

`PASS`; canonical evidence: `results/experiments/exp_b37d421f45727523`. This round implemented exactly the frozen N-only D2/D3 mappings and made no policy search, boundary retuning, alignment, NCU, external-SOTA, or specialized-kernel change.

## Frozen identity and implementation

All four identities were parsed from C/index1/B/index3 canonical provenance, including exact serialized policy, tied single/multi policy, source binary SHA-256, and CCCL `592fafa3d5e579339318b0aeef0e138833eac2b6` clean state. D2 is `N<=1024 -> Extended_large_best; else CUB_Default`; D3 is `N<=1024 -> Extended_large_best; N<=4096 -> CUB_Default; else Official_leader`. Each recorded state includes requested implementation, selected policy, and selected branch.

## Independent measurement

`9` valid independent randomized/interleaved rounds × `50` cold/no_batch samples/state, over Core-11 plus six frozen transition probes (`68` states/round). Correctness has `0` unresolved failures; environment validity is `True`. `extended=True`.

## Results

- D2: Core-11 GM vs Default `1.003717×`, vs Fast-Track `0.998450×`; excluding `2^10` `1.004253×`; worst Core vs Fast-Track `0.942236×`; gate `False`.
- D3: Core-11 GM vs Default `0.999174×`, vs Fast-Track `0.993931×`; excluding `2^10` `0.993412×`; worst Core vs Fast-Track `0.970688×`; gate `False`.

`N=65536` D2 vs Fast-Track round ratios: `1.000000, 1.000000, 1.125000, 1.000000, 1.000000, 1.000000, 1.000000, 1.111111, 1.000000`; median/GM `1.000000×` / `1.025104×`; >1% regression directions `0/9`. D3 corresponding ratios: `1.000000, 0.900000, 1.000000, 1.000000, 1.000000, 1.000000, 1.000000, 1.000000, 1.000000`; median/GM `1.000000×` / `0.988362×`.

Boundary status: D2 `STABLE_REGRESSION_CLIFF`, D3 `STABLE_REGRESSION_CLIFF`. Stable regressions: D2 `2`, D3 `2`.

## Final outcome

`DISPATCH_POTENTIAL_NOT_CONFIRMED`; selected dispatch: `None`. neither frozen dispatcher satisfies all independent-confirmation gates

The next step is deliberately left to the web GPT. Derived GM/speedup/gate values are analysis of append-only NVBench raw evidence, not raw measurements. Any retained policy is only an independently validated regime-aware CUB baseline candidate for the declared RTX 4060 Laptop + Primary FP32 SUM V1 + Core-11 scope, not a new algorithm or global optimum.
