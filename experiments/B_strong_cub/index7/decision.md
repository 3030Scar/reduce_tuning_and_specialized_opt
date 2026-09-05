# B_strong_cub/index7 decision.md

## 0. 本轮定位

本轮名称：

> **B_strong_cub/index7 — Selector Parity Audit + Aggressive Final Map Recovery**

上一轮 `B_strong_cub/index6` 已完成 per-N aggressive recovery search、finalist H2H、exact-N policy map 与 fresh selector validation。其核心事实为：

- 11 个 Core N 中：
  - Default：4
  - Best Single：1
  - dedicated per-N tuned：6
- map-defining finalist H2H 在多个 N 上找到了真实局部正收益；
- final fresh selector aggregate：
  - `1.0038245339x vs Default`
  - `0.9987459676x vs Best Single`
- 但 fresh selector 中出现了明显的 **direct-policy / selector-path performance inconsistency**：
  - 某些 map 中应走 Default 的 N，selector latency 与 direct Default 明显不一致；
  - 若干 tuned winner 在 finalist H2H 中为正收益，但进入最终 selector 后 fresh 结果明显缩水甚至反转；
  - 因此当前 selector implementation / binary realization / result mapping 必须先审计，不能直接把 index6 fresh selector aggregate 当作 workload-aware tuning 的性能上限。

本轮目标不是继续扩大 CUB policy 搜索空间，而是：

> **优先确认 selector 是否正确、是否无额外性能损失；若 selector 存在实现或映射问题，则修复后重新收回 index6 已经发现的局部 policy-level headroom，并在不新增大规模搜索的前提下构建更强的 exact-N final selector。**

本轮必须保持项目当前最高优先级目标：

> **Device/Workload-Specific CUB Optimization**

以及：

> **Aggressive Optimization Principle**

即：真实、正确、公平、可复现的局部正收益应尽可能被最终 workload-aware selector 收下；不得因为它只服务一个 N、收益不大、其他 N 回归或 aggregate 不够高而取消其局部 winner 资格。

---

# 1. 本轮必须回答的研究问题

本轮优先回答以下问题：

1. `index6` final selector 是否在 branch selection、policy identity、binary realization、timed region 或结果解析上存在问题？
2. 对每个 Core N：
   - direct execution 的目标 policy；
   - selector execution 选择同一 policy 后；
   是否满足性能 parity？
3. 对 map 中选择 `CUB Default` 的 N：
   - selector -> Default
   - direct CUB Default
   是否真正等价？
4. `index6` 中出现 H2H 正收益、但 fresh selector 中收益缩水/反转的 N，原因属于：
   - selector realization 问题；
   - result mapping / analysis 问题；
   - binary/codegen 问题；
   - 还是同轮 direct-vs-selector parity 正常、仅属于 measurement variation？
5. 修复/确认 selector 后，能否使用现有候选构建一个明显强于 index6 selector 的 exact-N map？
6. 最终 workload-aware selector 能否：
   - 稳定超过 CUB Default；
   - 尽量逼近或超过 Best Single Global；
   - 同时保留各 N 已确认的局部优化？

---

# 2. 本轮明确禁止的方向

本轮 **禁止**：

- 新一轮 96-candidate-per-N 大规模 search；
- 重跑完整 Official 1044-space；
- 无边界依据地继续 Extended / Pass-Aware 大搜索；
- Nsight Compute profiling；
- External SOTA；
- Specialized Kernel；
- 改变 Primary FP32 SUM V1；
- 改变 Core-11；
- 为获得更好结果而改变 correctness tolerance；
- 为获得更好结果而缩小 timed region 或改变 Default / Best Single / selector 的计时语义；
- 从最终 aggregate 中删除表现差的 Core N；
- 只报告有利 round 而隐藏 regression；
- 事后根据 final validation 数据再次修改同一版本 selector，然后继续把同一批数据当 independent final result。

本轮应该“激进”在：

