# B_strong_cub/index6 result

Status: `PASS`; no blocker. This handoff was refreshed solely from append-only canonical records—no benchmark, build, workload, protocol, candidate set, or selection rule was rerun or changed.

## Direct answers to decision §21

1. **Documentation correction:** complete for research direction, evaluation framework, engineering framework, workflow, `AGENTS.md`, and README.
2. **Current veto rules:** none may use global performance, other-N regression, a uniform material gain, or a historical contiguous-range result to veto a per-N winner.
3. **Aggressive Optimization Principle:** written as a current rule.
4. **Exact-N rule:** written: confirmed tuned `> Default` is used; otherwise Default is used; unknown/unsearched/unconfirmed N fall back Default.
5. **Best Single:** formally included at every N as a candidate, not as a universal replacement.
6. **Candidate coverage:** retained distinct counts are `{'256': 16, '1024': 16, '4096': 15, '16384': 16, '65536': 15, '262144': 14, '1048576': 13, '4194304': 16, '16777216': 15, '67108864': 15, '268435456': 15}`; new Wave-1 counts are `{'1048576': 96, '16384': 96, '16777216': 96, '256': 96, '262144': 96, '268435456': 96, '4096': 96, '4194304': 96, '65536': 96, '67108864': 96}` (96 at each non-1024 N, zero at frozen N=1024); finalist counts and every N's source are in `metrics.json`.
7. **Historical recovery:** B/index2 Official top candidates, B/index3 Extended and Pass-Aware candidates, historical FullObservedOracle, and C/index4 recovery positives were reintroduced, including candidates formerly sidelined by global/range/material or prior dispatch-mismatch logic.
8. **Final exact-N map:** Default `['256', '16384', '1048576', '268435456']`; Best Single `['16777216']`; dedicated per-N tuned `['1024', '4096', '65536', '262144', '4194304', '67108864']`.
9. **Per-N vs Default:** map-defining H2H values and separate fresh-selector values are both listed for all 11 N in `per_n_final_table.md`.
10. **Per-N vs Best Single:** the same table lists both H2H and fresh-selector values for all 11 N.
11. **Non-Default composition:** `7` N.
12. **Dedicated per-N composition:** `6` N (including frozen N=1024).
13. **Final Workload-Aware GM vs Default:** `1.0038245339134335`.
14. **Final Workload-Aware GM vs Best Single:** `0.9987459675588071`.
15. **Aggregate comparison:** no—the one fresh selector validation is below Best Single (`0.9987459675588071x`), which is reported without retroactive map veto.
16. **Default winners:** `['256', '16384', '1048576', '268435456']`.
17. **Search convergence:** no positive candidate remained on a continuing searchable boundary, so Wave-2 was not triggered; N=16384's boundary top was exactly `1.0`, not a positive trend.
18. **Further CUB policy optimization:** this completed search shows no declared continuing boundary opportunity, but the value of another policy-level round is a new research decision for webpage GPT; it is not started here.

For the decision's three numerical questions: among the ten re-searched N, `5` selected a dedicated per-N policy faster than Default; `4` of those strictly exceeded Best Single in map-defining H2H (`['4096', '262144', '4194304', '67108864']`); Best Single was faster than Default without a strictly faster specialist at `['65536', '16777216']`. Across all 11 N, dedicated policies strictly exceeded Best Single at `['1024', '4096', '262144', '4194304', '67108864']`; ties are retained as ties, never converted into a new exclusion gate.

Correctness: FP32 SUM V1 `rtol=1e-5`, `atol=1e-4`, zero unresolved failures. Environment: Adaptive Thermal V2 and `anchor_guard_v1` valid; pinned CCCL clean. All speedups and latency GMs are derived analyses over append-only NVBench raw timing, not raw measurements.
