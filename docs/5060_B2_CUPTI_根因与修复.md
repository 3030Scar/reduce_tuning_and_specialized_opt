# 5060 平台 B2（CUPTI "挂死"）根因与修复小结

> 文档定位：AGENTS.md 规则 8/10 要求的平台级问题小结。本文件只记录**本机已定位的平台/工具链问题**，不改变 workload、协议或搜索空间定义（规则 5）。

## 结论（一句话）

RTX 5060 主机上被判定为"机器级 CUPTI 挂死"的 B2 阻塞，经复测为**两个叠加的环境/探针假故障**，并非 CUPTI、驱动或机器故障；无需 DDU 重装、无需重启、无需升级驱动。

## 关键事实与证据

| # | 事实 | 证据 |
|---|---|---|
| 1 | 原生 C 探针以正确签名调用 `cuptiGetVersion(&ver)` 立即返回 `ret=0 ver=0x0001fcfd` | `build/cupti_native_probe.c/.exe`（exit 0） |
| 2 | 修正 argtypes 后的 Python ctypes 探针同样立即返回 | `build/cupti_probe_fixed.py` |
| 3 | NVBench 全链路（CUPTI 计时）正常，3 个 measurement + correctness PASS | `results/experiments/exp_cdaf577a8b749d6d_attempt_20260829T220457/` |
| 4 | "挂死"进程是 100% 用户态单核自旋于 python313.dll，非阻塞等待、无第三方注入 | `build/stackdump.py`、`build/spin_probe.py`、`build/probe_track.txt` |
| 5 | 驱动 `nvlddmkm=16.1074` / `nvpcf=16.1051` 版本失配真实存在，但在该组合下 CUPTI 工作正常 → 不是 B2 根因 | `build/diag_all.ps1` |

## 真实根因

1. **探针调用约定错误**：原 `build/ver_probe2.py` / `modprobe2.py` 用 `g()`（无参）调用签名 `uint32_t *version` 的 `cuptiGetVersion`。ctypes 把垃圾寄存器值当指针传入，CUPTI 解引用无效地址导致进程内用户态忙等 → 被误判为"CUPTI 死锁"。修复：设置 `g.argtypes=[ctypes.POINTER(ctypes.c_uint32)]` 并传 `byref(ver)`。
2. **bench 启动缺 DLL**：`reduce_project_bench.exe` 依赖 `nvbench.dll`（在 `build\windows-sm120-release\bin\`，非 exe 同目录）与 `cupti64_2026.2.1.dll`（在 CUPTI lib64）。裸跑 smoke 报 `0xC0000135 STATUS_DLL_NOT_FOUND`（3221225781），此前被误记为 `0xC0000409`。

## 修复方式

运行 smoke 前前置 PATH：

```bat
set PATH=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3\bin;^
C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3\extras\CUPTI\lib64;^
D:\HPC\reduce_tuning_and_specialized_opt\build\windows-sm120-release\bin;%PATH%
python scripts\run_smoke.py --build-dir build\windows-sm120-release --project-root D:\HPC\reduce_tuning_and_specialized_opt
```

或直接使用 `build\smoke_now.bat` 作为带 PATH 的入口。**未修改任何协议/代码语义。**

## 遗留观察

- 笔记本 GPU 电源/温控导致 smoke 中 GPU 频繁降到低时钟（NVBench 打印大量 throttled 丢弃警告，低至 48-280 MHz），测量噪声大（N=4096 时 51.68%）。计时为 analysis-only，不构成全局性能论断（规则 6/8）。
- `nvlddmkm/nvpcf` 版本失配可留作平台卫生建议，但与 P0 阻塞无关。

## 关联文件

- 结果：`experiments/A_pilot/index1/P0_result_rt5060_20260829_RESOLVED.{md,json}`、`P0_gate_summary.txt`
- 历史记录（保留原样）：`experiments/A_pilot/index1/P0_result_rt5060_20260829.{md,json}`、`5060_cuPTI_handoff_20260829.md`
- 原始证据：`results/experiments/exp_cdaf577a8b749d6d_attempt_20260829T220457/`
