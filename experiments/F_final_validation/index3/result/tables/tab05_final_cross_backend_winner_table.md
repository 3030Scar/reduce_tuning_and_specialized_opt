| N | 最终 winner | backend | 时间（ms） | 相对 CUB Default | 说明 |
| --- | --- | --- | --- | --- | --- |
| 256 | CPU Serial Reduction | CPU | 0.000123720005 | 33.107014× | tiny-N：CPU 串行更优 |
| 1024 | CPU Serial Reduction | CPU | 0.000585579983 | 8.743468× | tiny-N：CPU 串行更优 |
| 4096 | CPU Serial Reduction | CPU | 0.00289999996 | 1.765517× | tiny-N：CPU 串行更优 |
| 16384 | CUB Default | GPU | 0.00819199977 | 1.000000× | CUB Default fallback |
| 65536 | CUB Default | GPU | 0.00819199977 | 1.000000× | CUB Default fallback |
| 262144 | Exact-N Workload-Aware Tuned CUB | GPU | 0.0133120002 | 1.076923× | frozen exact-N tuned CUB branch |
| 1048576 | CUB Default | GPU | 0.031743999 | 1.000000× | CUB Default fallback |
| 4194304 | CUB Default | GPU | 0.101375997 | 1.000000× | CUB Default fallback |
| 16777216 | CUB Default | GPU | 0.37068798 | 1.000000× | CUB Default fallback |
| 67108864 | CUB Default | GPU | 1.17452804 | 1.000000× | CUB Default fallback |
| 268435456 | CUB Default | GPU | 4.39705607 | 0.999884× | CUB Default fallback |
