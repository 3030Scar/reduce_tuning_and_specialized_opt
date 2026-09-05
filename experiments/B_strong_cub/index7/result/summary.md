# B_strong_cub/index7 result

Status: `PASS`. Canonical evidence: `results/experiments/exp_acb52bb49b06df25`.

## Answers required by decision.md

1. Selector defect: no branch or policy-identity defect was observed. All 11 Core N static checks matched and unknown `N=257` fell back to Default. Direct-vs-selector parity is `PASS`; no sustained selector slowdown was found.
2. Defect type / repair: `NO_BRANCH_OR_POLICY_IDENTITY_DEFECT; V1_DIRECT_VS_SELECTOR_PARITY_CONFIRMED`. Thus this round did not confirm a selector-path performance-loss defect as the explanation for index6's aggregate discrepancy; the B7 same-protocol audit is compatible with measurement variation rather than a reproducible selector identity/parity error.
3. Frozen V2 composition: Default `7`, Best Single `2`, dedicated per-N tuned `2`. No new policy search was run.
4. Same-run Core-11 GM: V2 / Default = `1.0144306990179892`; V2 / Best Single = `1.0047019299972468`; Best Single / Default = `1.0096832391083086`.
5. Per-N composition: V2 is strictly faster by the observed round-GM at `7/11` N vs Default and `5/11` N vs Best Single. It is lower at N=262144, 67108864 vs Default and N=262144, 1048576 vs Best Single; these rows are retained rather than hidden.
6. Main observed contributors: vs Default N=1024 (1.131980x), N=4194304 (1.030266x), N=65536 (1.013958x); vs Best Single N=16777216 (1.029762x), N=4194304 (1.014959x), N=65536 (1.013958x).
7. Closure assessment: within the authorized existing-candidate space, parity audit, frozen-map validation, and same-run final protocol are complete and support closing the current CUB workload-aware optimization round. This does not authorize a next research stage; the web GPT must make that decision.

## Validity

- Phase-F contains 9 valid independent rounds, each with Core-11 × {CUB Default, Best Single, Selector V2} × 100 cold/no_batch samples; randomized/interleaved with Adaptive Thermal V2 and anchor_guard_v1.
- FP32 SUM V1 correctness passed with `rtol=1e-5`, `atol=1e-4`; unresolved failures: 0.
- Earlier invalid attempts are preserved append-only and excluded from final analysis. CCCL remained pinned and clean.
- All speedups are derived analysis over append-only NVBench raw timing, not raw measurements.
