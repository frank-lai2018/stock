# 盤後選股研究與觀察追蹤 Agent

第一版研究「強哥圖卡研究版＋趨勢持有 60 日」，沿用既有選股引擎。只有手動按下按鈕或執行 CLI 才啟動；開頁面、刷新或夜間排程都不會啟動 Agent。頁面上方的動能篩選與 Agent 的固定研究設定分開，報告會明列模式。

## 內容

- `cli.py`：入口、設定、快照驗證、AI 降級與本機保存。
- `research.py`：入選原因、財報／量價事實、下一步確認條件、名單變化、來源與報告。
- `ai.py`：OpenAI Responses API；模型可自行查詢大盤、候選、個股事實與前次狀態變化，再撰寫有依據的判讀。
- `prompts.md`：繁體中文研究規則。
- `storage.py`：SQLite 追蹤歷史，以及 Markdown／JSON 報告。
- `service.py`、`web.py`：手動執行、背景狀態與 API；只有 POST `/api/agent/run` 會啟動工作。
- `tests/`：離線測試，不推播、不呼叫付費 API。

Agent 的研究程式集中在此資料夾；後端只掛載 API，介面元件位於 `stockselect/frontend/src/components/agent/`。

## 從介面手動執行

開啟「今日決策中心」，最上方可看到「Agent 盤後研究／手動啟動」。按下「執行 Agent」才會開始。預設產生規則報告；若需要 AI，先勾選「使用 AI 判讀」。畫面會顯示執行中、資料錯誤或完成狀態，完成後展開報告。

重複按鈕與多分頁同時啟動會被阻擋；重新整理只會讀取狀態及已保存報告，不重送執行。手動研究使用最新完整行情日，因此週末也可查前一交易日；行情與選股快照未同步時仍會阻擋。

原本週一至週五 21:20 的資料更新、選股與兩則 LINE 日報維持原流程，已移除 Agent 自動呼叫與研究附件。介面按鈕只保存、顯示研究，不發送 LINE。

## 設定

使用環境變數，支援 Windows 使用者／系統設定及既有 `stockselect/backend/.env`：

| 變數 | 用途 |
| --- | --- |
| `OPENAI_API_KEY` | AI 研究使用的 OpenAI API 金鑰；API 使用有獨立費用 |
| `STOCK_AGENT_MODEL` | 選填，預設 `gpt-5-mini`；需支援 Responses、function calling 與 structured outputs |
| `DATABASE_URL` | 手動研究時讀取既有行情與選股資料 |
| `LINE_TOKEN`、`LINE_USER_ID` | 原夜間 LINE 日報使用；手動 Agent 不使用 |

未設定金鑰、API 額度不足、連線失敗、模型輸出不合規時，仍保存「規則報告」，並明列 AI 狀態。AI 不修改策略、不調整參數、不配置部位或下單。送給模型的是最多八檔候選的市場／財報事實及變化，不包含帳戶資金、持股股數、LINE 憑證或資料庫連線字串。

## 手動使用

在專案根目錄、使用原本可執行夜間程式的 Python：

```powershell
# 唯讀重算並預覽：不呼叫 AI、不寫追蹤、不推播
python -m agent --dry-run

# 執行 AI 研究並保存：使用 API 額度，不自行推播
python -m agent

# 只保存規則研究，不使用 AI
python -m agent --no-ai

# 預覽既有歷史快照（僅預覽可接受歷史資料）
python -m agent --snapshot path/to/lin-decision.json --dry-run

# 預覽也要呼叫 AI 時明確加上 --with-ai
python -m agent --dry-run --with-ai

# 執行離線測試（含 API，使用已裝好後端 requirements 的 Python）
stockselect/backend/.venv/Scripts/python.exe -m unittest discover -s agent/tests -v
```

報告保存於 `agent/.local/reports/日期-策略摘要.md` 與同名 `.json`；追蹤資料庫為 `agent/.local/research.sqlite3`。這些本機產物已被 Git 忽略。JSON 保留 AI 使用量、工具呼叫紀錄、資料來源及快照 SHA256，不保存 API 金鑰。

比較基準是「上一份已保存、相同策略版本且早於本次行情日的報告」，不是保證每天都有的昨日資料。同日重跑不會當成新的一天；事實相同時重用已完成的 AI 判讀。第一次執行先建立基準。

最新單季 EPS 必須 **> 0**；資料缺漏、0 或負值均不能進入研究／LINE 個股判讀。「未續列」只代表本次名單有變化，可能是 EPS、流動性、資料筆數或條件改變，不能單憑缺席推論停損或型態失敗。量縮收復支撐仍只是觀察，沿用原引擎固定支撐及追蹤期限。

## 參考文件

- [OpenAI function calling](https://developers.openai.com/api/docs/guides/function-calling)
- [OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
- [GPT-5 mini](https://developers.openai.com/api/docs/models/gpt-5-mini)
