# C/index6 final weak-regime matrix

Derived analysis over canonical B/index8 round-level final evidence and C/index1--index5 evidence. Ratios are Default / Selector V2.

| N | V2/Default | V2/Best Single | Stability log stdev | Frozen branch | Historical C evidence | Classification | Current interpretation |
|---:|---:|---:|---:|---|---|---|---|
| 256 | 1.000000 | 1.000000 | 0.000000 | `exact_N_256_default` | POLICY_SENSITIVE | `DEFAULT_EQUIVALENT` | frozen selector uses Default and shows no distinct residual |
| 1024 | 1.131980 | 1.025104 | 0.117607 | `exact_N_1024_confirmed_policy` | POLICY_SENSITIVE | `OPTIMIZED` | confirmed exact-N positive optimization; retain as strong positive control |
| 4096 | 1.000000 | 1.000000 | 0.000000 | `exact_N_4096_default` | ALREADY_GOOD_OR_LOW_PRIORITY | `DEFAULT_EQUIVALENT` | frozen selector uses Default and shows no distinct residual |
| 16384 | 1.000000 | 1.000000 | 0.000000 | `exact_N_16384_default` | ALREADY_GOOD_OR_LOW_PRIORITY | `DEFAULT_EQUIVALENT` | frozen selector uses Default and shows no distinct residual |
| 65536 | 0.975300 | 0.999809 | 0.049698 | `exact_N_65536_default` | ALREADY_GOOD_OR_LOW_PRIORITY; C4 did not reproduce the earlier anomaly | `DEFAULT_EQUIVALENT` | targeted confirmation is positive, but V2 itself selects Default; no policy-resistant residual remains |
| 262144 | 1.000000 | 1.000000 | 0.000000 | `exact_N_262144_confirmed_policy` | ALREADY_GOOD_OR_LOW_PRIORITY | `LOW_PRIORITY` | no policy-resistant, stable structural anomaly in retained evidence |
| 1048576 | 1.010469 | 0.996018 | 0.015765 | `exact_N_1048576_default` | TUNING_RESISTANT_CANDIDATE; C2=ORACLE_CONFLICT_UNRESOLVED | `NOISY_OR_UNSTABLE` | historical C2 Oracle gate remains unresolved; final Selector V2 has no new residual evidence |
| 4194304 | 0.990663 | 1.000000 | 0.039682 | `exact_N_4194304_confirmed_policy` | POLICY_SENSITIVE; C1 policy-sensitive diagnostic | `OPTIMIZED` | targeted confirmation is positive with the frozen Best Single branch; no residual regression remains |
| 16777216 | 0.999861 | 1.014300 | 0.065996 | `exact_N_16777216_default` | ALREADY_GOOD_OR_LOW_PRIORITY | `OPTIMIZED` | Selector V2 recovers the Best Single regression; policy-mismatch recovery, not a weak regime |
| 67108864 | 1.000846 | 1.015880 | 0.000580 | `exact_N_67108864_confirmed_policy` | ALREADY_GOOD_OR_LOW_PRIORITY | `OPTIMIZED` | Selector V2 recovers the Best Single regression; policy-mismatch recovery, not a weak regime |
| 268435456 | 0.999463 | 0.999937 | 0.001604 | `exact_N_268435456_default` | ALREADY_GOOD_OR_LOW_PRIORITY | `DEFAULT_EQUIVALENT` | frozen selector uses Default and shows no distinct residual |
