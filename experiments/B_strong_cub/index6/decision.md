# B_strong_cub/index6 — Aggressive Per-N Optimization & Final Workload-Aware CUB Recovery

## 0. 本轮性质

本轮不是成果整理轮，也不是进入 NCU / External SOTA / Specialized Kernel 的轮次。

本轮正式继续：

> **Device/Workload-Specific CUB Optimization**

核心目标只有一个：

> **针对当前 RTX 4060 Laptop + Frozen Core-11，对每一个 N 分别寻找它自己最好的 CUB policy，并通过 exact-N runtime dispatch 把各自的局部最佳结果同时收下来。**

本轮必须纠正此前实验中过度保守的研究习惯。

此前多轮实验存在以下问题：

- 过度关注 Best Single Global；
- 某 policy 在其他 N 上表现不好，就降低其价值；
- 因 global aggregate 不够好而忽略 per-N winner；
- 使用过强的统一 regression gate；
- 使用 material gain 门槛过滤真实的小幅收益；
- discovery positive 经常因为重复加码确认而被回退；
- 曾出现未经预注册的 `7/9` gate，直接误杀后来被确认约 `1.25×` 的 N=1024 winner；
- exact per-N optimization 曾被粗粒度 contiguous-range dispatch 的失败错误影响研究方向；
- 多个可能存在收益的 N 没有得到足够充分的独立 per-N 搜索。

这些做法不得继续影响当前研究。

---

# 1. Phase 0 — 先修改项目文档，再开始实验

实验开始前，Codex 必须首先修改项目知识源。

至少检查：

```text
docs/研究方向.md
docs/GPU_Reduce_统一评估框架设计思路.md
docs/GPU_Reduce_工程框架设计.md
docs/GPU_Reduce_多阶段实验与决策工作流.md
AGENTS.md
README.md（若包含研究规则）
docs/ 下其他可能包含旧实验 gate 的 Markdown
```

必须全文搜索并审计可能与当前目标冲突的内容，包括但不限于：

```text
Best Single Global
global winner
global score
regression guardrail
no regression
material gain
material slowdown
3%
5%
7/9
4/5
contiguous range
Fast-Track
Default fallback
weak regime
stop tuning
tuning closed
oracle
dispatch
selector
per-N
per-workload
```

## 1.1 必须写死的最高优先级 Dispatch 原则

以下思想必须作为项目当前最高优先级规则，明确写入研究方向、统一评估框架、工程框架和 Agent 约束中：

> **Workload-Aware Dispatch 的目标不是寻找一条能够覆盖所有 N 的统一 policy。**

> **每个 N 都是独立的优化问题。**

> **如果某个 N 有经过有效 benchmark 验证、性能高于 CUB Default 的 tuned policy，则该 N 使用自己的 tuned winner。**

> **如果该 N 搜索到的所有 tuned policy 都不如 CUB Default，则该 N 使用 CUB Default。**

> **如果 Best Single Global Policy 在该 N 上优于 Default，且没有更快的专用 per-N policy，则该 N 可以直接使用 Best Single Global Policy。**

> **最终 selector 应对每个 N 在 Default、Best Single Global、历史 retained candidate、新 per-N tuned candidate 中选择该 N 自己最快的有效实现。**

> **某个 policy 在其他 N 上 regression，不得影响它在当前 N 上作为 winner。**

> **某个 policy 的全局 GM 很差，也不得影响它在某个特定 N 上作为 winner。**

> **一个只对一个 N 有价值的 policy，仍然是完全有效的 optimization result。**

> **未知 N、未搜索 N、未验证 N 才 fallback 到 CUB Default。**

当前 Primary V1：

```text
WorkloadKey = exact N
```

最终逻辑必须等价于：

```text
for each known Core N:
    SelectedPolicy(N)
        = fastest valid policy observed and independently confirmed at this N

    if no tuned policy beats Default:
        SelectedPolicy(N) = Default

for unknown N:
    SelectedPolicy(N) = Default
```

---

# 2. 必须写入文档的“激进优化”原则

项目当前是短周期 GPU Reduce 性能优化研究，不是为了最大程度避免任何实验风险而牺牲大量潜在优化机会。

必须在文档中加入新的最高优先级原则：

# Aggressive Optimization Principle

当前研究要求：

> **主动寻找性能空间，而不是主动寻找否定收益的理由。**

具体写死：

