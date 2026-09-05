# B_strong_cub/index8 final result

Status: `PASS`. Canonical evidence: `results/experiments/exp_076b92be10f3d929`.

## Direct answers

1. Peak confirmed workload-specific speedup: **N=1024 direct and real exact-N dispatch remain `1.250000x` (+25.00%) vs CUB Default** from valid B/index5 evidence.
2. Best confirmed Core-11 single-policy tuning speedup: **`1.020638x` (+2.0638%)** from B/index5; it remains historical confirmed evidence.
3. Latest index8 Best Single vs Default: **`1.004525x`**.
4. Latest index8 Selector V2 vs Default: **`1.009147x`**.
5. Latest index8 Selector V2 vs Best Single: **`1.004602x`**.
6. Best Single B/index5 / index7 / index8 observed range: **`1.004525x`–`1.020638x`** (span `0.016114x`).
7. Benchmark/provenance defect: **none observed**. Frozen binary hashes, pinned/clean CCCL, correctness, anchor guard, and append-only raw evidence all passed.
8. Recommended defense headlines: (a) up to **+25.00%** confirmed workload-specific CUB speedup at N=1024; (b) **+2.06%** best independently confirmed Core-11 single-policy improvement; (c) latest same-run Selector V2 result **`1.009147x` vs Default** and **`1.004602x` vs Best Single**, demonstrating workload-aware dispatch's incremental contribution in its batch.
9. Closure: **CUB tuning/dispatch has a complete, multi-level evidence package and can formally close under this decision.** This does not authorize a subsequent research stage.

## Variability and limits

- The lower later batch does not invalidate earlier protocol-valid positive evidence; the result hierarchy reports best confirmed observed, latest same-run, and observed cross-run range separately.
- This laptop exposed no programmatic manufacturer performance-mode or MUX/dGPU-mode query. Those controls are explicitly recorded as unverified; every measured implementation still used identical Thermal V2, anchors, samples, and randomized/interleaved scheduling.
- Any per-N regression remains in `final_shootout_table.md`; it is not hidden or reclassified.