- 优先验证最有可能带来性能回收的 selector 路径；
- 充分利用 index6 已经找到的局部 winner；
- 用最少的新测量快速淘汰 selector realization 问题；
- 若发现实现问题，立即修复并重测；
- 若现有候选已经足以形成更强 map，不浪费时间扩大 policy search。

---

# 3. Phase A — Selector correctness / identity / branch audit

首先对当前 index6 exact-N selector 做静态与运行时审计。

## 3.1 对每个 Core N 必须记录

- requested N
- expected map entry
- expected selected type
- expected policy identity
- actual selected branch
- actual selected policy identity
- resolved policy
- benchmark binary SHA-256
- CCCL commit
- fallback status
- correctness status

要求：

> 对全部 11 个 Core N，`expected == actual`。

任何 branch / policy identity mismatch：

> 本轮立即标记为真实 selector defect，修复后重新执行对应 parity 测量。

未知 N fallback 仍必须为 CUB Default。

## 3.2 特别检查 index6 的可疑 N

至少重点检查：

```text
N=256
N=4096
N=65536
N=1048576
N=4194304
N=67108864
N=268435456
```

其中：

- `N=256 / 1048576 / 268435456` 用于 Default-path parity；
- `N=4096 / 65536 / 4194304 / 67108864` 用于 specialist-path parity。

---

# 4. Phase B — Direct-vs-Selector Parity Benchmark

## 4.1 Comparator

对每个 Core N，至少构造：

```text
A. CUB Default direct
B. Best Single Global direct
C. Current selected policy direct
D. Selector -> current selected policy
```

若 `C == A` 或 `C == B`，仍保留不同 implementation label，但 binary / policy identity 必须可核验。

核心比较是：

```text
DirectSelected(N)
vs
SelectorSelected(N)
```

## 4.2 目标

验证：

> selector 只负责选 branch，不应实质改变已选择 CUB policy 的 Reduce execution 性能。

若 selector host-side branch logic 位于 benchmark timed region 外，则 direct 与 selector 的 timed Reduce execution 应在经验噪声范围内保持 parity。

若 selector branch logic 当前位于 timed region 内，而 project contract 原本要求 timed region 仅包含 Reduce execution，则视为实现问题，应修正到与统一 benchmark contract 一致。

不得为了改善 selector 数字而给 selector 单独采用更窄 timed region；修正后必须保证所有 implementation 使用一致 measurement semantics。

---

# 5. Phase B 测量协议

本轮首先采用 **快速 selection-grade parity protocol**，因为目标是判断 selector realization，而不是重新做 publication-grade tuning。

建议：

```text
3 independent rounds
50 cold/no_batch samples/state/round
randomized + interleaved
Adaptive Thermal V2
anchor_guard_v1
FP32 SUM V1 correctness
```

若 direct-vs-selector 差异绝对值：

```text
<= 当前同协议 noise / A/A envelope
```

则记为：

```text
PARITY_OK
```

若 selector 相对 direct 出现持续同方向差异，并明显超出 noise：

```text
PARITY_FAIL
```

尤其：

- Default-path selector 明显慢于 direct Default；
- tuned-path selector 明显慢于 direct same-policy；

应优先视为 selector realization / benchmark mapping defect 候选，而不是立即否定 tuned policy。

若 3 round 后接近边界但无法判断，可只对该 N 扩到：

```text
5 rounds
```

本轮不得机械把全部状态扩到 9/15 rounds。

---

# 6. Phase C — Selector defect repair

若任何 N 为 `PARITY_FAIL`，Codex 必须定位问题，允许修复项目侧 selector / benchmark / analysis，但不得改变 CUB policy 本身。

允许检查和修复：

- selector branch 是否选择了错误 policy；
- exact-N table lookup 是否错误；
- Default branch 是否实际走了非 Default policy；
- compile-time policy materialization 是否被错误复用；
- generated header / binary 是否对应错误 map；
- multi / single policy 是否解析错误；
- policy identity / binary identity 是否错配；
- benchmark implementation label 与实际 binary 是否错配；
- result parser 是否把其他 implementation 的 latency 写入 selected；
- direct / selector binary 编译 flags 是否不一致；
- timed-region contract 是否不一致；
- selector binary 是否引入不必要的 device-side dispatch / wrapper execution；
- map 中不同 branch 是否因编译方式导致不可避免的 codegen 变化。

