"""CLI for the Round 11 screeners (E2 upgraded to T_trail15). Refresh only when requested."""
import argparse
import contextlib
import json
import sys
from pathlib import Path

import pandas as pd

from app.services.lin import lin_screener as screen


def main():
    parser = argparse.ArgumentParser(description="強哥雙策略選股，輸出 JSON 或 CSV")
    parser.add_argument("--asof", help="訊號日 YYYY-MM-DD，預設快取最後交易日")
    parser.add_argument("--refresh", action="store_true", help="唯讀更新行情與營收快取")
    parser.add_argument("--env-file", help="含 DATABASE_URL 的 .env 路徑")
    parser.add_argument("--output", type=Path, help="輸出 .json 或 .csv")
    args = parser.parse_args()
    if args.output and args.output.suffix.lower() not in (".json", ".csv"):
        parser.error("輸出副檔名需為 .json 或 .csv")
    try:
        if args.refresh:
            with contextlib.redirect_stdout(sys.stderr):
                screen.fw.refresh(args.env_file, folder=screen.CACHE)
        result = screen.scan(args.asof)
    except (ValueError, FileNotFoundError) as error:
        parser.exit(2, f"選股失敗，{error}\n")
    content = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        if args.output.suffix.lower() == ".csv":
            pd.DataFrame(result["rows"], columns=screen.fw.LOG_COLS[4:] + ["signal_day", "status", "priority", "order", "q", "shapes", "ext_pct", "vol_ratio"]).drop(
                columns=["action"], errors="ignore").to_csv(args.output, index=False, encoding="utf-8-sig")
            args.output.with_suffix(".meta.json").write_text(content, encoding="utf-8")
        else:
            args.output.write_text(content, encoding="utf-8")
        print(str(args.output))
    else:
        print(content)


if __name__ == "__main__":
    main()
