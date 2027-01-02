r"""nightly.py — 排程大腦：每晚無腦執行這一支，由它依「今天日期」自動判斷該跑哪些更新。

你只要每晚跑：
  python nightly.py --dsn "postgresql://frank:pwd@localhost:5432/twstock"
（或設環境變數 DATABASE_URL / FINMIND_TOKEN 後直接 python nightly.py）

補跑：完整 nightly 會先自動補近 14 天缺漏的交易日（見下方 backfill）。更早的缺口才手動補（例：漏了 9/3、9/4
兩個交易日）：依日期先後跑，只有最後一天讓它 refresh（mv_stock_snapshot 刷新一次要 ~200 秒，不必每天刷）：
  python nightly.py --only daily --date 2026-09-03 --skip-refresh
  python nightly.py --only daily --date 2026-09-04
連線字串請走環境變數，別寫進這個檔（本檔有進版控）：
  PowerShell：$env:DATABASE_URL = "postgresql://USER:PASSWORD@localhost:5432/twstock"
  或每條指令帶 --dsn "$env:DATABASE_URL"

它管理的工作與排程規則：
  backfill   排在 daily 前：補抓近 14 天「官方休市表判定應開市、price_daily 卻沒有資料」的交易日（電腦沒開、
               端點晚到或當晚失敗），依日期先後各跑一次 daily_update。非必要工作，失敗只在 LINE 日報列警告。
  daily      每晚都跑 daily_update.py（股價+官方除權息/減資/分割+還原價+法人+融資+PER）；非交易日腳本自己會跳過。
               還原價以上市櫃官方表為主（fetch_corp_actions.py，每晚 9 個請求），還原因子有變的股票自動整段重灌。
               官方休市表判定應開市、且已過 20:00 時，上市或上櫃任一邊沒資料不當成休市：每 10 分鐘重試、
               最多 3 次，仍沒有就失敗（必要工作失敗 → LINE 改發更新告警）。
  chips      排在 daily 後：用資料庫實際筆數核對近 14 天（含當晚）的法人／融資／外資持股，低於當日有股價檔數
               九成的日期重抓一次，仍不完整就標失敗（非必要工作，LINE 日報列警告），隔晚再試。更早的缺口手動補：
               python nightly.py --only chips --date 2026-08-20   （核對該日往前 14 天）
  holderdist 每晚檢查 update_holderdist.py（集保股權分散；TDCC 週資料，idempotent 自動抓最新週 + 存快照）。
  revenue    每月 11~20 號跑 update_revenue.py（月營收；cheap，順便補晚申報者）。
  quarterly  每晚跑 update_fundamentals_opendata.py（TWSE/櫃買 opendata 當期財報，全市場
               約 10 個請求、幾分鐘）。各家申報時間不一，每晚重跑才會陸續補齊。
  dividend   股利旺季 5~8 月「週日」每週跑一次 update_fundamentals.py --preset dividend（重工作）。
               更新 dividend 表（個股頁股利政策等）；還原價已改用官方除權息表，這裡只當官方還沒抓到時的後備。
  capreduction 減資（dividend 同理，還原價只拿它當後備）：綁季報窗口的「週日」跑，狀態檔防重（本季一次）。且**避開股利
               旺季**（5~8 月週日都被 dividend 佔用）→ 實際只在 4 月（Q4 窗口）與 11 月（Q3 窗口）
               各跑一次，一年兩次。要臨時補：python nightly.py --only capreduction

重工作為何只排週日：capreduction / dividend 走 FinMind 逐檔抓，約 2,300 檔，撞每小時上限
        （run_nightly.bat 設 FINMIND_MAX_PER_HOUR=550，帳號額度 600 留緩衝）就得睡到視窗釋放
        ≈ 4~5hr，平常上班日晚上跑不完。真的要在平日補跑：python nightly.py --only dividend
        （--only 會忽略此限制）。季報原本也是重工作（3 資料集 ≈ 6,900 次 ≈ 13hr），已改走 opendata。
        限流用量記在 finmind_rate_state.json，跨行程共用：同一晚先跑 dividend 再跑 capreduction
        不會各自重新計數，合計仍受 550/hr 約束。
  etfnav     每晚固定跑 fetch_etf_nav.py（ETF 淨值/折溢價/規模；mis.twse 單一請求，便宜）。
  etfhold    每晚固定跑 fetch_active_etf.py（主動式 ETF 每日持股 → 算進出 etf_flow；13 家投信官網，
               冪等、自動補近 10 個交易日的缺口）。各家傍晚到晚上才陸續公布，run_nightly.bat 在整套跑完後
               會再補抓一次：python nightly.py --only etfhold --skip-refresh（晚上 9 點後執行）。說明見 主動ETF追蹤設計.md。
               某檔持股落後滿 3 個交易日時 LINE 日報會提醒，之後每 5 個交易日再提醒一次。
  etfbacktest 每週第一次執行時跑 backtest_etf_flow.py（主動 ETF 進出訊號回測＋持股籃策略回測；約 20 秒，
               狀態檔防重）。不限週日：平日才執行 nightly 也會每週更新一次。
  tpexchain  每月第一個晚上跑 fetch_tpex_chain.py（櫃買產業價值鏈 → 族群 L2；約 1 分鐘，狀態檔防重）。
  theme      每晚固定跑 build_theme_daily.py（族群熱度 → theme_daily；約 10 秒，log 會印當天族群排行）。
               排在 tpexchain 之後，當月新成分當晚就生效。說明見 族群分類設計.md。
  usprice    每晚固定跑 us_stock/fetch_us_prices.py（美股日線 → us_price_daily；Yahoo 約 80 檔、40 秒）。
               美股前一晚已收盤；台灣晚上 9 點半後執行時，盤中那根會自動丟掉。
  ustheme    每晚固定跑 us_stock/build_us_theme_daily.py（美股題材熱度 → us_theme_daily，log 印美台題材對照；幾秒）。
               排在 theme 之後，對照才用得到當天的台股熱度。說明見 美台題材對照.md。
  renko      每晚固定跑 renko_etl.py（磚形圖/三線反轉狀態 → renko_state；全市場約 35 秒）。
               **必須排在 refresh 之前**，否則選股視圖 join 到的是昨天的狀態。
  refresh    以上跑完後，刷新選股物化視圖 mv_stock_snapshot（選股器同步最新；--skip-refresh 可略過）。
  decision   refresh 成功後保存今日決策中心候選、結算到期觀察，累積分數校準資料。
  line       完整夜間更新完成後，分別推播型態突破、強哥圖卡研究版＋趨勢持有60日日報。
             必要工作失敗改發更新告警；歷史補跑、單一工作與休市不發正常日報。
  lin_forward LINE 日報之後跑 stockselect/backend/research/research_lin_forward.py daily（強哥雙策略第十一輪，約 1 分鐘）：
               唯讀重建 .local/lin_forward 快取（/lin-screener 網頁讀這份）、登錄當日名單、對帳 15% 移動停利／
               雙破季線清倉，寫 research/lin_forward/。daily 失敗就略過（不用不完整行情登錄 append-only 紀錄）。
               寫完後接著更新研究基準（research/research_lin_forward_q.py：電子九業 Q＋三層排序、三成後放寬停利）的
               q_*.csv 與 q_latest.md，最後封存熟股、新股與研究原排名到 .local/lin_predictions.sqlite3。
               若後續步驟失敗，雙引擎紀錄仍完整，本工作會標成失敗。
               手動補跑：python nightly.py --only lin_forward（不發 LINE）
  line_lin_exits lin_forward 之後用 LINE 發強哥規則的逐檔賣出提醒（notify_lin_exits.py，幾秒）：交易帳上的股票碰到停損、
               從最高收盤價回落 15% 或大盤轉弱，當晚提醒隔天開盤賣。沒有新的該賣就不發；同一筆最多提醒三個晚上。
               行情沒更新到當天時改發一則說明。和其他日報一樣只在完整 nightly 發，同一天只發一次。
  line_lin_weekly 週四 lin_forward 之後用 LINE 發強哥週四名單（notify_lin_weekly.py，約 10 秒）：正式策略與研究基準兩套，
               標明大盤能不能買。行情沒更新到當天時改發提醒。和其他日報一樣只在完整 nightly 發，同一天只發一次。
  line_holdings  最後一則 LINE：持股診斷（notify_holdings.py，幾秒）。交易帳上還沒賣的每一筆買進，照兩份日報的出場條件
               （8% 停損、50 日線、60 個交易日）檢查，自成一則，不放進其他通知。沒有持股、休市或行情沒更新到當天時不發。
  brooks     lin_forward 之後跑 ai_brook/brooks_research/monthly.py（Brooks 月選，約 10 秒）：更新大盤狀態、S1 名單與
               已存名單的結果，寫 stockselect/backend/.local/brooks/latest.json（/brooks 網頁讀這份）。每月最後一個
               交易日把名單存進 ai_brook/brooks_research/goal80/forward/，存過不再更改；當晚漏跑，下次會補存上個月底。
               另外每晚存一份「每日短線」名單到 .local/brooks/short/ 並追蹤結果（nk_daily.py）；隔天開盤後才補跑的不存，
               當天沒有名單時本工作標成失敗，月選部分照常更新。
               daily 失敗就略過。不發 LINE；手動補跑：python nightly.py --only brooks

防重複：quarterly / dividend 是 FinMind 逐檔的重工作，用狀態檔 nightly_state.json 記錄
        「本季/本週已完成」，跨夜自動不重跑（daily / revenue 便宜則照排程窗口每晚跑）。

其他用法：
  python nightly.py --plan                      # 只印「今天會跑哪些、為什麼」，不執行
  python nightly.py --only quarterly --dsn ...  # 強制只跑某工作（忽略排程/狀態檔）
  python nightly.py --skip capreduction --dsn ...  # 今晚略過某支重工作，其餘照排程跑
  python nightly.py --date 2026-08-15 --plan    # 模擬某天的排程決策
"""
import argparse
import json
import os
import subprocess
from collections import deque
from stockselect.backend.app.repositories.pipeline_monitor import recording, track
from stockselect.backend.app.services.notification_calendar import closed_reason
from stock_paths import HOLDERS_DIR
import sys
import tempfile
from datetime import date, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(HERE, "nightly_state.json")
DAILY = os.path.join(HERE, "daily_update.py")
CHIPS = os.path.join(HERE, "update_chips.py")                  # 法人／融資／PER／外資持股（by-date 全市場）
REVENUE = os.path.join(HERE, "update_revenue.py")
FUND = os.path.join(HERE, "update_fundamentals.py")
FUND_OPEN = os.path.join(HERE, "update_fundamentals_opendata.py")   # 財報走 TWSE/櫃買 opendata（便宜）
HOLDERDIST = os.path.join(HERE, "update_holderdist.py")
ETFNAV = os.path.join(HERE, "fetch_etf_nav.py")
ACTIVEETF = os.path.join(HERE, "fetch_active_etf.py")         # 主動式 ETF 持股 → etf_flow 進出
ETFBACKTEST = os.path.join(HERE, "backtest_etf_flow.py")      # 主動式 ETF 進出訊號回測
TPEXCHAIN = os.path.join(HERE, "fetch_tpex_chain.py")          # 櫃買產業價值鏈 → 族群 L2
THEME = os.path.join(HERE, "build_theme_daily.py")             # 族群熱度 → theme_daily
US_DIR = os.path.join(HERE, "us_stock")                        # 美股相關（美台題材對照）都在這個資料夾
USPRICE = os.path.join(US_DIR, "fetch_us_prices.py")           # 美股日線 → us_price_daily
USTHEME = os.path.join(US_DIR, "build_us_theme_daily.py")      # 美股題材熱度 → us_theme_daily＋美台對照
BACKTEST_DIR = os.path.join(HERE, "stockselect", "backend")   # 回測腳本在後端（需 import app）
BACKTEST = os.path.join(BACKTEST_DIR, "backtest_patterns.py")
WALK_FORWARD = os.path.join(BACKTEST_DIR, "backtest_decision_center.py")
RENKO = os.path.join(BACKTEST_DIR, "renko_etl.py")            # 磚形圖狀態（同樣需 import app）
WAVE_COST = os.path.join(BACKTEST_DIR, "wave_cost_etl.py")    # 全市場波段成本線（投信/外資 FIFO + 突破 VWAP）
DECISION_CAPTURE = os.path.join(BACKTEST_DIR, "capture_daily_decisions.py")
LINE_NOTIFY = os.path.join(BACKTEST_DIR, "notify_daily_decision.py")
LIN_FORWARD = os.path.join(BACKTEST_DIR, "research", "research_lin_forward.py")   # 強哥雙策略快取＋前瞻登錄對帳
LIN_WEEKLY = os.path.join(BACKTEST_DIR, "notify_lin_weekly.py")       # 強哥週四名單 LINE（正式策略＋研究基準）
LIN_EXITS = os.path.join(BACKTEST_DIR, "notify_lin_exits.py")         # 強哥規則逐檔賣出提醒 LINE（交易帳上的股票）
HOLDINGS = os.path.join(BACKTEST_DIR, "notify_holdings.py")           # 持股診斷 LINE（自成一則，每晚最後發）
BROOKS = os.path.join(HERE, "ai_brook", "brooks_research", "monthly.py")   # Brooks 月選：狀態、月底名單、已存名單的結果


