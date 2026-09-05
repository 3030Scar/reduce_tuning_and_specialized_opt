# C_weak_regime/index6 — Final Workload-Aware Weak-Regime Refresh

## 0. 本轮定位

本轮名称：

> **C_weak_regime/index6 — Final Workload-Aware Weak-Regime Refresh + D-Stage Target Selection**

本轮不是重新执行旧 Stage C，也不是重新开始 CUB policy tuning。

B_strong_cub/index8 已完成当前 CUB tuning / workload-aware dispatch 的最终证据收口。当前正式 CUB baseline 层级为：

```text
CUB Default
Best Single Global
Frozen Selector V2 / Workload-Aware Tuned CUB
```

其中当前正式证据包括：

```text
Peak confirmed workload-specific:
N=1024 up to 1.250000x vs Default

Best independently confirmed Best Single Core-11:
1.020638x vs Default

Latest B/index8 same-run:
Best Single / Default = 1.004525x
Selector V2 / Default = 1.009147x
Selector V2 / Best Single = 1.004602x
```

旧 `C_weak_regime/index1–index5` 已经在 historical global-policy objective 下完成：

```text
weak-regime audit
Oracle verification
contiguous-range dispatch recovery
runtime dispatch validation
alignment fallback
```

并最终得到：

```text
PRIMARY_V1_NO_ACTIONABLE_WEAK_REGIME
```

但该结论产生时，最终 frozen workload-aware Selector V2 尚未完成。

因此本轮只回答一个新的、明确的问题：

> **以 B/index8 最终 Frozen Selector V2 作为当前 Primary FP32 SUM V1 的最强 deployable CUB baseline 后，现有 Core-11 与 retained diagnostic evidence 中，是否还存在值得进入 Nsight Compute / D_profile_sota 的明确 workload target？**

本轮是 Stage B 与 Stage D 之间的轻量 bridge。

---

# 1. 本轮必须回答的问题

本轮必须明确回答：

1. B/index8 Frozen Selector V2 在 Core-11 的哪些 N 上仍然表现出：
   - 相对 Default 的稳定 regression；
   - 高 round-to-round instability；
   - tuning / dispatch 后仍未解决的异常；
   - 或其他具有 profiling 价值的性能现象？

2. 旧 C/index1–index5 中的：
   - `N=2^20`
   - transition probes
   - alignment probes
   - large-N anomalies
   是否在最终 Selector V2 baseline 下仍有研究价值？

3. 是否存在至少一个 workload 可以合理定义为：

```text
PROFILING_TARGET_CANDIDATE
```

其依据必须来自当前 retained evidence 或极少量 targeted confirmation，而不是重新搜索 policy。

4. 如果有多个 target，最多选出：

```text
1 primary target
+ 最多 2 secondary targets
```

供下一阶段 Nsight Compute 使用。

5. 如果没有任何 target 足够有价值，必须明确关闭：

```text
PRIMARY_V1_FINAL_NO_ACTIONABLE_PROFILING_TARGET
```

不得为了进入 D 阶段而人为制造 weak regime。

---

# 2. 本轮最高原则

本轮优先：

```text
reuse retained evidence
→ derived cross-stage analysis
→ only minimal targeted confirmation if necessary
```

不得重新进行大规模 GPU sweep。

本轮目标不是证明 Selector V2 失败。

正确研究问题是：

> **在 policy-level tuning + workload-aware dispatch 已经完成以后，还剩下什么值得结构性解释？**

即使某个 workload：

```text
Selector V2 ≈ Default
```

也不自动属于 weak regime。

只有存在值得 profiling 的实际性能现象，才能进入 D。

---

# 3. 明确禁止

本轮禁止：

- 新 Official 1044 search；
- 新 Extended search；
- 新 Pass-Aware search；
- 新 per-N candidate generation；
- 修改 B/index7 Frozen Selector V2 policy map；
- 根据本轮结果重新选择 Selector policy；
- 修改 Core-11；
- 修改 Primary FP32 SUM V1 semantics；
- 修改 correctness tolerance；
- 扩大 alignment offset；
- 新 datatype/operator；
- 新 External SOTA；
- Nsight Compute；
- Specialized Kernel；
- 修改 `third_party/cccl`；
- post-hoc 删除不利 N；
- 为制造 profiling target 设置新的任意 material threshold；
- 把 timer noise / batch drift 直接包装为 structural weakness。

本轮只负责：

```text
target discovery / target qualification
```

真正 profiling 留给 D。

---

# 4. Phase A — Cross-Stage Evidence Reconstruction

首先不运行 GPU。

自动读取并核验 canonical evidence，至少包括：

