# 盤後選股研究與觀察追蹤 Agent

第一版研究「強哥圖卡研究版＋趨勢持有 60 日」，沿用既有選股引擎。只有手動按下按鈕或執行 CLI 才啟動；開頁面、刷新或夜間排程都不會啟動 Agent。頁面上方的動能篩選與 Agent 的固定研究設定分開，報告會明列模式。

## 內容

- `cli.py`：入口、設定、快照驗證、AI 降級與本機保存。
- `research.py`：入選原因、財報／量價事實、下一步確認條件、名單變化、來源與報告。
- `codex_ai.py`：預設透過官方 Codex CLI，使用本機已登入的 ChatGPT 帳號額度；程式提供市場快照，模型自行搜尋重點個股新聞，再回傳結構化研究。
- `news.py`、`news_prompts.md`：新聞搜尋規則、實際來源網址綁定、日期與數量檢查，以及一小時快取時效。
- `ai.py`：共用唯讀資料工具與引用驗證；也保留明確選用的 OpenAI Responses API 模式。
- `prompts.md`：繁體中文研究規則。
- `storage.py`：SQLite 追蹤歷史，以及 Markdown／JSON 報告。
- `service.py`、`web.py`：手動執行、背景狀態與 API；只有 POST `/api/agent/run` 會啟動工作。
- `tests/`：離線測試，不推播、不呼叫付費 API。

Agent 的研究程式集中在此資料夾；後端只掛載 API，介面元件位於 `stockselect/frontend/src/components/agent/`。

## 從介面手動執行

開啟「今日決策中心」，最上方可看到「Agent 盤後研究／手動啟動」。按下「執行 Agent」才會開始。預設產生規則報告；若需要 AI，先勾選「使用 AI 判讀」。「自行搜尋相關新聞」預設勾選，只有啟用 AI 才生效。畫面會顯示執行中、資料錯誤或完成狀態，完成後展開報告。

AI 判讀預設使用 Codex 的 ChatGPT 登入帳號額度，不需要 `OPENAI_API_KEY`。先在執行後端的同一個 Windows 使用者下執行 `codex login`，選擇 ChatGPT 登入；`codex login status` 應顯示 `Logged in using ChatGPT`。CLI 與桌面 App 可能登入不同帳號，實際使用的是本機 CLI 目前登入的帳號。未登入、額度不足或失敗時只保存規則報告，不會自動改用付費 API。

重複按鈕與多分頁同時啟動會被阻擋；重新整理只會讀取狀態及已保存報告，不重送執行。手動研究使用最新完整行情日，因此週末也可查前一交易日；行情與選股快照未同步時仍會阻擋。

原本週一至週五 21:20 的資料更新、選股與兩則 LINE 日報維持原流程，已移除 Agent 自動呼叫與研究附件。介面按鈕只保存、顯示研究，不發送 LINE。

## 設定

使用環境變數，支援 Windows 使用者／系統設定及既有 `stockselect/backend/.env`：

| 變數 | 用途 |
| --- | --- |
| `STOCK_AGENT_PROVIDER` | 預設 `codex`：使用 ChatGPT 登入帳號的 Codex 額度；只有明確設定 `openai` 才使用獨立計費 API |
| `STOCK_AGENT_CODEX_MODEL` | Codex 模型，預設 `gpt-6.2-sol`；需為登入帳號可用的模型 |
| `STOCK_AGENT_CODEX_BIN` | 選填，`codex.exe` 完整路徑；省略時從 PATH 或桌面 App 安裝位置尋找 |
| `OPENAI_API_KEY` | 僅 `openai` 模式使用；API 費用與 ChatGPT／Codex 帳號額度分開 |
| `STOCK_AGENT_MODEL` | 僅 `openai` 模式使用，預設 `gpt-5-mini`；需支援 Responses、function calling 與 structured outputs |
| `DATABASE_URL` | 手動研究時讀取既有行情與選股資料 |
| `LINE_TOKEN`、`LINE_USER_ID` | 原夜間 LINE 日報使用；手動 Agent 不使用 |

未登入、額度不足、連線失敗、模型輸出不合規時，仍保存「規則報告」，並明列 AI 狀態。AI 不修改策略、不調整參數、不配置部位或下單。送給模型的是最多八檔候選的市場／財報事實及變化，不包含帳戶資金、持股股數、LINE 憑證或資料庫連線字串。

Codex 模式在獨立暫存目錄以唯讀模式執行，停用 shell、App、plugin、hook、瀏覽器及多 Agent 功能，不載入使用者的 Codex 設定與專案指令。市場事實由程式預先查詢，新聞使用 Codex 內建即時網路搜尋；最多產出三檔判讀。行情說明仍須通過股票範圍、長度與 evidence_ids 驗證，新聞另用搜尋工具的來源紀錄核對網址。登入由官方 CLI 管理，程式不讀取或複製登入 Token，且子行程不繼承 API Key。AI 判讀上限 180 秒，包含新聞時上限 240 秒；行情掃描及登入檢查另計。

## 實際操作步驟

