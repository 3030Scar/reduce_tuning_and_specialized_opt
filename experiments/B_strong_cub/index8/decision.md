# B_strong_cub/index8 decision.md

## 0. 本轮定位

本轮名称：

> **B_strong_cub/index8 — Final Evidence Consolidation + Reproducibility Closure + Headline Recovery**

本轮不再进行新的 CUB policy search。

当前已经拥有三个不同层面的正式正向证据：

1. `B/index5`：
   - `N=1024` frozen tuned policy：
     - direct 与真实 exact-N dispatch 均已 independent confirmation；
     - speedup = `1.250000× vs CUB Default`
     - 即 **+25.00% workload-specific improvement**
   - Fast-Track Best Single：
     - fresh Core-11 aggregate = `1.020638×`
     - 即 **+2.0638% suite-wide improvement**

2. `B/index7`：
   - Selector V2 fresh same-run Core-11:
     - `1.0144306990× vs Default`
     - 即 **+1.4431%**
   - 同轮：
     - Best Single = `1.0096832391× vs Default`
     - Selector V2 = `1.0047019300× vs Best Single`
     - 即 workload-aware selection 在该批次中进一步提供约 **+0.4702% incremental gain**

3. 当前 unresolved issue：
   - 同一个 Best Single policy：
     - B/index5：`+2.0638%`
     - B/index7：`+0.9683%`
   - 两者差异约 1.1 percentage points；
   - 该差异已经足以影响最终答辩中的核心 aggregate claim。

因此本轮最高优先级目标不是继续搜索，而是：

> **在最短时间内完成最终证据整合，解释/压缩跨实验漂移，并尽可能在严格同轮条件下重新获得已有 strong positive performance signal；同时建立一套不会错误抹除历史 confirmed positive evidence 的最终成果表达方式。**

---

# 1. 本轮必须回答的问题

本轮只回答以下问题：

1. B/index5 的 Best Single `+2.0638%` 与 B/index7 的 `+0.9683%` 差异，能否通过更稳定的 same-session environment control 明显缩小？
2. 在新的 tightly-controlled same-run 条件下：
   - Best Single vs Default 到底大约处于什么水平？
   - Selector V2 vs Default 到底大约处于什么水平？
   - Selector V2 vs Best Single 是否仍保持正向 incremental gain？
3. 已经 independent confirmed 的：
   - `N=1024 +25%`
   - `Best Single +2.0638%`
   是否仍应保留为正式 historical confirmed positive evidence？
4. 最终项目应该如何同时表达：
   - peak workload-specific gain；
   - best confirmed suite-wide tuning gain；
   - latest same-run workload-aware gain；
   - workload-aware incremental contribution；
   而不是将全部成果压缩成一个数字。
5. 当前 CUB optimization 是否已经拥有足够漂亮、可信、可答辩的正式成果，可以立即进入成果包装 / 下一优化层？

---

# 2. 本轮明确禁止

本轮禁止：

- 新 Official 1044 search；
- 新 Extended search；
- 新 Pass-Aware search；
- 新 per-N Wave search；
- 新 candidate generation；
- 新 Oracle mining；
- 根据本轮 final data 修改 Selector V2 policy map；
- 修改 Core-11；
- 修改 FP32 SUM V1 semantics；
- 修改 correctness tolerance；
- 针对某 implementation 单独缩小 timed region；
- post-hoc 删除不利 Core N 后重新命名为 Core-11；
- 从多个 final round 中只挑最快 round；
- 将同一 final data 同时用于重新选 policy 和 final claim；
- 隐藏 observed regression；
- 将 theoretical reconstruction 当作 measured final result。

本轮也不进入：

- Nsight Compute；
- External SOTA；
- Specialized Kernel。

这些由网页端 GPT 在本轮完成后另行决定。

---

# 3. Phase A — Final Evidence Ledger

首先不运行 GPU。

从 canonical evidence 自动生成：

```text
final_evidence_ledger.md
```

至少列出：

