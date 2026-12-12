<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { getAgentStatus, runAgentResearch } from '../../api'

const useAi = ref(false)
const searchNews = ref(true)
const refreshNews = ref(false)
const starting = ref(false)
const checking = ref(false)
const state = ref({ status: 'idle', message: '尚未執行；按下按鈕才會開始研究。' })
const report = ref(null)
const error = ref('')
const opened = ref(false)
const showAll = ref(false)
const busy = computed(() => starting.value || state.value.status === 'running')
const labels = { selected: '配置入選', ready: '買點通過、未配置', observation: '提前觀察', waiting: '等待確認' }
const changes = { new: '新列入', changed: '狀態改變', continued: '持續追蹤', not_listed: '本次未續列' }
const countLabels = { selected: '配置入選', ready: '買點未配置', observation: '提前觀察', waiting: '等待確認' }
const stocks = computed(() => showAll.value ? (report.value?.stocks || []) : (report.value?.stocks || []).slice(0, 10))
const aiNotes = computed(() => Object.fromEntries((report.value?.ai?.notes || []).map((n) => [n.stock_id, n])))
const stockNews = computed(() => Object.fromEntries((report.value?.ai?.news?.stocks || []).map((n) => [n.stock_id, n])))
const newsKinds = { announcement: '公告／原始發布（AI 分類）', report: '媒體報導（AI 分類）', rumor: '未證實消息' }
const newsStatuses = { found: '找到相關消息', no_recent: '本次未找到近期相關消息', unavailable: '新聞來源暫時不可用', partial: '部分來源未通過檢查，請核對原文' }
const localTime = (value) => value ? new Date(value).toLocaleString('zh-TW', { timeZone: 'Asia/Taipei', hour12: false }) : '—'
const changed = computed(() => (report.value?.changes || []).filter((c) => c.kind !== 'continued'))
const aiLabel = computed(() => ({ completed: 'AI 判讀完成', failed: 'AI 未完成，已保留規則報告', unconfigured: 'AI 尚未設定，已保留規則報告',
  disabled: '規則報告', skipped: '規則報告：本次無候選' })[report.value?.ai?.status] || '規則報告')
let poll = null
let alive = true
const message = (e) => e.response?.data?.detail || 'Agent 服務暫時無法連線，請稍後重試。'

function accept(data, reveal = false) {
  state.value = data
  if (data.report) report.value = data.report
  if (reveal && data.status === 'completed') opened.value = true
  if (data.status === 'running') schedule()
}

function schedule() {
  clearTimeout(poll)
  if (alive) poll = setTimeout(() => refresh(true), 1500)
}

async function refresh(reveal = false) {
  checking.value = true
  try {
    const data = await getAgentStatus()
    if (!alive) return
    error.value = ''
    accept(data, reveal)
  } catch (e) {
    if (!alive) return
    error.value = message(e)
    if (state.value.status === 'running') schedule()
  } finally {
    if (alive) checking.value = false
  }
}

async function run() {
  if (busy.value || checking.value) return
  starting.value = true
  error.value = ''
  try {
    const data = await runAgentResearch({ use_ai: useAi.value, search_news: searchNews.value,
      refresh_news: useAi.value && searchNews.value && refreshNews.value })
    if (!alive) return
    accept(data)
    await refresh(true)
  } catch (e) {
    if (!alive) return
    const startError = message(e)
    // POST 回應中斷時只查詢狀態，不重送執行請求。
    await refresh(true)
    if (!['running', 'completed'].includes(state.value.status)) error.value = startError
  } finally {
    if (alive) starting.value = false
  }
}

// 開頁面僅讀取既有狀態／報告；不送出執行請求。
onMounted(() => refresh())
onBeforeUnmount(() => { alive = false; clearTimeout(poll) })
</script>