如果确认为实现 defect：

1. 保存旧 attempt 为 append-only evidence；
2. 不覆盖 index6 raw data；
3. 创建本轮新的 corrected selector binary；
4. 重新跑 Phase B parity；
5. 只有 corrected selector 通过 parity 后，才能进入后续 map recovery。

---

# 7. Phase D — Aggressive Existing-Candidate Map Recovery

**不搜索新 policy。**

候选只来自：

- CUB Default；
- Best Single Global；
- index6 current specialist；
- index6 retained finalist H2H 中已经物化且 correctness 通过的 finalist；
- N=1024 frozen confirmed policy。

## 7.1 选择原则

每个 N 独立选择。

目标为：

> **在现有 evidence 中尽可能收下真实正收益。**

不得用：

- 其他 N regression；
- global GM；
- uniform material threshold；
- contiguous-range requirement；
- policy 必须服务多个 N；

作为某个 exact N 的否决条件。

## 7.2 Candidate recovery priority

优先级：

1. 若 index6 current selected policy 在 corrected selector 中恢复 direct parity，优先保留；
2. 若 current selected policy 仍无优势，而另一个 retained finalist 在已有 H2H/fresh evidence 中更强，则允许替换；
3. 若 tuned candidate 不再明显优于 Default，则 Default 是安全 fallback；
4. Best Single 继续作为每个 N 的正式候选，而不是全局替换规则。

特别关注：

```text
N=4096
N=65536
N=262144
N=4194304
N=67108864
```

这些 N 是 index6 中 dedicated policy 的关键价值来源。

---

# 8. Phase E — Map-V2 pre-registration

在 final validation 前，必须生成并冻结：

```text
final_policy_map_v2.md
```

至少记录：

- N
- selected type
- selected policy
- origin
- reason for selection
- supporting evidence
- selector branch
- binary SHA-256

一旦进入 final validation：

> **不得再根据 final validation 结果修改 V2 map。**

若 final validation 暴露新的 selector defect，可以修复实现并保持同一逻辑 map；若需要改变 policy selection，则必须生成新的版本并使用新的 independent validation 数据。

---

# 9. Phase F — Final same-run comparison

最终必须在**同一批全新 independent rounds**中，同时比较：

```text
CUB Default
Best Single Global
Workload-Aware Selector V2
```

这样直接解决此前跨轮：

```text
Best Single +2.06%
vs
Best Single +0.51%
```

之类不可直接比较的问题。

## 9.1 Final protocol

建议：

```text
9 independent valid rounds
100 cold/no_batch samples/state/round
Core-11
randomized/interleaved
Adaptive Thermal V2
anchor_guard_v1
FP32 SUM V1 correctness
```

这批数据只用于验证冻结后的 V2 map。

## 9.2 必须报告

### Aggregate

```text
GM Selector V2 vs Default
GM Selector V2 vs Best Single
GM Best Single vs Default
```

### Per-N

每个 N：

```text
Default latency
Best Single latency
Selector V2 latency

Selector V2 vs Default
Selector V2 vs Best Single
```

### Composition

```text
# Default branches
# Best Single branches
# dedicated per-N branches
```

### Parity

最终仍要确认：

```text
selected branch
selected policy identity
fallback status
correctness
```

---

# 10. 成果判断与叙事原则

本轮的报告应坚持项目当前“激进优化”叙事，但必须建立在真实数据上。

## 10.1 可以积极强调

只要真实成立，应优先突出：

- workload-aware tuning 找到了多少个 exact-N local winner；
- 相比 Default，哪些 N 获得最明显提升；
- selector defect 修复前后恢复了多少性能；
- exact-N dispatch 如何把原本分散的局部 tuning 收益组合起来；
- Best Single 作为统一 policy 的折中，与 workload-aware map 的差异；
- N=1024 等高收益 case；
- 即使 aggregate 提升小，只要某些 workload 有真实明显收益，也作为正式优化成果展示。