```text
B_strong_cub/index5
B_strong_cub/index7
B_strong_cub/index8

C_weak_regime/index1
C_weak_regime/index2
C_weak_regime/index3
C_weak_regime/index4
C_weak_regime/index5
```

必须重点读取：

```text
B/index8 final per-N shootout
B/index8 round-level stability
B/index7 frozen Selector V2 map
B/index5 confirmed N=1024 evidence

C/index1 diagnostic matrix
C/index2 Oracle verification
C/index4 transition probe evidence
C/index5 alignment evidence
```

不得仅使用 compact summary 中的人类描述。

需要从 canonical data 自动生成：

```text
final_weak_regime_matrix.md
```

---

# 5. Phase B — Final Selector V2 Residual Analysis

对 Core-11 每个 N 形成统一表：

| N | Selector V2 / Default | Selector V2 / Best Single | Round Stability | Historical C Evidence | Current Interpretation |
|---:|---:|---:|---|---|---|

至少关注：

```text
N=2^8
2^10
2^12
2^14
2^16
2^18
2^20
2^22
2^24
2^26
2^28
```

不得只看 aggregate GM。

---

# 6. Residual Phenomenon 分类

每个 N 必须分类为以下之一：

```text
OPTIMIZED
DEFAULT_EQUIVALENT
NOISY_OR_UNSTABLE
POLICY_RESIDUAL
POSSIBLE_STRUCTURAL_TARGET
LOW_PRIORITY
```

含义：

## 6.1 OPTIMIZED

Selector V2 相对 Default 有明确正向结果。

这类 N 是 tuning / dispatch 成功案例，不进入 profiling 优先队列。

## 6.2 DEFAULT_EQUIVALENT

最终 Selector 使用 Default 或结果与 Default 基本等价。

仅仅“没有提升”不构成 weakness。

## 6.3 NOISY_OR_UNSTABLE

不同 round / batch 的表现方向明显变化。

如果现象无法与 measurement instability 区分，则不能直接进入 structural profiling。

## 6.4 POLICY_RESIDUAL

当前 Selector V2 仍出现负向现象，但 historical evidence 表明其他 CUB policy 曾经能够明显改善该 N。

这说明仍更像 policy-selection / reproducibility 问题，而不是 structural target。

## 6.5 POSSIBLE_STRUCTURAL_TARGET

只有当：

```text
最终 workload-aware CUB 已经使用当前冻结 best choice
+
历史 CUB policy evidence 没有明显解决该现象
+
performance anomaly 有实际量级或稳定性
+
现有证据无法简单归因于 timer / batch drift
```

才允许进入该分类。

## 6.6 LOW_PRIORITY

即使存在微小负向值，但量级、稳定性或研究价值不足以值得消耗 D-stage 时间。

---

# 7. 必须重点复查的 Case

## 7.1 N=65536

B/index8 Selector V2 / Default 大约：

```text
0.9753x
```

即约：

```text
-2.47%
```

必须检查：

- 该负向结果来自哪几个 round；
- 是否存在明显离群 batch；
- historical C / B evidence 中是否曾有其他 policy 在该 N 明显优于 Default；
- 当前 V2 为什么最终 fallback / select 当前 branch；
- 是否更像 cross-run variation；
- 是否值得 targeted confirmation。

不得因单个 aggregate ratio 自动称 structural weakness。

---

## 7.2 N=4194304

B/index8 Selector V2 / Default 大约：

```text
0.9907x
```

即约：

```text
-0.93%
```

重点判断：

- 是否稳定；
- 是否已超过当前实际 batch variability 的解释范围；
- 是否存在 historical positive CUB policy；
- 是否有任何 profiling 价值。

默认优先级低于 N=65536，除非 retained evidence 显示结构性迹象更强。

---

## 7.3 N=16777216

B/index8：

```text
Best Single / Default ≈ 0.9858x
Selector V2 / Default ≈ 0.9999x
Selector V2 / Best Single ≈ 1.0143x
```

这是 workload-aware dispatch 成功救回 Best Single regression 的典型 case。

本轮应优先将其作为：

```text
positive dispatch evidence
```

而非 weak regime。

但可以作为下一阶段 profiler 的 positive control candidate。

---

## 7.4 N=67108864

B/index8：

```text
Best Single / Default ≈ 0.9852x
Selector V2 / Default ≈ 1.00085x
Selector V2 / Best Single ≈ 1.01588x
```

同样优先作为：

```text
workload-aware recovery evidence
```

可考虑作为未来 NCU positive control：

```text
same workload
global policy bad
per-N policy recovers
```

用于解释 policy mismatch。

它不是默认 structural target。

---

## 7.5 N=1024

