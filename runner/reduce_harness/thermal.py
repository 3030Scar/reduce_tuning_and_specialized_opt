from __future__ import annotations

import math
import statistics
from collections import Counter
from typing import Any

from .telemetry import telemetry_value


def _median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def _range(values: list[float]) -> list[float] | None:
    return [min(values), max(values)] if values else None


def linear_slope(points: list[tuple[float, float]]) -> float | None:
    if len(points) < 2:
        return None
    mean_x = statistics.mean(point[0] for point in points)
    mean_y = statistics.mean(point[1] for point in points)
    denominator = sum((x - mean_x) ** 2 for x, _ in points)
    if denominator == 0.0:
        return None
    return sum((x - mean_x) * (y - mean_y) for x, y in points) / denominator


def summarize_trace(
    samples: list[dict[str, Any]], duration_seconds: float, bin_seconds: int = 10
) -> dict[str, Any]:
    eligible = [
        sample
        for sample in samples
        if 0.0 <= float(sample.get("elapsed_seconds", -1.0)) < duration_seconds
    ]
    bins: list[dict[str, Any]] = []
    for start in range(0, int(math.ceil(duration_seconds)), bin_seconds):
        end = min(start + bin_seconds, duration_seconds)
        group = [
            sample
            for sample in eligible
            if start <= float(sample["elapsed_seconds"]) < end
        ]
        if not group:
            continue
        numeric: dict[str, list[float]] = {}
        for field in (
            "clocks.current.sm",
            "clocks.current.memory",
            "power.draw",
            "temperature.gpu",
        ):
            numeric[field] = [
                float(value)
                for sample in group
                if (value := telemetry_value(sample, field)) is not None
            ]
        pstate_values = [
            str(value)
            for sample in group
            if (value := telemetry_value(sample, "pstate")) is not None
        ]
        temperature_points = [
            (float(sample["elapsed_seconds"]), float(value))
            for sample in group
            if (value := telemetry_value(sample, "temperature.gpu")) is not None
        ]
        bins.append(
            {
                "start_seconds": start,
                "end_seconds": end,
                "sample_count": len(group),
                "sm_clock_mhz": {
                    "median": _median(numeric["clocks.current.sm"]),
                    "range": _range(numeric["clocks.current.sm"]),
                },
                "memory_clock_mhz": {
                    "median": _median(numeric["clocks.current.memory"]),
                    "range": _range(numeric["clocks.current.memory"]),
                },
                "power_w": {
                    "median": _median(numeric["power.draw"]),
                    "range": _range(numeric["power.draw"]),
                },
                "temperature_c": {
                    "median": _median(numeric["temperature.gpu"]),
                    "range": _range(numeric["temperature.gpu"]),
                    "slope_c_per_s": linear_slope(temperature_points),
                },
                "pstate_distribution": dict(sorted(Counter(pstate_values).items())),
            }
        )
    return {"duration_seconds": duration_seconds, "bin_seconds": bin_seconds, "bins": bins}


def find_p1_plateau(
    samples: list[dict[str, Any]], trace_summary: dict[str, Any]
) -> dict[str, Any] | None:
    bins = trace_summary["bins"]
    for index in range(len(bins) - 2):
        window = bins[index : index + 3]
        if any(bin_item["sample_count"] < 5 for bin_item in window):
            continue
        start = float(window[0]["start_seconds"])
        end = float(window[-1]["end_seconds"])
        window_samples = [
            sample
            for sample in samples
            if start <= float(sample.get("elapsed_seconds", -1.0)) < end
        ]
        sm_values = [
            float(value)
            for sample in window_samples
            if (value := telemetry_value(sample, "clocks.current.sm")) is not None
        ]
        power_values = [
            float(value)
            for sample in window_samples
            if (value := telemetry_value(sample, "power.draw")) is not None
        ]
        temperature_points = [
            (float(sample["elapsed_seconds"]), float(value))
            for sample in window_samples
            if (value := telemetry_value(sample, "temperature.gpu")) is not None
        ]
        pstates = [
            str(value)
            for sample in window_samples
            if (value := telemetry_value(sample, "pstate")) is not None
        ]
        if not sm_values or not power_values or len(temperature_points) < 2 or not pstates:
            continue
        combined_sm = statistics.median(sm_values)
        combined_power = statistics.median(power_values)
        sm_medians = [bin_item["sm_clock_mhz"]["median"] for bin_item in window]
        power_medians = [bin_item["power_w"]["median"] for bin_item in window]
        if any(value is None for value in sm_medians + power_medians):
            continue
        sm_stable = all(abs(float(value) - combined_sm) <= 0.02 * combined_sm for value in sm_medians)
        power_stable = all(
            abs(float(value) - combined_power) <= 0.05 * combined_power
            for value in power_medians
        )
        slope = linear_slope(temperature_points)
        temperature_stable = slope is not None and slope <= 0.15
        pstate_stable = len(set(pstates)) == 1
        if sm_stable and power_stable and temperature_stable and pstate_stable:
            return {
                "status": "FOUND",
                "rule_status": "P1_ONLY_NOT_FINAL_PROTOCOL",
                "onset_seconds": start,
                "window_end_seconds": end,
                "combined_sm_clock_mhz_median": combined_sm,
                "combined_power_w_median": combined_power,
                "temperature_slope_c_per_s": slope,
                "pstate": pstates[0],
            }
    return None


def find_adaptive_thermal_v2(samples: list[dict[str, Any]], trace_summary: dict[str, Any]) -> dict[str, Any] | None:
    """Return the first V2-ready 30 s window after the required 60 s warm-up."""
    for index in range(2, len(trace_summary["bins"])):
        window = trace_summary["bins"][index - 2 : index + 1]
        if float(window[0]["start_seconds"]) < 30.0:
            continue
        if float(window[-1]["end_seconds"]) < 60.0 or any(item["sample_count"] < 9 for item in window):
            continue
        p0_ok = all(item["pstate_distribution"].get("P0", 0) / item["sample_count"] >= 0.9 for item in window)
        sm = [item["sm_clock_mhz"]["median"] for item in window]
        mem = [item["memory_clock_mhz"]["median"] for item in window]
        power = [item["power_w"]["median"] for item in window]
        temp = [item["temperature_c"]["median"] for item in window]
        if any(value is None for value in sm + mem + power + temp):
            continue
        power_median = statistics.median(float(value) for value in power)
        if not p0_ok or max(sm) - min(sm) > 30.0 or max(mem) - min(mem) > 50.0:
            continue
        if (max(power) - min(power)) / power_median > 0.03 or max(temp) - min(temp) > 1.0:
            continue
        return {
            "status": "THERMAL_READY",
            "ready_time_s": float(window[-1]["end_seconds"]),
            "last_30s_summary": window,
            "criteria": "P0>=90%; SM<=30MHz; MEM<=50MHz; power<=3%; temperature<=1C",
        }
    return None
