# B/index10 Pass-Aware winners

| N | multi component | single component | multi == single | vs Default | previous branch | confirmation |
|---:|---|---|---|---:|---|---|
| 256 | `CUB Default` | `CUB Default` | `True` | 1.0 | V3 | `5 rounds` |
| 1024 | `{'algorithm': 'RAKING_COMMUTATIVE_ONLY', 'ipt': 8, 'load': 'LOAD_DEFAULT', 'tpb': 512, 'vec': 1}` | `{'algorithm': 'RAKING_COMMUTATIVE_ONLY', 'ipt': 8, 'load': 'LOAD_DEFAULT', 'tpb': 512, 'vec': 1}` | `True` | 1.0 | V3 | `9 rounds` |
| 4096 | `CUB Default` | `CUB Default` | `True` | 1.0 | V3 | `5 rounds` |
| 16384 | `CUB Default` | `CUB Default` | `True` | 1.0 | V3 | `9 rounds` |
| 65536 | `CUB Default` | `CUB Default` | `True` | 1.0 | V3 | `9 rounds` |
| 262144 | `CUB Default` | `CUB Default` | `True` | 1.0 | V3 | `9 rounds` |
| 1048576 | `CUB Default` | `CUB Default` | `True` | 1.0 | V3 | `5 rounds` |
| 4194304 | `CUB Default` | `CUB Default` | `True` | 1.0 | V3 | `9 rounds` |
| 16777216 | `CUB Default` | `CUB Default` | `True` | 1.0 | V3 | `9 rounds` |
| 67108864 | `{'algorithm': 'WARP_REDUCTIONS', 'ipt': 12, 'load': 'LOAD_DEFAULT', 'tpb': 512, 'vec': 4}` | `{'algorithm': 'WARP_REDUCTIONS', 'ipt': 12, 'load': 'LOAD_DEFAULT', 'tpb': 512, 'vec': 4}` | `True` | 1.0 | V3 | `9 rounds` |
| 268435456 | `{'algorithm': 'RAKING_COMMUTATIVE_ONLY', 'ipt': 12, 'load': 'LOAD_DEFAULT', 'tpb': 768, 'vec': 4}` | `{'algorithm': 'WARP_REDUCTIONS', 'ipt': 4, 'load': 'LOAD_DEFAULT', 'tpb': 128, 'vec': 2}` | `False` | 1.026853501097165 | V3 | `5 rounds` |
