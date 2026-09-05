# B_strong_cub/index9 result

Status: `CONTROLLED_ENV_FINAL_SELECTOR_V3_CONFIRMED`.

Canonical evidence: `results/experiments/exp_0d87445c3a3ac6e1/`. All reported ratios are derived from append-only NVBench raw timing; they are not raw measurements.

## Direct answers

1. Hybrid mode and lower room temperature were operator-attested; MUX routing, manufacturer performance mode, and room temperature were intentionally not represented as programmatically verified. The run began at GPU `P8`, `31 C`, `8%` utilization; no numeric-background-memory CUDA client blocked the run.
2. Phase C SHA-256 audited and reranked all `616` eligible retained policies (`1,965` applicable candidate-N states). Phase D rebuilt exactly `10` historical near-winners, then reranked their applicable states; there were no unresolved correctness failures.
3. The V3 map changes exactly three Core N: `262144`, `4194304`, and `268435456`.
4. `262144` and `4194304` changed from the V2 tuned/Best-Single branches to Default because no tuned finalist independently confirmed positive. `268435456` changed from Default to retained E1 policy `1525d40f...` (`1.015499463x` vs Default). No recovered missing binary became a V3 branch.
5. In the complete discovery ranking, V2's non-Default branches ranked: N=1024 `87/133`, N=262144 `27/194`, N=4194304 `29/197`, N=67108864 `6/195`; Default branches remain the per-N baseline rather than a ranked retained executable. Full Top-8 evidence is in `rerank_topk.md`.
6. The map is `MAP_UPDATED`: Default `8`, Best Single `1`, per-N tuned `2`; unknown/unsearched/unconfirmed N still fall back to CUB Default.
7. Nine same-run final-validation rounds give V3/Default Core-11 GM `1.007030227x`, with valid correctness and environment records. This is a valid controlled-environment aggregate, not a claim of low variability.
8. The same shootout gives V3/Best-Single `1.002734384x`; Best-Single/Default is `1.004284128x`.
9. V3/V2 is `0.995751304x`; V3 did **not** establish an aggregate advantage over V2 in this final same-run comparison. The pre-frozen V3 map is not rewritten by Phase I.
10. Controlled environment validity improved operational isolation (idle start, thermal gate, no invalid successful-phase records), but a material reduction in round-to-round variability is **not confirmed**.
11. Controlled cross-round log standard deviations remain above 1% for V3/Default (`3.090976%`), Best-Single/Default (`2.446121%`), and V3/Best-Single (`1.163832%`); measurable variation therefore remains.
12. This round does not improve the aggregate performance headline over historical V2. It does provide a more controlled, full-retained-pool exact-N re-ranking and a locally updated V3 map.
13. The bounded retained-pool + near-winner recovery result does not authorize another CUB search expansion. It neither invalidates historical B/C evidence nor supplies an automatic profiling target.
14. `C_weak_regime/index6` remains `PRIMARY_V1_FINAL_NO_ACTIONABLE_PROFILING_TARGET`; NCU, External SOTA, Specialized Kernel, and any next stage require a new web-GPT decision.

## Validation record

- 77/77 Phase-C segments, 9/9 independent-confirmation rounds, and 9/9 final-shootout rounds are `SUCCESS`.
- Phase-H cool-down reached its telemetry gate before final validation.
- CCCL was pinned and clean at `592fafa3d5e579339318b0aeef0e138833eac2b6`.
- The earlier Windows error-206 run `exp_4a110dff213d3d2e` remains retained as an invalid path-launch attempt; its evidence was not used for this result.