1. **激进搜索**
   - per-N 搜索应该主动扩展可能有收益的区域；
   - 不因为历史 global search 已完成就认为 per-N 已搜索充分；
   - 不因为旧 selector 失败就关闭 exact per-N tuning；
   - 不因为某个 policy 在其他 N 很差就停止研究它在当前 N 的价值。

2. **激进保留正收益**
   - `+0.2%`、`+0.5%`、`+1%`、`+2%`、`+10%` 都属于可以研究和保留的 optimization signal；
   - 禁止重新设置统一 `3% / 5%` 等收益门槛；
   - 收益大小影响“价值大小”，不影响“它是不是优化”。

3. **激进推进候选**
   - discovery 阶段只要出现可信 positive signal，就应进入 finalist；
   - 不得因为 global GM、其他 N regression 或旧历史标签而淘汰；
   - 搜索边界出现 positive trend 时，应继续沿该方向 probe；
   - 不得为了减少候选数量而把潜在 per-N winner 提前丢弃。

4. **减少重复验证**
   - search / discovery 只负责找到可能更快的 candidate；
   - 不应对每一个 discovery candidate 进行昂贵 final validation；
   - 只对每个 N 的少量 finalist 做最终确认；
   - 不得出现“确认 → 再确认 → 再新增 gate → 再回退 → 再重新确认”的循环。

5. **禁止事后增加新门槛**
   - 所有 candidate selection 和 final selection 规则必须在实验开始前确定；
   - 实验结束后不得临时加入 `7/9`、额外 percentage threshold、额外 global gate 等条件；
   - 若实验发现 protocol 设计本身有问题，应保留结果并交网页端 GPT 决策，不得自行用新的规则推翻结果。

6. **局部最佳优先**
   - 本项目追求的是：
     ```text
     best policy for each workload
     ```
     而不是：
     ```text
     one acceptable policy for every workload
     ```

7. **Default 是候选，不是目标**
   - Default 永远作为安全 baseline；
   - 但不得因为 Default 已很强就提前停止 search；
   - 只有在该 N 的 tuned candidates 最终确实没有超过 Default 时才选择 Default。

---

# 3. 项目文档冲突清理要求

Codex 必须检查所有当前有效规则，确保不存在任何会再次导致以下错误的现行条款：

```text
Policy A 在其他 N 慢
-> 所以 A 不能用于它擅长的 N
```

禁止。

```text
Policy A global GM 不够好
-> 所以不能作为 per-N winner
```

禁止。

```text
某 N 收益只有 +1%
-> 太小，不采用
```

禁止。

```text
Best Single Global 有某个 regression
-> 整条 policy 所有 N 都废弃
```

禁止用于 workload-aware selection。

正确处理：

```text
该 regression N 不使用它
其他获益 N 继续使用
```

```text
历史 contiguous-range selector 失败
-> exact per-N dispatch 没价值
```

禁止。

```text
历史 per-N Oracle 不是 global winner
-> 淘汰
```

禁止。

```text
没有 structural weak regime
-> 不继续 CUB per-N optimization
```

禁止。

旧历史实验记录可以保留。

但必须明确标记：

```text
HISTORICAL OBJECTIVE / HISTORICAL GATE
NOT APPLICABLE TO CURRENT PER-N PRIMARY OBJECTIVE
```

历史事实不能删除，但不能继续作为当前执行约束。

---

# 4. 当前冻结事实

## 4.1 Workload

继续冻结 Primary FP32 SUM V1：

