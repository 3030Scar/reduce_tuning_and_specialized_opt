| 指标 | 数值 | 含义/解读 |
| --- | --- | --- |
| Best Single Global Tuned CUB vs Default | 1.020638× | best confirmed CUB-only aggregate, historical |
| Pass-Aware Exact-N Tuned CUB vs Default | 1.007497× | latest same-run CUB aggregate, historical |
| Final Backend/Algorithm-Aware Selector vs Default | 1.774787× | final frozen resident-input cross-backend GM |
| N=1024 final selector speedup | 8.743468× | CPU serial winner |
| Maximum workload-specific speedup | 33.107014× | N=256, CPU serial |
| Winner counts | CPU 3 / classic GPU 0 / CUB 8 | Core-11 final map |
| Transfer limitation | H2D/D2H excluded | CPU host-resident; GPU device-resident |