1. 更新後重新啟動後端（若原本使用 `uvicorn --reload`，確認已完成重載）；前端開發伺服器會更新，正式部署則需使用重新建置的前端。
2. 確認原本行情更新已完成。Agent 會先比對 `price_daily` 與 `mv_stock_snapshot`，日期不同會中止。週末使用最新完整交易日，不需要製造週末行情。
3. 進入「今日決策中心」，勾選「使用 AI 判讀」，保留「自行搜尋相關新聞」。不勾選 AI 就只產生規則報告，不使用模型額度。
4. 按「執行 Agent」。畫面輪詢狀態，重新整理只會讀取狀態，不會再次發出執行要求。
5. 完成後查看個股下方的「新聞研究」：來源連結、發布日期、公告／報導／傳聞分類、摘要、與該股的可能關聯，以及待確認事項。新聞分類與日期由 AI 摘錄，不代表程式已證明內容真實。
6. 報告上方分別顯示行情日與台北時間的新聞搜尋時間。行情日之後發布的消息會標記「行情日後消息」，不視為當時選股已知資訊。沒有發布日期的消息會明列日期未確認。
7. 同一行情日、同一模型、同一快照事實，一小時內可重用完整 AI 研究。想立即找新消息時，勾選「重新搜尋新聞」再執行；跨台北日期、超過一小時、切換是否搜尋、部分來源失敗或程式版本變更，都不沿用舊新聞研究。

## 後端執行流程與限制

```text
手動 POST /api/agent/run
  → 檢查行情與選股快照同步
  → 原引擎產生強哥／趨勢持有研究候選
  → 整理事實與前次名單變化
  → 檢查同設定的一小時新聞研究快取
  → Codex 從最多八檔候選挑最多三檔，實際搜尋相關新聞
  → 核對結構、股票、搜尋來源網址與日期
  → 保存 Markdown／JSON／SQLite
  → 介面顯示報告與原文連結
```

- 每檔先找最近七個日曆日，資料不足再擴大為三十天，每檔最多三則；依提示優先公司原始發布、公開資訊觀測站與交易所，再參考財經媒體。每檔一至兩組查詢、整體六組查詢是提示目標，不是 CLI 提供的硬性工具次數上限；240 秒逾時與回傳股票／新聞數量則由程式限制。
- 程式只接受本次 Codex `web_search` 實際回傳的 `source_ref` 與相符網址；同一網址去除追蹤參數後去重，拒絕未知來源、無效網址、未來日期、超出期間日期及格式錯誤。外部文章沒有直接讀寫本機或改變策略的權限。
- 第一版以搜尋結果摘要作為可保存的來源證據，不保證取得全文，付費牆或網站限制可能讓內容不完整。來源網址存在不等於文章內容已證實；發布日期、分類、摘要與公司關聯仍須人工核對原文。發布日期未知時不推斷它屬於行情日前或後。
- 「未找到近期相關消息」「來源不可用」「部分來源未通過檢查」分別顯示；查不到不代表沒有風險。部分不合格來源會被排除，其餘可用來源仍顯示；未實際搜尋、整體驗證失敗或逾時時保留規則報告，不自動改用 API。
- 新聞另存於 `ai.news`，行情 `notes` 維持原始快照引用，避免將即時消息混成歷史選股依據。新聞不會改寫策略、分數、入選狀態或交易紀錄。
- OpenAI API 相容模式目前只做原本的行情判讀，沒有新聞搜尋；想使用新聞功能須維持 `STOCK_AGENT_PROVIDER=codex`。現有 `rag_news.py` 未接入這條流程，不會植入其示範新聞，也不會產生額外 embedding API 費用。

## 手動使用

在專案根目錄、使用原本可執行夜間程式的 Python：

```powershell
# 唯讀重算並預覽：不呼叫 AI、不寫追蹤、不推播
python -m agent --dry-run

# 執行 AI 研究並保存：預設使用 Codex 登入帳號額度，不自行推播
python -m agent

# 只保存規則研究，不使用 AI
python -m agent --no-ai

# 使用 Codex 判讀市場快照，但不搜尋新聞
python -m agent --no-news

# 略過新聞研究快取，重新搜尋
python -m agent --refresh-news

# 預覽既有歷史快照（僅預覽可接受歷史資料）
python -m agent --snapshot path/to/lin-decision.json --dry-run

# 預覽也要呼叫 AI 時明確加上 --with-ai
python -m agent --dry-run --with-ai

# 執行離線測試（模擬 Codex／API，不使用帳號或 API 額度）
stockselect/backend/.venv/Scripts/python.exe -m unittest discover -s agent/tests -v
```

報告保存於 `agent/.local/reports/日期-策略摘要.md` 與同名 `.json`；追蹤資料庫為 `agent/.local/research.sqlite3`。這些本機產物已被 Git 忽略。JSON 保留 AI 來源、模型、使用量、工具查詢紀錄、資料來源及快照 SHA256，不保存登入 Token 或 API 金鑰；Codex 模式以 `evidence_delivery=prefetched` 標示資料由程式預先查詢。

比較基準是「上一份已保存、相同策略版本且早於本次行情日的報告」，不是保證每天都有的昨日資料。同日重跑不會當成新的一天；快照判讀依事實、AI 來源與模型重用，包含新聞的研究另受一小時與台北日期限制。第一次執行先建立基準。手動介面可在週末產生正式報告；CLI 非預覽模式仍沿用原本只接受當日行情的規則，週末請使用介面，或以 `--dry-run --with-ai` 預覽（會使用模型額度、不保存）。

最新單季 EPS 必須 **> 0**；資料缺漏、0 或負值均不能進入研究／LINE 個股判讀。「未續列」只代表本次名單有變化，可能是 EPS、流動性、資料筆數或條件改變，不能單憑缺席推論停損或型態失敗。量縮收復支撐仍只是觀察，沿用原引擎固定支撐及追蹤期限。

## 參考文件

- [Codex 帳號登入與 API 登入](https://learn.chatgpt.com/docs/auth)
- [Codex 非互動模式與結構化輸出](https://learn.chatgpt.com/docs/non-interactive-mode)
- [OpenAI function calling](https://developers.openai.com/api/docs/guides/function-calling)
- [OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
- [GPT-5 mini](https://developers.openai.com/api/docs/models/gpt-5-mini)