def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


# ---------- 排程規則：回傳今天各工作的決策 ----------

# FinMind 逐檔抓的重工作：約 2,300 檔 × 資料集，撞每小時上限（run_nightly.bat 設
# FINMIND_MAX_PER_HOUR=550）就得睡到視窗釋放 → 平常上班日晚上跑不完，一律排週日。
#   capreduction / dividend 各 1 資料集 ≈ 2,300 次 ≈ 4~5hr（兩者同日跑則共用額度，會接著排隊）
# （季報原本 3 資料集 ≈ 6,900 次 ≈ 23hr，已改走 TWSE/櫃買 opendata，見 update_fundamentals_opendata.py）
JOBS = ["backfill", "daily", "chips", "broker_inbox", "memory", "market_activity", "main_cost", "broker_rankings",
        "holderdist", "revenue", "quarterly", "dividend",
        "capreduction", "etfnav", "etfhold", "etfbacktest", "tpexchain", "theme", "usprice", "ustheme",
        "renko", "wave_cost", "backtest", "walkforward", "lin_forward", "brooks"]   # --only / --skip 可指定的工作名
# 決策與 LINE 通知之後才跑，不拖延日報。main_cost 逐檔連線約 15 分鐘，排最後才不會耽誤或連累前兩項
POST_NOTIFY = ("broker_rankings", "lin_forward", "brooks", "main_cost")
BACKFILL_DAYS = 14                                # backfill、chips 回看的日曆天數（約 10 個交易日）
CHIP_TABLES = {"inst_trades": "法人", "margin_trading": "融資", "shareholding": "外資持股"}
ETF_LAG, ETF_REMIND = 3, 5                         # 主動 ETF 持股落後幾個交易日開始在 LINE 提醒、之後隔幾個交易日再提醒
CHIP_SHARE = 0.9                                  # 籌碼檔數低於當日有股價檔數的九成 = 沒抓完整（近 18 個月正常日最低 94%；只少 ETF 時約 81～87%）

