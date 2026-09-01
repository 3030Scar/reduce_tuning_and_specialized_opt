# GPU Reduce Optimization

Research harness for hardware- and workload-aware GPU reduction optimization. The project starts from NVIDIA CUB, establishes a strong policy-tuned baseline, and only later investigates structural specialization when evidence supports it.

Current progress on this branch (`feat/5060-support`, RTX 5060 / sm_120):
- **P0** toolchain + harness smoke validation (FP32 SUM) — closed, PASS.
- **P1** noise-band quantification + environment-validity protocol — closed, CONDITIONAL PASS (lock infeasible on host; per-cohort guardrails).
- **P2** CUB policy (TPB×IPT×VEC) stage-A tuning — **closed, NEGATIVE result**: no (TPB,IPT,VEC) config beats the CUB DeviceReduce default across the 4 declared sizes; best-observed-in-search-space = v30 (768,7,2); TPB=768 boundary probe (9 cells) flat within 0.09%.

Deliverables live under `experiments/A_pilot/index1/` (per-stage `decision_P*.md`, `P*_result_rt5060_*.md`, `P*_gate_summary.txt`); canonical raw evidence under `results*/experiments/<experiment_id>/`. Next stage requires a new `decision.md` (AGENTS rule 3).

## P0 quick start (Windows)

Use a Visual Studio 2022 developer shell, or run the helper commands through `scripts/run_smoke.py`:

```powershell
cmake --preset windows-sm89-release
cmake --build --preset windows-sm89-release
py -3.11 -m unittest discover -s tests -p "test_*.py"
py -3.11 scripts/run_smoke.py --build-dir build/windows-sm89-release
```

## P0 quick start (Windows, RTX 5060 / SM120)

Requires CUDA ≥ 12.8 (sm_120) and a Visual Studio 2022 developer shell:

```powershell
git submodule status third_party/cccl   # must show 592fafa3d5e579339318b0aeef0e138833eac2b6, clean
cmake --preset windows-sm120-release
cmake --build --preset windows-sm120-release
py -3.11 -m unittest discover -s tests -p "test_*.py"
py -3.11 scripts/run_smoke.py --build-dir build/windows-sm120-release
```

Canonical runtime evidence is written under `results/experiments/<experiment_id>/`. Human-readable stage deliverables are under `experiments/A_pilot/index1/result/`.

Read `AGENTS.md`, `docs/`, and the current `decision.md` before modifying or running experiments.
