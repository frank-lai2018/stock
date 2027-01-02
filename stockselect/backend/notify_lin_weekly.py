"""強哥週四名單的 LINE 推播：正式策略（引擎二）與研究基準兩套名單，並標明大盤現在能不能買。

nightly.py 每週四更新完 .local/lin_forward（lin_forward 工作）後執行，名單和 /lin-screener 網頁、前瞻登錄同一份。
只讀快取，不連資料庫、不改任何紀錄；和每晚兩則日報（型態突破、強哥圖卡版）分開發送、分開防重。
行情或加權指數還沒更新到當天時不發舊名單，改發一則提醒。休市的週四不發。研究用，不是投資建議。

    python notify_lin_weekly.py --dry-run [--date 2026-12-24]   # 只預覽，任何一個快取內的週四都可以
    python notify_lin_weekly.py                                 # 當天是週四才會發；同一天只發一次
"""
import argparse
import sys
from datetime import date, datetime

from app.services import line_notify, notification_calendar
from app.services.lin import lin_screener as screen

STARS = {True: "★", False: ""}


def tradable(market):
    """大盤那幾行：能不能買，和手上照這套規則買的要不要全賣。"""
    above = market["above_ma60"]
    lines = [f"大盤：{'可以買 ✅' if above else '現在不要買 ⛔'}",
             f"加權 {market['taiex']:,.0f}，在季線 {market['taiex_ma60']:,.0f} {'上面' if above else '下面'}"
             f"{'' if above else '，名單只做紀錄'}"]
    if market["bear_exit"]:
        days = market["bear_days"]
        lines.append("加權和電子股平均都在季線下：" + ("今天剛成立，照這兩套買的，下一個交易日開盤全賣" if days == 1 else
                                                   f"已經 {days} 個交易日，照這兩套買的應該都賣掉了"))
    return lines


def stock(r):
    """一檔一行；營收是近三個月合計的年增率。"""
    parts = [f"・{STARS[bool(r.get('seed'))]}{r['name']} {r['stock']}", f"收 {r['close']:,.1f}", f"營收 {r['yoy3']:+.0f}%"]
    return "｜".join(parts + ([f"型態 {r['q']}/4"] if r["engine"] == "Q" else []))


def section(data, engine, title, no):
    """一套名單；研究基準照先買順序分段。"""
    state = next(s["state"] for s in data["strategies"] if s["id"] == engine)
    rows = [r for r in data["rows"] if r["engine"] == engine]
    if state == "這次算不出來":
        return [f"【{title}】這次算不出來，請看網頁上的說明"]
    if not rows:
        return [f"【{title}】這週沒有"]
    lines, last = [f"【{title}】{len(rows)} 檔{no}"], None
    for r in rows:
        if engine == "Q" and r["order"] != last:
            last = r["order"]
            lines.append("先買順序" + last)
        lines.append(stock(r))
    return lines


def render(data):
    above = data["market"]["above_ma60"]
    no = "" if above else "（不買）"
    lines = [f"📋 強哥週四名單 {data['as_of']}", *tradable(data["market"]), "",
             *section(data, "E2", "正式策略｜AI 硬體週線突破", no), "",
             *section(data, "Q", "研究基準｜電子股週線突破，觀察中", no), ""]
    if any(r.get("seed") for r in data["rows"] if r["engine"] == "E2"):
        lines.append("★ 核心或受惠股，正式策略先買")
    lines += ["買：下一個交易日開盤，兩套分開算，每套最多十檔、每檔一成；照先買順序，同一順序不分先後",
              "賣：跌 20% 停損；收盤比買進後最高的收盤價低 15%，隔天賣；加權和電子股平均都跌破季線，隔天全賣",
              "買了請記到交易帳，每晚會檢查，該賣時另外提醒",
              "研究基準還在觀察，2026-12-24 才開始留紀錄。研究用，不是投資建議。"]
    return "\n".join(lines)


def weekly(day):
    """(名單, 不能發的原因, 休市原因)，三者只有一個有值。"""
    try:
        data = screen.report(day.isoformat())
    except (ValueError, FileNotFoundError):         # 快取裡沒有這一天
        closed = notification_calendar.closed_reason(day)
        return None, None if closed else "行情還沒有更新到今天", closed
    except Exception as exc:
        return None, f"名單算不出來（{type(exc).__name__}）", None
    if data["market"]["above_ma60"] is None:
        return None, "加權指數還沒有更新到今天，無法判斷大盤能不能買", None
    return data, None, None


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(description="強哥週四名單 LINE 推播（正式策略＋研究基準）")
    ap.add_argument("--date", help="名單日期 YYYY-MM-DD，預設今天；不是今天時只能搭配 --dry-run")
    ap.add_argument("--dry-run", action="store_true", help="只預覽，不發 LINE")
    args = ap.parse_args(argv)
    today = datetime.now(screen.fw.TZ).date()
    day = date.fromisoformat(args.date) if args.date else today
    if day.weekday() != 3:
        print("強哥週四名單只在週四發送，略過。")
        return 0
    try:
        auth = None if args.dry_run else line_notify.credentials()
        if not args.dry_run and auth is None:
            print("未設定 LINE 環境變數，略過通知。")
            return 0
        if not args.dry_run and day != today:
            print("歷史或未來日期，略過 LINE 推播。")
            return 0
        data, wrong, closed = weekly(day)
        if closed:
            print(f"{closed}，這週沒有名單。")
            return 0
        if wrong:
            key, text = f"weekly-failure/{day}/lin", (f"⚠️ 強哥週四名單 {day}\n{wrong}，今晚先不發，避免拿舊資料選股。\n"
                                                      "資料補上以後，當天可以再執行 notify_lin_weekly.py 補發。")
        else:
            key, text = f"weekly/{day}/lin/{screen.VERSION}", line_notify.fit_text(render(data))
        if args.dry_run:
            print("[預覽：未推播]\n" + text)
        else:
            print(line_notify.send_once(key, text, auth=auth)["message"])
        return 2 if wrong else 0            # 2：已提醒，但名單沒有發出
    except line_notify.NotificationError as exc:
        print("LINE 通知：" + str(exc), file=sys.stderr)
        return 1
    except Exception as exc:                # 不回顯內容，避免把設定印進日誌
        print(f"LINE 通知：處理失敗（{type(exc).__name__}），名單沒有發出。", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