HEAVY_DAY = {"capreduction": 6, "dividend": 6}   # 6=週日（季報已改走 opendata，不再是重工作）
HEAVY_NAME = {"capreduction": "減資", "dividend": "股利"}
DAY_NAME = {5: "週六", 6: "週日"}


DIVIDEND_MONTHS = (5, 8)                         # 股利旺季：這幾個月每個週日都跑 dividend


def in_dividend_season(d):
    return DIVIDEND_MONTHS[0] <= d.month <= DIVIDEND_MONTHS[1]


def heavy_why(job):
    """重工作被擋掉時的說明（給 --plan 看）。"""
    return (f"{HEAVY_NAME[job]}為 FinMind 逐檔重工作，平日晚上跑不完 → "
            f"固定排{DAY_NAME[HEAVY_DAY[job]]}")


def on_heavy_day(d, job):
    return d.weekday() == HEAVY_DAY[job]


def due_quarterly(d):
    """今天是否在某季報的更新窗口 → 回傳 (季別標籤, fetch/load 起始日) 或 (None, None)。"""
    y = d.year
    if d.month == 4:                                  # 年報/Q4（前一年，3/31 公告）整個 4 月
        return f"{y - 1}Q4", f"{y - 2}-01-01"
    if d.month == 5 and d.day >= 16:                  # Q1（5/15 公告）
        return f"{y}Q1", f"{y - 1}-01-01"
    if d.month == 8 and d.day >= 15:                  # Q2（8/14 公告）
        return f"{y}Q2", f"{y - 1}-01-01"
    if d.month == 11 and d.day >= 15:                 # Q3（11/14 公告）
        return f"{y}Q3", f"{y - 1}-01-01"
    return None, None


def week_label(d):
    iso = d.isocalendar()
    return f"{iso[0]}W{iso[1]:02d}"


