"""Weight the latest five broadcasts inside the recent title bucket."""
from research_lin_quota import inputs, compare
from research_lin_round99 import waits


def main():
    m = inputs("videos","aired")
    gap,_ = waits(m)
    flag = (gap>=0) & (gap<5)
    compare(105,m,"最近五場還在提，值得提高順位嗎？",
            "近 5 場直播至少標過一次，原分數加 0.5，仍按 12＋4＋4 選取。",flag,
            notes="最近五場涵蓋的股票本來就常出現在原榜，只有跨過組內名額邊界才會改變結果。")


if __name__ == "__main__":
    main()
