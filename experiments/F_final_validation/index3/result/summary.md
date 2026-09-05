# F_final_validation/index3 result

## Status

`PASS_CPU_FP32_SEMANTIC_CLOSURE_AND_DEFENSE_ARTIFACT_FREEZE`.

## Direct answers

- C0 is now `C0-FP32`: FP32 input, strict FP32 serial accumulator, and FP32 output.
- CPU Core-11 correctness failures: `[1048576, 4194304, 16777216, 67108864, 268435456]`; the 9×100 host-resident, 64 MiB cache-eviction-outside-timer protocol completed.
- Fresh GPU benchmarks: `0`; fresh CUB benchmarks: `0`; CUB rebuilds: `0`; policy search: `0`.
- Final CPU winners: `[256, 1024, 4096]`. Classic GPU winners: `0`. CUB winners: `8`.
- Final resident-input cross-backend GM: `1.774787x` vs CUB Default and `1.762832x` vs CUB V4. Max per-N speedup vs CUB Default: `33.107014x`.
- Compared with G/index1, the map and aggregates are determined only from fresh C0-FP32 plus reused accepted GPU/CUB evidence; old C0 FP64 is not a final Primary candidate.
- CPU uses host-resident input; GPU uses device-resident input; H2D/D2H transfer is excluded. This is not a GPU-only speedup claim.
- Selector branch identity and unknown `N=257 -> CUB Default` fallback both pass.
- All requested defense artifacts are complete: 10 figures (PNG+PDF) and 8 tables (CSV+Markdown+PNG), cross-checked against frozen CSV/metrics. Final `images.md` was executed.
- Performance experimentation is final closed: CUB search closed, classic benchmark closed, Stage C closed, D/E not entered. Next: PPT/report/defense preparation.

## Defense artifact checklist

- A-class figures: complete. B-class figures: complete.
- A-class tables: complete. B-class tables: complete.
- Figures use final frozen data where required and explicitly label accepted historical CUB/classic provenance.
- Internal aliases are removed from rendered figures/tables; multi-curve plots include abbreviation guidance.
- CPU/GPU figures state host/device residency and transfer exclusion.
- Output validation: `defense_artifact_validation.json`.
