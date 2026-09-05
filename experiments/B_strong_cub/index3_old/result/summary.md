# B_strong_cub/index3 — Fast-Track Extended + Pass-Aware Closure

## Status

`PASS`。本轮只执行 decision 授权的 E1 categorical screen、E2 independent confirmation、small Pass-Aware probe 与 `selection_final_v1`；未进入 weak-regime、NCU、external SOTA 或 specialized implementation。

Canonical evidence: `results/experiments/exp_b1e903c028bdf21d_attempt_20260831T170000`。

## Results

- E1: `120` candidates; E2: `10` finalists. Exact cross-attempt binary provenance reuse `120`; new binary builds `13`; same-attempt cache hits `13`.
- Official best observed aggregate remains `ipt_8.tpb_512.ipv_1` at `1.020114`.
- Extended two-pass best: `multi.ipt_8.tpb_512.vec_1.raking_commutative_only.load_default__single.ipt_8.tpb_512.vec_1.raking_commutative_only.load_default` (`1.022014`). `material_extended_gain=False`; `material_regime_gain=False`.
- Pass-Aware best: `multi.ipt_8.tpb_512.vec_1.raking_commutative_only.load_default__single.ipt_8.tpb_512.vec_1.raking_commutative_only.load_default`; gain vs best tied `-0.0014728737493019395`. `worth_retaining=False`.
- Final Fast-Track Strong CUB: `multi.ipt_8.tpb_512.vec_1.raking_commutative_only.load_default__single.ipt_8.tpb_512.vec_1.raking_commutative_only.load_default`. `selection_final_v1` uses `3×50` cold/no_batch samples per state; its Global/Small/Medium/Large derived speedups are in `metrics.json`.

## Direct answers

- Extended categorical knobs: completed at selection grade, but no material global or regime gain. The two-pass best (`1.022014`) is only `0.190` percentage point above the Official leader (`1.020114`).
- `LOAD_LDG`: appeared in E1 top-10, but the retained two-pass policy uses `LOAD_DEFAULT`; no material retained gain was established.
- `Vec=1` and `RAKING_COMMUTATIVE_ONLY`: both are used by the selected tied policy, but their additional two-pass global gain is only `0.190` percentage point, below the material-gain gate.
- Pass-Aware: not worth retaining; gain versus the best tied policy is `-0.001473` (about `-0.147` percentage point), so the result remains tied single/multi policy.
- Selection/demo confirmation versus CUB Default: Global `1.011013`, Small `1.037891`, Medium `0.998376`, Large `0.992765`; worst per-N speedup `0.978683`. The Global score is `0.013` percentage point above the Official leader in this `3×50` confirmation.
- Further CUB tuning: `STOP further CUB tuning; use this bounded Strong CUB result for weak-regime/profiling decision.`
- Next decision: `网页端 GPT 决定是否进入 weak-regime / profiling; do not auto-start it.`

All scores/speedups are derived from retained NVBench raw timings, not raw measurements. The selected policy is only the best observed Fast-Track policy within this decision's declared space, not a global/theoretical optimum.