def plan_jobs(d, state, only, skip=()):
    """回傳 [(job, 理由, 是否執行, cmd_extra)]；cmd_extra 供組指令用。
    skip：本次要略過的工作（--skip）；用於「今晚不想跑某支重工作，但其他照跑」。"""
    jobs = []

    # backfill：先補近 BACKFILL_DAYS 天缺漏的交易日，daily 再接著抓今天（還原價與入庫依日期先後）
    run = only in (None, "backfill")
    jobs.append(("backfill", f"補抓近 {BACKFILL_DAYS} 天缺漏的交易日（非必要工作）", run, {}))

    # daily：每晚都跑
    run = only in (None, "daily")
    jobs.append(("daily", "每晚固定（休市日自動跳過；應開市卻沒資料會重試，仍沒有則失敗）", run, {}))
    jobs.append(("chips", f"核對近 {BACKFILL_DAYS} 天法人／融資／外資持股，沒抓完整的日期重抓（非必要工作）", only in (None, "chips"), {}))
    jobs.append(("broker_inbox", "掃描官方分點 CSV 收件夾自動入庫並歸檔（無檔案時立即跳過）", only in (None, "broker_inbox"), {}))
    jobs.append(("memory", "記憶體免費報價自動抓取（依 MEMORY_AUTO_FETCH）＋收件夾 CSV 入庫歸檔", only in (None, "memory"), {}))
    jobs.append(("market_activity", "官方借券／當沖，更新最近三交易日（含修訂）", only in (None, "market_activity"), {}))

    # holderdist：集保股權分散（TDCC 週資料；便宜且 idempotent，每晚檢查自動抓最新週）
    run = only in (None, "holderdist")
    jobs.append(("holderdist", "每晚檢查（TDCC 週更新，自動抓最新一週 + 存快照）", run, {}))

    # revenue：每月 11~20 號
    in_win = 11 <= d.day <= 20
    if only == "revenue":
        run, why = True, "強制 --only revenue"
    elif only is None:
        run = in_win
        why = "在每月 11~20 號窗口" if in_win else f"不在營收窗口（今天 {d.day} 號，需 11~20）"
    else:
        run, why = False, "本次 --only 指定其他工作"
    jobs.append(("revenue", why, run, {}))

    # quarterly：改走 TWSE/櫃買 opendata（全市場當期，約 10 個請求）→ 便宜到可以每晚跑。
    # 不再綁公告窗口/狀態檔：各家申報時間不一，每晚重跑才會把陸續公告的補進來（upsert 冪等）。
    q_label, q_start = due_quarterly(d)
    run = only in (None, "quarterly")
    jobs.append(("quarterly", "每晚檢查（opendata 當期財報，全市場約 10 個請求）", run,
                 {"label": q_label, "start": q_start}))

    # capreduction：減資（還原價會用到）；綁季報窗口跑，狀態檔防重（本季只跑一次）
    # 且避開股利旺季：5~8 月每個週日都被 dividend 佔滿，兩支各 ~4.5hr 的重工作若同晚跑會拖到 ~9hr。
    # → 減資只排「dividend 不跑」的兩個窗口：4 月（Q4）與 11 月（Q3），一年更新兩次。
    #   4 月/11 月都用 --refresh 從 q_start 全量重抓，所以中間發生的減資不會漏，只是延後入庫。
    #   急著要（例如某檔剛減資、要算還原價）：python nightly.py --only capreduction
    done_c = state.get("capreduction")
    if only == "capreduction":
        run, why = True, "強制 --only capreduction"
        c_label = q_label or f"{d.year}Q?"
        c_start = q_start or f"{d.year - 2}-01-01"
    elif only is None:
        c_label, c_start = q_label, q_start
        if q_label is None:
            run, why = False, "不在季報窗口（減資綁季報窗口跑）"
        elif in_dividend_season(d):
            run, why = False, (f"股利旺季（{DIVIDEND_MONTHS[0]}~{DIVIDEND_MONTHS[1]} 月）週日都被 dividend 佔用 → "
                               f"減資只排 4 月／11 月窗口（避免同晚兩支重工作）")
        elif done_c == q_label:
            run, why = False, f"{q_label} 本季已跑過減資（狀態檔）"
        elif not on_heavy_day(d, "capreduction"):
            run, why = False, f"{heavy_why('capreduction')}；{q_label} 窗口內，等最近的週日"
        else:
            run, why = True, f"季報窗口 {q_label}（週日），跑減資"
    else:
        run, why = False, "本次 --only 指定其他工作"
        c_label, c_start = q_label, q_start
    jobs.append(("capreduction", why, run, {"label": c_label, "start": c_start or f"{d.year - 2}-01-01"}))

    # dividend：5~8 月每週一次 + 狀態檔防重
    wl = week_label(d)
    done_w = state.get("dividend")
    if only == "dividend":
        run, why = True, "強制 --only dividend"
    elif only is None:
        if not in_dividend_season(d):
            run, why = False, f"不在股利旺季（{DIVIDEND_MONTHS[0]}~{DIVIDEND_MONTHS[1]} 月）"
        elif not on_heavy_day(d, "dividend"):
            run, why = False, heavy_why("dividend")
        elif done_w == wl:
            run, why = False, f"本週 {wl} 已跑過（狀態檔）"
        else:
            run, why = True, f"股利旺季週日，本週 {wl} 尚未跑"
    else:
        run, why = False, "本次 --only 指定其他工作"
    jobs.append(("dividend", why, run, {"label": wl, "start": f"{d.year}-01-01"}))

    # etfnav：ETF 每日淨值/折溢價/規模（mis.twse 單一請求，便宜；每晚固定，收盤後）
    run = only in (None, "etfnav")
    jobs.append(("etfnav", "每晚固定（ETF 淨值/規模，單一請求）", run, {}))

    # etfhold：主動式 ETF 每日持股（各投信官網）→ 算進出 etf_flow。冪等，每次自動補近 10 個交易日的缺口，
    # 所以某晚還沒公布或失敗，下一次（run_nightly.bat 最後的補抓或隔晚）會自己補上。要排在 daily 之後（金額用當日收盤價）。
    run = only in (None, "etfhold")
    jobs.append(("etfhold", "每晚固定（主動 ETF 持股＋進出；自動補近 10 日缺口）", run, {}))

    # etfbacktest：主動 ETF 進出訊號回測＋持股籃策略（約 20 秒）。每週第一次執行時跑，狀態檔防重；不綁週日，
    # 平日才跑 nightly 的人也會每週更新。排在 etfhold 之後，才用得到當天新抓的進出。
    done_eb = state.get("etfbacktest")
    if only == "etfbacktest":
        run, why = True, "強制 --only etfbacktest"
    elif only is None:
        run = done_eb != wl
        why = f"本週 {wl} 尚未跑主動 ETF 回測" if run else f"本週 {wl} 已跑過主動 ETF 回測（狀態檔）"
    else:
        run, why = False, "本次 --only 指定其他工作"
    jobs.append(("etfbacktest", why, run, {"label": wl}))

    # tpexchain：櫃買產業價值鏈（族群 L2）每月一次；平台更新不頻繁，也對網站友善。狀態檔防重。
    ml = f"{d:%Y-%m}"
    done_t = state.get("tpexchain")
    if only == "tpexchain":
        run, why = True, "強制 --only tpexchain"
    elif only is None:
        run = done_t != ml
        why = f"本月 {ml} 尚未更新產業鏈" if run else f"本月 {ml} 已更新過產業鏈（狀態檔）"
    else:
        run, why = False, "本次 --only 指定其他工作"
    jobs.append(("tpexchain", why, run, {"label": ml}))

    # theme：族群熱度（全市場約 10 秒，冪等）。排在 tpexchain 之後，當月新成分當晚就生效。
    run = only in (None, "theme")
    jobs.append(("theme", "每晚固定（族群熱度 → theme_daily，約 10 秒）", run, {}))

    # usprice／ustheme：美股日線＋美股題材熱度與美台對照（便宜、冪等）。ustheme 排在 theme 之後，
    # 對照報表才用得到當天的台股熱度；usprice 失敗時 ustheme 照跑，用庫裡現有的美股資料。
    run = only in (None, "usprice")
    jobs.append(("usprice", "每晚固定（美股日線，Yahoo 約 80 檔、40 秒）", run, {}))
    run = only in (None, "ustheme")
    jobs.append(("ustheme", "每晚固定（美股題材熱度 → us_theme_daily，印美台對照）", run, {}))

    # renko：磚形圖/三線反轉狀態（全市場 ~35 秒，冪等）。要在 refresh 之前跑完，
    # 選股視圖才 join 得到今天的狀態。非交易日重跑結果相同，成本低就不特別擋。
    run = only in (None, "renko")
    jobs.append(("renko", "每晚固定（磚形圖狀態 → renko_state，約 35 秒；須早於 refresh）", run, {}))

    run = only in (None, "wave_cost")
    jobs.append(("wave_cost", "每晚固定（投信/外資 FIFO 與突破 VWAP → wave_cost_state，約 20 秒）", run, {}))

    # backtest：型態回測，每週一次（週日跑；重工作 ~數十分鐘，狀態檔防重）
    done_bt = state.get("backtest")
    if only == "backtest":
        run, why = True, "強制 --only backtest"
    elif only is None:
        if d.weekday() != 6:
            run, why = False, "型態回測每週日跑（重工作）"
        elif done_bt == wl:
            run, why = False, f"本週 {wl} 已跑過回測（狀態檔）"
        else:
            run, why = True, f"週日型態回測，本週 {wl} 尚未跑"
    else:
        run, why = False, "本次 --only 指定其他工作"
    jobs.append(("backtest", why, run, {"label": wl}))

    run = only == "walkforward" or (only is None and d.weekday() == 6 and state.get("walkforward") != wl)
    jobs.append(("walkforward", "週日滾動驗證（重工作；成功後本週略過）", run, {"label": wl}))
    jobs.append(("broker_rankings", "決策與通知後更新候選與自選股當日 Top15 分點（隔日沖／官股檢查）", only in (None, "broker_rankings"), {}))
    jobs.append(("lin_forward", "決策與通知後更新強哥雙策略快取、前瞻登錄與對帳（daily 失敗則略過）", only in (None, "lin_forward"), {}))
    jobs.append(("brooks", "更新 Brooks 月選並存每日短線名單；每月最後一個交易日存月選名單（daily 失敗則略過）", only in (None, "brooks"), {}))
    jobs.append(("main_cost", "決策與通知後更新候選、自選及追蹤股的主力成本（約 15 分鐘，排最後）", only in (None, "main_cost"), {}))

    if skip:            # --skip 最後統一蓋掉，語意單純：不管排程怎麼判，指定的就是不跑
        jobs = [(j, "--skip 指定略過" if j in skip else why, run and j not in skip, e)
                for j, why, run, e in jobs]
    return jobs


