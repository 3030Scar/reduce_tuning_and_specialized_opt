| 指标 | 数值 | 含义/解读 |
| --- | --- | --- |
| Best Single Global Tuned CUB vs Default | 1.020638× | CUB-Family.md 校准 CUB-only equal-weight GM |
| CUB-PA / CUB-only Selector vs Default | 1.039575× | CUB-Family.md / Selector.md confirmed direct-policy calibration |
| BA-Selector vs Default（校准） | 1.791811× | Selector.md direct-policy calibrated GM；非 F/index3 frozen |
| Final Backend/Algorithm-Aware Selector vs Default（F/index3 frozen） | 1.774787× | F/index3 frozen derived GM；与校准 BA 分列 |
| N=1,024 的 CUB local speedup | 1.250000× | exact-N tuned CUB |
| 最大 workload-specific speedup | 33.107014× | N=256，CPU Serial |
| Winner counts | CPU 3 / classic GPU 0 / CUB 8 | Core-11 frozen final map |
| Transfer limitation | H2D/D2H excluded | CPU host-resident；GPU device-resident |
