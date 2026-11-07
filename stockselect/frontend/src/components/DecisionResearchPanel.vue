<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { getDecisionResearch, getDecisionResearchStatus, runDecisionResearch } from '../api'

const props = defineProps({ lotSize: { type: Number, default: 1 } })
const lotSize = ref(props.lotSize)
const loading = ref(false)
const result = ref({ status: 'unvalidated', variants: [] })
const job = ref({ status: 'idle', message: '' })
const starting = ref(false)
const checking = ref(false)
const jobError = ref('')
const startDate = ref('2024-07-01')
const endDate = ref(null)
let datesEdited = false
const isoDate = value => typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value) &&
  Number.isFinite(new Date(`${value}T00:00:00Z`).getTime()) && new Date(`${value}T00:00:00Z`).toISOString().slice(0, 10) === value
function taipeiToday() {
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Taipei', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date()).map(p => [p.type, p.value]))
  return `${parts.year}-${parts.month}-${parts.day}`
}
const dateRangeError = computed(() => {
  if (!isoDate(startDate.value)) return '請選擇有效的訊號起日。'
  if (endDate.value && !isoDate(endDate.value)) return '請選擇有效的訊號截止日。'
  if (startDate.value > taipeiToday() || (endDate.value && endDate.value > taipeiToday())) return '研究日期不可晚於今天（台灣時間）。'
  if (endDate.value && endDate.value < startDate.value) return '訊號截止日不可早於訊號起日。'
  return ''
})
const disableFutureDate = value => `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, '0')}-${String(value.getDate()).padStart(2, '0')}` > taipeiToday()
const dateEdited = () => { datesEdited = true }
const busy = computed(() => starting.value || job.value.status === 'running')
const stageLabels = { loading: '載入行情與財報', scan: '掃描歷史訊號', evaluate: '模擬訊號成交', portfolio: '計算連續資金組合', saving: '儲存報告', completed: '完成' }
const phasePercent = computed(() => job.value.total > 0 ? Math.round(job.value.completed / job.value.total * 100) : null)
const jobAlertType = computed(() => ['failed', 'interrupted'].includes(job.value.status) ? 'error' : job.value.status === 'completed' ? 'success' : 'info')
const timeText = value => value ? new Date(value).toLocaleString('zh-TW', { timeZone: 'Asia/Taipei', hour12: false }) : '—'
let poll, alive = true, reportSequence = 0
const chartEl = ref(null)
let chart, observer
const percent = (v) => v == null ? '—' : `${(Number(v) * 100).toFixed(2)}%`
const num = (v) => v == null ? '—' : Number(v).toFixed(2)
const metricDefinitions = computed(() => {
  const split = result.value.validation?.forward_split_date || '分段界線'
  const start = result.value.signal_start || '研究起日'
  const end = result.value.data_end || '結算日'
  return [
    { field: '策略版本', meaning: '比較的選股與出場規則。動能20日以20個市場交易日為持有期限；趨勢持有60日以60日為期限，或收盤跌破50日均線後安排隔日開盤出場。', reading: '名稱後半部是進場條件；「實驗」表示尚待驗證。原始規則使用自己的停損與目標；其他版本使用8%停損。到期於當日收盤出場，停損可能提前出場，鎖跌停可能延後成交。' },
    { field: '組合總報酬', meaning: '整個帳戶從研究開始到結算的累積報酬：期末淨值 ÷ 初始淨值 − 1。淨值包含現金與尚未賣出的持股市值，並反映交易成本與滑價。', reading: '例如100萬元變110萬元，就是+10%。這是帳戶的整體結果，判讀時搭配最大回撤與0050比較。' },
    { field: '最大回撤', meaning: '帳戶淨值從之前的最高點往下跌，期間最深的一次跌幅。', reading: '例如淨值曾到120萬元，之後跌到96萬元，就是−20%。負值越接近0，歷史跌幅越小；它不是單筆交易的停損幅度。' },
    { field: '年化報酬', meaning: '將整段組合報酬換算成每年的複利成長率（CAGR）；本研究以每年252個交易日換算。', reading: '例如年化+10%，表示這段歷史相當於每年複利成長10%的速度，不代表每個年度都賺10%。' },
    { field: 'Sharpe', meaning: '每日帳戶報酬的平均值 ÷ 每日報酬的波動程度，再換算成年化；此處以無風險利率0計算。', reading: '不是百分比；同一期間與計算方式下，通常越高表示每單位波動換到的報酬越多。負值表示平均日報酬為負；也要看交易數與回撤。' },
    { field: '組合交易數', meaning: '連續帳戶模擬中，已完成買進並賣出的交易筆數。', reading: '同一檔股票分次進出會分別計數；未成交與期末仍持有的部位不計入。樣本很少時，績效容易受少數交易影響。' },
    { field: '平均曝險', meaning: '每天「持股市值 ÷ 帳戶淨值」的平均值，包含最後只結算、不開新倉的期間。', reading: '例如30%表示平均約三成淨值放在股票，其餘主要是現金。它不是虧損機率或停損風險；曝險低可能讓報酬與回撤都較小。' },
    { field: '前段組合報酬', meaning: `研究起日 ${start} 到分段界線 ${split}（含當日）的帳戶報酬。`, reading: '用來看策略在較早一段歷史的表現；前後兩段都屬於已研究過的歷史資料。' },
    { field: '後段組合報酬', meaning: `分段界線 ${split} 之後到結算日 ${end}，以前段期末淨值為起點計算的帳戶報酬。`, reading: '帳戶與持股延續前段。合併報酬＝（1＋前段報酬）×（1＋後段報酬）−1，不能直接相加；後段也不是獨立的樣本外驗證。' },
    { field: '訊號平均淨報酬', meaning: '每天以空持股帳戶挑出訊號，各自模擬成交與出場後，將已完成交易的淨報酬等權平均。每筆已扣成本與滑價。', reading: '例如兩筆分別+10%、−4%，平均就是+3%。訊號不延續跨日持股與現金限制，且每筆權重相同，結果會與連續帳戶的組合總報酬不同。' },
    { field: '60日漲幅前10%', meaning: '已完成模擬成交的訊號中，60日參考漲幅位於訊號當日流動性母體前10%的比例；母體是當天符合基本交易與流動性條件的股票。', reading: '例如100筆訊號有15筆進入前10%，顯示15%。用來看是否選到後續相對強勢的股票，不是交易勝率，也不表示策略實際抱滿60日。' },
    { field: '60日漲逾30%', meaning: '已完成模擬成交的訊號中，60日參考漲幅達30%以上的比例。', reading: '例如100筆訊號有20筆達標，顯示20%。即使股票後來大漲，策略也可能已提前停損或出場；同檔重複訊號亦會分別計數。' },
  ]
})
async function load() {
  const sequence = ++reportSequence
  loading.value = true
  try {
    const data = await getDecisionResearch(lotSize.value)
    if (!alive || sequence !== reportSequence) return
    result.value = data
    await nextTick()
    if (alive && sequence === reportSequence) draw()
  } catch (e) {
    if (alive && sequence === reportSequence) ElMessage.error('研究結果載入失敗：' + (e?.response?.data?.detail || e.message))
  } finally { if (alive && sequence === reportSequence) loading.value = false }
}

