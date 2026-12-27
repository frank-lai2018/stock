"""Previous US close only. Never mix a TW session with the US session of the same date."""
from research_lin_checkpoint import panel, snapshot, compare, export, np, pd


def morning(days,day):
    k = days.searchsorted(day)-1
    return k if k>=0 and (day-days[k]).days<=4 else None


def main():
    m = panel()
    d = snapshot("us","""select trade_date,code,ret_1d from us_theme_daily join theme using(theme_id)
        where trade_date between '2025-09-01' and '2026-12-24' and n_members>=2 order by 1,2""")
    us = d.pivot(index="trade_date",columns="code",values="ret_1d").rename(index=pd.Timestamp)
    v = np.full_like(m.score,np.nan)
    rows = []
    for t in m.e.t.unique():
        day = m.days[t+1]
        k = morning(us.index,day)
        if k is None:
            continue
        for code,ret in us.iloc[k].dropna().items():
            if code in m.groups:
                j = m.groups[code]
                v[t,j] = np.fmax(v[t,j],float(ret>=.02))
                rows.append(dict(day=day,us=us.index[k],code=code,move=ret))
    a = pd.DataFrame(rows)
    export(84,"align",a)
    compare(84,m,v,"隔夜美股題材漲 2%，早上重排有用嗎？",
            f"台股買進日開盤前，取日期嚴格早於台股的最近美股交易日，最多相隔 4 個日曆日。{a.code.nunique()} 個對應題材，美股籃子成員至少 2 檔、單日平均漲幅至少 2% 即加分。台股有多個題材時任一符合即算。",
            "美股收盤在台灣清晨，因此只評估早盤補充，不能用來回填昨晚封存。美台題材對照為事後整理，非當年逐日成分。資料齊全指至少有一個美股對應題材報酬。",timing="早上重排後")


if __name__=="__main__":
    main()