保留 B/index5：

```text
+25.00% peak confirmed workload-specific
```

与 B/index8：

```text
Selector V2 batch average ≈ +13.2%
```

本轮不再确认性能 claim。

它应作为下一阶段可能的：

```text
strong positive optimization control
```

如果 D 阶段需要对比“tuning 成功 case vs weak case”，N=1024 是优先 positive control。

---

## 7.6 Historical N=2^20

必须明确结合：

```text
C/index1
C/index2
B/index7
B/index8
```

重新判断。

历史结论：

```text
ORACLE_CONFLICT_UNRESOLVED
```

因此不能因为旧 Stage C 曾关注它，就机械重新设为 primary target。

如果最终 Selector V2 也没有提供新的异常证据：

```text
downgrade to historical diagnostic only
```

---

# 8. Phase C — Target Ranking

根据 Phase A/B，生成：

```text
profiling_target_ranking.md
```

最多列 5 个候选，并给出：

| Rank | Workload | Why Interesting | Why Not Yet Structural | Confirmation Needed? |
|---:|---|---|---|---|

推荐评分维度：

```text
Residual performance magnitude
Cross-round persistence
Cross-run consistency
Policy resistance
Existing diagnostic richness
Expected profiling interpretability
Potential specialization value
```

评分只能帮助排序。

不得因为评分高就绕过 evidence validity。

---

# 9. Phase D — Minimal Targeted Confirmation

只有当 retained evidence 无法区分：

```text
real residual phenomenon
vs
cross-run measurement variation
```

时，才允许运行 targeted GPU confirmation。

最多：

```text
2 Core N
```

不得重新跑完整 Core-11。

每个 selected N：

```text
CUB Default
Frozen Best Single
Frozen Selector V2
```

不得新 policy。

协议：

```text
100 cold/no_batch samples/state
randomized + interleaved
minimum 5 valid rounds
maximum 9 valid rounds only if direction remains ambiguous
Adaptive Thermal V2
anchor_guard_v1
FP32 SUM V1 correctness
same frozen binaries / hashes where possible
```

必须整组扩展 implementation，不得只扩对结论有利的一方。

如果 Phase A/B 已足够给出 target，则跳过 GPU confirmation。

---

# 10. Profiling Target Gate

本轮不设置新的固定百分比门槛。

Primary target 应综合满足：

1. correctness valid；
2. environment valid；
3. Frozen Selector V2 仍存在值得解释的现象；
4. 现象不只是 Best Single regression，因为 Selector 已经负责纠正 policy mismatch；
5. historical retained CUB candidates 没有明显说明“换个 policy 就解决”；
6. round-level evidence 不只是单次异常；
7. 有合理可能从 NCU 获得可解释机制；
8. 有潜力进一步形成 specialized optimization hypothesis。

最终最多输出：

```text
1 PRIMARY_PROFILING_TARGET
2 SECONDARY_PROFILING_TARGET
```

---

# 11. 如果没有 Target

如果所有异常最终属于：

```text
noise
cross-run drift
policy-sensitive
too-small-to-prioritize
already recovered by Selector V2
```

则必须正式输出：

```text
PRIMARY_V1_FINAL_NO_ACTIONABLE_PROFILING_TARGET
```

此时不要自动进入 D。

summary 中应明确建议网页端 GPT 在以下方向中重新决策：

```text
A. 收口 Primary V1，进入 final validation / presentation
B. Versioned workload semantic extension
   - alignment
   - datatype
   - operator
   - tail / irregular workload
C. 主动进入 exploratory profiling，仅作为机制研究，不宣称 weak-regime driven
```

本轮不得自行选择。

---

# 12. 如果找到 Target

如果找到 primary target：

正式 outcome：

```text
D_PROFILE_TARGET_READY
```

并输出：

```text
Primary target:
Workload definition
Current Selector branch/policy
Default latency/performance
Selector latency/performance
Historical CUB policy evidence
Why policy mismatch is insufficient explanation
Why NCU may be informative
Recommended positive control
Recommended negative/neutral control
```

下一轮网页端 GPT 再决定是否正式进入：

```text
D_profile_sota/index1
```

本轮不得直接运行 NCU。

---

# 13. 对 D 阶段的预备建议

如果 `D_PROFILE_TARGET_READY`，本轮可以在 summary 中建议 D 阶段的 case 组成，但不能执行：

```text
Primary residual target
+
N=1024 strong positive tuning control
+
one policy-mismatch recovery control
  e.g. N=2^24 or 2^26 depending retained evidence
```

目的：

让后续 NCU 不只是看“慢的一个点”，还能够比较：

