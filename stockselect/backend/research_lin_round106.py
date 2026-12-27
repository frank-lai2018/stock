"""Five simultaneous signals among previously mentioned but dormant stocks."""
from research_lin_quota import inputs, compare


def main():
    m = inputs("bias","r5","r20","volume","foreign5")
    flag = ((m.kind==1) & (m.bias>0) & (m.r5>0) & (m.r20>0) & (m.volume>1) & (m.foreign5>0))
    compare(106,m,"保留四個較早標過的名額，價量與外資一起看有用嗎？",
            "只有較早標過的股票同時站上月線、近 5 日與 20 日上漲、當日量高於此前 20 日均量、5 日外資淨買，原分數才加 0.5。",flag,
            notes="沿用原資料，量比至少需 15 日可用量，外資至少需 4 日可用。第 100 輪沒有固定分組，本輪用配額限制對其他兩組的影響。")


if __name__ == "__main__":
    main()
