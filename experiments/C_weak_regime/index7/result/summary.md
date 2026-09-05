# C_weak_regime/index7 result

## Outcome

`SCALING_AND_BANDWIDTH_AUDIT_NO_ACTIONABLE_WEAK_REGIME`. Existing canonical evidence is sufficient for the primary audit. This round was fully analysis-only: GPU benchmark runs `0`, new binaries `0`, historical binaries reused at runtime `0`, policy generation/search `0`, Nsight/External/Specialized work `0`.

## Direct answers

1. C/index1 supplies the dense same-experiment basis: 26 N, 7 fixed CUB policies, 3 valid independent rounds, 50 cold/no_batch samples/state; absolute timing and logical bandwidth are reconstructed only within that experiment.
2. The observed large-N logical-throughput reference is `233.656 GB/s`, defined as the median CUB Default value over C/index1 `N >= 2^24`; it is not a theoretical DRAM specification or a copy-bandwidth measurement.
3. Its default large-N efficiency points are `N=16777216: 0.773, N=16777217: 0.768, N=33554432: 0.898, N=67108864: 0.977, N=134217728: 1.023, N=268435455: 1.033, N=268435456: 1.046, N=268435457: 1.043`. `plateau_detected=False` under the declared descriptive spread check. The present C/index1 points therefore support a rising observed throughput region, **not** a claim that a stable streaming plateau has been established; this reference is retained to expose troughs without substituting a theoretical ceiling.
4. Tiny N bandwidth values are not interpreted as memory efficiency. Transition-sized deviations are reported continuously in the analysis artifacts and assessed with occupancy/dispatch context rather than a uniform material-gain threshold.
5. Historical `N=1024` is the required policy-sensitive positive control: B/index5 independently confirmed exact-N dispatch `+25%`; it is not a structural weakness.
6. `N=2^20` remains `ORACLE_CONFLICT_UNRESOLVED` from C/index2, hence `P2`/insufficient evidence rather than a new profiling claim. No fresh run is authorized because the full minimal fresh-confirmation gate is not met.
7. `N=2^22` is policy-sensitive in C/index1 and its C/index6 frozen-branch confirmation is positive. `N=2^28` has B/index10 exact-N pass-aware positive evidence. Neither is a policy-resistant structural target.
8. Candidate rows retained for transparency: `1024, 1048576, 4194304`. None satisfies same-experiment persistence plus cross-experiment support plus an unresolved decision-changing ambiguity. `D_PROFILE_TARGET_READY=false`; fresh confirmation targets are empty.
9. Current evidence supports: under current RTX 4060 Laptop / Primary FP32 SUM V1 / existing coverage, no clearly actionable policy-resistant scaling or bandwidth weak regime was observed. It does not claim CUB is globally, theoretically, or universally optimal.
10. External SOTA, specialization, NCU, or another policy search remain `WEB_GPT_DECISION_REQUIRED`.

## Integrity

All derived times, bandwidths, ratios and residuals are regenerated from append-only canonical JSON records. Cross-experiment timing is never merged into one absolute curve. Source paths and SHA-256 fingerprints are in `analysis/evidence_inventory.json`; raw evidence is not copied or modified.
