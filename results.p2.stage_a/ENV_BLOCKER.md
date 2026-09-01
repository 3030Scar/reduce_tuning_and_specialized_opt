# ENV_BLOCKER — GPU clock-locking infeasible on this host

- timestamp_utc: 2026-08-30T~20:45Z
- gpu: NVIDIA GeForce RTX 5060 Laptop GPU (compute 12.0, 26 SM, 8 GB GDDR7, L2 32 MB)
- driver: 610.74  ·  CUDA: 13.3
- idle snapshot: P8, SM 180 MHz, MEM 405 MHz, 51 C, 3.0 W

## Intended action
Attempt to lock clocks to the cohort-B floor (SM 2017 MHz, MEM 11001 MHz) so the
P2-4 50-variant sweep + boundary probes could be captured under `env_valid=true`,
removing the clock-state + cross-binary confound vs the P1 baseline
(`exp_94ece869bc76cf80`, measured under valid, higher clocks with a DIFFERENT binary
`reduce_project_bench.exe`).

## Result: BLOCKED
`nvidia-smi -lgc 2017,2017` and `nvidia-smi -lmc 11001,11001` both fail:

```
nvidia-smi -lgc  2017   ->  exit 4:  The current user does not have permission to change clocks for GPU 00000000:01:00.0.
nvidia-smi -lmc 11001   ->  exit 4:  The current user does not have permission to change clocks for GPU 00000000:01:00.0.
```

Admin check: `net session` -> access denied (exit 2). The running user is NOT elevated.

## Interpretation / impact
- The 50-variant sweep already completed 200/200 cells (all `nvbench SUCCESS`).
- 199/200 cells have `env_valid=false`: in-work dominant pstate is P2 (correct cohort)
  but SM max ~1995–2017 MHz skims/below the 2017 MHz cohort-B floor and MEM 9001–11001 MHz
  vs 11001 MHz spec. This is a mobile-laptop persistence/NVML-override limitation, NOT a
  harness defect (AGENTS rule 10: preserve evidence, do not change research semantics to
  force a pass).
- Within-session (variant-vs-variant at the SAME N) relative ordering is still physically
  meaningful (same thermal/power state across all cells of one batch). Absolute
  speedup-vs-baseline is confounded by (a) clock state vs the P1 baseline and (b) a
  different benchmark binary. See `combined_summary.md` env caveat.

## Fallback taken
Proceed to the §5.2 boundary-probe step without clock-locking; carry
`env_validity: "degraded"` metadata into the consolidated summaries (per plan step 3).
The negative result ("no tuned config stably beats the CUB default heuristic") is
evaluated on the within-session relative ranking, documented as best-observed within the
declared search space (AGENTS rules 6 + 8).

## How to unblock (if a valid-clock capture is ever required)
- Run the runner from an **elevated** (Administrator) PowerShell, then `nvidia-smi -lgc 2017,2017`.
- Or set the power limit / use a desktop board without laptop clock gating.