## 10.2 不允许

- 隐藏 regression；
- 删除不利 N 后重新算“Core-11”；
- 使用 discovery 与 final validation 同一数据做 selection + final claim；
- 改 baseline 语义；
- 用错误的 direct/selector mapping 放大收益；
- 把理论 oracle 当成 deployable final result；
- 把 measurement noise 描述成稳定收益。

## 10.3 推荐答辩叙事

若最终 V2 明显优于 index6：

> `index6` 证明了不同 N 的局部最优 policy 确实不同，但第一次组合进 runtime selector 后暴露了 realization/parity 问题。`index7` 通过 direct-vs-selector parity audit 修复 selector，再把已经发现的局部 winner 正确收回，形成最终 workload-aware tuned CUB。

这个叙事本身具有很好的工程研究价值：

```text
Search
→ Local Winners
→ Runtime Realization
→ Parity Failure
→ Selector Diagnosis
→ Recovery
→ Final Validation
```

---

# 11. Success Criteria

本轮 `PASS` 至少要求：

1. 11 个 Core N 的 expected/actual selector branch 全部核验；
2. direct-selected vs selector-selected parity 全部得到解释：
   - `PARITY_OK`
   - 或 defect 已定位、修复并重新验证；
3. 不新增大规模 policy search；
4. 生成冻结 `final_policy_map_v2.md`；
5. 完成新的 same-run 9-round：
   - Default
   - Best Single
   - Selector V2
6. correctness：
   - `rtol=1e-5`
   - `atol=1e-4`
   - zero unresolved failure
7. environment valid；
8. raw evidence append-only；
9. CCCL pinned/clean；
10. 对以下结论给出明确答案：

```text
A. index6 selector 是否存在 defect？
B. defect 类型是什么？
C. 修复前后 selector aggregate 变化多少？
D. V2 vs Default GM？
E. V2 vs Best Single GM？
F. Best Single vs Default GM？
G. V2 在多少个 N 上严格快于 Default？
H. V2 在多少个 N 上严格快于 Best Single？
I. 哪些 N 是最终主要性能贡献来源？
J. 当前 CUB workload-aware optimization 是否已经适合收口？
```

---

# 12. Stop Rule / 下一阶段权限

本轮完成后必须停止。

不得自动：

- 继续新的 CUB search；
- 启动 NCU；
- 启动 External SOTA；
- 实现 Specialized Kernel；
- 进入 final presentation packaging。

网页端 GPT 根据 index7 结果重新决定：

```text
1. 若 selector defect 被修复且 V2 形成满意 workload-aware gain：
   -> CUB workload-aware optimization 正式收口
   -> 决定成果整理或进入 specialization

2. 若 selector parity 全部正常，但 workload-aware 仍不能超过 Best Single：
   -> 接受“局部 winner 存在，但 aggregate advantage 有限”
   -> 不再浪费时间扩大 CUB policy search
   -> 决定是否以 Best Single + local per-N wins 作为成果并转向下一层

3. 若 selector 实现仍存在无法解释的 parity 问题：
   -> 继续 selector/benchmark engineering closure
   -> 不进入新的算法研究阶段
```

---

# 13. Web GPT compact handoff

`result/` 默认只交付：

```text
summary.md
metrics.json
selector_parity_table.md
final_policy_map_v2.md
per_n_final_table.md
```

其中 `summary.md` 必须优先回答：

1. selector 是否是 index6 performance loss 的元凶；
2. 修复了什么；
3. 哪些 N 的性能被恢复；
4. 最终 V2 vs Default；
5. 最终 V2 vs Best Single；
6. Best Single 同轮 vs Default；
7. 当前是否值得结束 CUB tuning 阶段。

大量 raw timing、telemetry、build logs、manifest、binary hash、failed attempts 继续保留在 canonical `results/experiments/<experiment_id>/`，不要塞入网页端 compact handoff。
