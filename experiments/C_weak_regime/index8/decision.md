# C_weak_regime/index8 — Minimal GPU Memory Bandwidth Calibration

## 1. 本轮目标

只回答一个问题：

> 当前 RTX 4060 Laptop 在现有实验环境下，实际可持续的 GPU 显存 streaming bandwidth 大约是多少？

然后将该结果与现有 C/index7 中：

```text
N = 2^28
CUB Default logical throughput ≈ 244.45 GB/s
```

进行对比。

本轮是 **Stage C 最终补充校准**，不是新的 Reduce tuning / profiling 阶段。

---

## 2. 最高原则

```text
FAST
MINIMAL
NO EXPANSION
```

禁止：

```text
CUB tuning
policy search
Core-11 rerun
26-N sweep
NCU
Nsight Systems
External SOTA
Specialized Reduce
Pass-Aware search
重新验证历史 CUB 数据
```

只测 memory bandwidth。

---

## 3. Benchmark

优先使用已有可靠工具或项目中可快速实现的最小 device-memory streaming benchmark。

目标测量：

```text
device global memory
large contiguous buffer
steady-state streaming throughput
```

优先使用简单、容易解释的：

```text
device-to-device copy / copy-like streaming bandwidth
```

或等价的纯显存 streaming benchmark。

不要测：

```text
PCIe H2D
PCIe D2H
CPU memory bandwidth
```

结果必须明确写成：

```text
empirical GPU DRAM / device-memory streaming bandwidth
```

若具体 benchmark 实际测量语义不是纯 DRAM copy，必须如实说明。

---

## 4. 数据规模

只需要足够大到明显超过 cache。

默认选择：

```text
256 MiB – 1 GiB
```

范围内的一个或少数大 buffer。

如果显存容量或实现限制不方便：

> 选择能够稳定进入 large streaming regime 的最大合理规模即可。

不做 dense size sweep。

最多测试：

```text
1–3 个 large buffer size
```

仅用于确认结果已经基本稳定。

---

## 5. Measurement

保持简洁。

建议：

```text
warm-up
+
至少 20 次 timed repetitions
```

报告：

```text
median bandwidth
min/max 或简单 spread
```

如现有 NVBench 基础设施可低成本复用，可使用 NVBench。

若使用独立 CUDA Event benchmark 更简单，也允许，但必须：

```text
计时只包含 GPU streaming operation
```

不得把 allocation / initialization / host transfer 算入时间。

本轮不需要沿用 `9 rounds × 100 samples` 的 Reduce final protocol。

这是 calibration，不是 candidate-vs-baseline winner confirmation。

---

## 6. 环境

继续保持：

```text
AC power
正常 performance mode
无明显后台 GPU workload
```

无需为了 calibration 增加复杂的新环境控制。

记录至少：

```text
GPU model
memory clock（若可获得）
temperature
driver/CUDA
```

---

## 7. Derived Result

计算：

```text
BW_empirical
```

然后从 C/index7 canonical evidence 读取：

```text
BW_CUB_2^28 ≈ 244.45 GB/s
```

不得手工重新输入历史 timing。

计算：

```text
CUB_to_empirical_ratio
=
244.45 / BW_empirical
```

最终重点报告：

```text
CUB logical throughput
Empirical memory bandwidth
Ratio
```

---

## 8. 解释规则

### Case A

如果：

```text
CUB logical throughput
接近 empirical bandwidth
```

则可总结：

> 在当前 RTX 4060 Laptop 和实验环境下，large-N CUB Reduce 已接近本机可持续 device-memory streaming bandwidth，因此 large streaming regime 中通过普通 Reduce specialization 获得大幅额外收益的空间可能有限。

不要写：

```text
CUB theoretically optimal
zero optimization space
```

### Case B

如果 empirical bandwidth 明显高于 CUB：

如实报告 gap。

但：

> 本轮仍然停止。

不得自动运行 NCU 或继续寻找新 kernel。

是否进一步研究由网页端 GPT 再决定。

---

## 9. Correctness / Integrity

Bandwidth benchmark 至少验证 copy/streaming operation 输出正确。

禁止：

```text
挑最快的一次作为结果
删除不利 sample
修改历史 C/index7 数字
```

历史 CUB 数据继续从 canonical evidence 自动读取。

---

## 10. Build Rule

Existing implementation / tool 可用：

```text
REUSE
```

否则最多新增：

```text
一个极简 bandwidth benchmark
```

不允许大规模工程修改。

---

## 11. 交付

网页端只需要：

```text
summary.md
metrics.json
```

`summary.md` 必须简单回答：

1. 实测显存/device-memory streaming bandwidth 是多少？
2. 测量是否已基本稳定？
3. CUB `N=2^28` 的约 `244.45 GB/s` 占该 bandwidth 的多少？
4. 结果是否支持 large-N CUB 已接近 memory-bandwidth ceiling？
5. 是否仍存在明显 large-N bandwidth headroom？
6. 本轮是否发生任何额外 tuning / profiling / specialization？

`metrics.json` 至少：

```json
{
  "stage": "C_weak_regime/index8",
  "status": "...",
  "empirical_memory_bandwidth_gbps": null,
  "cub_n2p28_logical_bandwidth_gbps": null,
  "cub_to_empirical_ratio": null,
  "buffer_sizes": [],
  "samples": 0,
  "new_binaries_built": 0,
  "cub_benchmarks_rerun": 0,
  "ncu_runs": 0,
  "recommended_next_stage": "WEB_GPT_DECISION_REQUIRED"
}
```

---

## 12. Stop Rule

获得可信的 empirical bandwidth 后立即停止。

禁止：

```text
“既然都写 benchmark 了，再测几个 kernel”
“顺便重新测 CUB”
“顺便跑 NCU”
“顺便扩展 workload”
```

本轮只做：

```text
Memory bandwidth calibration
→ compare with existing CUB large-N throughput
→ STOP
```