function schedule() {
  clearTimeout(poll)
  if (alive) poll = setTimeout(() => refreshStatus(true), 2000)
}

async function refreshStatus(refreshReport = false) {
  if (checking.value) return
  checking.value = true
  try {
    const previous = job.value
    const data = await getDecisionResearchStatus()
    if (!alive) return
    job.value = data
    jobError.value = ''
    if (refreshReport && ((data.status === 'completed' && (previous.status === 'running' || previous.job_id !== data.job_id)) ||
      (previous.external_running && !data.external_running))) await load()
    if (data.status === 'running' || data.external_running) schedule()
  } catch (e) {
    if (!alive) return
    jobError.value = e?.response?.data?.detail || '研究狀態暫時無法讀取；連線恢復後可重新讀取。'
    if (job.value.status === 'running' || job.value.external_running) schedule()
  } finally { if (alive) checking.value = false }
}

async function rerun() {
  if (busy.value || checking.value || job.value.external_running || dateRangeError.value) return
  starting.value = true
  const previousId = job.value.job_id
  jobError.value = ''
  try {
    const data = await runDecisionResearch({ start_date: startDate.value, end_date: endDate.value || null, lot_size: lotSize.value })
    if (!alive) return
    job.value = data
    schedule()
  } catch (e) {
    if (!alive) return
    const message = e?.response?.data?.detail || '啟動回應中斷；請查看研究狀態。'
    // POST 逾時可能已啟動，只查狀態，不能自動再送出重跑。
    await refreshStatus(true)
    if (alive && !(job.value.status === 'running' || (job.value.status === 'completed' && job.value.job_id !== previousId))) jobError.value = message
  } finally { if (alive) starting.value = false }
}