# ---------- 執行 ----------

def run_cmd(cmd, cwd=HERE):
    shown = ["[已隱藏連線字串]" if i and cmd[i - 1] == "--dsn" else value for i, value in enumerate(cmd)]
    print(f"    $ {' '.join(shown)}")
    # 執行紀錄的名稱：模組只取 app 和最後一段，換資料夾後仍和以前的紀錄同名
    name = f"app.{cmd[2].rsplit('.', 1)[-1]}" if cmd[1] == "-m" else os.path.splitext(os.path.basename(cmd[1]))[0]
    if "--strategy" in cmd:
        name += "/" + cmd[cmd.index("--strategy") + 1]
    with track(name) as step:
        tail = deque(maxlen=12)
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        with subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, encoding="utf-8", errors="replace") as process:
            for line in process.stdout:
                print(line, end="")
                tail.append(line.strip())
            step["returncode"] = process.wait()
        if step["returncode"]:
            step["error"] = " | ".join(tail)
        return step["returncode"]


def refresh_snapshot(dsn):
    """資料更新後刷新選股物化視圖 mv_stock_snapshot（選股器同步最新）。回傳 (成功, 錯誤訊息)。"""
    try:
        import psycopg2
        conn = psycopg2.connect(dsn)
        conn.autocommit = True                          # REFRESH … CONCURRENTLY 不可在交易內
        cur = conn.cursor()
        try:
            cur.execute("REFRESH MATERIALIZED VIEW CONCURRENTLY mv_stock_snapshot")
        except psycopg2.Error:
            cur.execute("REFRESH MATERIALIZED VIEW mv_stock_snapshot")   # 退回非並行
        cur.close(); conn.close()
        return True, None
    except Exception as e:
        return False, str(e)[:150]


def daily_flags(d, now=None, closed=closed_reason):
    """官方休市表判定開市、且排程日已過 20:00（行情應已公布）→ 要求兩市場都有資料，當天重試 3 次；
    過去日期（手動補跑）不重試。休市日、未來日期、白天手動跑當天照舊：沒資料就略過。"""
    now = now or datetime.now()
    if closed(d) or d > now.date() or (d == now.date() and now.hour < 20):
        return []
    return ["--require-data"] + (["--retries", "3"] if d == now.date() else [])


def missing_trading_days(d, loaded, closed=closed_reason, days=BACKFILL_DAYS):
    """d 之前 days 天內，官方休市表判定應開市、price_daily 卻沒有資料的日期（由舊到新）。"""
    window = (d - timedelta(days=n) for n in range(days, 0, -1))
    return [x for x in window if x not in loaded and not closed(x)]


def backfill(d, dsn, closed=closed_reason):
    """依日期先後補抓缺漏的交易日，每天各跑一次完整 daily_update（股價、還原、入庫、籌碼、指數）。"""
    import psycopg2
    conn = psycopg2.connect(dsn)
    try:
        cur = conn.cursor()
        cur.execute("SELECT DISTINCT trade_date FROM price_daily WHERE trade_date >= %s AND trade_date < %s",
                    (d - timedelta(days=BACKFILL_DAYS), d))
        loaded = {r[0] for r in cur.fetchall()}
    finally:
        conn.close()
    missing = missing_trading_days(d, loaded, closed)
    if not missing:
        print(f"    近 {BACKFILL_DAYS} 天沒有缺漏的交易日")
        return 0
    print(f"    缺 {len(missing)} 個交易日：{'、'.join(map(str, missing))}")
    rc = 0
    for day in missing:
        rc = max(rc, run_cmd([sys.executable, DAILY, "--date", day.isoformat(), "--dsn", dsn, "--require-data"]))
    if rc:
        print("    ⚠️ 仍有日期補不到；若當天其實是臨時停市（颱風等），請加進 stockselect/backend/market_closures.json")
    return rc


def chip_counts(d, dsn):
    """d 往前 BACKFILL_DAYS 天（含 d）每個有股價的交易日：(日期, 有股價檔數, 各籌碼表檔數…)，表的順序同 CHIP_TABLES。"""
    import psycopg2
    counts = ", ".join(f"(SELECT count(*) FROM {table} x WHERE x.trade_date = p.trade_date)" for table in CHIP_TABLES)
    conn = psycopg2.connect(dsn)
    try:
        cur = conn.cursor()
        cur.execute(f"""SELECT p.trade_date, p.n, {counts}
                        FROM (SELECT trade_date, count(*) AS n FROM price_daily
                              WHERE trade_date > %s AND trade_date <= %s GROUP BY trade_date) p
                        ORDER BY 1""", (d - timedelta(days=BACKFILL_DAYS), d))
        return cur.fetchall()
    finally:
        conn.close()


def incomplete_chips(rows):
    """{日期: [沒抓完整的資料與檔數]}；rows 格式見 chip_counts。"""
    short = {day: [f"{name} {n}/{priced} 檔" for name, n in zip(CHIP_TABLES.values(), counts) if n < CHIP_SHARE * priced]
             for day, priced, *counts in rows}
    return {day: items for day, items in short.items() if items}


