"""強哥規則的逐檔賣出提醒（LINE）：交易帳上的股票碰到賣出條件的那天晚上，提醒下一個交易日開盤賣。

nightly.py 每個交易日更新完 .local/lin_forward（lin_forward 工作）後執行，和「強哥雙策略」頁的「手上的股票該不該賣」同一份檢查。
只讀資料庫，不改交易帳。有新的才發；同一筆最多連續提醒三個晚上，交易帳記了賣出就停。第一次執行會先發一則，列出目前已經過了賣出點的股票。
沒有要賣的就不發。行情或大盤資料還沒更新到當天時，改發一則說明今晚沒有檢查到什麼。研究用，不是投資建議。

    python notify_lin_exits.py --dry-run [--date 2026-12-24]   # 只預覽；日期可以是過去任何一個交易日
    python notify_lin_exits.py                                 # 當天才會發，同一天只發一次
"""
import argparse
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone

from app.paths import LOCAL_DIR
from app.services import line_notify, notification_calendar

TAIPEI = timezone(timedelta(hours=8))
MEMORY = LOCAL_DIR / "lin_exits.json"     # 從哪天起的賣出點才提醒、每一筆提醒過幾次
TIMES = 3


# ---------- 記得提醒過什麼 ----------

def remembered(path):
    """(從哪天起, {哪一筆: 次數})；第一次執行或檔案壞掉時是 None。"""
    try:
        m = json.loads(path.read_text(encoding="utf-8"))
        return date.fromisoformat(m["start"]), {str(k): int(n) for k, n in m["told"].items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def remember(path, start, told):
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(".tmp")
    draft.write_text(json.dumps(dict(start=start.isoformat(), told=told), ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(draft, path)


def key(r):
    return f"{r['user']}/{r['stock']}/{r['day']}/{r['since']}"


# ---------- 內容 ----------

def short(day, now):
    """同一年的日期不寫年份。"""
    return f"{day:%m/%d}" if day.year == now.year else f"{day:%Y/%m/%d}"


def grouped(rows, what):
    out = {}
    for r in rows:
        out.setdefault((r["stock"], what(r)), []).append(r)
    return out.values()


def line(rows, tail, now):
    """同一檔、同樣原因的幾筆買進寫成一行。"""
    lists = sorted({x for r in rows for x in r["lists"]})
    bought = "、".join(short(d, now) for d in sorted({r["day"] for r in rows}))
    return "｜".join([f"・{rows[0]['name']} {rows[0]['stock']}", f"{bought} 買 {sum(r['shares'] for r in rows):,.0f} 股", tail] + ([f"{'、'.join(lists)}名單"] if lists else []))


def render(data, new, old, first=False, warnings=()):
    """new 是這次要提醒的，old 是更早就過了賣出點、不再逐檔提醒的。"""
    now = data["as_of"]
    today, again = [r for r in new if r["since"] == now], [r for r in new if r["since"] != now]
    lines = [f"🔔 強哥規則賣出提醒 {now}"]
    if first:
        lines += ["", f"從今天起，每個交易日晚上檢查交易帳上的 {len({r['stock'] for r in data['rows']})} 檔股票，有新的該賣才會通知。"]
    if today:
        lines += ["", "【下一個交易日開盤賣】", *(line(g, g[0]["why"], now) for g in grouped(today, lambda r: r["why"]))]
    if again:
        lines += ["", "【前幾天就該賣，交易帳上還沒賣】", *(line(g, f"{short(g[0]['since'], now)} {g[0]['why']}", now) for g in grouped(again, lambda r: (r["since"], r["why"])))]
    if old:
        names = [f"{g[0]['name']}（{short(min(r['since'] for r in g), now)} 起）" for g in grouped(old, lambda r: None)]
        lines += ["", f"照這套規則更早就該賣、還在交易帳上的有 {len(names)} 檔：" + "、".join(names)]
    lines += ["", *(f"⚠️ {w}" for w in warnings)] if warnings else []
    lines += ["", "規則：盤中跌到買價的八成、收盤比買進後最高的收盤價低 15%、加權和電子股平均都在季線下，任何一條成立就賣。",
              "收盤後才檢查，盤中不會提醒。賣了請記到交易帳，就不會再提醒。"]
    if any(r["lists"] for r in new):
        lines.append("寫了名單的，是買進前一週內在週四名單上的；其他股票只供參考。")
    return "\n".join(lines + ["研究用，不是投資建議。"])


def missing(data):
    """(大盤資料是不是沒有更新, 今晚哪些沒檢查到)。某一檔沒有行情，只在第一天說；已經該賣的不用再說。"""
    waiting = [r for r in data["rows"] if r["state"] == "hold"]
    checked, before = data["market"]["checked"], data["days"][:-1]
    stale = bool(waiting) and (checked is None or checked < data["as_of"])
    halted = sorted({f"{r['name']} {r['stock']}" for r in waiting if before and r["last_day"] == before[-1]})
    return stale, ([f"大盤轉弱這一條今晚沒有檢查，資料{f'只到 {checked:%m/%d}' if checked else '讀不到'}"] if stale else []) + ([f"今天沒有行情，沒有檢查：{'、'.join(halted)}"] if halted else [])


def decide(data, memory):
    """(這次提醒的, 更早就該賣的, 從哪天起, 提醒過幾次)。"""
    start, told = memory or (data["days"][0] if data["days"] else data["as_of"], {})
    due = [r for r in data["rows"] if r["state"] == "sell"]
    new = [r for r in due if r["since"] >= start and told.get(key(r), 0) < TIMES]
    return new, [r for r in due if r not in new and r["since"] < data["as_of"]], start, told


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(description="強哥規則逐檔賣出提醒 LINE 推播")
    ap.add_argument("--dsn", default="")
    ap.add_argument("--date", help="檢查日期 YYYY-MM-DD，預設今天；不是今天時只能搭配 --dry-run")
    ap.add_argument("--dry-run", action="store_true", help="只預覽，不發 LINE、不記錄提醒次數")
    args = ap.parse_args(argv)
    if args.dsn:
        os.environ["DATABASE_URL"] = args.dsn
    try:
        today = datetime.now(TAIPEI).date()
        day = date.fromisoformat(args.date) if args.date else today
        auth = None if args.dry_run else line_notify.credentials()
        if not args.dry_run and auth is None:
            print("未設定 LINE 環境變數，略過通知。")
            return 0
        if not args.dry_run and day != today:
            print("歷史或未來日期，略過 LINE 推播。")
            return 0
        from app.services.lin import lin_exits                   # 連線字串設定好以後才能載入
        data = lin_exits.report(until=day)
        if not data["rows"]:
            print("交易帳上沒有要檢查的股票。")
            return 0
        if data["as_of"] != day:
            closed = notification_calendar.closed_reason(day)
            if closed:
                print(f"{closed}，今天沒有要檢查的。")
                return 0
            event, wrong, new = f"exits-failure/{day}/lin", True, []
            text = (f"⚠️ 強哥規則賣出提醒 {day}\n行情還沒有更新到今天，今晚沒有檢查手上的股票該不該賣。\n"
                    "資料補上以後，當天可以再執行 notify_lin_exits.py；沒有補，下一次會連今天一起檢查。")
        else:
            memory = remembered(MEMORY) if day == today else None
            new, old, start, told = decide(data, memory)
            first, (wrong, warnings) = memory is None and day == today, missing(data)
            if not (new or warnings or first):
                print("今天沒有新的該賣，不發 LINE。")
                return 0
            event = f"exits{'-partial' if wrong else ''}/{day}/lin/{lin_exits.VERSION}"
            text = line_notify.fit_text(render(data, new, old, first, warnings))
        if args.dry_run:
            print("[預覽：未推播]\n" + text)
            return 2 if wrong else 0
        result = line_notify.send_once(event, text, auth=auth)
        print(result["message"])
        if result.get("status") == "accepted" and data["as_of"] == day:
            due = {key(r) for r in data["rows"] if r["state"] == "sell"}
            told = {k: n for k, n in told.items() if k in due}
            remember(MEMORY, start, told | {key(r): told.get(key(r), 0) + 1 for r in new})
        return 2 if wrong else 0                    # 2：已提醒，但行情或大盤資料沒更新
    except line_notify.NotificationError as exc:
        print("LINE 通知：" + str(exc), file=sys.stderr)
        return 1
    except Exception as exc:                        # 不回顯內容，避免把連線字串或持股印進日誌
        print(f"LINE 通知：處理失敗（{type(exc).__name__}），今晚沒有檢查賣出條件。", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
