"""Build the Round 19 standalone interactive HTML report and Markdown companion."""
import json
import pandas as pd
from markdown_it import MarkdownIt

from research_lin_round15_html import STYLE, table
from research_lin_round19 import (
    OUT, FULL, ALL_PER, PERIODS, SEGS, POOLS, VARIANTS, VARIANT_NAMES,
)

REPORT = OUT.parent / "lin_round19_20261221"
POOL_TITLES = dict(week="AI 週線", day="電子股日線", all="全電子週線（無題材名單）")
HYP_CODES = ("H3", "H5", "VQ", "SC", "RS", "CTRL2", "C2", "F2", "A2", "Q2")


def load():
    def read(name):
        return pd.read_csv(OUT / (name + ".csv"))

    acc = read("accounts").set_index(["pool", "segment", "variant"])
    es = read("events_summary").set_index(["pool", "period", "code", "group"])
    con = read("contrasts").set_index(["pool", "period", "code"])
    ev_v = read("event_verdict")
    ac_v = read("account_verdict")
    buy = read("buyback_paired").set_index(["pool", "segment", "variant", "parent"])
    adopt = read("adopt")

    assert len(acc) == 96 and acc.index.is_unique
    passed_ev = set(ev_v[ev_v.passed][["pool", "code"]].itertuples(index=False, name=None))
    assert passed_ev == {("day", "RS")} and not ev_v.strict_t3.any()
    passed_ac = set(ac_v[ac_v.passed][["pool", "variant"]].itertuples(index=False, name=None))
    assert passed_ac == {("all", "F_ctrl")} and not adopt.adopt.any()
    for pool in POOLS:
        for per in (*PERIODS, ALL_PER):
            n_a2 = es.loc[(pool, per, "A2", "hit"), "signals"]
            n_c2 = es.loc[(pool, per, "C2", "hit"), "signals"]
            n_f2 = es.loc[(pool, per, "F2", "hit"), "signals"]
            assert n_a2 == n_c2 + n_f2
    return acc, es, con, ev_v, ac_v, buy, adopt


def sgn(v, places=2, suffix=""):
    return "—" if pd.isna(v) else f"{v:+.{places}f}{suffix}"


def num(v, places=2, suffix=""):
    return "—" if pd.isna(v) else f"{v:.{places}f}{suffix}"