def refill_chips(d, dsn):
    """籌碼沒抓完整的交易日逐日重抓一次，重抓後仍不完整才算失敗。
    update_chips.py 某天抓失敗只印訊息、結束碼仍是 0，所以一律看資料庫實際筆數，不看結束碼。"""
    short = incomplete_chips(chip_counts(d, dsn))
    if not short:
        print(f"    近 {BACKFILL_DAYS} 天的法人、融資、外資持股都完整")
        return 0
    for day, items in short.items():
        print(f"    {day} 沒抓完整：{'、'.join(items)} → 重抓")
        run_cmd([sys.executable, CHIPS, "--date", day.isoformat(), "--dsn", dsn])
    left = incomplete_chips(chip_counts(d, dsn))
    print(f"    已補齊 {len(short.keys() - left.keys())} 天")
    for day, items in left.items():
        print(f"    ⚠️ {day} 仍不完整：{'、'.join(items)}（明晚會再試，持續 {BACKFILL_DAYS} 天）")
    return 1 if left else 0


def stale_etfs(d, dsn):
    """已支援的主動 ETF 各自的 (代號, 最新持股日, 之後到 d 為止又過了幾個交易日)。"""
    import psycopg2
    conn = psycopg2.connect(dsn)
    try:
        cur = conn.cursor()
        cur.execute("""SELECT e.etf_id, s.last, (SELECT count(*) FROM market_index m WHERE m.index_id = 'TWSE'
                                                 AND m.trade_date > s.last AND m.trade_date <= %s)
                       FROM etf_fund e JOIN (SELECT etf_id, max(as_of) AS last FROM etf_snapshot GROUP BY etf_id) s USING (etf_id)
                       WHERE e.is_active AND e.adapter IS NOT NULL ORDER BY e.etf_id""", (d,))
        return cur.fetchall()
    finally:
        conn.close()


def etf_notices(d, dsn):
    """主動 ETF 持股停止更新時抓取程式仍算成功，要另外提醒。log 每晚都印；回傳給 LINE 的只在落後滿 ETF_LAG 個交易日
    當晚和之後每 ETF_REMIND 個交易日，免得同一句話天天出現。"""
    try:
        behind = [(etf, last, lag) for etf, last, lag in stale_etfs(d, dsn) if lag >= ETF_LAG]
    except Exception as exc:
        print("    主動 ETF 持股落後檢查失敗", type(exc).__name__)
        return []
    for etf, last, lag in behind:
        print(f"    ⚠️ {etf} 持股停在 {last}，落後 {lag} 個交易日")
    due = [f"{etf} 停在 {last:%m/%d}" for etf, last, lag in behind if (lag - ETF_LAG) % ETF_REMIND == 0]
    return [f"主動 ETF 持股（{'、'.join(due)}）"] if due else []


def build_cmd(job, d, dsn, extra):
    if job == "main_cost":
        return [sys.executable, os.path.join(BACKTEST_DIR, "update_main_cost.py"), "--date", str(d), "--dsn", dsn]
    if job == "broker_rankings":
        return [sys.executable, os.path.join(HERE, "fetch_broker_rankings.py"), "--candidates", "--save-db", "--dsn", dsn]
    if job == "broker_inbox":
        return [sys.executable, os.path.join(HERE, "import_broker_flow.py"), "--scan-inbox", "--dsn", dsn]
    if job == "memory":
        return [sys.executable, os.path.join(BACKTEST_DIR, "memory_admin.py"), "scan", "--dsn", dsn]
    if job == "lin_forward":
        return [sys.executable, LIN_FORWARD, "daily", "--dsn", dsn]   # cwd=BACKTEST_DIR：快取路徑相對於後端
    if job == "brooks":
        return [sys.executable, BROOKS, "--dsn", dsn]
    di = d.isoformat()
    if job == "market_activity":
        return [sys.executable, os.path.join(HERE, "update_market_activity.py"), "--end", di, "--dsn", dsn]
    if job == "daily":
        return [sys.executable, DAILY, "--date", di, "--dsn", dsn, *extra.get("flags", [])]
    if job == "revenue":
        return [sys.executable, REVENUE, "--dsn", dsn]
    if job == "holderdist":
        return [sys.executable, HOLDERDIST, "--dsn", dsn, "--raw-root", HOLDERS_DIR]     # 週快照封存（往後自建歷史）
    if job == "quarterly":
        return [sys.executable, FUND_OPEN, "--dsn", dsn]        # opendata：全市場當期，約 10 個請求
    if job == "dividend":
        return [sys.executable, FUND, "--preset", "dividend", "--start", extra["start"], "--dsn", dsn]
    if job == "capreduction":
        return [sys.executable, FUND, "--preset", "capreduction", "--start", extra["start"], "--dsn", dsn]
    if job == "etfnav":
        return [sys.executable, ETFNAV, "--dsn", dsn]
    if job == "etfhold":
        return [sys.executable, ACTIVEETF, "--dsn", dsn]
    if job == "etfbacktest":
        return [sys.executable, ETFBACKTEST, "--dsn", dsn]
    if job == "tpexchain":
        return [sys.executable, TPEXCHAIN, "--dsn", dsn]
    if job == "theme":
        return [sys.executable, THEME, "--dsn", dsn]
    if job == "usprice":
        return [sys.executable, USPRICE, "--dsn", dsn]
    if job == "ustheme":
        return [sys.executable, USTHEME, "--dsn", dsn]
    if job == "renko":
        return [sys.executable, RENKO]             # 同 backtest：cwd=BACKTEST_DIR 才 import 得到 app
    if job == "wave_cost":
        return [sys.executable, WAVE_COST, "--dsn", dsn]
    if job == "backtest":
        return [sys.executable, BACKTEST]          # 讀 backend/.env 的 DATABASE_URL；cwd=BACKTEST_DIR
    if job == "walkforward":
        backend_python = os.path.join(BACKTEST_DIR, ".venv", "Scripts" if os.name == "nt" else "bin", "python.exe" if os.name == "nt" else "python")
        return [backend_python if os.path.isfile(backend_python) else sys.executable,
                WALK_FORWARD, "--walk-forward-only", "--dsn", dsn]
    raise ValueError(job)


def lin_forward_ready(results):
    """強哥前瞻紀錄是 append-only：當晚 daily 有跑卻失敗時，行情可能不完整，不可拿來登錄。"""
    return all(ok for job, ok in results if job == "daily")


def lin_exits_due(to_run, notify):
    """完整 nightly 每晚都檢查交易帳上的股票該不該賣；沒有要賣的由它自己決定不發。"""
    return notify and any(job == "lin_forward" for job, _ in to_run)


def lin_weekly_due(d, to_run, notify):
    """週四的完整 nightly 才發強哥週四名單；規則只在週四收盤後選股。"""
    return d.weekday() == 3 and lin_exits_due(to_run, notify)


