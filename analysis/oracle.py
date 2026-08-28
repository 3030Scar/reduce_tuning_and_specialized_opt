def fastest_per_n(rows: list[dict]) -> dict[int, dict]:
    result: dict[int, dict] = {}
    for row in rows:
        n = int(row["N"])
        if n not in result or row["gpu_time_s"] < result[n]["gpu_time_s"]:
            result[n] = row
    return result