| Evidence | Result | Protocol | Status | Role |
|---|---:|---|---|---|
| B/index5 N=1024 direct | 1.250000× | final_cold_v3 | CONFIRMED | Peak workload-specific |
| B/index5 N=1024 dispatch | 1.250000× | final_cold_v3 | CONFIRMED | Deployable local gain |
| B/index5 Best Single Core-11 | 1.020638× | final_cold_v3 | CONFIRMED | Best confirmed global tuning |
| B/index5 selector Core-11 | 1.013947× | final_cold_v3 | CONFIRMED | Historical exact-N selector |
| B/index7 Best Single Core-11 | 1.009683× | same-run 9×100 | CONFIRMED | Latest same-run |
| B/index7 Selector V2 Core-11 | 1.014431× | same-run 9×100 | CONFIRMED | Latest workload-aware |
| B/index7 V2 / Best Single | 1.004702× | same-run 9×100 | CONFIRMED | Incremental dispatch value |

必须明确：

> **Later lower measurements do not retroactively delete earlier valid independently-confirmed measurements.**

若两个结果都满足各自 protocol、correctness、environment 与 provenance：

- 二者均保留；
- 标记为 cross-run variability / performance drift；
- 不允许把后一轮较低值自动解释为前一轮“无效”；
- 同样不允许只因为前一轮更高就删除后一轮较低值。

最终要区分：

```text
best confirmed observed result
latest same-run result
cross-run observed range
```

---

# 4. Phase B — Environment Stabilization Audit

当前核心疑点已经从 selector defect 转向：

> **cross-experiment device performance state / benchmark drift**

因此本轮在正式性能 run 前，优先把可控环境做到当前设备允许范围内最稳定。

必须确认并记录：

- AC power；
- manufacturer performance mode；
- MUX / dGPU mode；
- GPU background load；
- driver / CUDA / CCCL / NVBench；
- project commit；
- benchmark binary SHA-256；
- fan / thermal operating state；
- GPU clock / memory clock / power / temperature；
- P-state；
- throttle reason。

允许 Agent 使用当前机器已经支持、且对所有 implementation 完全一致的稳定化措施，例如：

- 更长的 thermal preconditioning；
- 固定高性能电源模式；
- 稳定 fan profile；
- 若平台真实支持且不会改变比较公平性，可锁定 GPU clocks；
- 若无法锁频，则继续使用 telemetry + anchor guard。

重要：

> 环境稳定化可以比历史 protocol 更积极，但必须对 Default、Best Single、Selector 完全相同。

不得对某一 implementation 使用不同 power/clock/fan 条件。

若采用新的稳定化配置：

```text
final_cold_v4_reproducibility
```

必须版本化记录，不能静默覆盖旧 protocol。

---

# 5. Phase C — Narrow Final Shootout

只比较三个已经冻结的 implementation：

```text
A. CUB Default
B. Frozen Best Single Global
C. Frozen Selector V2
```

不得改变 B 或 C 的逻辑 policy。

## 5.1 Core workload

仍使用完整：

```text
Core-11
```

同时把：

```text
N=1024
```

作为 headline workload 单独保留详细结果。

## 5.2 Protocol

为了控制时间，本轮采用：

```text
5 independent valid rounds minimum
100 cold/no_batch samples/state/round
randomized + interleaved
Core-11 × 3 implementations
Adaptive Thermal V2 or versioned stronger stabilization
anchor_guard_v1
FP32 SUM V1 correctness
```

若 5 round 后同时满足：

- Best Single vs Default direction stable；
- Selector V2 vs Default direction stable；
- Selector V2 vs Best Single direction stable；
- 无 environment invalid；
- 无 correctness issue；

则停止。

若 Best Single 的 aggregate 仍处于：

```text
approximately 1.00x ~ 1.02x
```

且跨 round 波动足以无法解释 B/index5 vs B/index7 discrepancy，则扩展到：

```text
9 valid rounds
```

