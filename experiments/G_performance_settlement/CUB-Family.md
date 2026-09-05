# CUB 算法族性能对比表

## 1. 计算口径

本表比较以下 CUB 算法族：

- **CUB Default**：CUB 默认策略。
- **CUB-Off**：Official-Space Tuned CUB；这里采用已确认的 **Official fixed leader**，不是 B/index2 的 diagnostic per-N Oracle。
- **CUB-SG**：Best Single Global Tuned CUB；11 个 N 始终使用同一条固定全局策略。
- **CUB-WA**：Workload-Aware Tuned CUB（原 CUB-ExN，现正式更名为 **CUB-WA**）；每个 N 从已确认的非 Pass-Aware direct policy 中选择最佳策略。
- **CUB-PA**：Pass-Aware Workload-Aware Tuned CUB；在 CUB-WA 基础上允许 multi-tile / single-tile 使用不同 policy。
- **CUB-only Selector**：在全部已确认 CUB policy/family 中逐 N 选择最快 direct policy。当前 confirmed evidence 下，它与理论 CUB-PA 完全相同。

### 1.1 理论运行时间

不同历史实验 batch 的绝对运行时间不能直接横向拼接。因此每条算法族只使用其 source 内可靠的 direct speedup，并统一投影到 F/index3 冻结的 CUB Default Core-11 时间曲线：

```text
T_theory(family, N) = T_frozen_CUB_Default(N) / Speedup_direct(family, N)
```

这样所有算法族的理论运行时间都位于同一条基准时间尺度上。

### 1.2 Integrated 公平综合加速比

Core-11 的 11 个 workload 在项目定义中等权，因此 Integrated 不使用“11 个绝对毫秒直接相加”的方式，而使用每个 N 相对 CUB Default speedup 的**等权几何平均（GM）**：

```text
S_i = T_Default(i) / T_Family(i)

Integrated Speedup
= GM(S_1, S_2, ..., S_11)
= (S_1 × S_2 × ... × S_11)^(1/11)
```

对应的公平综合归一化时间为：

```text
Integrated Normalized Time = 1 / Integrated Speedup
```

这种方法保证每个 N 对综合结果贡献同等权重，不会让 `N=2^28` 因绝对耗时最大而淹没 tiny/medium workload 的真实优化，也不会像算术平均 speedup 那样让某个单点的大收益过度主导结果。

---

## 2. 理论运行时间对比（ms）

| N | CUB Default | CUB-Off | CUB-SG | CUB-WA | CUB-PA | CUB-only Selector |
|---:|---:|---:|---:|---:|---:|---:|
| 256 | 0.004096000 | 0.004096000 | 0.004148353 | 0.004096000 | 0.004096000 | 0.004096000 |
| 1,024 | 0.005120000 | 0.004096000 | 0.004097425 | 0.004096000 | 0.004096000 | 0.004096000 |
| 4,096 | 0.005120000 | 0.005120000 | 0.005120000 | 0.004994617 | 0.004994617 | 0.004994617 |
| 16,384 | 0.008192000 | 0.008192000 | 0.008192000 | 0.008192000 | 0.008192000 | 0.008192000 |
| 65,536 | 0.008192000 | 0.008192000 | 0.008192000 | 0.008085489 | 0.008085489 | 0.008085489 |
| 262,144 | 0.014336000 | 0.014336000 | 0.014226523 | 0.014010069 | 0.014010069 | 0.014010069 |
| 1,048,576 | 0.031743999 | 0.031743999 | 0.030870901 | 0.030870901 | 0.030870901 | 0.030870901 |
| 4,194,304 | 0.101375997 | 0.101891909 | 0.101079979 | 0.095666875 | 0.095666875 | 0.095666875 |
| 16,777,216 | 0.370687980 | 0.370687980 | 0.370783740 | 0.365298875 | 0.365298875 | 0.365298875 |
| 67,108,864 | 1.174528035 | 1.173761060 | 1.210374636 | 1.155981591 | 1.155981591 | 1.155981591 |
| 268,435,456 | 4.397056065 | 4.395573845 | 4.368757833 | 4.329944256 | 4.282067560 | 4.282067560 |

> 注：`Integrated` 不在此表中以毫秒相加表示，因为那会重新引入大 N 支配问题。公平综合“时间”使用第 4 节的 **Integrated Normalized Time**。

---

## 3. 相对 CUB Default 的逐 N 加速比

