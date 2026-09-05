# B_strong_cub/index7 selector parity

Selection-grade protocol: 3 independent randomized/interleaved rounds with 50 cold/no_batch samples/state; only borderline exact-N cases were extended to 5 rounds. `DirectSelected / Selector` > 1 means the selector was faster in that derived comparison, while < 1 is only a defect when it is a sustained selector slowdown beyond the empirical A/A envelope.

| N | expected policy | actual branch | static | rounds | DirectSelected / Selector GM | parity |
|---:|---|---|---|---:|---:|---|
| 256 | `CUB_Default` | `exact_N_256_default` | `True` | 5 | 1.0205879377732248 | `PARITY_OK_SELECTOR_NONREGRESSIVE` |
| 1024 | `36502d8757ed638466fed451ef28a7c22aaadbcc72bc9484c03c9326c07713a3` | `exact_N_1024_confirmed_policy` | `True` | 3 | 1.0 | `PARITY_OK` |
| 4096 | `06745fbdaad7c7253c194790f544bf858406fba3bec3a368123e3b664d25f844` | `exact_N_4096_confirmed_policy` | `True` | 3 | 1.0 | `PARITY_OK` |
| 16384 | `CUB_Default` | `exact_N_16384_default` | `True` | 5 | 0.973647189880587 | `PARITY_OK_NO_SUSTAINED_DIRECTION` |
| 65536 | `d7ae14cc26574231e1cdead9108c53f95799e16b1256f2f31f1255e3ba7976db` | `exact_N_65536_confirmed_policy` | `True` | 5 | 0.9873376562747457 | `PARITY_OK` |
| 262144 | `06745fbdaad7c7253c194790f544bf858406fba3bec3a368123e3b664d25f844` | `exact_N_262144_confirmed_policy` | `True` | 3 | 1.0 | `PARITY_OK` |
| 1048576 | `CUB_Default` | `exact_N_1048576_default` | `True` | 5 | 1.009961897534277 | `PARITY_OK_SELECTOR_NONREGRESSIVE` |
| 4194304 | `ebec01ca41d4f743811a0c0250b8bed0e76bd46f55d2d38dc132bc5d5acd26b4` | `exact_N_4194304_confirmed_policy` | `True` | 3 | 1.0 | `PARITY_OK` |
| 16777216 | `05e630b314979d1d78699b2bab9eb5f34662b06ecd2fb639306a6a440f912a56` | `exact_N_16777216_confirmed_policy` | `True` | 5 | 1.0545661458050255 | `PARITY_OK_SELECTOR_NONREGRESSIVE` |
| 67108864 | `c1d84fa023518363927d8db084792646b439bc654b0de8bf2ef045f040c26453` | `exact_N_67108864_confirmed_policy` | `True` | 5 | 0.9998095589335328 | `PARITY_OK_NO_SUSTAINED_DIRECTION` |
| 268435456 | `CUB_Default` | `exact_N_268435456_default` | `True` | 5 | 1.0010888459933318 | `PARITY_OK` |

Unknown `N=257` resolved to `CUB_Default` through `unknown_workload_fallback`; static audit status is `PASS`.
