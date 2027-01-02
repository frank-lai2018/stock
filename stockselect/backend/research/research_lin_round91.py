"""Peak rank over the last five evenings, without using extra seats."""
from research_lin_next import load, compare, np


def peak(rank,original):
    best = rank.copy()
    for lag in range(1,5):
        best[lag:] = np.minimum(best[lag:],rank[:-lag])
    # A strictly monotonic tie break with range < 1.
    return np.where(np.isfinite(original),-best.astype(float)+np.arctan(original)/4,-np.inf)


if __name__=="__main__":
    m = load()
    compare(91,m,"保留近五晚最強的股票，會提高命中嗎？",
            "含今晚共五個交易日晚，依各股最佳原名次排序，並列時先取今晚原分高者。只列今晚仍在池內的股票，前四晚只看已有紀錄。",
            "五晚聯集會膨脹名單，因此只比同樣 20 席。跨月時使用每個晚上當時的排名，不用新月份權重回算。",
            score=peak(m.rank,m.score))