"""每晚更新 Brooks 月選的狀態，月底自動存名單，並計算已存名單目前的結果。網頁 /brooks 讀這裡寫出的檔案。

另外每晚存一份「每日短線」名單並計算實際紀錄，做法在 nk_daily.py。

用法：
    python monthly.py                     最近一個交易日，寫到 stockselect/backend/.local/brooks/latest.json
    python monthly.py --date 2026-10-30   指定日期，只看狀態，不存名單
    python monthly.py --no-save           不存名單，月選與每日短線都不存
    python monthly.py --out PATH          寫到別的檔案
    python monthly.py --dsn DSN           資料庫連線，沒給就用環境變數 DATABASE_URL 或 .env

月選名單只在每月最後一個交易日存進 goal80/forward/，存過就不再更改。當晚電腦沒開，下一次執行會補存上個月底的名單。
每日短線沒有更新成功時，月選照常寫出，只是結束代碼為 1，讓每晚更新標成失敗。
規則與成績見 ai_brook/I_Brooks_有效策略.md。
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "stockselect" / "backend" / ".local" / "brooks" / "latest.json"
FIRST = "2026-12-31"   # 第一份正式名單。更早的月底不補，避免把回測混進前瞻紀錄
PLANS = {"s1": ("S1", "S1籃"), "s1e": ("S1電短", "S1電短"), "c1b": ("C1", "C1籃"), "g1t": ("G1", "G1台籃")}
STATE = {"持有中": "持有中", "下個交易日開盤停利": "明天開盤全部賣出", "下個交易日開盤期滿": "明天開盤全部賣出", "停利": "已停利", "期滿": "已到期賣出", "等待買進": "等待買進"}


def pending(days, saved, today_is_end, first=FIRST):
    """還沒存的月底：上個月最後一個交易日，以及今天（如果今天就是月底）。days 為由舊到新的交易日。"""
    if not days:
        return []
    last = [d for d in days if d[:7] < days[-1][:7]]
    want = last[-1:] + ([days[-1]] if today_is_end else [])
    return [d for d in want if d >= first and d not in saved]


def add_months(month, n):
    y, m = map(int, month.split("-"))
    k = y * 12 + m - 1 + n
    return f"{k // 12}-{k % 12 + 1:02d}"


def spoken(month):
    y, m = month.split("-")
    return f"{y} 年 {int(m)} 月底"


# s1.py 的 C1 說明用「第二批」，網頁上只有這一種買點，改成直接說要不要買
C1_WORDS = {"第二批先不動用": "先不買", "等站回再買第二批": "等站回再買", "今天是第二批的訊號": "今天是買點", "第二批的訊號已經出現過": "這次大跌的買點已經過了"}


def plain(note):
    for a, b in C1_WORDS.items():
        note = note.replace(a, b)
    return note


def next_step(run, gap, month, is_end):
    """S1 不能買時，最早哪個月底可以買。這個月還沒收完時，月底仍可能跌破均線。"""
    if run >= 20:
        first = add_months(month, 11 if is_end else 10)
        return f"月收盤跌破 20 個月均線之後，還要再等 10 個月，最早 {spoken(first)}。過去六次都等了 17 到 22 個月。"
    if gap < 10:
        return f"再等 {10 - gap} 個月，最早 {spoken(add_months(month, 10 - gap))}。"
    return "每月最後一個交易日收盤後看一次名單，隔天開盤買。"


def strategies(state):
    """四種策略目前的狀態。tone 為 yes 可以買、small 小額、wait 先等。"""
    run, on = state["run"], state["crash_on"]
    picks = "、".join(f"{r['id']} {r['name']}" for r in state["g1_picks"])
    china = any(r["market"] in ("上海", "深圳") for r in state["g1_picks"])
    return [
        dict(id="S1", name="平穩強勢股", buy="S1 名單前 10 到 20 檔，等額買一籃", tone="yes" if state["allowed"] else "wait",
             label="可以買" if state["allowed"] else "不能買", why=state["reason"], next=state["next"],
             stats="台股 1993–2022 年 90.4% 獲利、每籃 +17.1%。合理期待 85% 至 90%、+14% 至 +17%", limit="最多七成資金"),
        dict(id="C1", name="大跌後站回均線", buy="S1 名單 20 檔，或 0050", tone="yes" if state["c1_signal"] else "wait",
             label="今天是買點" if state["c1_signal"] else "等訊號",
             why=state["c1_note"] or "加權指數沒有從一年高點回落 25%，目前用不到。",
             next="隔天開盤買，賣法和 S1 整籃相同。" if state["c1_signal"] else "觸發大跌後，先有一個月底收在 20 個月均線之下，之後第一次月底站回，隔天開盤買。",
             stats="買指數 86.3% 獲利、+15.4%，1930 年起 36 個指數", limit="最多三成資金"),
        dict(id="E1", name="0050 循環", buy="0050，先買一半，跌 15% 再買一半", tone="small" if run >= 20 or on else "yes",
             label="先用一半以下資金" if run >= 20 or on else "可以買",
             why=(f"大盤已連續 {run} 個月在均線之上，過去這時候買只有 84.5% 獲利、+8.2%。" if run >= 20
                  else f"大盤在 {on} 觸發大跌，途中可能再跌。" if on else "手上沒有部位時，每個月底都可以開始。"),
             next="一次只做一筆，賣出後的下一個月底再開始。",
             stats="台股大盤 1990–2022 年 96.7% 獲利、+14.6%，海外 90.0%、+11.4%", limit="一次一筆"),
        dict(id="G1", name="國家籃，台股掛牌", buy="允許的市場取前 3 檔 ETF", tone="yes" if picks else "wait",
             label="可以買" if picks else "先等",
             why=(f"允許的市場有 {state['g1_allowed']} 個：{picks}。" + ("名單有中國時過去只有 78.1% 獲利，可以跳過這個月。" if china else "")
                  if picks else f"允許的市場只有 {state['g1_allowed']} 個，要 2 個以上才買。"),
             next="月底收盤後確認，隔天開盤等額買，賣法和 S1 整籃相同。" if picks else "允許的市場滿 2 個。", stats="1991–2023 年 88.6% 獲利、+14.8%", limit="獨立一份資金"),
    ]


def rounded(v, n=1):
    return None if v is None or v != v else round(float(v), n)


def records(s1, index):
    """已存名單目前的結果，新的在前面。"""
    import pandas as pd
    out = []
    for key, (name, plan) in PLANS.items():
        f = s1.KEEP / f"{key}_signals.csv"
        if not f.exists():
            continue
        z = pd.read_csv(f, dtype=str, encoding="utf-8-sig")
        for day, v in z.groupby("signal", sort=False):
            after = [d for d in index.index if d > day]
            codes, names = v.stock_id.tolist(), dict(zip(v.stock_id, v["name"]))
            row = dict(signal=day, strategy=name, allowed=bool((v.allowed == "是").all()), reason=v.reason.iloc[0], count=len(codes),
                       recorded=v.recorded.iloc[0], state="等待買進", bought=None, date=None, day=0, avg=None, net=None, goal=None, left=None,
                       avg10=None, index=None, winners=None, missing=[], stocks=[dict(id=c, name=names[c], pct=None) for c in codes])
            if after:
                r = s1.crate(codes, after[0], index, plan)
                if "淨報酬" in r:
                    row.update(state=STATE.get(r["狀態"], r["狀態"]), bought=r["買進日"], date=r["日期"], day=int(r["天數"]), avg=rounded((r["平均"] - 1) * 100),
                               net=rounded(r["淨報酬"] * 100), goal=rounded(r["明天目標"] * 100, 0) if "明天目標" in r else None, left=r.get("剩幾日"),
                               winners=r["賺錢"], missing=r["沒買到"], index=rounded((index[r["日期"]] / index[day] - 1) * 100),
                               stocks=[dict(id=c, name=names[c], pct=rounded(r["明細"][c] * 100) if c in r["明細"] else None) for c in codes])
                    if len(codes) >= 20:
                        ten = s1.crate(codes[:10], after[0], index, plan)
                        row["avg10"] = rounded(ten["淨報酬"] * 100) if "淨報酬" in ten else None
                else:
                    row["state"] = r["狀態"]
            out.append(row)
    return sorted(out, key=lambda r: (r["signal"], r["strategy"]), reverse=True)


def previous(path):
    """上一次寫出的每日短線資料，沒有就回傳空的。"""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")).get("short") or {}
    except (OSError, ValueError, AttributeError):
        return {}


def short_term(index, save, old):
    """每日短線的名單與實際紀錄。出錯時沿用上一次的內容並註明，不影響月選。"""
    try:
        import nk_daily
        return nk_daily.snapshot(index, save)
    except Exception as e:
        print(f"  每日短線更新失敗：{type(e).__name__} {e}")
        return dict(old, warning="今天的每日短線沒有更新成功，下面是上一次的內容。")


def snapshot(day=None, save=True, old=None):
    import pandas as pd
    import s1
    index = s1.series(None)
    s = index[index.index <= day] if day else index
    day = s.index[-1]
    notes = []
    if save:
        f = s1.KEEP / "s1_signals.csv"
        saved = set(pd.read_csv(f, dtype=str, encoding="utf-8-sig").signal) if f.exists() else set()
        for d in pending(index.index.tolist(), saved, s1.months_end(index.index[-1])):
            notes += s1.save(d, index)
    allow, why, on, ok, close, ema, ma60 = s1.verdict(s, day)
    w = s1.months_above(s).iloc[-1]
    lst, _, eligible, lst_e, eligible_e = s1.pick(day, s, with_elec=True)
    signal, note = s1.second_batch(s, day)
    markets, g1 = s1.world(day, s)
    is_end = s1.months_end(day)
    five = s.iloc[-1200:].mean()
    state = dict(close=rounded(close, 0), ema20=rounded(ema, 0), ma60=rounded(ma60, 0), run=int(w.run), gap=int(w.gap) if w.gap < 900 else None,
                 above_five_year=rounded((close / five - 1) * 100, 0), allowed=bool(allow), reason=why + "。", next=next_step(int(w.run), int(w.gap), day[:7], is_end),
                 crash_on=on, crash_ok=ok, c1_signal=bool(signal), c1_note=(plain(note) + "。") if note else "", g1_allowed=int(markets.允許.sum()),
                 g1_picks=[dict(id=r.代號, name=r.名稱, market=r.市場) for r in g1.itertuples()])
    to_rows = lambda d: [dict(rank=k + 1, id=r.代號, name=r.名稱, close=rounded(r.收盤, 2), from_high=rounded(r.距高點),
                              daily_move=rounded(r.日波動, 2), amount=rounded(r.成交額億, 2)) for k, r in enumerate(d.itertuples())]
    return dict(as_of=day, generated=pd.Timestamp.now().strftime("%Y-%m-%d %H:%M"), is_month_end=bool(is_end), notes=notes, market=state, strategies=strategies(state),
                eligible=int(eligible), list=to_rows(lst), eligible_elec=int(eligible_e), list_elec=to_rows(lst_e),
                markets=[dict(market=r.市場, id=r.代號, name=r.名稱, run=int(r.連續月數), allowed=bool(r.允許), close=rounded(r.收盤, 2)) for r in markets.itertuples()],
                records=records(s1, index), first_record=FIRST, short=short_term(s, save, old or {}))


def write(data, path):
    """先寫暫存檔再換名，網頁不會讀到寫一半的內容。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, allow_nan=False), encoding="utf-8")
    tmp.replace(path)