def build_markdown(acc, es, con, ev_v, ac_v, buy):
    ev_idx = ev_v.set_index(["pool", "code"])
    # Section 01: AI weekly causal split (pre_ret vs post 20d excess vs >=50% big wave)
    s1_rows = []
    for code in ("H3", "H5", "VQ", "SC", "RS", "CTRL2", "C2", "F2", "Q2"):
        hit = es.loc[("week", ALL_PER, code, "hit")]
        c = con.loc[("week", ALL_PER, code)]
        v = ev_idx.loc[("week", code)]
        s1_rows.append([
            c["title"],
            f"{int(hit.signals):,}",
            sgn(hit.pre_ret, 2, "%"),
            sgn(c.hit_exc20, 2),
            sgn(c.diff_exc20, 2),
            sgn(c.nw_t, 2),
            f"{hit.gt50:.1f}%（{sgn(c.diff_gt50, 1)}）",
            "三段皆正" if v.consistent_3periods else "方向不一",
        ])

    # Section 02: Three-pool cross-check on key event hypotheses
    s2_rows = []
    for pool in POOLS:
        for code in ("H3", "VQ", "SC", "RS", "C2", "F2", "Q2"):
            v = ev_idx.loc[(pool, code)]
            c = con.loc[(pool, ALL_PER, code)]
            status = "通過（t≥2.5）" if v.passed else ("三段皆正" if v.consistent_3periods else "未過")
            s2_rows.append([
                POOL_TITLES[pool],
                c["title"],
                sgn(v.diff_2012_16, 2),
                sgn(v.diff_2017_23, 2),
                sgn(v.diff_2024_26, 2),
                sgn(v.diff_all, 2),
                sgn(v.nw_t, 2),
                sgn(v.diff_gt50, 2),
                status,
            ])

    # Section 03: Ladders (CTRL 0..3 and Q_score 0..4) for week & all
    ladder_ctrl, ladder_q = [], []
    for pool in ("week", "all"):
        for ct in range(4):
            r = es.loc[(pool, ALL_PER, f"CTRL_{ct}", "ladder")]
            ladder_ctrl.append([
                POOL_TITLES[pool], f"{ct} 分", f"{int(r.signals):,}",
                sgn(r.pre_ret, 2, "%"), sgn(r.exc20, 2),
                f"{r.gt30:.1f}%", f"{r.gt50:.1f}%",
            ])
        for q in range(5):
            r = es.loc[(pool, ALL_PER, f"Q_{q}", "ladder")]
            ladder_q.append([
                POOL_TITLES[pool], f"{q} 分", f"{int(r.signals):,}",
                num(r.raw20, 2, "%"), sgn(r.exc20, 2),
                f"{r.gt30:.1f}%", f"{r.gt50:.1f}%",
            ])

    # Section 04: Main account results (week & day, 2017-26)
    def acc_table(pool):
        rows = []
        for v in VARIANTS:
            r = acc.loc[(pool, FULL, v)]
            rows.append([
                VARIANT_NAMES[v],
                f"{r.cagr:.2f}%",
                f"{r.mdd:.2f}%",
                f"{r.sharpe:.2f}",
                f"{r.invested:.1f}%",
                f"{r.entries:g}",
                f"{r.early_exits:g}",
                f"{r.reentries:g}",
                f"{r.gt50:g}",
                "—" if v == "base" else sgn(r.gain, 2),
                "—" if v == "base" else f"{r.beat:.0f}%",
            ])
        return table(
            ["配置", "年化", "最大回檔", "夏普", "平均投入", "總買進", "提早出場", "二次買回", "≥50%筆數", "配對年化差", "勝出率"],
            rows,
        )

    # Buyback repair table
    bb_rows = []
    for pool, v, p_code, label in [
        ("week", "S_reclaim", "R18_WD", "AI 週線：連兩收破＋買回 對 單純連兩收破（第十八輪）"),
        ("day", "S_reclaim", "R18_LD", "電子日線：連兩收破＋買回 對 單純連兩收破（第十八輪）"),
        ("week", "S_mid3_re", "E_mid3", "AI 週線：三日未守半＋買回 對 單純三日未守半"),
        ("day", "S_mid3_re", "E_mid3", "電子日線：三日未守半＋買回 對 單純三日未守半"),
    ]:
        z = buy.loc[(pool, FULL, v, p_code)]
        vs_base = acc.loc[(pool, FULL, v), "gain"]
        bb_rows.append([
            label,
            *[sgn(buy.loc[(pool, seg, v, p_code), "gain"], 2) for seg in SEGS],
            sgn(z.risk, 2),
            f"{z.beat:.0f}%",
            sgn(vs_base, 2),
        ])

    # Section 05: All-electronics theme-free weekly pool (all)
    all_rows = []
    for v in VARIANTS:
        r = acc.loc[("all", FULL, v)]
        all_rows.append([
            VARIANT_NAMES[v],
            *[f"{acc.loc[('all', seg, v), 'cagr']:.2f}%" for seg in SEGS],
            f"{r.mdd:.2f}%",
            f"{r.sharpe:.2f}",
            "—" if v == "base" else sgn(r.gain, 2),
            "—" if v == "base" else f"{r.beat:.0f}%",
        ])

    w_base = acc.loc[("week", FULL, "base")]
    w_only2 = acc.loc[("week", FULL, "S_only2")]
    w_rec = acc.loc[("week", FULL, "S_reclaim")]
    all_base = acc.loc[("all", FULL, "base")]
    all_f = acc.loc[("all", FULL, "F_ctrl")]
    day_rs = ev_idx.loc[("day", "RS")]

    return f"""# 攻擊 K 棒後的控盤整理與二次發動，能幫我們抓到大波段嗎？

**強哥研究第十九輪　｜　2012 年至 2026 年 12 月 18 日　｜　三股票池 × 八種帳戶 × 200 組排序**

把突破後觀察期內「已經發生的漲跌」與確認後「未來報酬」嚴格拆開後，**突破後三天或五天守住長紅一半，並未提高確認後 20 日的平均相對報酬，但確實與更高的續抱大波段率（單筆淨賺 ≥50%）伴隨出現。** 十項事件檢驗中，僅電子股日線「大盤下跌日仍守攻擊 K 中點」通過三期一致門檻（校正 t = {day_rs.nw_t:+.2f}）。把控盤或假跌破當成提早換股條件，即使加上「二次發動買回」，年化仍落後原策略；但若把**進場前已知的攻擊與控盤品質**用在**不使用 AI 題材名單的全電子週線池**，2017–26 年化從 {all_base.cagr:.2f}% 升至 **{all_f.cagr:.2f}%**（超越 0050 的 21.29%，94% 排序勝出）。因兩主池未同時過關，**現行正式策略維持不變。**

## 01　為什麼圖形上「守住一半」看起來很強？先拆開前期漲跌與未來報酬

許多事後圖例會從突破隔日開盤起算總報酬，但「三天守住攻擊 K 一半」要到第三天收盤才揭曉。下表以 2012–26 年 AI 週線候選為例，將**確認前已發生的漲跌**與**確認次日開盤才起算的未來 20 日相對報酬**、以及**自確認次日開盤起算的 `T_trail15` 大波段率（淨報酬 ≥50%）**拆開並列。相對報酬與差額單位為百分點。

{table(["假設（AI 週線）", "符合筆數", "確認前已漲跌", "未來20日相對", "對照差距", "差額校正 t", "未來≥50%波段（差）", "三期方向"], s1_rows)}

- **前期機械差距遠大於未來平均差距**：三日守半組在確認前已平均上漲 +3.00%，未守半組則已下跌 −3.73%（相差 6.73 個百分點）；但從第四日開盤往後看 20 日，兩組相對電子股表現幾乎相同（+2.23 與 +2.24 個百分點）。若在第三日收盤砍掉未守半持股，等於先實現 −3.73% 的拉回，卻錯過跌深組隨後的短期反彈。
- **尾端大波段確實集中在抗跌與守線組**：雖然 20 日平均差距不顯著，但從確認後重新起算，大盤下跌日仍守住中點者（`RS`）出現 ≥50% 大波段的比率達 **9.85%**，是失守組（4.62%）的兩倍以上；**守線控盤二次發動（`C2`）**的 ≥50% 大波段率達 **10.43%**，而**曾跌破低點或收破中點的洗盤假跌破二次發動（`F2`）**僅 **2.86%**。

## 02　跨股票池三期事件檢驗：只有「大盤下跌仍守攻擊 K」通過門檻

事件通過判準要求 2012–16、2017–23、2024–26 三段相對報酬差皆為正、每段至少 20 個事件日，且全期 Newey–West 校正 t ≥ 2.5。

{table(["股票池", "檢驗項目", "2012-16", "2017-23", "2024-26", "全期差", "校正 t", "≥50%波段差", "判定"], s2_rows)}

- **大盤下跌日的壓力測試最有效**：在電子股日線突破池，`RS` 三段皆正（全期 +1.23 個百分點，校正 t = +2.59，通過 2.5 門檻但未達 3.0 嚴格門檻）；在無題材偏誤的全電子週線池，`RS` 同樣三段皆正（全期 +1.18 個百分點，t = +2.10，≥50% 大波段率高出 2.37 個百分點）。相較第十三輪「大盤破頸線時買抗跌股」未過關，這裡的關鍵差異在於**先有帶量突破攻擊 K，再看大盤回檔時是否拒跌**。
- **單純量價比（`VQ`）與碎步小 K（`SC`）跨期不穩**：兩者在部分時期正、部分時期負，校正 t 均未達顯著門檻，支持第十三輪觀察到直播中對量能與小 K 解讀前後不一的現象。
- **進場前品質（`Q2`）方向一致但未過 t 門檻**：在 AI 週線與電子日線三段差額皆為正（日線全期 +3.57 個百分點、t = +2.43，僅差 0.07 達 2.5）。

## 03　控盤分數階梯與大波段命中率

下表比較「突破後五日控盤綜合分 `CTRL`（守半＋漲放量跌縮量＋碎步墊高，0～3 分，第 6 日開盤起算）」與「進場前已知品質 `Q_score`（飽滿帶量攻擊 K＋十日漲放跌縮＋前五日墊高＋二十日抗跌，0～4 分，隔日開盤起算）」在 2012–26 全期的表現。

### 五日控盤分數（確認後起算）

{table(["股票池", "控盤分數", "筆數", "前五日已漲跌", "未來20日相對", "未來≥30%波段", "未來≥50%波段"], ladder_ctrl)}

### 進場前攻擊與控盤品質（不延遲進場）

{table(["股票池", "進場前分數", "筆數", "20日毛報酬", "20日相對報酬", "≥30%波段", "≥50%波段"], ladder_q)}

進場前品質完全不引用突破後的價格，因此沒有前期漲幅干擾：在 AI 週線與全電子週線池，`Q_score` 從 0 分到 4 分，20 日相對報酬呈現單調遞增（AI 週線由 −1.55 升至 +4.36 個百分點；全電子週線由 +0.15 升至 +2.74 個百分點）。

## 04　放進十檔帳戶：提早汰弱或等二次發動划算嗎？

承接第十七、十八輪完全相同的十檔上限、單格一成、稅費滑價與 200 組固定排序種子。以下為 2017–26 年跨排序中位數。

### AI 週線帳戶（2017–26）

{acc_table("week")}

### 電子股日線帳戶（2017–26）

{acc_table("day")}

1. **空手等二次發動（`S_only2`）嚴重流失報酬**：AI 週線年化由 {w_base.cagr:.2f}% 跌至 {w_only2.cagr:.2f}%（落後 9.50 個百分點），日線由 19.45% 跌至 9.58%。約三分之二的突破不會在 20 日內給出標準「整理後帶量紅 K 再過高」訊號，且觸發二次發動的股票在確認前平均已先漲 7%～8%。
2. **「破線先走、二次發動買回」能修補提早停損，但仍追不上原策略**：

{table(["買回修補比較", *SEGS, "回檔差", "勝出率", "對原基準差"], bb_rows)}

與第十八輪單純「連兩收跌破就賣」（`WD` 年化 20.29%）相比，加上 20 日內二次發動買回（`S_reclaim` 年化 {w_rec.cagr:.2f}%）在 2017–26 配對提升 +0.31 個百分點（84% 排序勝出，2024–26 勝出率達 96%）；三日未守半加上買回（`S_mid3_re`）也比單純三日汰弱提升 +0.74 個百分點、回檔縮小 3.18 個百分點。然而，257 次連兩收跌破中僅 24 次在 20 日內帶量創高買回（帳戶中位數僅買回 6 次），多數被洗掉的股票需要更久時間築底，加上賣低買高的價差與雙重交易成本，整體仍落後原策略 {abs(w_rec.gain):.2f} 個百分點。

## 05　重要旁證：拿掉 AI 題材名單後，進場前控盤過濾大幅改善全電子週線策略

第十二輪曾指出，現行 AI 週線策略受惠於事後歸納的九大 AI 硬體名單；若改用**全部電子股週線突破且不設優先序（`all`）**，2017–26 年化為 {all_base.cagr:.2f}%，落後 0050 含息（21.29%）。下表檢驗本輪八種方案在無題材名單全電子週線池的表現：

{table(["全電子週線方案", *SEGS, "2017-26回檔", "夏普", "配對年化差", "勝出率"], all_rows)}

- **`F_ctrl`（進場前攻擊與控盤品質 ≥ 2 分才買）是本輪唯一通過單池升級判準的帳戶方案**：在無題材偏誤的全電子週線池，剔除約 16.5% 品質僅 0～1 分的勉強突破後，2012–16（+1.54）、2017–23（+3.63）、2024–26（+1.66）與 2017–26 全期（**+3.08 個百分點**）年化全面提升，2017–26 年化達 **{all_f.cagr:.2f}%**（超越 0050 的 21.29%），最大回檔略改善至 {all_f.mdd:.2f}%，夏普由 0.95 升至 1.08，200 組排序中有 **94%** 勝過原基準。
- 為何在 AI 週線池沒有同樣效果？因為 AI 九大題材與種子股優先序已事先篩掉大量冷門弱勢突破，且平均資金投入僅約 52%，再過濾會略微降低資金使用率（年化 −0.09 個百分點，但回檔改善 0.64 個百分點、夏普升至 1.20）。依事先判準（兩主池須同時過關），**正式選股工具維持不變**，建議將 `Q_score`（進場前攻擊與控盤品質分）與突破後大盤下跌日抗跌（`RS`）列為前瞻觀察指標。

## 方法、檔案與限制

- [事前研究設計](lin_round19/design.md) 於計算前固定所有門檻，參考[第十三輪直播規則目錄](lin_round13/rules_catalog.md)與本機語音辨識片段。觀察天數（3、5、20 日）、量比（0.8、1.2）與小實體（2.5%）皆為研究假設，並非強哥固定下單參數。
- 所有事件報酬嚴格自確認日之**次一交易日開盤**起算，絕不回填觀察期漲跌；週線攻擊 K 棒僅取當週截至週四已知高低開收，不引用週五資料。雙組比較採用日曆時間 Bartlett 核心 Newey–West HAC t 檢定（20 日持有落後 19 日）。
- 帳戶模擬完全承接第十二、十七、十八輪快取與成本（單邊滑價 0.1%、來回稅費 0.6%、十檔上限、200 組固定排序），各池 `base` 與第十八輪 `D` 防線皆通過跨輪逐筆一致性檢驗。歷史電子股池具存續偏誤，同一批資料經多輪探索，新發現須累積未來前瞻樣本驗證。
- [事件統計](lin_round19/events_summary.csv) · [對照差額](lin_round19/contrasts.csv) · [事件判定](lin_round19/event_verdict.csv) · [子類診斷](lin_round19/diagnostics_sub.csv) · [帳戶彙整](lin_round19/accounts.csv) · [帳戶判定](lin_round19/account_verdict.csv) · [買回配對](lin_round19/buyback_paired.csv) · [採用檢查](lin_round19/adopt.csv) · [候選涵蓋](lin_round19/coverage.csv) · [週線逐筆特徵](lin_round19/week_episodes.csv) · [200組明細](lin_round19/seeds.csv)
"""


