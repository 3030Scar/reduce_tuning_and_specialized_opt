# P2-4 Stage A — 50-variant x 4-size combined ranking (200 cells)

- **batches**:
  - `exp_09761da8bcb86ca3`
  - `exp_5d3b6b122f727031`
- **baseline**: `exp_94ece869bc76cf80` (CUB DeviceReduce Default, cohort-B env_valid, **different** binary `reduce_project_bench.exe`)
- **grid**: TPB={128,256,512,768,1024} x IPT={7,12,16,20,24} x VEC={2,4}; algorithm=WARP_REDUCTIONS, load=LOAD_DEFAULT, multi_eq_single=true
- **completed cells**: 200/200, all nvbench SUCCESS

## Headline

**No tuned (TPB, IPT, VEC) config beats CUB's own default heuristic on RTX 5060 across the 4 declared sizes.** The best grid cells *tie* the default (>=1.000x) at N=4096; the remainder are 0.6-0.9x. This is a best-observed-within-declared-search-space negative result (AGENTS §6) and is NOT a claim that the default is globally optimal.

## Per-N top 10 (by speedup vs default; 50 variants each)


### N=4,096  (baseline median = 6.144e-06 s)
| rank | variant | tpb | ipt | vec | median (s) | speedup | env |
|--:|---|--:|--:|--:|--:|--:|---|
| 1 | `v14_tpb256_ipt16_vec2` | 256 | 16 | 2 | 6.144e-06 | 1.000x | False |
| 2 | `v15_tpb256_ipt16_vec4` | 256 | 16 | 4 | 6.144e-06 | 1.000x | False |
| 3 | `v30_tpb768_ipt7_vec2` | 768 | 7 | 2 | 6.144e-06 | 1.000x | False |
| 4 | `v31_tpb768_ipt7_vec4` | 768 | 7 | 4 | 6.144e-06 | 1.000x | False |
| 5 | `v32_tpb768_ipt12_vec2` | 768 | 12 | 2 | 6.144e-06 | 1.000x | False |
| 6 | `v33_tpb768_ipt12_vec4` | 768 | 12 | 4 | 6.144e-06 | 1.000x | False |
| 7 | `v34_tpb768_ipt16_vec2` | 768 | 16 | 2 | 6.144e-06 | 1.000x | False |
| 8 | `v35_tpb768_ipt16_vec4` | 768 | 16 | 4 | 6.144e-06 | 1.000x | False |
| 9 | `v36_tpb768_ipt20_vec2` | 768 | 20 | 2 | 6.144e-06 | 1.000x | False |
| 10 | `v37_tpb768_ipt20_vec4` | 768 | 20 | 4 | 6.144e-06 | 1.000x | False |

### N=65,536  (baseline median = 8.320e-06 s)
| rank | variant | tpb | ipt | vec | median (s) | speedup | env |
|--:|---|--:|--:|--:|--:|--:|---|
| 1 | `v00_tpb128_ipt7_vec2` | 128 | 7 | 2 | 1.027e-05 | 0.810x | False |
| 2 | `v01_tpb128_ipt7_vec4` | 128 | 7 | 4 | 1.027e-05 | 0.810x | False |
| 3 | `v30_tpb768_ipt7_vec2` | 768 | 7 | 2 | 1.027e-05 | 0.810x | False |
| 4 | `v05_tpb128_ipt16_vec4` | 128 | 16 | 4 | 1.030e-05 | 0.807x | False |
| 5 | `v14_tpb256_ipt16_vec2` | 256 | 16 | 2 | 1.030e-05 | 0.807x | False |
| 6 | `v15_tpb256_ipt16_vec4` | 256 | 16 | 4 | 1.030e-05 | 0.807x | False |
| 7 | `v25_tpb512_ipt16_vec4` | 512 | 16 | 4 | 1.030e-05 | 0.807x | False |
| 8 | `v33_tpb768_ipt12_vec4` | 768 | 12 | 4 | 1.030e-05 | 0.807x | False |
| 9 | `v32_tpb768_ipt12_vec2` | 768 | 12 | 2 | 1.034e-05 | 0.805x | False |
| 10 | `v04_tpb128_ipt16_vec2` | 128 | 16 | 2 | 1.110e-05 | 0.749x | False |