def main(argv=None):
    ap = argparse.ArgumentParser(description="更新 Brooks 月選的狀態、月底名單與已存名單的結果")
    ap.add_argument("--dsn", default="")
    ap.add_argument("--date", default=None)
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--no-save", action="store_true")
    a = ap.parse_args(argv)
    if a.dsn:
        os.environ["DATABASE_URL"] = a.dsn
    data = snapshot(a.date, save=not (a.no_save or a.date), old=previous(a.out))
    write(data, a.out)
    m = data["market"]
    print(f"Brooks 月選　資料日 {data['as_of']}　S1 {'可以買' if m['allowed'] else '不能買'}：{m['reason']}　已存 {len(data['records'])} 份名單")
    for n in data["notes"]:
        print("  " + n)
    d = data["short"]
    if d.get("list"):
        print(f"每日短線　{d['as_of']} 前 5 檔 " + "、".join(f"{r['id']} {r['name']}" for r in d["list"] if r["buy"]) + f"　{'可以買' if d['market']['allowed'] else '不能買，只對照'}　已存 {d['days']} 天")
    for text in (d.get("warning"), d.get("note")):
        if text:
            print("  " + text)
    print(f"  寫到 {a.out}")
    return 1 if d.get("warning") else 0


if __name__ == "__main__":
    sys.exit(main())