async function reload() {
  await Promise.allSettled([load(), refreshStatus()])
  if (!alive || datesEdited) return
  const parameters = job.value.status === 'running' ? job.value.parameters : result.value.research_request || job.value.parameters
  if (parameters?.start_date) {
    startDate.value = parameters.start_date
    endDate.value = parameters.end_date || null
  }
}
function draw() {
  if (!chartEl.value) { observer?.disconnect(); chart?.dispose(); chart = null; return }
  if (!chart) {
    chart = echarts.init(chartEl.value)
    observer = new ResizeObserver(() => chart?.resize())
    observer.observe(chartEl.value)
  }
  const r = result.value
  const lines = (r.variants || []).map(v => ({ name: v.name, curve: v.curve }))
  if (r.benchmark?.curve?.length) lines.push(r.benchmark)
  const selected = Object.fromEntries(lines.map(v => [v.name,
    // 預設只開基準、預設規則與各實驗的動能 20 日版；其餘點圖例再打開
    v.name === r.benchmark?.name || v.name === '動能20日・趨勢模板' || (v.name.startsWith('動能20日') && v.name.includes('（實驗）'))]))
  chart.setOption({
    tooltip: { trigger: 'axis', valueFormatter: v => `${Number(v).toFixed(2)}%` },
    legend: { type: 'scroll', top: 0, selected },
    grid: { left: 65, right: 25, top: 55, bottom: 65 },
    xAxis: { type: 'time' }, yAxis: { type: 'value', axisLabel: { formatter: '{value}%' } },
    dataZoom: [{ type: 'inside' }, { type: 'slider', bottom: 5 }],
    series: lines.map(v => ({ name: v.name, type: 'line', showSymbol: false,
      data: (v.curve || []).map(p => [p.date, (p.equity / r.capital - 1) * 100]) })),
  }, true)
}
onMounted(reload)
onBeforeUnmount(() => { alive = false; clearTimeout(poll); observer?.disconnect(); chart?.dispose() })
</script>

