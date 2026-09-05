# CUB-only Selector 与 BA-Selector：加速比

## 1. 统一计算口径

本文件与 `CUB-Family.md` 使用**完全相同的 confirmed direct-policy evidence**。

统一规则：

1. CUB-only Selector 在每个 Core-11 N 上，从所有已确认、正确、有效的 **direct CUB policy** 中选择最快者；
2. BA-Selector 在 `N=256/1024/4096` 允许选择最终 FP32 CPU Serial，其余 N **完全继承 CUB-only Selector 的 CUB 选择**；
3. 不使用 selector runtime 代替 direct policy performance；
4. 跨实验 batch 的绝对 ms 不直接横向比较，理论 ms 由 direct speedup 投影到统一 frozen CUB Default 时间曲线；
5. Integrated 使用 Core-11 11 个 workload 的**等权几何平均（GM）**。

```text
S_i = T_default(i) / T_selector(i)
Integrated Speedup = (Π S_i)^(1/11)
Integrated Normalized Time = 1 / Integrated Speedup
```

这样每个 N 权重相同，不会被大 N 的绝对毫秒数支配。

> 统一修正：`N=262144` 使用 confirmed direct `1.023264×`，不再使用属于 selector runtime 的 `1.076923×`；`N=1048576` 使用已确认的 CUB-SG direct `1.028282×`，不再回退 Default。

---

## 2. CUB-only Selector

定义：11 个 N 全部限制在 CUB 内部选择，每个 N 使用当前 confirmed direct evidence 中的理论最佳 CUB policy。

| N | 理论选择策略 | 理论运行时间 (ms) | Speedup vs CUB Default | 归一化时间比 |
|---:|---|---:|---:|---:|
| 256 | CUB Default | 0.004096000 | **1.000000×** | 1.000000× |
| 1,024 | Exact-N Tuned CUB | 0.004096000 | **1.250000×** | 0.800000× |
| 4,096 | Per-N Tuned CUB | 0.004994617 | **1.025104×** | 0.975511× |
| 16,384 | CUB Default | 0.008192000 | **1.000000×** | 1.000000× |
| 65,536 | Per-N Tuned CUB | 0.008085489 | **1.013173×** | 0.986998× |
| 262,144 | Workload-Aware Tuned CUB | 0.014010069 | **1.023264×** | 0.977265× |
| 1,048,576 | Best Single Tuned CUB | 0.030870901 | **1.028282×** | 0.972496× |
| 4,194,304 | Per-N Tuned CUB | 0.095666875 | **1.059677×** | 0.943684× |
| 16,777,216 | Best Single Tuned CUB | 0.365298875 | **1.014753×** | 0.985462× |
| 67,108,864 | Per-N Tuned CUB | 1.155981591 | **1.016044×** | 0.984209× |
| 268,435,456 | Pass-Aware Per-N Tuned CUB | 4.282067560 | **1.026854×** | 0.973849× |
| **Integrated (Core-11 Equal-Weight GM)** | **CUB-only Selector** | **—** | **1.039575×** | **0.961931×** |

**统一综合结果：CUB-only Selector = 1.039575×，即相对 CUB Default 综合提升 3.96%。**

> 该结果与 `CUB-Family.md` 中的 CUB-only Selector / CUB-PA 完全一致。

---

## 3. BA-Selector

定义：`N=256/1024/4096` 选择最终正确的 CPU Serial FP32；其余 8 个 N 直接继承上表 CUB-only Selector 的最优 CUB policy。

| N | 理论选择策略 | Backend | 理论运行时间 (ms) | Speedup vs CUB Default | 归一化时间比 |
|---:|---|:---:|---:|---:|---:|
| 256 | CPU Serial Reduction | CPU | 0.000123720 | **33.107014×** | 0.030205× |
| 1,024 | CPU Serial Reduction | CPU | 0.000585580 | **8.743468×** | 0.114371× |
| 4,096 | CPU Serial Reduction | CPU | 0.002900000 | **1.765517×** | 0.566406× |
| 16,384 | CUB Default | GPU | 0.008192000 | **1.000000×** | 1.000000× |
| 65,536 | Per-N Tuned CUB | GPU | 0.008085489 | **1.013173×** | 0.986998× |
| 262,144 | Workload-Aware Tuned CUB | GPU | 0.014010069 | **1.023264×** | 0.977265× |
| 1,048,576 | Best Single Tuned CUB | GPU | 0.030870901 | **1.028282×** | 0.972496× |
| 4,194,304 | Per-N Tuned CUB | GPU | 0.095666875 | **1.059677×** | 0.943684× |
| 16,777,216 | Best Single Tuned CUB | GPU | 0.365298875 | **1.014753×** | 0.985462× |
| 67,108,864 | Per-N Tuned CUB | GPU | 1.155981591 | **1.016044×** | 0.984209× |
| 268,435,456 | Pass-Aware Per-N Tuned CUB | GPU | 4.282067560 | **1.026854×** | 0.973849× |
| **Integrated (Core-11 Equal-Weight GM)** | **BA-Selector** | **CPU + GPU** | **—** | **1.791811×** | **0.558095×** |

**统一综合结果：BA-Selector = 1.791811×，即相对 CUB Default 综合提升 79.18%。**

---

## 4. Integrated 结果汇总

| 理论方案 | 公平综合加速比（Core-11 等权 GM） | 综合提升 | 公平综合归一化时间 |
|---|---:|---:|---:|
| CUB-only Selector | **1.039575×** | **+3.96%** | **0.961931× Default** |
| BA-Selector | **1.791811×** | **+79.18%** | **0.558095× Default** |

---

## 5. 与 CUB-Family 的一致性

- `CUB-Family.md` 中的 **CUB-only Selector = CUB-PA = 1.039575×**。
- 本文件中的 **CUB-only Selector = 1.039575×**，逐 N policy、运行时间和 speedup 与 CUB-Family 完全一致。
- BA-Selector 仅在前三个 tiny-N 将 CUB 分支替换为 CPU Serial；其余 8 个 GPU workload 与 CUB-only Selector 完全相同。
- 因此 BA-Selector 的统一 Integrated GM 为 **1.791811×（+79.18%）**。

## 6. 数据口径说明

- `N=262144`：统一使用 B/index7 supporting direct comparator 的 `1.023264089339949×`；旧 `1.076923×` 是 selector runtime/derived winner，**NOT DIRECT**。
- `N=1048576`：统一使用 CUB-SG direct `1.028282218815035×`。
- `N=268435456`：统一使用 B/index10 Pass-Aware direct `1.026853501097165×`。
- BA 的 CPU/GPU 语义保持不变：CPU host-resident、GPU device-resident，H2D/D2H transfer excluded。