```text
datatype = FP32
operator = SUM
device-resident input
device-resident scalar output
Core-11:
2^8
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

不得改变 workload semantic。

## 4.2 Correctness

继续保持：

```text
rtol = 1e-5
atol = 1e-4
correctness outside timed region
```

correctness failure 的 candidate 不得进入性能结论。

## 4.3 已确认 N=1024 winner

N=1024 已完成最终确认：

```text
speedup ≈ 1.25x vs Default
direct = FAST
dispatch = FAST
```

该 N 不再进行大规模重新搜索。

本轮 policy map 中：

```text
N=1024
-> frozen confirmed winner
```

除非本轮其他 retained candidate 明确已有比它更好的可信 evidence，否则不要浪费大量预算重新攻击 N=1024。

---

# 5. 当前必须重新优化的目标

重点：

```text
N = 2^8
N = 2^12
N = 2^14
N = 2^16
N = 2^18
N = 2^20
N = 2^22
N = 2^24
N = 2^26
N = 2^28
```

即除 `N=2^10` 外的剩余 10 个 Core workload。

每个 N 必须独立回答：

> **在我们目前已有 + 新允许的 CUB policy space 中，这个 N 能不能找到比 Default 更快的 policy？**

其次回答：

> **这个 N 最好的 policy 是否比 Best Single Global 在这个 N 上还快？**

---

# 6. Phase A — Retained Evidence Per-N Re-Mining

在跑任何新 benchmark 前，必须重新利用所有已有 canonical evidence。

至少包括：

```text
B/index2 Official 1044-space
B/index3 Extended / categorical evidence
B/index3 Pass-Aware evidence
C/index1 fixed-policy matrix
C/index2 Oracle evidence
C/index3 derived analysis
C/index4 targeted recovery search
B/index5 Best Single Global fresh evidence
```

对每个 N 独立重建 candidate ranking。

## 6.1 Candidate pool

每个 N 的候选集合必须至少包含：

```text
CUB Default
Best Single Global
Official-space per-N top candidates
Extended-space per-N top candidates
Pass-Aware candidates
historical FullObservedOracle candidate
C/index4 recovery candidates
所有在该 N 上出现过 positive signal 的 retained candidate
```

## 6.2 严禁使用 cross-N penalty

重新 ranking 时：

```text
score(policy, N)
=
performance only at this N
```

不得加入：

```text
global GM
other-N regression
global rank
worst-case across Core-11
single-policy suitability
contiguous-range suitability
```

这些字段可以保存用于分析，但不得影响该 N 的候选排名。

## 6.3 输出

对每个 N 生成：

```text
Default
Best Single
retained top-K
best retained speedup
evidence source
historical reason candidate was previously rejected
whether rejection is still valid under current objective
```

特别标出：

```text
PREVIOUSLY_REJECTED_BUT_NOW_RELEVANT
```

---

# 7. Phase B — Aggressive Per-N Recovery Search

本阶段允许真正继续搜索新 policy。

目标不是重新完整跑一次已经完成的 Official 1044-space。

目标是：

> **针对每个 N 独立扩大它自己的局部最优区域。**

## 7.1 Search seed

每个 N 至少从以下 seed 开始：

```text
Default
Best Single Global
per-N Official Top-K
per-N Extended Top-K
per-N historical Oracle
C/index4 recovery winner
其他 retained positive candidate
```

## 7.2 Search knobs

允许继续探索公开 CUB policy 维度：

```text
TPB
IPT
Vec
Algorithm
Load
single_tile
multi_tile
```

允许：

```text
multi_tile != single_tile
```

但不要求一次形成全量巨大 Cartesian product。

Codex 自行选择高效的 staged / neighborhood / coordinate / bounded combinational search 实现。

核心要求：

> **搜索策略必须服务于当前 N，而不是 global score。**

## 7.3 搜索要足够激进

上一轮每个 N 仅有限 candidate 的 bounded recovery 不得视为“已经搜索充分”。

本轮建议：

### Wave 1

从 retained top candidates 周围做较宽 local expansion。

目标：

```text
约 64~96 个新 unique resolved candidate / N
```

允许跨 N 复用相同 build。

### Wave 2

如果满足任一情况：

```text
best candidate 位于 search boundary
仍存在向某一 knob 方向持续变快趋势
Top candidates 差距很小但分布表明附近还有未覆盖区域
新 candidate 已超过 retained best
```

则继续扩：

```text
额外约 64~96 unique candidate / affected N
```

### Wave 3

若某个 N 明显仍存在未收敛搜索方向：

允许继续定向扩展。

不得因为该 candidate 的 global GM 很差而停止。

---

# 8. Discovery 测量策略

Discovery 的目的：

> 找 candidate，不负责产生最终答辩 claim。

因此使用 selection-grade、低成本 protocol。

推荐：

```text
3 independent rounds
50 cold/no_batch samples/state/round
randomized/interleaved
```

或项目已有等价的低成本有效协议。

要求：

```text
correctness PASS
environment valid
raw evidence append-only
```

Discovery candidate promotion：

只要某 candidate 在当前 N：

```text
observed GM > Default
```

并且不是明显由 invalid run / broken correctness 造成，

就不得仅因为：

```text
收益小
其他 N 慢
global GM 差
Best Single Global 更稳定
历史曾被淘汰
```

而删除。

每个 N 保留至少：

```text
Top 3 tuned candidates
+
Best Single Global
+
Default
```

进入 finalist comparison。

如果 Top candidates 差距极小，可以保留 Top 5。

---

# 9. Phase C — Per-N Finalist Head-to-Head

每个 N 独立进行。

比较：

```text
CUB Default
Best Single Global
Per-N Finalist 1
Per-N Finalist 2
Per-N Finalist 3
必要时 Finalist 4/5
```

N=1024 使用 frozen winner，不重复大规模 search。

## 9.1 第一阶段确认

执行：

```text
5 independent valid rounds
100 cold/no_batch samples/state/round
randomized/interleaved
```

如果 winner 已表现清楚：

直接确定当前 per-N provisional winner。

如果 Default / Best Single / tuned finalist 之间仍难区分：

只对这些少数 candidate 扩展：

```text
up to 9 independent valid rounds
```

禁止自动把所有 candidate 都扩到 9 或 15 rounds。

## 9.2 选择规则

最终每个 N：

### Case A — Tuned candidate fastest

如果某个 tuned policy 在该 N 的最终有效比较中快于 Default：

```text
SelectedPolicy(N) = tuned per-N winner
```

无论它：

```text
在其他 N 多慢
global GM 多差
是否只服务这一个 N
```

都不得影响这个结果。

### Case B — Best Single fastest

如果：

```text
Best Single Global > Default
```

且没有专用 candidate 超过 Best Single：

```text
SelectedPolicy(N) = Best Single Global
```

### Case C — Default fastest

如果：

```text
所有 tuned candidate <= Default
```

则：

```text
SelectedPolicy(N) = Default
```

这不叫实验失败。

它表示：

> **该 workload 当前最优选择就是 Default。**

---

# 10. 禁止任何统一最低收益门槛

本轮禁止出现：

```text
必须 >=3%
必须 >=5%
material gain threshold
收益太小不算
```

最终 speedup：

```text
1.002x
1.005x
1.010x
1.020x
1.100x
```

只要真实测得、正确且能够稳定复现，都应按真实幅度报告。

不同收益的意义可以不同：

```text
+0.2% = small optimization
+1% = useful optimization
+5% = strong optimization
+25% = very strong optimization
```

但全部都是 optimization。

---

# 11. Phase D — Build the Real Workload-Aware Policy Map

完成所有 Core-11 per-N selection 后构建真正的 final map。

格式：

```text
N=2^8  -> selected winner
N=2^10 -> frozen N1024 winner
N=2^12 -> selected winner
N=2^14 -> selected winner
N=2^16 -> selected winner
N=2^18 -> selected winner
N=2^20 -> selected winner
N=2^22 -> selected winner
N=2^24 -> selected winner
N=2^26 -> selected winner
N=2^28 -> selected winner

