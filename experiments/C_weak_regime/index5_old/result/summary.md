# C_weak_regime/index5 — Deferred Alignment Fallback + Stage-C Final Closure

## Status

`PASS`. C/index4 is frozen `PASS` / `DISPATCH_POTENTIAL_NOT_CONFIRMED`: its D2/D3 dispatches failed independent gates, while the historical `N=65536` anomaly did not stably recur. No C/index4 measurement was rerun and no dispatch boundary or policy was changed.

## Alignment implementation and discovery

The C5 adapter allocates `N+3` FP32 elements, keeps logical Reduce length exactly `N`, and changes only the device input pointer by frozen offsets `0/1/2/3`; setup, allocation, transfers, and correctness remain outside the timed region. Discovery completed `24/24` states over `N=2^20,2^24,2^28` and Default/Fast-Track only; discovery valid=True.

Selected discovery anomalies: [{'N': 268435456, 'offset': 1}]. Confirmation candidates: N=268435456, offset=1: Default 1.001088×, Fast-Track 1.003148×, gate=False.

## Classification and closure

Alignment policy-sensitive evidence: `True`. Alignment profiling candidate: `False`. Confirmation rounds: `3`; correctness unresolved failures: `0`; environment valid: `True`. Timer quantization results are retained per candidate in `metrics.json` and canonical raw sidecars.

Final outcome: `PRIMARY_V1_NO_ACTIONABLE_WEAK_REGIME`. `D_profile_sota` is not automatically authorized; this handoff only states whether an NCU-worthy paired alignment case exists. All slowdown/speedup/gate values are derived analysis of append-only NVBench raw timing, not raw measurements.