只允许整个 frozen shootout 一起扩展，不得只增加最有利 implementation。

本轮最高上限：

```text
9 rounds
```

不得因结果不好无限追加 round。

---

# 6. Phase D — Cross-Run Drift Analysis

本轮必须直接比较：

```text
B/index5
B/index7
B/index8
```

重点对象只需：

```text
Best Single vs Default
Selector / Selector V2 vs Default
N=1024 tuned vs Default
```

至少报告：

### Best Single

```text
B/index5 GM
B/index7 GM
B/index8 GM
min
max
range
```

### Workload-Aware

```text
B/index5 selector GM
B/index7 V2 GM
B/index8 V2 GM
```

### N=1024

保留：

```text
B/index5 confirmed 1.250000x
```

并报告本轮相应 observed result。

分析目标不是证明某一轮“错了”，而是回答：

> **当前 laptop GPU 上，长期 measurement state 对 1–2% aggregate optimization claim 有多大影响？**

若 index8 重新接近 `~1.02×`：

正式结论可写：

> B/index7 的较低 Best Single result 更可能属于跨 run performance-state variation；Best Single 的 best confirmed independent evidence 仍约为 +2.06%。

若 index8 更接近 `~1.01×`：

正式结论应写：

> Best Single 在不同 independent batches 中观察到约 +1% 至 +2.1% 的 suite-wide improvement；+2.06% 是当前 best confirmed observed result，而约 +1% 是近期 repeated same-run level。

不得将任一情况描述成失败。

---

# 7. Phase E — Final Result Hierarchy

本轮最终交付不得再只给一个：

```text
Core-11 aggregate
```

作为整个项目成果。

必须采用多层结果表达。

## 7.1 Headline 1 — Peak Confirmed Workload-Specific Gain

优先展示：

```text
N=1024
+25.00% vs CUB Default
```

前提：

- 引用 B/index5 independent confirmed direct + dispatch evidence；
- 明确是 specific workload；
- 不写成所有 workload 都 +25%。

推荐最终表述：

> **Peak confirmed workload-specific CUB optimization: up to 25% speedup at N=1024 on RTX 4060 Laptop.**

---

## 7.2 Headline 2 — Best Confirmed Suite-Wide CUB Tuning

保留：

```text
B/index5 Best Single
+2.0638% Core-11 GM
```

除非发现其 canonical evidence / correctness / protocol 实际有 defect，否则不得因后一轮较低结果自动删除。

推荐：

> **Best independently confirmed single-policy Core-11 improvement observed: +2.06%.**

如果 index8 获得更高合法结果，则使用新的更高 confirmed result。

---

## 7.3 Headline 3 — Workload-Aware Runtime Dispatch

必须报告最新 frozen same-run：

```text
Selector V2 vs Default
Selector V2 vs Best Single
```

B/index7 已经提供：

```text
+1.4431% vs Default
+0.4702% vs same-run Best Single
```

若 index8 更高，则 headline 更新为 index8。

推荐叙事：

> workload-aware dispatch 在同一运行批次中进一步优于统一 Best Single，证明 per-workload policy selection 本身具有额外价值。

---

## 7.4 Headline 4 — Method Contribution

最终必须突出：

```text
Official / Extended CUB tuning
→ Best Single
→ per-workload candidate mining
→ exact-N runtime dispatch
→ selector parity audit
→ reproducibility closure
```

最终贡献不是一个单独 magic policy，而是一套：

> **Hardware/Workload-Aware Autotuning + Selection + Runtime Dispatch workflow**

---

# 8. 最终叙事原则

本轮 `summary.md` 必须使用积极、成果导向的结构。

推荐顺序：

1. **最强 confirmed result 是什么**
2. **peak workload-specific gain 是什么**
3. **best suite-wide tuning gain 是什么**
4. **workload-aware dispatch 增加了什么**
5. **跨 run variation 怎么解释**
6. **有哪些 observed regression**
7. **当前阶段是否可以收口**

禁止以：