def explorer(acc, con, es):
    acc_data = {}
    for pool in POOLS:
        for seg in SEGS:
            sub = acc.xs((pool, seg), level=("pool", "segment"))
            acc_data[f"{pool}_{seg}"] = [
                [VARIANT_NAMES[v],
                 round(float(sub.loc[v, "cagr"]), 2),
                 round(float(sub.loc[v, "mdd"]), 2),
                 round(float(sub.loc[v, "gain"]), 2),
                 round(float(sub.loc[v, "risk"]), 2),
                 round(float(sub.loc[v, "gt50"]), 1)]
                for v in VARIANTS
            ]

    ev_data = {}
    for pool in POOLS:
        for per in (ALL_PER, *PERIODS):
            rows = []
            for code in HYP_CODES:
                c = con.loc[(pool, per, code)]
                h = es.loc[(pool, per, code, "hit")]
                rows.append([
                    str(c["title"]),
                    int(h["signals"]),
                    round(float(h["pre_ret"]) if pd.notna(h["pre_ret"]) else 0.0, 2),
                    round(float(c["diff_exc20"]) if pd.notna(c["diff_exc20"]) else 0.0, 2),
                    round(float(c["diff_gt50"]) if pd.notna(c["diff_gt50"]) else 0.0, 2),
                    round(float(c["nw_t"]) if pd.notna(c["nw_t"]) else 0.0, 2),
                ])
            ev_data[f"{pool}_{per}"] = rows

    def sel(el_id, label, pairs):
        opts = "".join(f'<option value="{k}">{v}</option>' for k, v in pairs)
        return f'<label>{label} <select id="{el_id}">{opts}</select></label>'

    ev_controls = (
        sel("ev_pool", "股票池", POOL_TITLES.items())
        + sel("ev_per", "期間", [(ALL_PER, "2012-26 全期"), *((p, p) for p in PERIODS)])
        + sel("ev_col", "指標", [
            (3, "確認後20日相對報酬差（百分點）"),
            (4, "未來≥50%大波段率差（百分點）"),
            (2, "確認前已發生漲跌（%）"),
        ])
    )
    ac_controls = (
        sel("ac_pool", "股票池", POOL_TITLES.items())
        + sel("ac_seg", "區間", [(FULL, "2017-26 全期"), ("2012-16", "2012-16"),
                                ("2017-23", "2017-23"), ("2024-26", "2024-26")])
        + sel("ac_col", "指標", [
            (1, "年化報酬 %"),
            (3, "配對年化差（百分點）"),
            (2, "最大回檔 %"),
            (4, "回檔改善差（正＝較淺）"),
            (5, "單筆≥50%大波段成交數"),
        ])
    )
    return (
        '<aside class="box"><h3>互動檢視一：十項控盤與二次發動假設（前期漲跌 vs 未來預測力）</h3>'
        f'<nav>{ev_controls}</nav><div id="ev_bars" aria-live="polite"></div>'
        '<small>確認後報酬一律從觀察期結束次日開盤起算，避免混入確認前漲幅。</small></aside>'
        '<aside class="box"><h3>互動檢視二：三股票池 × 八種帳戶模擬（200 組排序中位數）</h3>'
        f'<nav>{ac_controls}</nav><div id="ac_bars" aria-live="polite"></div>'
        '<small>綠青色代表正向或優於基準，磚紅色代表負向或低於基準。</small>'
        f'<script>const EV={json.dumps(ev_data, ensure_ascii=False)},'
        f'AC={json.dumps(acc_data, ensure_ascii=False)};{SCRIPT}</script></aside>'
    )