<template>
  <div v-loading="loading">
    <div class="title-row">
      <h2>同版本策略研究</h2>
      <div class="actions">
        <el-button :loading="loading" @click="reload">重新讀取</el-button>
        <el-button type="primary" :loading="busy" :disabled="loading || checking || job.external_running || !!dateRangeError" @click="rerun">
          {{ busy ? '研究執行中…' : '重跑同版本研究' }}
        </el-button>
      </div>
    </div>
    <el-form inline size="small" class="research-dates" aria-label="研究訊號日期設定">
      <el-form-item label="交易單位">
        <el-select v-model="lotSize" style="width: 110px" @change="load">
          <el-option :value="1000" label="整張" />
          <el-option :value="1" label="允許零股" />
        </el-select>
      </el-form-item>
      <el-form-item label="訊號起日" for="decision-research-start">
        <el-date-picker id="decision-research-start" v-model="startDate" type="date" value-format="YYYY-MM-DD" format="YYYY-MM-DD"
          placeholder="選擇起日" :clearable="false" :disabled="busy || job.external_running" :disabled-date="disableFutureDate" @change="dateEdited" />
      </el-form-item>
      <el-form-item label="訊號截止日" for="decision-research-end">
        <el-date-picker id="decision-research-end" v-model="endDate" type="date" value-format="YYYY-MM-DD" format="YYYY-MM-DD"
          placeholder="留空：最新可結算日" :disabled="busy || job.external_running" :disabled-date="disableFutureDate" @change="dateEdited" />
      </el-form-item>
    </el-form>
    <el-alert v-if="dateRangeError" :title="dateRangeError" type="warning" :closable="false" show-icon class="job-status" />
    <p class="muted run-hint">以 100 萬元及選定交易單位重算全市場策略，可能耗時數十分鐘以上。研究採標準篩選及風險設定。截止日限制新訊號，出場使用後續行情結算。留空時採最新可完整結算的訊號日。</p>
    <el-alert v-if="jobError" :title="jobError" type="error" :closable="false" show-icon class="job-status" />
    <el-alert v-if="job.external_running" title="命令列或排程的策略研究／Walk-forward 正在執行，完成後才能重跑。" type="info" :closable="false" show-icon class="job-status" />
    <el-alert v-else-if="job.status !== 'idle'" :title="job.message" :type="jobAlertType" :closable="false" show-icon class="job-status">
      <div v-if="job.started_at" class="job-meta">開始：{{ timeText(job.started_at) }}<template v-if="job.finished_at">；結束：{{ timeText(job.finished_at) }}</template></div>
      <div v-if="job.parameters">本次工作：{{ job.parameters.lot_size === 1000 ? '整張' : '允許零股' }}・{{ job.parameters.start_date }}～{{ job.parameters.end_date || '最新可完整結算日' }}</div>
      <div v-if="busy">目前階段：{{ stageLabels[job.stage] || '準備研究' }}。可切換頁面，重新開啟會接回狀態。</div>
      <div v-if="busy && phasePercent != null" class="phase-progress">
        <span>此階段 {{ job.completed }}/{{ job.total }}</span>
        <el-progress :percentage="phasePercent" :stroke-width="8" />
      </div>
    </el-alert>
    <p v-if="result.computed_at" class="muted run-hint">目前報告產生時間：{{ timeText(result.computed_at) }}。重跑成功且版本一致後才替換報告。</p>
    <p v-if="result.research_request" class="muted run-hint">此報告指定訊號期間：{{ result.research_request.start_date }}～{{ result.research_request.end_date || '最新可完整結算日' }}；實際有資料的訊號期間與結算日如下。</p>
    <el-alert :type="result.status === 'in_sample' ? 'warning' : 'info'" :closable="false" show-icon>
      {{ result.message || '等待研究結果' }}
      <div v-if="result.signal_start">訊號 {{ result.signal_start }}～{{ result.signal_end }}；結算至 {{ result.data_end }}。最後 60 日保留給結算，不開新倉。</div>
    </el-alert>
    <template v-if="result.variants?.length">
      <p class="muted">同一成交模型、同一訊號期間：隔日開盤（支撐轉強、W 底測右底為隔日盤中漲到觸發價才買）、8% 停損、每邊 0.1% 滑價加 0.6% 成本。連續組合限制現金、重複持股、同產業 2 檔、總持股 10 檔與總停損風險 4%；初始淨值 {{ Number(result.capital).toLocaleString() }} 元，{{ result.variants[0]?.portfolio?.lot_size === 1 ? '允許零股' : '整張交易' }}。原始規則使用自己的停損與目標。</p>
      <el-table :data="result.variants" border stripe>
        <el-table-column prop="name" label="策略版本" min-width="225" fixed />
        <el-table-column label="組合總報酬" width="120"><template #default="{ row }">{{ percent(row.portfolio.total_return) }}</template></el-table-column>
        <el-table-column label="最大回撤" width="115"><template #default="{ row }">{{ percent(row.portfolio.max_drawdown) }}</template></el-table-column>
        <el-table-column label="年化報酬" width="115"><template #default="{ row }">{{ percent(row.portfolio.cagr) }}</template></el-table-column>
        <el-table-column label="Sharpe" width="95"><template #default="{ row }">{{ num(row.portfolio.sharpe) }}</template></el-table-column>
        <el-table-column prop="portfolio.trades" label="組合交易數" width="115" />
        <el-table-column label="平均曝險" width="110"><template #default="{ row }">{{ percent(row.portfolio.mean_exposure) }}</template></el-table-column>
        <el-table-column label="前段組合報酬" width="130"><template #default="{ row }">{{ percent(row.periods?.[0]?.total_return) }}</template></el-table-column>
        <el-table-column label="後段組合報酬" width="130"><template #default="{ row }">{{ percent(row.periods?.[1]?.total_return) }}</template></el-table-column>
        <el-table-column label="訊號平均淨報酬" width="140"><template #default="{ row }">{{ percent(row.event.mean_net_return) }}</template></el-table-column>
        <el-table-column label="60日漲幅前10%" width="145"><template #default="{ row }">{{ percent(row.event.top10_60d_rate) }}</template></el-table-column>
        <el-table-column label="60日漲逾30%" width="135"><template #default="{ row }">{{ percent(row.event.up30_60d_rate) }}</template></el-table-column>
      </el-table>
      <section class="metric-guide" aria-labelledby="research-metric-guide-title">
        <h3 id="research-metric-guide-title">表格欄位說明</h3>
        <p class="muted">「組合」是持續運作的整個帳戶；「訊號」則是逐筆獨立模擬。建議先看組合總報酬、最大回撤與平均曝險，再看交易數和最後兩欄的強勢股比例。</p>
        <el-table :data="metricDefinitions" border stripe class="metric-definition-table" aria-label="策略研究欄位說明">
          <el-table-column prop="field" label="欄位" width="170" fixed />
          <el-table-column prop="meaning" label="代表什麼" min-width="330" />
          <el-table-column prop="reading" label="如何判讀／例子" min-width="330" />
        </el-table>
        <p class="muted metric-note">最後兩欄的60日參考漲幅，統一用「訊號隔日開盤」到「訊號日後第60個市場交易日收盤」的還原價計算，未扣交易成本，與各策略的實際成交價、出場日及淨報酬不同。表中的「—」表示無法計算或缺資料，不代表0。</p>
      </section>
      <p v-if="result.benchmark?.total_return != null">0050 同期間含成本總報酬 {{ percent(result.benchmark.total_return) }}，最大回撤 {{ percent(result.benchmark.max_drawdown) }}。基準全額持有，策略可能保留現金，請同時比較曝險與回撤。</p>
      <div ref="chartEl" class="chart" />
      <p class="muted">訊號報酬與飆股捕捉率採允許零股的單筆事件模擬，零股價格以一般交易日線近似。組合績效採上方選定的交易單位。飆股捕捉率參考訊號日後第 60 個市場交易日收盤，前 10% 排名來自當日流動性母體。母體 60 日漲逾 30% 的比例為 {{ percent(result.opportunity?.up30_60d_rate) }}。分段界線 {{ result.validation?.forward_split_date }}，兩段都屬歷史研究。</p>
      <ul class="muted"><li v-for="text in result.validation?.limitations || []" :key="text">{{ text }}</li></ul>
    </template>
    <el-empty v-else description="沒有適用目前規則的回測；規則變更後會停用舊結果" />
  </div>
</template>

<style scoped>
.title-row { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.actions { display: flex; gap: 8px; flex-wrap: wrap; }
.actions .el-button + .el-button { margin-left: 0; }
.run-hint { margin: 8px 0 12px; font-size: 13px; }
.research-dates { margin-top: 16px; }
.research-dates :deep(.el-form-item) { margin-bottom: 8px; }
.job-status { margin: 10px 0; }
.job-meta { margin-top: 4px; }
.phase-progress { margin-top: 8px; min-width: 220px; max-width: 480px; }
.phase-progress > span { font-size: 12px; }
h2 { margin: 0; font-size: 22px; }
.muted { color: #73767a; line-height: 1.7; }
.metric-guide { margin-top: 24px; }
.metric-guide h3 { margin: 0 0 8px; font-size: 18px; }
.metric-guide > p { margin: 8px 0 12px; }
.metric-definition-table :deep(.cell) { line-height: 1.7; padding-top: 5px; padding-bottom: 5px; }
.metric-guide .metric-note { font-size: 13px; }
.chart { width: 100%; height: 420px; margin-top: 20px; }
@media (max-width: 700px) { .title-row { align-items: flex-start; gap: 12px; flex-direction: column; } }
</style>
