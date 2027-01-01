# Tasks

## 1. 第 128 輪：直播圖表時點校正與標線用途分群

- [x] 1.1 逐張核對 63 張直播截圖與逐字稿，建立 `research/lin_round128/verified_cases.csv`（記錄原表截止日、核實可見截止日、畫面價格證據、時點狀態與標線用途分類），並確認 63 筆欄位與來源齊全
- [x] 1.2 在開始選線計算前撰寫並提交 `research/lin_round128/design.md`，鎖定時點採用規則、用途分類定義與第 127 輪固定選線對照基準，以 git 提交紀錄確認設計先於結果
- [ ] 1.3 實作 `research_lin_round128.py` 與遮價練習頁 `research_lin_round128_view.py`，固定第 127 輪選線法輸出校正前後全體與各用途子群結果（`lines.csv`、`summary.csv`、`practice.html`），並以單核心限流執行完成
- [ ] 1.4 實作不共用選線模組的獨立核對程式 `research_lin_round128_audit.py` 與單元測試 `tests/test_research_lin_round128.py`，確認 `audit.csv` 差異為 0 且 `unittest` 全數通過
- [ ] 1.5 撰寫第 128 輪研究報告 `research/lin_round128_20270101.md` 並更新總整理 `research_lin_overview.py`，確認內部連結檢查與第 127、128 輪回歸測試皆通過

## 2. 第 129 輪：波峰群聚與影線／實體選價比較

- [ ] 2.1 撰寫並預先提交 `research/lin_round129/design.md`，定義跨波峰共同壓力區及影線高點與實體上緣的一致性選價規則，以 git 提交紀錄確認設計先於計算
- [ ] 2.2 實作 `research_lin_round129.py` 與獨立核對 `research_lin_round129_audit.py`，在校正後樣本與底部壓力主群比較新選價法與第 128 輪基準，確認核對差異為 0
- [ ] 2.3 新增 `tests/test_research_lin_round129.py` 並產出第 129 輪報告與總整理更新，確認單元測試全數通過

## 3. 第 130 輪：底部形態區段與結構辨識

- [ ] 3.1 撰寫並預先提交 `research/lin_round130/design.md`，定義 W 底、N 字底、圓弧／U 底及多重／不規則底的完整底部區間與次級轉折排除規則，以 git 提交紀錄確認設計先於計算
- [ ] 3.2 實作 `research_lin_round130.py` 與獨立核對 `research_lin_round130_audit.py`，輸出各形態子群選線結果並確認核對差異為 0
- [ ] 3.3 新增 `tests/test_research_lin_round130.py` 並產出第 130 輪報告與總整理更新，確認單元測試全數通過

## 4. 第 131 輪：上升／下降趨勢線與頸線交會

- [ ] 4.1 撰寫並預先提交 `research/lin_round131/design.md`，定義裸 K 上升趨勢線、下降趨勢線畫法及其與水平頸線交會的選線約束，以 git 提交紀錄確認設計先於計算
- [ ] 4.2 實作 `research_lin_round131.py` 與獨立核對 `research_lin_round131_audit.py`，評估加入趨勢線結構後的命中與誤差變化並確認核對差異為 0
- [ ] 4.3 新增 `tests/test_research_lin_round131.py` 並產出第 131 輪報告與總整理更新，確認單元測試全數通過

## 5. 第 132 輪：月 K、週 K、日 K 多週期頸線整合

- [ ] 5.1 撰寫並預先提交 `research/lin_round132/design.md`，定義截至可見截止日的月、週、日多週期 K 棒彙整與跨週期頸線對應規則，以 git 提交紀錄確認設計先於計算
- [ ] 5.2 實作 `research_lin_round132.py` 與獨立核對 `research_lin_round132_audit.py`，比較單一週期與多週期整合的選線表現並確認核對差異為 0
- [ ] 5.3 新增 `tests/test_research_lin_round132.py` 並產出第 132 輪報告與總整理更新，確認單元測試全數通過

## 6. 第 133 輪：頸線突破、假突破與回測確認

- [ ] 6.1 撰寫並預先提交 `research/lin_round133/design.md`，固定前五輪無洩漏頸線定義並訂定突破、假突破失敗與回測守穩的事件判準，以 git 提交紀錄確認設計先於計算
- [ ] 6.2 實作 `research_lin_round133.py` 與獨立核對 `research_lin_round133_audit.py`，分開統計突破、回測與失敗事件的後續表現並確認核對差異為 0
- [ ] 6.3 新增 `tests/test_research_lin_round133.py`、產出第 133 輪報告與總整理更新，並執行第 127 至 133 輪全套單元測試確認零回歸錯誤

## Workflow follow-up

- 依播出順序累積設計封存後的新直播 30 檔獨立盲測樣本，與舊 63 張探索結果分開核對。
- 第 128 至 133 輪任務全數完成並經檢視確認後，再執行 OpenSpec 變更封存（archive）。
