# G_optional_extension/index1 result (stored in F_final_validation/index2)

## Status

`PASS_BACKEND_ALGORITHM_AWARE_SELECTION`.

## Direct answers

- B/index10 CUB Core-11 was not fully rerun; fresh CUB tie-break Ns: `[268435456]`; frozen CUB binaries were reused and no CUB binary was rebuilt.
- G0-G9 used the new single `classic_reduce_nvbench` binary with NVBench cold/no_batch, 9 independent rounds × 100 samples/state; C0 used host timer, 9 × 100 and cache eviction outside timing.
- Winners: CPU `3`, classic GPU `0`, CUB `8`. Final resident-input selector GM: `1.778504x` vs CUB Default and `1.766524x` vs CUB V4.
- Largest workload-specific gain vs CUB Default: `31.921608x`.
- CPU/GPU comparison is a resident-input compute selector only: host/device transfer is deliberately outside the timed region.
- Stage C is not overturned: it closed CUB policy/weak-regime profiling routes, while this decision checks existing implementation/backend branches.
- No NCU, external SOTA, specialized kernel, or new tuning was run. Research performance experimentation is complete; next action is PPT/report authoring.