unknown N -> CUB Default
```

每条 map entry 至少记录：

```text
N
selected policy
policy type:
  DEFAULT
  BEST_SINGLE
  PER_N_TUNED

origin
confirmation experiment
speedup vs Default
speedup vs Best Single
```

最终 selector 必须是真实 project-side runtime dispatch。

不得只生成 Python theoretical Oracle。

---

# 12. Phase E — Fresh Final Selector Validation

当 policy map 完成后，只做一次完整 final selector validation。

比较：

```text
CUB Default
Best Single Global
Final Workload-Aware Dispatch
```

Core-11：

```text
9 independent valid rounds
100 cold/no_batch samples/state/round
randomized/interleaved
```

这一次是最终总体验证。

不要再为 Final Selector 增加新的第二轮、第三轮额外 gate。

除非出现：

```text
incorrect result
invalid environment
binary/policy identity mismatch
```

否则完成后直接交网页端 GPT。

---

# 13. Final Metrics

必须输出：

## 13.1 Per-N table

```text
N
Default latency
Best Single latency
selected winner latency
selected winner type
speedup vs Default
speedup vs Best Single
policy origin
final valid rounds
```

## 13.2 Aggregate

```text
Best Single Core-11 GM vs Default
Final Workload-Aware GM vs Default
Final Workload-Aware GM vs Best Single
```

## 13.3 Dispatch composition

```text
count(Default)
count(Best Single)
count(Per-N Tuned)
```

以及：

```text
N list using Default
N list using Best Single
N list using Per-N policy
```

---

# 14. 特别审计以前可能被误杀的 N

Codex 必须专门检查历史 evidence 中：

```text
Phase-C positive
但 final dispatch negative