```text
为什么 tuning 在 A 上非常成功
为什么 workload-aware dispatch 在 B 上能修复 global policy
为什么 C 上仍可能存在 residual weakness
```

这样 profiling 更容易形成可答辩的机制故事。

---

# 14. 项目文档更新

本轮结束后仅在 evidence 支持时更新 docs。

至少应记录：

## 14.1 Stage C 新定位

旧 C/index1–index5：

```text
historical global-policy / structural-gate Stage C
```

C/index6：

```text
final workload-aware residual refresh
```

两者不得混写。

## 14.2 Final Strong CUB Baseline

后续所有 profiling / SOTA / specialized 分析的 CUB baseline 应优先使用：

```text
Frozen Workload-Aware Selector V2
```

Best Single Global 保留为辅助 comparator。

## 14.3 D-stage Authorization Rule

不得仅因为项目目录存在：

```text
D_profile_sota/
```

就自动进入。

只有：

```text
D_PROFILE_TARGET_READY
```

或网页端 GPT 显式改变研究目标时才可执行。

---

# 15. Compact Handoff

网页端只交付：

```text
summary.md
metrics.json
final_weak_regime_matrix.md
profiling_target_ranking.md
```

如果进行了 targeted confirmation，可附：

```text
target_confirmation_table.md
```

不要复制：

- raw NVBench；
- telemetry；
- full logs；
- binary artifacts；
- profiler placeholders；
- historical C matrix 全量副本。

这些留在 canonical evidence。

---

# 16. summary.md 第一屏必须直接回答

必须首先回答：

```text
1. Final Selector V2 后是否存在 actionable weak regime？
2. Primary profiling target 是什么？
3. Secondary targets 是什么？
4. 为什么它值得进入 NCU？
5. 是否仍可能只是 policy mismatch？
6. 是否需要 targeted confirmation？如果做了，结果是什么？
7. N=65536 如何解释？
8. historical N=2^20 是否仍值得研究？
9. N=1024 是否保留为 positive control？
10. 是否推荐进入 D_profile_sota？
```

不要让网页端 GPT 从表格中自己挖答案。

---

# 17. metrics.json 最低字段

至少包含：

```json
{
  "status": "...",
  "stage": "C_weak_regime/index6",
  "analysis_only_initially": true,
  "new_policy_search_count": 0,
  "core11": {},
  "candidate_targets": [],
  "primary_target": null,
  "secondary_targets": [],
  "targeted_confirmation_executed": false,
  "historical_two_p20_status": "...",
  "n65536_status": "...",
  "n1024_role": "positive_control",
  "recommended_next_stage": "...",
  "correctness": {},
  "environment_validity": {}
}
```

---

# 18. Success Criteria

本轮 `PASS` 要求：

1. 不新增任何 CUB policy search；
2. 不改 Frozen Selector V2；
3. 复核 B/index5/index7/index8 与 C/index1–index5 canonical evidence；
4. 完成 Core-11 final residual matrix；
5. 对所有 residual anomaly 给出明确分类；
6. 明确重新判断 `N=65536`；
7. 明确重新判断 historical `N=2^20`；
8. 明确保留 N=1024 的 positive-control 角色；
9. targeted confirmation 最多 2 个 N；
10. correctness unresolved failure = 0；
11. 若无 profiling target，明确 negative closure；
12. 若有 target，最多选 1 primary + 2 secondary；
13. 不运行 Nsight Compute；
14. 不调研 External SOTA；
15. 不实现 Specialized Kernel；
16. 最终明确是否推荐进入 D_profile_sota。

---

# 19. Stop Rule

完成本轮后立即停止。

不得自动：

- 创建 D/index1；
- 运行 Nsight Compute；
- 搜论文；
- 拉 external implementation；
- 写 specialized kernel；
- 重开 CUB tuning；
- 扩展 workload semantic。

最终只允许以下两种主要 outcome：

```text
D_PROFILE_TARGET_READY
```

或：

```text
PRIMARY_V1_FINAL_NO_ACTIONABLE_PROFILING_TARGET
```

网页端 GPT 根据结果再做下一轮研究决策。

---

# 20. 本轮理想结束状态

本轮不是为了强行制造新的性能问题。

理想状态是用极低成本完成以下连接：

```text
Final Workload-Aware CUB
        ↓
Residual Performance Audit
        ↓
明确一个值得解释的 workload
        ↓
D_profile_sota
```

如果确实没有这样的 workload，也应果断停止：

```text
Final Workload-Aware CUB
        ↓
No actionable residual
        ↓
Primary V1 negative structural closure
```

这样无论结果是哪一种，Stage B → Stage C → Stage D 的研究逻辑都完整、可解释、可答辩。