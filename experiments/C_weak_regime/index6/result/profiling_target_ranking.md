# C/index6 profiling target ranking

Scores are not used as a gate. Ranking records the retained evidence and the minimal confirmation outcome.

| Rank | Workload | Why interesting | Why not yet structural | Confirmation needed? | Result |
|---:|---:|---|---|---|---|
| 1 | 65536 | largest index8 residual (-2.47%) | historically not reproduced; V2 selects Default | True | `CONFIRMED_SELECTOR_POSITIVE` |
| 2 | 4194304 | index8 residual (-0.93%) | C1 policy-sensitive; V2 is Best Single | True | `CONFIRMED_SELECTOR_POSITIVE` |
| 3 | 1048576 | historical C1 tuning-resistant diagnostic | C2 Oracle conflict remains unresolved; no new V2 anomaly | False | `None` |
| 4 | 16777216 | clear policy-mismatch recovery control | Selector recovers Best Single regression | False | `None` |
| 5 | 1024 | strong tuning-success control | positive optimization, not residual weakness | False | `None` |