historical Oracle positive
但 global score low

policy positive at one N
但 because other-N regression 被淘汰

因 material gate 被淘汰

因 global winner requirement 被淘汰

因 contiguous-range selector failure 被放弃

因 selection/demo protocol 不够强而被搁置
```

这些 candidate 必须重新纳入当前 N 的候选池。

特别关注历史上曾出现明显 positive signal 的 workload。

包括但不限于此前：

```text
N=2^24
```

曾出现较明显 tuned positive、但 subsequent dispatch 不一致的 case。

本轮要重新判断：

```text
search candidate 本身是否真的有收益
actual exact-N dispatch 是否能复现
```

不得把历史 dispatch mismatch 自动解释为：

```text
该 N 没有 tuning space
```

---

# 15. 实验停止规则

单个 N 的 search 可以停止，当满足：

1. retained evidence 已重挖；
2. 至少完成一轮较宽 recovery search；
3. top region 已完成必要 expansion；
4. 当前 top candidates 附近未再发现持续上升方向；
5. finalist head-to-head 已完成；
6. 最终确定：
   ```text
   Default
   或 Best Single
   或 per-N tuned winner
   ```

不能因为：

```text
global gain 很小
global tuning 历史已关闭
旧 Stage C 没找到 structural weakness
```

而提前停止 per-N search。

---

# 16. 禁止事项

本轮禁止：

1. 运行 NCU；
2. 调研 External SOTA；
3. 实现 Specialized Kernel；
4. 修改 Primary FP32 SUM V1；
5. 修改 timed region；
6. 修改 correctness tolerance；
7. 修改 CCCL upstream；
8. 使用 candidate 在其他 N 的表现淘汰当前 N candidate；
9. 使用 global GM 淘汰当前 N candidate；
10. 设置统一 3% / 5% optimization threshold；
11. 实验完成后增加新 selection gate；
12. 自动创建下一阶段；
13. 因某 N 最终选择 Default 而宣布整个 per-N tuning 路线失败；
14. 因 Best Single aggregate 较强而停止 per-N search。

---

# 17. Environment / Evidence 底线

激进搜索不等于接受错误数据。

以下底线继续保持：

```text
FP32 correctness V1
same timed region
same Reduce semantics
clean pinned CCCL
valid benchmark execution
append-only raw evidence
invalid attempt 不进入性能 ranking
```

环境控制继续复用当前稳定协议。

不得因为 aggressive search 而：

```text
篡改数据
隐藏 regression
忽略 correctness failure
把 invalid environment 当 valid
```

但也不得把：

```text
可能存在的小收益
```

因为过度过滤而直接归零。

---

# 18. 本轮科研目标

本轮最终要回答：

## Q1

剩余 10 个 Core N 中，有多少 N 实际存在：

```text
Per-N tuned policy > Default
```

？

## Q2

有多少 N：

```text
Per-N tuned policy > Best Single
```

？

## Q3

有多少 N：

```text
Best Single > Default
```

且没有更好的 per-N policy？

## Q4

最终真正的：

```text
Best Observed Workload-Aware CUB
```

到底比：

```text
CUB Default
Best Single Global
```

快多少？

---

# 19. 成功定义

本轮成功不要求：

```text
11/11 N 全部 tuned
```

正确目标是：

> **把每个 N 能真实拿到的性能全部拿走。**

例如最终：

```text
4 N -> per-N tuned
4 N -> Best Single
3 N -> Default
```

完全可以是成功结果。

或者：

```text
8 N -> per-N tuned
2 N -> Best Single
1 N -> Default
```

同样可以。

甚至某些 N 搜不到任何收益：

```text
SelectedPolicy(N) = Default
```

也是合法最终答案。

真正禁止的是：

> **因为某个 policy 不能全局通吃，就放弃它在局部 workload 上真实存在的收益。**

---

# 20. Handoff

网页端只交：

```text
result/
├── summary.md
├── metrics.json
├── per_n_final_table.md
└── final_policy_map.md
```

canonical evidence 中保留：

```text
raw timing
all discovery candidates
all build logs
telemetry
invalid attempts
policy manifests
binary hashes
full candidate rankings
```

网页端不需要接收大量 raw artifact。

---

# 21. summary.md 必须直接回答

1. 项目文档是否已经完成当前 objective 的统一纠偏？
2. 是否还存在任何现行规则会因为 global performance / other-N regression 淘汰 per-N winner？
3. 是否已把 Aggressive Optimization Principle 写入文档？
4. 是否明确写死：
   ```text
   per-N tuned winner > Default -> use tuned winner
   tuned not better than Default -> use Default
   ```
5. Best Single 是否正式作为每个 N 的 candidate？
6. 剩余 10 个 N 各自重新搜索了多少 retained/new candidate？
7. 哪些历史 candidate 曾因旧规则被淘汰、现在重新进入 candidate pool？
8. 每个 N 最终选择：
   ```text
   Default / Best Single / Per-N Tuned
   ```
   中哪一种？
9. 每个 N speedup vs Default 是多少？
10. 每个 N speedup vs Best Single 是多少？
11. 最终有多少个 N 使用非 Default？
12. 最终有多少个 N 使用专用 per-N winner？
13. Final Workload-Aware Core-11 GM vs Default 是多少？
14. Final Workload-Aware GM vs Best Single 是多少？
15. workload-aware 是否终于超过当前 Best Single aggregate？
16. 哪些 N 仍然由 Default 获胜？
17. 是否还有明显未搜索收敛的 per-N tuning opportunity？
18. 下一步是否还有必要继续 CUB policy-level optimization？

---

# 22. metrics.json 建议字段

```text
status
blockers