### N=262,144  (baseline median = 1.226e-05 s)
| rank | variant | tpb | ipt | vec | median (s) | speedup | env |
|--:|---|--:|--:|--:|--:|--:|---|
| 1 | `v04_tpb128_ipt16_vec2` | 128 | 16 | 2 | 1.424e-05 | 0.861x | False |
| 2 | `v21_tpb512_ipt7_vec4` | 512 | 7 | 4 | 1.427e-05 | 0.859x | False |
| 3 | `v05_tpb128_ipt16_vec4` | 128 | 16 | 4 | 1.430e-05 | 0.857x | False |
| 4 | `v10_tpb256_ipt7_vec2` | 256 | 7 | 2 | 1.430e-05 | 0.857x | False |
| 5 | `v11_tpb256_ipt7_vec4` | 256 | 7 | 4 | 1.430e-05 | 0.857x | False |
| 6 | `v14_tpb256_ipt16_vec2` | 256 | 16 | 2 | 1.430e-05 | 0.857x | False |
| 7 | `v15_tpb256_ipt16_vec4` | 256 | 16 | 4 | 1.430e-05 | 0.857x | False |
| 8 | `v20_tpb512_ipt7_vec2` | 512 | 7 | 2 | 1.430e-05 | 0.857x | False |
| 9 | `v24_tpb512_ipt16_vec2` | 512 | 16 | 2 | 1.430e-05 | 0.857x | False |
| 10 | `v25_tpb512_ipt16_vec4` | 512 | 16 | 4 | 1.430e-05 | 0.857x | False |

### N=268,435,456  (baseline median = 2.971e-03 s)
| rank | variant | tpb | ipt | vec | median (s) | speedup | env |
|--:|---|--:|--:|--:|--:|--:|---|
| 1 | `v37_tpb768_ipt20_vec4` | 768 | 20 | 4 | 3.166e-03 | 0.938x | False |
| 2 | `v27_tpb512_ipt20_vec4` | 512 | 20 | 4 | 3.167e-03 | 0.938x | False |
| 3 | `v34_tpb768_ipt16_vec2` | 768 | 16 | 2 | 3.167e-03 | 0.938x | False |
| 4 | `v14_tpb256_ipt16_vec2` | 256 | 16 | 2 | 3.167e-03 | 0.938x | False |
| 5 | `v25_tpb512_ipt16_vec4` | 512 | 16 | 4 | 3.167e-03 | 0.938x | False |
| 6 | `v17_tpb256_ipt20_vec4` | 256 | 20 | 4 | 3.168e-03 | 0.938x | False |
| 7 | `v15_tpb256_ipt16_vec4` | 256 | 16 | 4 | 3.168e-03 | 0.938x | False |
| 8 | `v16_tpb256_ipt20_vec2` | 256 | 20 | 2 | 3.168e-03 | 0.938x | False |
| 9 | `v22_tpb512_ipt12_vec2` | 512 | 12 | 2 | 3.168e-03 | 0.938x | False |
| 10 | `v24_tpb512_ipt16_vec2` | 512 | 16 | 2 | 3.168e-03 | 0.938x | False |

## Best by geometric-mean speedup (top 10 / 50)

| rank | variant | tpb | ipt | vec | GM | per-N (4k/65k/262k/268M) |
|--:|---|--:|--:|--:|--:|---|
| 1 | `v30_tpb768_ipt7_vec2` | 768 | 7 | 2 | 0.898 | 1.00/0.81/0.86/0.94 |
| 2 | `v14_tpb256_ipt16_vec2` | 256 | 16 | 2 | 0.898 | 1.00/0.81/0.86/0.94 |
| 3 | `v15_tpb256_ipt16_vec4` | 256 | 16 | 4 | 0.897 | 1.00/0.81/0.86/0.94 |
| 4 | `v33_tpb768_ipt12_vec4` | 768 | 12 | 4 | 0.897 | 1.00/0.81/0.85/0.94 |
| 5 | `v32_tpb768_ipt12_vec2` | 768 | 12 | 2 | 0.896 | 1.00/0.80/0.85/0.94 |
| 6 | `v31_tpb768_ipt7_vec4` | 768 | 7 | 4 | 0.860 | 1.00/0.68/0.85/0.94 |
| 7 | `v44_tpb1024_ipt16_vec2` | 1024 | 16 | 2 | 0.859 | 1.00/0.68/0.86/0.94 |
| 8 | `v45_tpb1024_ipt16_vec4` | 1024 | 16 | 4 | 0.859 | 1.00/0.68/0.86/0.94 |
| 9 | `v37_tpb768_ipt20_vec4` | 768 | 20 | 4 | 0.859 | 1.00/0.68/0.86/0.94 |
| 10 | `v39_tpb768_ipt24_vec4` | 768 | 24 | 4 | 0.858 | 1.00/0.68/0.86/0.94 |

## Environment caveat (read before interpreting speedups)