def clean_dsn(dsn):
    """容錯＋防呆：剝掉誤貼進值裡的旗標／引號，並先擋掉明顯不合法的連線字串。
    （踩過的雷：DATABASE_URL="--dsn postgresql://…" 會一路傳到 psycopg2 才爆
     invalid dsn: missing "=" after "--dsn"，而且 daily 已先燒掉數十秒的還原價計算。）"""
    dsn = (dsn or "").strip().strip('"').strip("'").strip()
    if dsn.startswith("--dsn"):                      # 誤把旗標本身貼進值裡
        dsn = dsn[5:].lstrip().lstrip("=").lstrip()
    if dsn and not (dsn.startswith(("postgresql://", "postgres://")) or "=" in dsn):
        raise SystemExit(f"連線字串格式不對：{dsn!r}；"
                         "應為 postgresql://user:pw@host:port/db（或 key=value 形式）")
    return dsn


def capture_and_notify(dsn, requested_date, results, notify=True, notices=()):
    """刷新後使用同次決策快照發送；通知失敗不撤銷已保存的決策。notices 是工作成功但仍要列在 LINE 警告的事。"""
    prerequisites = {"daily", "quarterly", "revenue", "refresh", "decision"}
    failures = [job for job, success in results if job in prerequisites and not success]
    if not failures:
        with tempfile.TemporaryDirectory(prefix="twstock-line-") as folder:
            snapshot = os.path.join(folder, "decision.json")
            lin_snapshot = os.path.join(folder, "lin-decision.json")
            command = [sys.executable, DECISION_CAPTURE, "--dsn", dsn]
            if notify:
                command += ["--line-snapshot", snapshot, "--lin-line-snapshot", lin_snapshot, "--date", str(requested_date)]
            print("\n----- daily decision capture -----")
            try:
                rc = run_cmd(command, cwd=BACKTEST_DIR)
            except Exception:
                rc = 1
            results.append(("decision", rc == 0))
            print(f"    → {'成功' if rc == 0 else f'失敗 (rc={rc})'}")
            if rc == 0:
                print("\n----- continuous paper account -----")
                try:
                    paper_rc = run_cmd([sys.executable, "-m", "app.services.decision.paper_account", "--dsn", dsn], cwd=BACKTEST_DIR)
                except Exception:
                    paper_rc = 1
                results.append(("paper_account", paper_rc == 0))
            if notify and rc == 0:
                warnings = [job for job, success in results if job not in prerequisites and not success] + list(notices)
                original_rc = run_line_notify(dsn, requested_date, results,
                                              ["--snapshot", snapshot, "--warning-jobs", ",".join(warnings)])
                lin_rc = run_line_notify(dsn, requested_date, results,
                                        ["--snapshot", lin_snapshot, "--warning-jobs", ",".join(warnings)], strategy="lin_bojin")
                return max(original_rc, lin_rc)
    else:
        results.append(("decision", False))
        print("    → 必要上游資料更新失敗，跳過決策保存；既有結果可供查閱")
    if notify:
        failures = [job for job, success in results if job in prerequisites and not success]
        extra = ["--failed-jobs", ",".join(failures)]
        original_rc = run_line_notify(dsn, requested_date, results, extra)
        lin_rc = run_line_notify(dsn, requested_date, results, extra, strategy="lin_bojin")
        return max(original_rc, lin_rc)


def run_line_notify(dsn, requested_date, results, extra, strategy="breakout"):
    print(f"\n----- LINE notification ({strategy}) -----")
    try:
        rc = run_cmd([sys.executable, LINE_NOTIFY, "--dsn", dsn, "--date", str(requested_date), "--strategy", strategy, *extra],
                     cwd=BACKTEST_DIR)
    except Exception:
        rc = 1
    results.append(("line" if strategy == "breakout" else "line_lin_bojin", rc == 0))
    return rc


