# GPU Reduce Optimization

Research harness for hardware- and workload-aware GPU reduction optimization. The project starts from NVIDIA CUB and builds a target-device, target-workload policy selector through retained-evidence mining, targeted tuning, independent confirmation, and runtime dispatch. Structural specialization remains an optional later layer when evidence supports it.

The latest completed decision-gated round is **B_strong_cub/index6** (`PASS`; canonical evidence: `results/experiments/exp_b501662c9d897e1e/`). It re-mined retained per-N evidence, searched the ten non-1024 Core workloads, independently confirmed finalists, and validated a real exact-N map on frozen Core-11. The map uses Default for 4 N, Best Single for 1 N, and dedicated per-N tuned policies for 6 N; its fresh selector GM is `1.003825x` vs Default and `0.998746x` vs Best Single. At each known N the selector chooses the fastest valid confirmed candidate; unknown or unconfirmed N fall back to CUB Default. No next experiment may be run without a new decision. The portable contribution is the autotuning/selection/dispatch method, not this GPU's exact policy map.

## P0 quick start (Windows)

Use a Visual Studio 2022 developer shell, or run the helper commands through `scripts/run_smoke.py`:

```powershell
cmake --preset windows-sm89-release
cmake --build --preset windows-sm89-release
py -3.11 -m unittest discover -s tests -p "test_*.py"
py -3.11 scripts/run_smoke.py --build-dir build/windows-sm89-release
```

An experiment may be run only under its current `decision.md` (the following is the completed index6 runner, not authority to rerun/extend the stage):

```powershell
py -3.11 scripts/run_b6.py --project-build build/windows-sm89-release
```

Canonical runtime evidence is written under `results/experiments/<experiment_id>/`. Human-readable stage deliverables use the compact `summary.md + metrics.json + per_n_policy_map.md` handoff under the current experiment index.

Read `AGENTS.md`, `docs/`, and the current `decision.md` before modifying or running experiments.