<template>
  <section class="agent-panel" aria-label="Agent 盤後研究" :aria-busy="busy">
    <div class="agent-header">
      <div>
        <div class="heading"><b>Agent 盤後研究</b><el-tag size="small" type="info" effect="plain">手動啟動</el-tag></div>
        <div class="hint">強哥研究版・趨勢持有 60 日・最新單季 EPS &gt; 0。按下按鈕才執行，使用獨立研究設定。</div>
      </div>
      <div class="actions">
        <el-checkbox v-model="useAi" :disabled="busy" aria-label="使用 AI 判讀">使用 AI 判讀</el-checkbox>
        <el-checkbox v-model="searchNews" :disabled="busy || !useAi" aria-label="自行搜尋相關新聞">自行搜尋相關新聞</el-checkbox>
        <el-checkbox v-model="refreshNews" :disabled="busy || !useAi || !searchNews" aria-label="重新搜尋新聞">重新搜尋新聞</el-checkbox>
        <el-button type="primary" :loading="busy" :disabled="checking && !busy" @click="run">{{ busy ? 'Agent 執行中…' : '執行 Agent' }}</el-button>
      </div>
    </div>
    <div v-if="useAi" class="hint ai-hint">預設使用本機 Codex 登入帳號的額度；額度不足、驗證或連線失敗時，保留規則報告。若後端明確設定為 OpenAI API，則使用獨立 API 額度。</div>
    <div v-if="useAi && searchNews" class="hint">最多研究 3 檔、每檔 3 則，先找近 7 天，必要時擴大至 30 天。相同條件一小時內可重用結果；勾選「重新搜尋新聞」會略過快取。新聞搜尋與判讀最長 4 分鐘。</div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon class="status" />
    <el-alert v-else-if="state.status === 'failed'" :title="state.message" type="error" :closable="false" show-icon class="status" />
    <el-alert v-else-if="busy" :title="state.message" type="info" :closable="false" show-icon class="status" />
    <div v-else class="status-line">
      <span>{{ state.message }}</span>
      <el-button v-if="report" link type="primary" @click="opened = !opened">{{ opened ? '收起報告' : `查看研究報告（${report.as_of}）` }}</el-button>
    </div>
    <el-button v-if="error || state.status === 'failed'" link type="primary" :loading="checking" @click="refresh()">重新讀取狀態</el-button>

    <div v-if="opened && report" class="report">
      <div class="report-heading"><b>資料日 {{ report.as_of }}</b><el-tag size="small" :type="report.ai?.status === 'completed' ? 'success' : 'info'">{{ aiLabel }}</el-tag></div>
      <div class="hint">比較基準：{{ report.baseline_date || '首次建立追蹤，尚無前次報告' }}。完整研究已保存在本機。</div>
      <div v-if="report.ai?.news?.searched_at" class="news-meta">
        新聞搜尋時間（台北）：{{ localTime(report.ai.news.searched_at) }}｜行情資料日：{{ report.as_of }}
        <el-tag v-if="report.ai_reused" size="small" type="info">重用一小時內研究</el-tag>
        <div class="hint">{{ report.ai.news.limitations }}</div>
        <div v-if="report.ai.news.rejected_items" class="pending">已排除 {{ report.ai.news.rejected_items }} 則網址、日期或格式不符的消息。</div>
      </div>
      <div class="counts"><div v-for="(label, key) in countLabels" :key="key"><span>{{ label }}</span><b>{{ report.counts?.[key] || 0 }}</b></div></div>
      <el-alert v-if="report.ai?.message" :title="report.ai.message" :type="report.ai.status === 'failed' || report.ai.status === 'unconfigured' ? 'warning' : 'info'" :closable="false" class="status" />
      <div v-if="changed.length" class="changes"><b>與前次的變化</b><div v-for="c in changed" :key="c.stock_id">
        {{ c.stock_id }} {{ c.name }}：{{ changes[c.kind] }}<span v-if="c.before">，{{ labels[c.before] }}</span><span v-if="c.after"> → {{ labels[c.after] }}</span>
        <div v-if="c.reason" class="hint">{{ c.reason }}</div>
      </div></div>
      <p v-if="!report.stocks?.length" class="hint">本次沒有符合研究條件的股票。</p>
      <article v-for="s in stocks" :key="s.stock_id" class="stock">
        <div class="stock-heading"><b>{{ s.stock_id }} {{ s.name }}</b><el-tag size="small" :type="s.state === 'selected' || s.state === 'ready' ? 'success' : 'info'">{{ labels[s.state] }}</el-tag><span class="hint">{{ (s.themes || []).join('／') || '族群待補' }}｜EPS {{ s.eps }}｜RS {{ s.rs ?? '—' }}</span></div>
        <p v-if="aiNotes[s.stock_id]">{{ aiNotes[s.stock_id].explanation }}<br /><span class="hint">待核對：{{ aiNotes[s.stock_id].watch_for }}</span></p>
        <section v-if="stockNews[s.stock_id]" class="stock-news" :aria-label="`${s.name} 新聞研究`">
          <b>新聞研究</b> · 近 {{ stockNews[s.stock_id].window_days }} 天 · {{ newsStatuses[stockNews[s.stock_id].status] }}
          <div v-for="item in stockNews[s.stock_id].items" :key="item.id" class="news-item">
            <a :href="item.url" target="_blank" rel="noopener noreferrer">{{ item.title }}</a>
            <div class="hint">{{ item.domain }}｜{{ item.published_date || '發布日期未確認' }}｜{{ newsKinds[item.kind] }}｜搜尋摘要，未保證核對全文</div>
            <div v-if="item.after_market_date" class="pending">行情日後消息：屬最新補充，非當時選股已知資訊。</div>
            <div>{{ item.summary }}</div>
            <div>與該股的關聯：{{ item.relevance }}</div>
            <div class="hint">待核對：{{ item.watch_for }}</div>
          </div>
          <div v-if="!stockNews[s.stock_id].items.length" class="hint">查不到可用新聞不代表沒有風險；仍以原選股條件及後續公告核對。</div>
        </section>
        <div v-for="(c, i) in s.checks" :key="i" class="check"><span :class="c.passed ? 'passed' : 'pending'">{{ c.passed ? '✓ 通過' : '待確認' }}</span> {{ c.label }}：{{ c.reason }}</div>
        <div v-if="s.next_steps?.length" class="next"><b>下一步確認</b><div v-for="(line, i) in s.next_steps" :key="i">{{ line }}</div></div>
        <details v-if="s.risks?.length || s.facts?.length"><summary>限制與資料來源</summary><div v-for="(risk, i) in s.risks" :key="i">{{ risk }}</div><div v-for="f in s.facts" :key="f.id" class="source">{{ f.id }}：{{ f.source }}</div></details>
      </article>
      <el-button v-if="report.stocks?.length > 10" link type="primary" @click="showAll = !showAll">{{ showAll ? '顯示前 10 檔' : `顯示全部 ${report.stocks.length} 檔` }}</el-button>
      <details class="limitations"><summary>研究限制</summary><div v-for="(warning, i) in report.warnings" :key="i">{{ warning }}</div></details>
    </div>
  </section>