SCRIPT = """
const el=id=>document.getElementById(id);
function renderBars(target, rows, idx, unit, showT){
  const vals=rows.map(r=>r[idx]);
  const max=Math.max(...vals.map(v=>Math.abs(v)),1);
  const hasNeg=vals.some(v=>v<0), hasPos=vals.some(v=>v>0);
  const zero=hasNeg&&hasPos?50:(hasNeg?96:4);
  const span=hasNeg&&hasPos?46:92;
  target.innerHTML=rows.map(r=>{
    const v=r[idx], w=Math.abs(v)/max*span, left=v<0?zero-w:zero;
    const col=v<0?'#aa442b':'#117769';
    const extra=showT?' <small style="color:#526975">(t='+(r[5]>=0?'+':'')+r[5].toFixed(2)+', n='+r[1]+')</small>':'';
    const txt=(v>0&&idx!==1&&idx!==5?'+':'')+v.toFixed(idx===5?1:2)+unit;
    return '<div class="bar-row"><span>'+r[0]+extra+'</span><i><em style="left:'+zero+'%"></em>'
      +'<b style="left:'+left+'%;width:'+w+'%;background:'+col+'"></b></i>'
      +'<strong style="color:'+col+'">'+txt+'</strong></div>';
  }).join('');
}
function drawEv(){
  const rows=EV[el('ev_pool').value+'_'+el('ev_per').value], c=Number(el('ev_col').value);
  renderBars(el('ev_bars'), rows, c, c===2?'%':'', c===3);
}
function drawAc(){
  const rows=AC[el('ac_pool').value+'_'+el('ac_seg').value], c=Number(el('ac_col').value);
  const unit=(c===1||c===2)?'%':'';
  renderBars(el('ac_bars'), rows, c, unit, false);
}
['ev_pool','ev_per','ev_col'].forEach(k=>el(k).onchange=drawEv);
['ac_pool','ac_seg','ac_col'].forEach(k=>el(k).onchange=drawAc);
drawEv();drawAc();
"""

