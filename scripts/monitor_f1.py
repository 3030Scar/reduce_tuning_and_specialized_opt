"""30-second Ctrl+C-safe monitor for F_final_validation/index1 classic measurements."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

EXPERIMENT = "exp_242468a2709d0259"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--interval", type=int, default=30)
    args = parser.parse_args()
    progress = args.project_root / "results" / "experiments" / EXPERIMENT / "state" / "progress.json"
    print(f"监视 F/index1：{progress}（每 {args.interval} 秒；Ctrl+C 仅退出监视，不会停止实验）")
    try:
        while True:
            if not progress.exists(): print("尚未写入进度文件，等待 runner 启动……")
            else:
                payload = json.loads(progress.read_text(encoding="utf-8"))
                print(f"[{payload.get('updated_utc')}] {payload.get('phase')} | 全局 {payload.get('completed')}/{payload.get('total')} ({payload.get('global_progress_percent')}%) | {payload.get('detail')}")
                if payload.get("terminal"):
                    print("监测到终态：runner 已结束。")
                    return 0
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("已安全退出监视；实验 runner 未被停止。")
        return 0


if __name__ == "__main__": raise SystemExit(main())
