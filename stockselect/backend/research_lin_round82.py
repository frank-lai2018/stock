"""Separate a lagging peer from the leader itself."""
from research_lin_checkpoint import panel, compare, export, np, pd


def rotate(values):
    good = np.isfinite(values)
    leaders = good & (values>=.10)
    lag = good & (values<=.03)
    return np.where(good & (good.sum()>=3), (lag & (leaders.sum()-leaders.astype(int)>0)).astype(float),np.nan)


def main():
    m = panel()
    flag = np.full_like(m.score,np.nan)
    rows = []
    for k,j in m.groups.items():
        for t in m.e.t.unique():
            x = m.r5[t,j]
            f = rotate(x)
            flag[t,j] = np.fmax(flag[t,j],f)
            if np.nansum(f):
                rows.append(dict(theme=k,day=m.days[t],leader=m.ids[j[np.nanargmax(x)]],
                                 high=np.nanmax(x),laggards=int(np.nansum(f))))
    export(82,"rotation",pd.DataFrame(rows))
    compare(82,m,flag,"同題材有股票領漲，強哥會買還沒漲的嗎？",
            f"在 {len(m.groups)} 個題材分別找至少 3 檔有五日還原報酬的股票。另一檔五日漲至少 10%，自己同期不超過 3% 即列為落後股，跨題材取聯集。rotation 記錄題材中五日最強者。",
            "這種輪動定義看價格先後，不能證明資金流向或公司地位。分類使用事後整理的題材名單，未涵蓋者留在原榜，不視為未觸發的對照。")


if __name__=="__main__":
    main()