docs_audit
  files_checked
  files_modified
  conflicting_current_rules_found
  conflicting_current_rules_fixed
  historical_rules_relabelled
  aggressive_optimization_principle_written
  dispatch_principle_written

protocol
  discovery
  finalist
  final_selector

per_n
  N
    candidate_count_retained
    candidate_count_new
    finalist_count

    default
    best_single
    selected

    selected_type
    selected_policy
    origin

    speedup_vs_default
    speedup_vs_best_single
    valid_rounds

    search_boundary_status
    historical_recovery_notes

final_dispatch
  policy_map
  default_count
  best_single_count
  per_n_tuned_count

  core11_gm_vs_default
  core11_gm_vs_best_single
  aggregate_interval

correctness
environment_validity
canonical_paths
cost
```

---

# 23. 本轮最终验收标准

本轮 PASS 要求：

1. 项目文档完成一次全局规则审计；
2. 当前 dispatch 原则明确写死；
3. Aggressive Optimization Principle 写入项目文档；
4. 当前有效规则不再允许使用其他 N regression 否定局部 winner；
5. 当前有效规则不再允许使用 global GM 否定局部 winner；
6. 当前有效规则不再使用统一 3% / 5% optimization threshold；
7. Best Single 被纳入每个 N 的候选；
8. 除 N=1024 外剩余 Core N 均完成 retained evidence re-mining；
9. 剩余 Core N 均完成 aggressive per-N recovery search；
10. positive search boundary 得到继续 probe；
11. 每个 N 完成 finalist head-to-head；
12. 每个 N 最终明确选择 Default / Best Single / per-N tuned；
13. exact-N runtime policy map 已真实实现；
14. unknown N fallback Default；
15. final selector 完成 fresh Core-11 validation；
16. correctness 全部通过；
17. performance evidence 来自有效环境；
18. raw evidence append-only；
19. final workload-aware GM 与 Best Single / Default 均明确报告；
20. 完成后停止，交网页端 GPT 决策。

---

# 24. 给 Codex Agent 的最高优先级提醒

此前项目已经为过度保守付出了大量重复实验成本。

N=1024 就是最直接的教训：

> 一个曾经因为后加 gate 被回退 Default 的 candidate，最终被正确验证为约 `1.25×` 的真实优化。

本轮不要再重复这种模式。

当前目标不是证明：

> “为什么这个 candidate 不能用。”

当前目标是：

> **“这个 N 到底能不能更快，如果能，就把最快的那个策略收下来。”**

牢记：

```text
N A:
    Policy X fastest
    -> use X

N B:
    Policy X terrible
    Policy Y fastest
    -> use Y

N C:
    all tuned policies slower than Default
    -> use Default
```

这就是本项目当前 workload-aware dispatch 的核心思想。

**每个 workload 都应该只为自己的性能负责。**

最终真正需要得到的是：

> **RTX 4060 Laptop + Frozen Core-11 上，我们目前能够观测并验证到的最强 CUB policy map。**

完成本轮后停止，不自动进入下一阶段。