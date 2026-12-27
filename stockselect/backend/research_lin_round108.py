"""Non-recursive two-evening retention bonus."""
import numpy as np
from research_lin_quota import inputs, compare


def retained(fixed,kind):
    flag = np.zeros_like(fixed)
    flag[2:] = (fixed[:-2] & fixed[1:-1] & (kind[:-2]==kind[1:-1]) & (kind[1:-1]==kind[2:]))
    return flag


def main():
    m = inputs()
    flag = retained(m.fixed,m.kind)
    compare(108,m,"連續兩晚留榜，能少換股又保住命中嗎？",
            "先前兩晚都在固定 12＋4＋4，且這三晚標題分組沒有改變，今晚上調 0.5 分。前兩晚用未調整榜單，不讓加分一路累積。",flag,
            notes="換入數比較每天需重新查閱的股票數，沒有模擬買進或計算交易成本。")


if __name__ == "__main__":
    main()