EXTRA = """
aside.box{background:#f3f8f7;border-radius:8px;padding:16px 18px;margin:20px 0}
aside.box h3{margin:0 0 10px;font-size:1.06em;color:#0e4f49}
aside.box nav{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:12px;font-size:14px}
aside.box select{padding:5px 8px;background:white;border:1px solid #7c9d9a;border-radius:4px;color:#154944}
.bar-row{display:grid;grid-template-columns:minmax(180px,34%) 1fr 78px;align-items:center;gap:8px;font-size:13.5px;padding:3px 0}
.bar-row i{position:relative;height:20px;background:#e6efef;border-radius:3px}
.bar-row em{position:absolute;top:-2px;height:24px;width:1px;background:#8ea6b0}
.bar-row b{position:absolute;top:3px;height:14px;border-radius:2px}
.bar-row strong{text-align:right;font-variant-numeric:tabular-nums}
aside.box>small{display:block;margin-top:8px;color:#4f6670}
h3{margin-top:26px}
@media print{aside.box{display:none}}
"""


def build():
    acc, es, con, ev_v, ac_v, buy, _ = load()
    md = build_markdown(acc, es, con, ev_v, ac_v, buy)
    REPORT.with_suffix(".md").write_text(md, encoding="utf-8")
    html = MarkdownIt().enable("table").render(md)
    html = html.replace("<table>", "<div><table>").replace("</table>", "</table></div>")
    for sign, cls in [("+", "pos"), ("-", "neg"), ("−", "neg")]:
        html = html.replace('<td style="text-align:right">' + sign,
                            f'<td class="{cls}" style="text-align:right">' + sign)
    widgets = explorer(acc, con, es)
    parts = widgets.split("</aside>", 1)
    ev_widget = parts[0] + "</aside>"
    ac_widget = parts[1]
    html = html.replace("<h2>02", ev_widget + "<h2>02")
    html = html.replace("<h2>05", ac_widget + "<h2>05")
    doc = (
        '<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>強哥研究第十九輪｜攻擊 K 棒、控盤整理與二次發動</title>'
        f'<style>{STYLE}{EXTRA}</style><main>{html}</main></html>'
    )
    REPORT.with_suffix(".html").write_text(doc, encoding="utf-8")
    print("Built", REPORT.with_suffix(".html"), "and .md")


if __name__ == "__main__":
    build()