```text
“某些 N regression”
“aggregate 不够大”
“dedicated policy 不稳定”
```

作为 summary 开头。

这些事实仍必须报告，但放在：

```text
Limitations / Variability
```

或 per-N table 中。

这不是隐藏 regression，而是避免让 secondary negative evidence 覆盖 primary positive contribution。

---

# 9. 项目文档更新

在本轮完成后，如果 evidence 支持，应把以下规则写入研究/评估文档：

## 9.1 Confirmed Evidence Persistence

> 一个满足当时冻结 protocol、correctness、environment validity 和 provenance 的 independent confirmed positive result，不会因为后来另一批次观测到更低收益而自动失效。

后续应该表达为：

```text
best confirmed observed
latest observed
observed cross-run range
```

而不是：

```text
new lower result -> delete old positive result
```

## 9.2 Result Hierarchy

最终项目成果必须同时允许：

```text
Peak Workload-Specific Gain
Best Confirmed Suite-Wide Gain
Latest Same-Run Gain
Incremental Dispatch Gain
```

不能强制所有成果压缩成唯一 aggregate。

## 9.3 Aggressive Evidence Presentation

在不修改事实的前提下：

- summary 优先展示最大 confirmed optimization；
- local optimization 按 local optimization 正式报告；
- suite aggregate 按 suite aggregate 报告；
- regression 不隐藏，但不作为成果叙事的主标题；
- historical positive evidence 和 latest result 并列，不做无依据的 retroactive invalidation。

---

# 10. 本轮交付

网页端 compact handoff 只需要：

```text
summary.md
metrics.json
final_evidence_ledger.md
final_shootout_table.md
```

可选：

```text
cross_run_variability_table.md
```

大量：

- raw NVBench；
- telemetry；
- binary hashes；
- logs；
- invalid attempts；
- environment snapshots；

全部留在 canonical evidence，不塞入网页端上下文。

---

# 11. summary.md 必须直接回答

第一屏必须直接给出：

```text
1. Peak confirmed workload-specific speedup？
2. Best confirmed Core-11 tuning speedup？
3. Latest index8 Best Single vs Default？
4. Latest index8 Selector V2 vs Default？
5. Latest index8 Selector V2 vs Best Single？
6. B/index5 / index7 / index8 的 Best Single 差异有多大？
7. 是否发现真实 benchmark/provenance defect？
8. 当前最终推荐用于答辩的三条 headline 是什么？
9. 当前 CUB optimization 是否可以正式收口？
```

不要让网页端 GPT 从大量统计表里自己挖结论。

---

# 12. Success Criteria

本轮 `PASS` 要求：

1. 不新增任何 policy search；
2. historical canonical evidence 全部复核 provenance；
3. B/index5 `+25%`、`+2.0638%` 的 status 被明确核验；
4. 完成新的 frozen same-run shootout；
5. 至少 5 valid rounds，必要时扩至 9；
6. Default / Best Single / Selector 使用完全相同环境和 measurement semantics；
7. correctness unresolved failure = 0；
8. CCCL pinned / clean；
9. raw evidence append-only；
10. 给出 cross-run variability 解释；
11. 最终明确生成至少三条正式可用于答辩的 positive headline；
12. 不把后续较低 measurement 自动用于删除历史 valid confirmed positive result。

---

# 13. Stop Rule

完成本轮后立即停止。

不得自动：

- 再搜索 CUB policy；
- 进入 NCU；
- 调研 SOTA；
- 实现 Specialized Kernel；
- 自动制作最终 PPT。

网页端 GPT 根据本轮 evidence 再决定。

本轮理想结束状态应是：

> **CUB optimization 已形成足够清楚且成果导向的最终证据包：最高 workload-specific improvement、最佳 confirmed suite-wide tuning improvement、runtime workload-aware dispatch improvement 以及跨 run variability 均已被分别量化。**

若达到这一状态：

> **CUB tuning / dispatch 阶段正式关闭，不再继续消耗时间在边际 policy search 上。**