# GPU Reduce Optimization

Research harness for hardware- and workload-aware GPU reduction optimization. The project starts from NVIDIA CUB, establishes a strong policy-tuned baseline, and only later investigates structural specialization when evidence supports it.

The current implemented stage is **A/index1 P0**: toolchain and harness smoke validation for FP32 SUM.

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