| N | CUB Default | CUB-Off | CUB-SG | CUB-WA | CUB-PA | CUB-only Selector |
|---:|---:|---:|---:|---:|---:|---:|
| 256 | 1.000000× | 1.000000× | 0.987380× | 1.000000× | 1.000000× | 1.000000× |
| 1,024 | 1.000000× | 1.250000× | 1.249565× | 1.250000× | 1.250000× | 1.250000× |
| 4,096 | 1.000000× | 1.000000× | 1.000000× | 1.025104× | 1.025104× | 1.025104× |
| 16,384 | 1.000000× | 1.000000× | 1.000000× | 1.000000× | 1.000000× | 1.000000× |
| 65,536 | 1.000000× | 1.000000× | 1.000000× | 1.013173× | 1.013173× | 1.013173× |
| 262,144 | 1.000000× | 1.000000× | 1.007695× | 1.023264× | 1.023264× | 1.023264× |
| 1,048,576 | 1.000000× | 1.000000× | 1.028282× | 1.028282× | 1.028282× | 1.028282× |
| 4,194,304 | 1.000000× | 0.994937× | 1.002929× | 1.059677× | 1.059677× | 1.059677× |
| 16,777,216 | 1.000000× | 1.000000× | 0.999742× | 1.014753× | 1.014753× | 1.014753× |
| 67,108,864 | 1.000000× | 1.000653× | 0.970384× | 1.016044× | 1.016044× | 1.016044× |
| 268,435,456 | 1.000000× | 1.000337× | 1.006477× | 1.015499× | 1.026854× | 1.026854× |
| **Integrated (Core-11 Equal-Weight GM)** | **1.000000×** | **1.020114×** | **1.020638×** | **1.038525×** | **1.039575×** | **1.039575×** |

---

## 4. CUB 算法族 Integrated 汇总

| 算法族 | Integrated Speedup vs CUB Default | 综合提升 | Integrated Normalized Time |
|---|---:|---:|---:|
| CUB Default | **1.000000×** | **+0.00%** | **1.000000× Default** |
| CUB-Off | **1.020114×** | **+2.01%** | **0.980283× Default** |
| CUB-SG | **1.020638×** | **+2.06%** | **0.979779× Default** |
| CUB-WA | **1.038525×** | **+3.85%** | **0.962904× Default** |
| CUB-PA | **1.039575×** | **+3.96%** | **0.961931× Default** |
| CUB-only Selector | **1.039575×** | **+3.96%** | **0.961931× Default** |

### 综合排名

1. **CUB-PA** — `1.039575×`
2. **CUB-only Selector** — `1.039575×`
3. **CUB-WA** — `1.038525×`
4. **CUB-SG** — `1.020638×`
5. **CUB-Off** — `1.020114×`
6. **CUB Default** — `1.000000×`

---

## 5. 关键解释

### 5.1 CUB-Off

- Official fixed leader 的 Integrated GM 为 **1.020114×（+2.01%）**。
- B/index2 另有 Official per-N Oracle，GM 更高，但它被明确标记为 diagnostic，并未作为 independently confirmed workload-aware branch，因此本正式算法族表不使用该 Oracle。

### 5.2 CUB-SG

- CUB-SG 的 Integrated GM 为 **1.020638×（+2.06%）**。
- 它是一条 policy 覆盖完整 Core-11，因此某些 N 会出现小幅 regression；这正体现了单一全局策略的折中。

### 5.3 CUB-WA

- CUB-WA 的 Integrated GM 为 **1.038525×（+3.85%）**。
- 它体现 workload-aware 的核心思想：不同 N 使用不同已确认 direct policy，不再要求一条全局 policy 通吃所有 workload。
- `N=262144` 使用的是 B/index7 direct comparator 的 `1.023264×`。此前最终 winner 表中的 `1.076923×` 来自 selector runtime / derived winner，属于 **NOT DIRECT**，本表明确排除。

### 5.4 CUB-PA

- CUB-PA 的 Integrated GM 为 **1.039575×（+3.96%）**。
- B/index10 中只有 `N=268435456` 确认了真正 `multi != single` 且成为 direct 最优的 Pass-Aware policy，因此 CUB-PA 相比 CUB-WA 只在该点进一步提升。

### 5.5 CUB-only Selector

- 当前 confirmed direct evidence 下，CUB-only Selector 与 CUB-PA 的 11 个选择完全相同，因此 Integrated GM 同为 **1.039575×（+3.96%）**。
- 这意味着在当前已确认 CUB policy family 中，理论 CUB-PA 已经达到 CUB-only selector 的 confirmed direct 上界。

---

## 6. 一句话结论

> 从统一的 CUB Default 出发，Official fixed tuning 与 Best Single Global 分别达到约 **+2.01%** 和 **+2.06%** 的 Core-11 等权综合收益；引入 workload-aware exact-N selection 后，CUB-WA 提升到 **+3.85%**；进一步允许 Pass-Aware multi/single policy 分离后，CUB-PA 达到 **+3.96%**，并与当前 confirmed-evidence 下的理论 CUB-only Selector 上界重合。

## 7. 数据口径备注

- 所有 per-N speedup 都来自对应 accepted/canonical source 内的 paired Default / direct policy。
- 不使用 selector runtime 作为理论 direct policy 性能。
- 跨实验的原始 ms 不直接比较；理论 ms 由 direct speedup 统一投影到最终冻结 CUB Default 曲线。
- B/index2 Official per-N Oracle 仅保留为 diagnostic，不进入 CUB-WA / CUB-PA / CUB-only Selector。
- `CUB-WA` 为原 `CUB-ExN` 的正式新名称，强调 Workload-Aware optimization。