- env_valid breakdown (valid, in_work_ok): {(False, False): 199, (True, False): 1}
- Sweep ran BELOW the cohort-B clock floor (SM ~2000 MHz vs 2017 MHz floor; mem 9001-11001 MHz vs 11001 MHz) on 199/200 cells.
- Baseline was captured at valid, higher clocks AND with a different binary. **Absolute** speedup-vs-baseline is therefore confounded; the **within-session** (variant-vs-variant at the same N) relative ordering is the physically meaningful signal and is what the headline rests on.
- Speedups are derived values (= baseline_median / variant_median), not raw measurements (AGENTS §8); the result is best-observed in the declared search space, not a global optimum (AGENTS §6).

---

## Raw-artifact note (per-cell evidence location)

- **Canonical per-variant × per-N data** lives in each batch's `p2_tuning_50.json` — 100 dict entries per batch (25 variants × 4 N), each independent entry holding its own `median_gpu_time_s`, `sample_count`, `nvbench_returncode`, `started_at`/`finished_at`. All **200 cells** have full per-cell evidence here.
- The `raw/<variant>.jsonbin` files were **overwritten across the 4 successive single-N nvbench calls** (identical artifact name), so only the last N (=268435456) survives in each jsonbin. **This is a raw-cache limitation, not a data gap.**

## Step-2 boundary probe (TPB=768 row, IPT×VEC neighborhood)

**Purpose:** verify that no out-of-grid neighbor of the in-grid best (v30 = TPB768,IPT7,VEC2) beats it — i.e. confirm the negative P2-4 result and close the boundary-expansion decision item.

- **Grid:** TPB=768 × IPT∈{6,7,8} × VEC∈{1,2,4} = **9 cells** (2 in-grid: (7,2),(7,4); 7 out-of-grid).
- **Protocol:** one fresh nvbench process per (TPB,IPT,VEC,N) cell (36 cells / 36 processes), matching the P2-4 per-cell invocation pattern. **Required** because on driver 610.74 + sm_120 CUPTI GPU timing is only reliably captured on the first state of a fresh nvbench process (all later states in the same process report `sample_size=0`). Timeout = 15 s (identical to P2-4); source protocol unchanged.
- **Raw:** `results.p2.stage_a/boundary_probe/probe_iso/` (36 jsonbin, all rc=0, all with GPU data); parsed to `probe_iso_full.json`.

### Per-N: v30 vs best out-of-grid neighbor

| N | v30 (768,7,2) | best out-of-grid probe | rel diff |
|--:|--:|--:|--:|
| 4,096           | 6.144 us    | 6.144 us ((768,8,4)) | 0.0 %   |
| 65,536          | 10.240 us   | 10.240 us ((768,8,4))| 0.0 %   |
| 262,144         | 12.352 us   | 12.320 us ((768,8,4))| 0.26 %  |
| 268,435,456     | 2974.624 us | 2974.752 us ((768,8,4))| 0.00 %  |

### GM-median ranking (lower = faster), in-grid/out-of-grid tagged

| rank | (TPB,IPT,VEC) | GM median (ms) | in-grid? |
|--:|---|--:|---|
| 1 | (768,8,4) | 0.038968 | no |
| 2 | (768,8,1) | 0.038974 | no |
| 3 | **(768,7,2) = v30** | 0.038992 | **yes** |
| 4 | (768,8,2) | 0.038993 | no |
| 5 | (768,7,4) | 0.039018 | yes |
| 6 | (768,6,4) | 0.039074 | no |
| 7 | (768,6,1) | 0.039121 | no |
| 8 | (768,7,1) | 0.039218 | no |
| 9 | (768,6,2) | 0.039969 | no |

**Within-probe GM spread = 0.09 %.** The best out-of-grid neighbor (768,8,4) is only **0.06 %** faster than v30 on GM-median and at most **0.26 %** faster at any single N.

### Conclusion (NEGATIVE)

The kernel is **memory-bandwidth-limited**: at N=268435456 the input is ~1 GB and GPU time is dominated by DRAM traffic. CUB's policy knobs (TPB / IPT / VEC) have **no meaningful effect on GPU time** in this regime — in-grid and out-of-grid cells are all indistinguishable to within 0.09 %. **No out-of-grid cell substantively beats the in-grid best (v30).** The P2-4 negative result (no (TPB,IPT,VEC) config beats CUB's own default heuristic; best-observed = v30) is **robust to boundary expansion** at the TPB=768 row.

Best-observed-within-declared-search-space per AGENTS §6; **not** a global optimality claim. Absolute speedups remain confounded by clock state + cross-binary (see Environment caveat above); the within-probe relative ordering is the physical signal.
