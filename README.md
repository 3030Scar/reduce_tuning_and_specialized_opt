# GPU Reduce Optimization

Research harness for hardware- and workload-aware GPU reduction optimization. The project starts from NVIDIA CUB and builds a target-device, target-workload policy selector through retained-evidence mining, targeted tuning, independent confirmation, and runtime dispatch. Structural specialization remains an optional later layer when evidence supports it.

The current decision-gated round is **B_strong_cub/index4**. It reuses the completed Official/Extended/Pass-Aware evidence, performs only necessary per-N recovery tuning, independently confirms per-N winners, and validates an exact-N dispatch on the frozen Core-11 suite. Unknown workloads fall back to CUB Default. The portable contribution is the autotuning/selection/dispatch method, not this GPU's exact policy map.

## P0 quick start (Windows)

Use a Visual Studio 2022 developer shell, or run the helper commands through `scripts/run_smoke.py`:

```powershell
cmake --preset windows-sm89-release
cmake --build --preset windows-sm89-release
py -3.11 -m unittest discover -s tests -p "test_*.py"
py -3.11 scripts/run_smoke.py --build-dir build/windows-sm89-release
```

The active experiment is run only under its current `decision.md`:

```powershell
py -3.11 scripts/run_b4.py --project-build build/windows-sm89-release
```

Canonical runtime evidence is written under `results/experiments/<experiment_id>/`. Human-readable stage deliverables use the compact `summary.md + metrics.json + per_n_policy_map.md` handoff under the current experiment index.

Read `AGENTS.md`, `docs/`, and the current `decision.md` before modifying or running experiments.
