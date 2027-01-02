"""Low-overhead plan imported by the timer, worker and commit code."""
TASKS = {
    "reference": "首買樣本與同成交額對照",
    "turnover": "只看成交額",
    "surge": "成交量與金額升溫",
    "pressure": "接近前高且收盤強",
    "leader": "個股強於市場與同業",
    "rest": "漲後量縮整理",
    "foreign": "外資與投信同步買超",
    "sales": "營收成長與創高",
    "sector": "近期點名同業接棒",
    "co_move": "與強哥近期標題股連動",
    "voice": "直播中疑似先提過",
    "blend": "量價與族群合併",
    "learn": "逐月只用已公開首次買進學習",
    "learn_title": "逐月加入首次標題輔助學習",
    "review": "固定席次與逐季穩定度總結",
}


def files(name):
    if name == "review":
        return ["review.csv","review.md","README.md"]
    extra = ["profile.csv","sample.csv"] if name == "reference" else []
    return ["README.md","scores.csv",f"{name}_events.csv",f"{name}_list.csv",
            f"{name}_quarters.csv",f"{name}.md",*extra]
