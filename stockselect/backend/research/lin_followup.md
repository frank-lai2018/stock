# 強哥研究續篇

第 79 至 88 輪採探索性檢驗。保留第 74 輪原榜、正式規則和前瞻封存，歷史發現不回填。每份報告附逐筆資料，連結旁的數字是輪次。

## 重現環境

於 stockselect/backend 使用 Python、numpy、pandas、markdown-it-py 和既有研究依賴。執行 python research_lin_checkpoint.py 需要第 74 輪 .local/lin_round74 快照和既有研究資料。重建時逐筆斷言 102 筆原排名相符。研究資料不含完整會員交易或未公開虧損。各輪採同一試驗加分幅度，沒有搜尋最佳加分。當代主題分類來自倉庫根目錄 theme_defs.py，回看歷史可能高估關聯。
第 80、81、84、85 輪首次執行需提供 DATABASE_URL 連線至相同的台股 PostgreSQL 快照，使用 psycopg2 唯讀擷取，快取在 .local/lin_followup。第 79 輪另需 .local/lin_said 的語音檔逐字稿。來源資料後續若補訂，重新擷取的結果可能改變。
第 87 輪使用第 53 輪修正快取 .local/lin_round53/skip 和 Git 版本 b0c2312、5ba8ce8。只需這些快取，不另依賴第 74 輪。成分差異以 members.csv 留存。
第 88 輪使用與上面相同的唯讀連線，來源為 price_daily、stock、market_index、fundamentals_quarterly 與 decision_capture。只讀取通知設定下的匯總及買點，未存個人部位。歷史圖卡逐年執行，每年訊號放在 .local/lin_followup/signals88_年份.csv，可中斷後續算。若要更換資料或規則，請用全新的快取目錄重建。台股價格與企業財報若事後修訂，結果可能有差異。

程式可重建逐輪報告。於 backend 先執行 python research_lin_overview.py page 更新索引，然後用 python -m unittest discover -s tests -p "test_research_lin_followup.py" 核對逐筆排名、可得時間、績效與各頁連結。