</template>

<style scoped>
.agent-panel { padding: 14px 18px; margin: 0 0 12px; border: 1px solid #d9e6f5; border-radius: 6px; background: #fafcff; }
.agent-header, .actions, .heading, .report-heading, .stock-heading { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.agent-header { justify-content: space-between; }
.heading b { font-size: 16px; color: #303133; }
.hint, .status-line { font-size: 13px; color: #737983; line-height: 1.7; }
.ai-hint, .status { margin-top: 8px; }
.status-line { margin-top: 6px; display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
.report { border-top: 1px solid #dfe7f1; margin-top: 14px; padding-top: 14px; }
.counts { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin: 12px 0; }
.counts > div { display: flex; justify-content: space-between; padding: 10px; background: white; border: 1px solid #ebeef5; border-radius: 4px; }
.counts span { color: #737983; font-size: 13px; }
.counts b { color: #303133; }
.changes, .stock { padding: 12px 0; border-bottom: 1px solid #e5eaf1; font-size: 13px; line-height: 1.8; }
.stock p { margin: 8px 0; }
.check { margin-top: 3px; }
.passed { color: #3b8c48; }
.pending { color: #a96d13; }
.next { margin: 8px 0; }
.news-meta { margin-top: 10px; padding: 10px; background: #f0f5fb; font-size: 13px; line-height: 1.8; }
.stock-news { margin: 12px 0; padding: 10px 12px; border-left: 3px solid #8eb6e0; background: #f2f6fc; }
.news-item { margin-top: 10px; overflow-wrap: anywhere; }
.news-item a { color: #245d9f; text-decoration: underline; }
summary { cursor: pointer; color: #4c7aaf; }
.source { color: #909399; font-size: 12px; overflow-wrap: anywhere; }
.limitations { margin-top: 12px; font-size: 13px; line-height: 1.8; }
@media (max-width: 700px) { .counts { grid-template-columns: repeat(2, minmax(0, 1fr)); } .agent-panel { padding: 12px; } }
</style>