def main():
    ap = argparse.ArgumentParser(description="排程大腦：依今天日期自動決定該跑哪些更新")
    ap.add_argument("--dsn", default=os.environ.get("DATABASE_URL", ""), help="PostgreSQL 連線字串")
    ap.add_argument("--date", default=date.today().isoformat(), help="模擬日期 YYYY-MM-DD（預設今天）")
    ap.add_argument("--only", choices=JOBS, help="強制只跑某工作")
    ap.add_argument("--skip", default="", help="本次略過某些工作（逗號分隔，如 --skip capreduction）；"
                                               "其餘照排程跑。適合「今晚不想跑某支重工作」")
    ap.add_argument("--skip-refresh", action="store_true", help="跑完不刷新 mv_stock_snapshot 選股視圖")
    ap.add_argument("--skip-line", action="store_true", help="本次不發送 LINE 通知")
    ap.add_argument("--plan", action="store_true", help="只印排程決策，不執行")
    args = ap.parse_args()
    args.dsn = clean_dsn(args.dsn)

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    except (AttributeError, ValueError):
        pass

    try:
        d = date.fromisoformat(args.date)
    except ValueError:
        raise SystemExit("--date 需為 YYYY-MM-DD 格式")

    skip = {s.strip() for s in args.skip.split(",") if s.strip()}
    if skip - set(JOBS):
        raise SystemExit(f"--skip 有無效工作名：{sorted(skip - set(JOBS))}；可選：{JOBS}")
    if args.only in (*POST_NOTIFY, "broker_inbox", "memory", "chips"):
        args.skip_refresh = True
    notify = not (args.only or args.skip_refresh or args.skip_line or skip & {"daily", "quarterly", "revenue"})

    state = load_state()
    jobs = plan_jobs(d, state, args.only, skip)

    print(f"=== nightly {args.date}（{['一','二','三','四','五','六','日'][d.weekday()]}）"
          f" @ {datetime.now():%H:%M:%S} ===")
    print("排程決策：")
    for job, why, run, _ in jobs:
        print(f"  [{'✓ 跑' if run else '– 略'}] {job:10} {why}")
    if not args.skip_refresh:
        print(f"  [✓ 跑] {'refresh':10} 執行後刷新 mv_stock_snapshot（選股器同步最新）")
        print(f"  [✓ 跑] {'decision':10} refresh 成功後保存候選並結算分數校準")
        if notify:
            print(f"  [✓ 跑] {'line':10} 決策完成後 LINE 日報／必要資料失敗告警（需環境變數）")
        if lin_exits_due([(j, e) for j, _, run, e in jobs if run], notify):
            print(f"  [✓ 跑] {'line_lin_exits':10} lin_forward 之後檢查交易帳上的股票，有新的該賣才發 LINE")
        if lin_weekly_due(d, [(j, e) for j, _, run, e in jobs if run], notify):
            print(f"  [✓ 跑] {'line_lin_weekly':10} lin_forward 之後發強哥週四名單（正式策略＋研究基準）")
        if notify:
            print(f"  [✓ 跑] {'line_holdings':10} 最後一則 LINE：持股診斷，檢查交易帳上還沒賣的每一筆")

    if args.plan:
        print("\n(--plan：僅顯示決策，未執行)")
        return

    to_run = [(j, e) for j, why, run, e in jobs if run]
    if not to_run:
        print("\n今天沒有要執行的工作。")
        return

    if not args.dsn:
        raise SystemExit("需要 --dsn 或環境變數 DATABASE_URL")

    with recording(d) as journal:
        print("\n開始執行：")
        results, notices = [], []
        for job, extra in to_run:
            if job in POST_NOTIFY:
                continue  # 需要當日決策掃描，並避免延遲原本的 LINE 通知
            print(f"\n----- {job} -----")
            try:
                cwd = BACKTEST_DIR if job in ("backtest", "renko", "wave_cost", "walkforward") else HERE
                if job == "backfill":
                    rc = backfill(d, args.dsn)
                elif job == "chips":
                    rc = refill_chips(d, args.dsn)
                else:
                    if job == "daily":
                        extra = {**extra, "flags": daily_flags(d)}
                    rc = run_cmd(build_cmd(job, d, args.dsn, extra), cwd=cwd)
            except Exception as e:
                rc, msg = 1, str(e)[:120]
                print(f"    例外：{msg}")
            ok = rc == 0
            results.append((job, ok))
            if job == "etfhold":
                notices += etf_notices(d, args.dsn)
            if ok and job in ("quarterly", "dividend", "capreduction", "backtest", "tpexchain", "etfbacktest", "walkforward"):   # 成功才記狀態，避免跨夜重跑
                state[job] = extra["label"]
                state.setdefault("last_run", {})[job] = f"{args.date} {datetime.now():%H:%M:%S}"
                save_state(state)
            print(f"    → {'成功' if ok else f'失敗 (rc={rc})'}")

        # 刷新選股視圖（讓選股器同步今天更新的資料）
        if not args.skip_refresh:
            print("\n----- refresh mv_stock_snapshot -----")
            with track("refresh") as step:
                ok, err = refresh_snapshot(args.dsn)
                step["returncode"], step["error"] = (0 if ok else 1), err
            results.append(("refresh", ok))
            print("    → " + ("已刷新 ✓" if ok else f"刷新失敗（{err}）；若尚未建視圖請先跑 stockselect/sql/mv_stock_snapshot.sql"))
            capture_and_notify(args.dsn, d, results, notify=notify, notices=notices)

        if any(job == "broker_rankings" for job, _ in to_run):
            print("\n----- broker_rankings -----")
            try:
                rc = run_cmd(build_cmd("broker_rankings", d, args.dsn, {}), cwd=HERE)
            except Exception as exc:
                print("候選股 Top15 分點更新失敗", type(exc).__name__)
                rc = 1
            results.append(("broker_rankings", rc == 0))

        if any(job == "lin_forward" for job, _ in to_run):
            print("\n----- lin_forward -----")
            if not lin_forward_ready(results):
                print("    daily 失敗，略過強哥雙策略：不用不完整的行情登錄前瞻紀錄（明晚或手動 --only lin_forward 補）")
            else:
                try:
                    rc = run_cmd(build_cmd("lin_forward", d, args.dsn, {}), cwd=BACKTEST_DIR)
                except Exception as exc:
                    print("強哥雙策略更新失敗", type(exc).__name__)
                    rc = 1
                results.append(("lin_forward", rc == 0))

            # Back up the ledgers even when a market refresh fails.
            try:
                rc = run_cmd([sys.executable, os.path.join(HERE, "backup_lin.py")], cwd=HERE)
            except Exception as exc:
                print("強哥帳本備份失敗", type(exc).__name__)
                rc = 1
            results.append(("lin_backup", rc == 0))

        if lin_exits_due(to_run, notify):
            print("\n----- LINE notification (lin_exits) -----")
            try:                    # 行情或大盤資料有沒有更新到今天由它自己檢查，沒有時會改發說明
                rc = run_cmd([sys.executable, LIN_EXITS, "--dsn", args.dsn, "--date", str(d)], cwd=BACKTEST_DIR)
            except Exception as exc:
                print("強哥賣出提醒推播失敗", type(exc).__name__)
                rc = 1
            results.append(("line_lin_exits", rc == 0))

        if lin_weekly_due(d, to_run, notify):
            print("\n----- LINE notification (lin_weekly) -----")
            try:                    # 名單是否更新到今天由它自己檢查，lin_forward 略過或失敗時會改發提醒
                rc = run_cmd([sys.executable, LIN_WEEKLY, "--date", str(d)], cwd=BACKTEST_DIR)
            except Exception as exc:
                print("強哥週四名單推播失敗", type(exc).__name__)
                rc = 1
            results.append(("line_lin_weekly", rc == 0))

        if notify:
            print("\n----- LINE notification (holdings) -----")
            try:                    # 行情有沒有更新到今天由它自己檢查，沒有時不發
                rc = run_cmd([sys.executable, HOLDINGS, "--dsn", args.dsn, "--date", str(d)], cwd=BACKTEST_DIR)
            except Exception as exc:
                print("持股診斷推播失敗", type(exc).__name__)
                rc = 1
            results.append(("line_holdings", rc == 0))

        if any(job == "brooks" for job, _ in to_run):
            print("\n----- brooks -----")
            if not lin_forward_ready(results):
                print("    daily 失敗，略過 Brooks 月選：不用不完整的行情存名單（下次執行會補存月底；每日短線要在隔天開盤前補跑才會存）")
            else:
                try:
                    rc = run_cmd(build_cmd("brooks", d, args.dsn, {}), cwd=HERE)
                except Exception as exc:
                    print("Brooks 月選更新失敗", type(exc).__name__)
                    rc = 1
                results.append(("brooks", rc == 0))

        if any(job == "main_cost" for job, _ in to_run):
            print("\n----- main_cost -----")
            try:
                rc = run_cmd(build_cmd("main_cost", d, args.dsn, {}), cwd=BACKTEST_DIR)
            except Exception as exc:
                print("主力成本更新失敗", type(exc).__name__)
                rc = 1
            results.append(("main_cost", rc == 0))

        print("\n=== nightly 完成 ===")
        for job, ok in results:
            print(f"  {job:10} {'✓' if ok else '✗ 失敗'}")
        journal.finish(results)
    if any(not ok for _, ok in results):
        sys.exit(1)                                      # 有失敗 → 非 0 離開，方便排程器告警


if __name__ == "__main__":
    main()
