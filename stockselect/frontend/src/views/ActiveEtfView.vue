<script setup>
// 主動ETF動向：頂部控制與 4 張摘要卡 + 4 主分頁（跨投信動向 / 各檔概況與明細 / 策略與訊號回測 / 對照投信驗證）
// 支援 ?etf=00981A 直接打開單檔深度明細；切分頁延遲載入、切日期自動更新顯示中資料。
import { ref, computed, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import * as echarts from 'echarts'
import {
  getActiveEtfOverview, getActiveEtfConsensus, getActiveEtfFund, getActiveEtfBacktest,
  getActiveEtfBacktestEvents, getActiveEtfBasket, getActiveEtfRelative, getActiveEtfVsTrust,
} from '../api'
import {
  UP_COLOR, DOWN_COLOR, BK_MAIN, upColor,
  fmtYi, fmtLots, fmtLotsAbs, fmtPct, fmtSignedPct, fmtKpct, fmtWeight,
  summarizeOverviewKpis, summarizeBasketKpi, resolveInitialRouteState,
} from '../utils/activeEtfSummary'

const route = useRoute()
const router = useRouter()

// 主分頁與子視角狀態
const MAIN_TABS = [
  { key: 'flows', label: '跨投信動向' },
  { key: 'funds', label: '各檔概況與明細' },
  { key: 'research', label: '策略與訊號回測' },
  { key: 'verify', label: '對照投信驗證' },
]
const activeTab = ref('flows')
const visitedTabs = ref(new Set(['flows']))
const flowSub = ref('consensus')      // 'consensus' | 'relative'
const fundView = ref('overview')      // 'overview' | 'detail'
const singleSub = ref('flows')        // 'flows' | 'holdings'
const researchSub = ref('basket')     // 'basket' | 'signal'

// 核心概況與日期
const ov = ref(null)
const date = ref(null)
const loading = ref(false)
let disposed = false

// 動作標籤常數
const ACT = {
  new: { label: '新建倉', type: 'danger', effect: 'dark' },
  add: { label: '加碼', type: 'danger', effect: 'plain' },
  add_rel: { label: '相對加碼', type: 'warning', effect: 'plain' },
  exit: { label: '出清', type: 'success', effect: 'dark' },
  cut: { label: '減碼', type: 'success', effect: 'plain' },
  cut_rel: { label: '相對減碼', type: 'info', effect: 'plain' },
  flow: { label: '隨等比例', type: 'info', effect: 'plain' },
  corp: { label: '除權/減資', type: 'info', effect: 'plain' },
}
const BUY = ['new', 'add']
const SELL = ['exit', 'cut']
const REL = {
  new: { label: '新建倉', type: 'danger', effect: 'dark' },
  up: { label: '加重', type: 'danger', effect: 'plain' },
  exit: { label: '出清', type: 'success', effect: 'dark' },
  down: { label: '減輕', type: 'success', effect: 'plain' },
}
const minorTip = '規模不到 1% 的投信：照列，但不計入家數'
const kc = (k) => upColor(k == null ? null : Number(k) - 1)

// 衍生摘要（頂部 4 卡與涵蓋率文字）
const overviewKpi = computed(() => summarizeOverviewKpis(ov.value))
const coverageText = computed(() => {
  const c = ov.value?.coverage
  if (!c) return ''
  return `涵蓋 ${c.n_covered}/${c.n_total} 檔・${c.issuers.length} 家投信・約占台股主動 ETF 規模 ${fmtPct(c.pct, 0)}`
})
const minorIssuers = computed(() => (ov.value?.coverage?.issuer_share || []).filter((x) => !x.major))
const majorText = computed(() => {
  const all = ov.value?.coverage?.issuer_share || []
  if (!all.length) return ''
  const minor = minorIssuers.value
  return `家數只算規模 ≥${fmtPct(ov.value.coverage.min_share, 0)} 的 ${all.length - minor.length} 家投信`
    + (minor.length ? `（${minor.map((x) => `${x.issuer} ${fmtPct(x.share, 1)}`).join('、')} 照列、不計入）` : '')
})

// ---- Tab 1A：跨投信共識買賣 ----
const days = ref(1)
const buys = ref([])
const sells = ref([])
const cLoading = ref(false)
const consensusLoadedKey = ref('')

function sideEtfs(row, acts) {
  const seen = new Map()
  for (const x of row.detail || []) if (acts.includes(x.action) && !seen.has(x.etf_id)) seen.set(x.etf_id, x)
  return [...seen.values()]
}

async function loadConsensus(force = false) {
  if (!date.value) return
  const key = `${date.value}:${days.value}`
  if (!force && consensusLoadedKey.value === key) return
  cLoading.value = true
  try {
    const [b, s] = await Promise.all([
      getActiveEtfConsensus({ date: date.value, days: days.value, side: 'buy', limit: 40 }),
      getActiveEtfConsensus({ date: date.value, days: days.value, side: 'sell', limit: 40 }),
    ])
    if (disposed) return
    buys.value = b.rows
    sells.value = s.rows
    consensusLoadedKey.value = key
  } catch (e) {
    if (!disposed) ElMessage.error('載入跨投信共識失敗：' + (e?.response?.data?.detail || e.message))
  } finally {
    if (!disposed) cLoading.value = false
  }
}

// ---- Tab 1B：近 N 日相對加重／減輕 ----
const relWindow = ref(20)
const relUp = ref([])
const relDown = ref([])
const relMeta = ref(null)
const relLoading = ref(false)
const relLoadedKey = ref('')

function relEtfs(row, side) {
  return (row.detail || []).filter((x) => (side === 'up' ? ['new', 'up'] : ['exit', 'down']).includes(x.status))
}

async function loadRelative(force = false) {
  if (!date.value) return
  const key = `${date.value}:${relWindow.value}`
  if (!force && relLoadedKey.value === key) return
  relLoading.value = true
  try {
    const [u, d] = await Promise.all([
      getActiveEtfRelative({ date: date.value, window: relWindow.value, side: 'up', limit: 30 }),
      getActiveEtfRelative({ date: date.value, window: relWindow.value, side: 'down', limit: 30 }),
    ])
    if (disposed) return
    relUp.value = u.rows
    relDown.value = d.rows
    relMeta.value = u
    relLoadedKey.value = key
  } catch { /* 表未建或資料不足 → 保留空狀態 */ } finally {
    if (!disposed) relLoading.value = false
  }
}

// ---- Tab 2：單檔 ETF 明細與曝險走勢圖 ----
const selectedEtfId = ref(null)
const fund = ref(null)
const fundDate = ref(null)
const fLoading = ref(false)
const chartEl = ref(null)
let chart = null
let chartObserver = null

const realHoldings = computed(() => (fund.value?.holdings || []).filter((h) => !h.dust))

function renderFundChart() {
  if (!chartEl.value || !fund.value || !chartEl.value.clientWidth || !chartEl.value.clientHeight) return
  if (!chart) chart = echarts.init(chartEl.value)
  const h = fund.value.history || []
  const x = h.map((s) => s.as_of)
  const sw = h.map((s) => (s.stock_weight == null ? null : Number(s.stock_weight)))
  const fw = h.map((s) => (s.futures_weight == null ? null : Number(s.futures_weight)))
  chart.setOption({
    grid: { left: 8, right: 8, top: 36, bottom: 28, containLabel: true },
    legend: { top: 0 },
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: x, axisLabel: { formatter: (v) => v.slice(2) } },
    yAxis: [
      { type: 'value', name: '%', scale: true, splitLine: { lineStyle: { color: '#f0f0f0' } } },
      { type: 'value', name: '億單位', scale: true, splitLine: { show: false } },
    ],
    series: [
      {
        name: '股票＋期貨', type: 'line', showSymbol: false,
        data: sw.map((v, i) => (v == null ? null : +(v + (fw[i] || 0)).toFixed(2))),
        lineStyle: { width: 2 }, itemStyle: { color: UP_COLOR },
      },
      { name: '股票', type: 'line', showSymbol: false, data: sw, itemStyle: { color: '#e6a23c' } },
      { name: '期貨', type: 'line', showSymbol: false, data: fw, itemStyle: { color: '#409eff' } },
      {
        name: '單位數', type: 'bar', yAxisIndex: 1, barMaxWidth: 6, itemStyle: { color: '#dcdfe6' },
        data: h.map((s) => (s.units == null ? null : +(Number(s.units) / 1e8).toFixed(2))),
      },
    ],
  }, true)
  chart.resize()
}

function observeEl(elRef, prevObserver, cb) {
  if (typeof ResizeObserver === 'undefined' || !elRef.value) return prevObserver
  prevObserver?.disconnect()
  const ob = new ResizeObserver(cb)
  ob.observe(elRef.value)
  return ob
}

function resizeFundChart() {
  if (!chartEl.value?.clientWidth || !chartEl.value?.clientHeight) return
  if (chart) chart.resize()
  else if (fund.value) renderFundChart()
}

async function openFund(etfId, d, switchToDetail = false) {
  if (!etfId) return
  selectedEtfId.value = etfId
  if (switchToDetail) {
    activeTab.value = 'funds'
    visitedTabs.value.add('funds')
    fundView.value = 'detail'
  }
  fLoading.value = true
  try {
    const res = await getActiveEtfFund(etfId, d || undefined)
    if (disposed) return
    fund.value = res
    fundDate.value = res.as_of
    await nextTick()
    chartObserver = observeEl(chartEl, chartObserver, resizeFundChart)
    renderFundChart()
  } catch (e) {
    if (!disposed) ElMessage.error('載入 ETF 明細失敗：' + (e?.response?.data?.detail || e.message))
  } finally {
    if (!disposed) fLoading.value = false
  }
}

function fundRowClass({ row }) {
  return selectedEtfId.value && row.etf_id === selectedEtfId.value ? 'current-row-etf' : ''
}

// ---- Tab 3A：持股籃策略 ----
const bk = ref(null)
const bkLoading = ref(false)
const bkLoaded = ref(false)
const bkEl = ref(null)
let bkChart = null
let bkObserver = null

const BK_STYLE = {
  basket4_m: { color: UP_COLOR, width: 2.5 }, '00981A': { color: '#303133', width: 2.5 },
  '0050': { color: '#909399', width: 1.5, type: 'dashed' }, basket4_vw: { color: '#e6a23c', width: 1.2 },
  basket4_w: { color: '#f89898', width: 1.2, type: 'dotted' }, basket5_m: { color: '#9b59b6', width: 1.2 },
  basket3_m: { color: '#16a085', width: 1.2 },
  basket2_m: { color: '#67c23a', width: 1.2 }, basket1_m: { color: '#409eff', width: 1.2 },
}
const basketKpi = computed(() => summarizeBasketKpi(bk.value, BK_MAIN))

function renderBasket() {
  if (!bkEl.value || !bk.value?.rows?.length || !bkEl.value.clientWidth || !bkEl.value.clientHeight) return
  if (!bkChart) bkChart = echarts.init(bkEl.value)
  const curves = bk.value.curves
  const base = new Map((curves['00981A'] || []).map(([d, v]) => [d, v]))
  const series = bk.value.rows.filter((r) => curves[r.strategy]).map((r) => {
    let pts = curves[r.strategy]
    const k = pts.length && pts[0][0] > (curves['00981A']?.[0]?.[0] || '') ? (base.get(pts[0][0]) || 1) : 1
    if (k !== 1) pts = pts.map(([d, v]) => [d, v * k])
    const st = BK_STYLE[r.strategy] || {}
    return {
      name: r.name, type: 'line', showSymbol: false, data: pts,
      lineStyle: { width: st.width || 1.2, type: st.type || 'solid' },
      itemStyle: { color: st.color },
    }
  })
  bkChart.setOption({
    grid: { left: 8, right: 16, top: 56, bottom: 24, containLabel: true },
    legend: { top: 0, type: 'scroll' },
    tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? '—' : Number(v).toFixed(2)) },
    xAxis: { type: 'time' },
    yAxis: { type: 'log', name: '淨值（起始＝1，對數）', min: 'dataMin', splitLine: { lineStyle: { color: '#f0f0f0' } } },
    series,
  }, true)
  bkChart.resize()
}

function resizeBasketChart() {
  if (!bkEl.value?.clientWidth || !bkEl.value?.clientHeight) return
  if (bkChart) bkChart.resize()
  else if (bk.value?.rows?.length) renderBasket()
}

async function loadBasket() {
  if (bkLoaded.value || bkLoading.value) return
  bkLoading.value = true
  try {
    const res = await getActiveEtfBasket()
    if (disposed) return
    bk.value = res
    bkLoaded.value = true
    await nextTick()
    bkObserver = observeEl(bkEl, bkObserver, resizeBasketChart)
    renderBasket()
  } catch { /* 尚未跑過持股籃回測 → 保留空狀態 */ } finally {
    if (!disposed) bkLoading.value = false
  }
}

// ---- Tab 3B：訊號回測 ----
const bt = ref(null)
const btLoaded = ref(false)
const btH = ref(20)
const btSig = ref(null)
const btEvents = ref([])
const btLoading = ref(false)

const btRows = computed(() => (bt.value?.rows || []).filter((r) => r.horizon === btH.value))
const btRange = computed(() => {
  const rs = btRows.value
  if (!rs.length) return ''
  const lo = rs.map((r) => r.date_from).filter(Boolean).sort()[0]
  const hi = rs.map((r) => r.date_to).filter(Boolean).sort().slice(-1)[0]
  return `訊號日 ${lo} ~ ${hi}`
})
function verdict(r) {
  if (r.verdict === 'effective') return r.sign < 0 ? { label: '有效（避開）', type: 'success' } : { label: '有效', type: 'danger' }
  if (r.verdict === 'reverse') return { label: '反向', type: 'warning' }
  return { label: '不顯著', type: 'info' }
}
async function loadBacktest() {
  if (btLoaded.value) return
  try {
    const res = await getActiveEtfBacktest()
    if (disposed) return
    bt.value = res
    btLoaded.value = true
  } catch { /* 還沒跑過回測 */ }
}
async function openSignal(sig) {
  btSig.value = sig
  if (sig === 'basket') { btEvents.value = []; return }
  btLoading.value = true
  try {
    const rows = await getActiveEtfBacktestEvents(sig, btH.value, 100)
    if (!disposed) btEvents.value = rows
  } finally {
    if (!disposed) btLoading.value = false
  }
}
function onBtH() { if (btSig.value) openSignal(btSig.value) }
function btRowClass({ row }) { return row.signal === btSig.value ? 'current-row-etf' : '' }

// ---- Tab 4：對照投信買賣超與持股日對齊 ----
const vt = ref(null)
const vtLoading = ref(false)
const vtLoadedDate = ref('')
const vtEl = ref(null)
let vtChart = null
let vtObserver = null

const vtHasSuspect = computed(() => Boolean(vt.value?.lag?.some((x) => x.suspect)))
const vtSummary = computed(() => {
  const rs = (vt.value?.rows || []).filter((r) => r.trust_net)
  if (!rs.length) return ''
  const shares = rs.map((r) => r.share).filter((v) => v != null).sort((a, b) => a - b)
  const med = shares.length ? shares[Math.floor(shares.length / 2)] : null
  return `持股日 ${vt.value.as_of}：主動 ETF 實際買賣前 ${rs.length} 檔，方向跟投信買賣超一致 ${rs.filter((r) => r.same).length} 檔`
    + (med != null ? `，占投信買賣超中位數 ${fmtPct(med, 0)}` : '')
})

function renderVsTrust() {
  if (!vtEl.value || !vt.value?.series?.length || !vtEl.value.clientWidth || !vtEl.value.clientHeight) return
  if (!vtChart) vtChart = echarts.init(vtEl.value)
  const s = vt.value.series
  vtChart.setOption({
    grid: { left: 8, right: 8, top: 36, bottom: 24, containLabel: true },
    legend: { top: 0 },
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: s.map((x) => x.date), axisLabel: { formatter: (v) => v.slice(5) } },
    yAxis: [
      { type: 'value', name: '檔', min: 0, max: vt.value.top, splitLine: { lineStyle: { color: '#f0f0f0' } } },
      { type: 'value', name: '占比', min: 0, axisLabel: { formatter: (v) => Math.round(v * 100) + '%' }, splitLine: { show: false } },
    ],
    series: [
      {
        name: `前 ${vt.value.top} 檔方向一致`, type: 'bar', barMaxWidth: 10, itemStyle: { color: '#e6a23c' },
        data: s.map((x) => x.same),
      },
      {
        name: '占投信買賣超（中位數）', type: 'line', yAxisIndex: 1, showSymbol: false, itemStyle: { color: '#409eff' },
        data: s.map((x) => (x.median_share == null ? null : +Number(x.median_share).toFixed(3))),
      },
    ],
  }, true)
  vtChart.resize()
}

function resizeVtChart() {
  if (!vtEl.value?.clientWidth || !vtEl.value?.clientHeight) return
  if (vtChart) vtChart.resize()
  else if (vt.value?.series?.length) renderVsTrust()
}

async function loadVsTrust(force = false) {
  if (!date.value) return
  if (!force && vtLoadedDate.value === date.value) return
  vtLoading.value = true
  try {
    const res = await getActiveEtfVsTrust({ date: date.value, top: 15, days: 60 })
    if (disposed) return
    vt.value = res
    vtLoadedDate.value = date.value
    await nextTick()
    vtObserver = observeEl(vtEl, vtObserver, resizeVtChart)
    renderVsTrust()
  } catch { /* inst_trades 未建 */ } finally {
    if (!disposed) vtLoading.value = false
  }
}

// ---- 分頁與全域日期聯動 ----
function selectMainTab(tab) {
  activeTab.value = tab
  visitedTabs.value.add(tab)
  if (tab === 'flows') {
    if (flowSub.value === 'consensus') loadConsensus()
    else loadRelative()
  } else if (tab === 'funds') {
    if (fundView.value === 'detail') {
      if (!fund.value && selectedEtfId.value) openFund(selectedEtfId.value, date.value)
      else nextTick(() => { chartObserver = observeEl(chartEl, chartObserver, resizeFundChart); resizeFundChart() })
    }
  } else if (tab === 'research') {
    loadBasket()
    loadBacktest()
    nextTick(() => { bkObserver = observeEl(bkEl, bkObserver, resizeBasketChart); resizeBasketChart() })
  } else if (tab === 'verify') {
    loadVsTrust()
    nextTick(() => { vtObserver = observeEl(vtEl, vtObserver, resizeVtChart); resizeVtChart() })
  }
}

function selectFlowSub(sub) {
  flowSub.value = sub
  if (sub === 'consensus') loadConsensus()
  else loadRelative()
}

function selectFundView(view) {
  fundView.value = view
  if (view === 'detail') {
    if (!fund.value && selectedEtfId.value) {
      openFund(selectedEtfId.value, date.value)
    } else {
      nextTick(() => { chartObserver = observeEl(chartEl, chartObserver, resizeFundChart); resizeFundChart() })
    }
  }
}

function selectResearchSub(sub) {
  researchSub.value = sub
  if (sub === 'basket') {
    loadBasket()
    nextTick(() => { bkObserver = observeEl(bkEl, bkObserver, resizeBasketChart); resizeBasketChart() })
  } else {
    loadBacktest()
  }
}

function onDate() {
  if (activeTab.value === 'flows') {
    if (flowSub.value === 'consensus') loadConsensus(true)
    else loadRelative(true)
  } else if (activeTab.value === 'verify') {
    loadVsTrust(true)
  }
  if (fund.value && fund.value.dates.includes(date.value)) {
    openFund(fund.value.etf_id, date.value)
  }
}

function onResize() {
  resizeFundChart()
  resizeBasketChart()
  resizeVtChart()
}

function go(id) { router.push(`/stock/${id}`) }

onMounted(async () => {
  loading.value = true
  // 持股籃摘要輕量，並行先載入以填充頂部第 4 張摘要卡
  loadBasket()
  try {
    ov.value = await getActiveEtfOverview()
    if (disposed) return
    date.value = ov.value.as_of

    const init = resolveInitialRouteState(route.query, ov.value.funds)
    activeTab.value = init.mainTab
    visitedTabs.value.add(init.mainTab)
    fundView.value = init.fundView
    selectedEtfId.value = init.selectedEtfId

    if (init.unsupportedWanted) {
      ElMessage.info(`${init.unsupportedWanted} 還沒支援抓取（目前涵蓋 ${ov.value.coverage.issuers.join('、')}）`)
    }

    if (init.mainTab === 'flows') {
      await loadConsensus()
    } else if (init.mainTab === 'funds' && init.fundView === 'detail' && init.selectedEtfId) {
      await openFund(init.selectedEtfId, date.value)
    } else if (init.mainTab === 'research') {
      await Promise.allSettled([loadBasket(), loadBacktest()])
    } else if (init.mainTab === 'verify') {
      await loadVsTrust()
    }
  } catch (e) {
    if (!disposed) ElMessage.error('載入主動 ETF 資料失敗：' + (e?.response?.data?.detail || e.message))
  } finally {
    if (!disposed) loading.value = false
  }
  window.addEventListener('resize', onResize)
})

onBeforeUnmount(() => {
  disposed = true
  chartObserver?.disconnect()
  bkObserver?.disconnect()
  vtObserver?.disconnect()
  window.removeEventListener('resize', onResize)
  if (chart) chart.dispose()
  if (bkChart) bkChart.dispose()
  if (vtChart) vtChart.dispose()
})
</script>

<template>
  <div v-loading="loading && !ov" class="active-etf-page">
    <!-- ==================== 1. 頂部常駐控制與 4 張摘要卡 ==================== -->
    <section class="etf-hero">
      <div class="hero-top">
        <div class="hero-left">
          <h1 class="hero-title">主動式 ETF 動向</h1>
          <el-select v-model="date" size="small" style="width: 140px" @change="onDate">
            <el-option v-for="d in ov?.dates || []" :key="d" :label="d" :value="d" />
          </el-select>
          <el-tag v-if="coverageText" size="small" type="info" effect="plain">{{ coverageText }}</el-tag>
          <el-tooltip v-if="majorText" :content="majorText" placement="top">
            <el-tag size="small" type="warning" effect="plain" style="cursor: help">家數僅計規模 ≥1% 投信 ⓘ</el-tag>
          </el-tooltip>
        </div>
        <span class="muted-text">已扣除申購贖回與全面等比例增減</span>
      </div>

      <div v-if="ov" class="kpi-grid">
        <button type="button" class="kpi-card" @click="selectMainTab('funds'); selectFundView('overview')">
          <div class="kpi-head">
            <span>追蹤總規模與更新</span>
            <el-tag
              size="small"
              :type="overviewKpi.laggedCount === 0 ? 'success' : 'warning'"
              effect="plain"
            >
              {{ overviewKpi.updatedCount }}/{{ overviewKpi.totalCount }} 已更新
            </el-tag>
          </div>
          <b class="kpi-val">{{ fmtYi(overviewKpi.totalNav, false) }}</b>
          <small class="kpi-sub">點看各檔概況與單檔明細 →</small>
        </button>

        <button type="button" class="kpi-card" @click="selectMainTab('flows')">
          <div class="kpi-head">
            <span>最新日實際買賣力道</span>
            <span class="kpi-net" :style="{ color: upColor(overviewKpi.netAmt) }">
              淨額 {{ fmtYi(overviewKpi.netAmt) }}
            </span>
          </div>
          <div class="kpi-val-pair">
            <b :style="{ color: UP_COLOR }">{{ fmtYi(overviewKpi.buyAmt) }}</b>
            <span class="muted-text">／</span>
            <b :style="{ color: DOWN_COLOR }">{{ fmtYi(overviewKpi.sellAmt) }}</b>
          </div>
          <small class="kpi-sub">最新持股日全體涵蓋 ETF 買／賣合計</small>
        </button>

        <button type="button" class="kpi-card" @click="selectMainTab('flows')">
          <div class="kpi-head">
            <span>最新日主動調倉筆數</span>
            <span class="muted-text">{{ ov.as_of || '—' }}</span>
          </div>
          <div class="action-pills">
            <el-tag size="small" type="danger" effect="dark">新建倉 {{ overviewKpi.nNew }}</el-tag>
            <el-tag size="small" type="danger" effect="plain">加碼 {{ overviewKpi.nAdd }}</el-tag>
            <el-tag size="small" type="success" effect="plain">減碼 {{ overviewKpi.nCut }}</el-tag>
            <el-tag size="small" type="success" effect="dark">出清 {{ overviewKpi.nExit }}</el-tag>
          </div>
          <small class="kpi-sub">點看跨投信共識買賣 →</small>
        </button>

        <button type="button" class="kpi-card" @click="selectMainTab('research')">
          <div class="kpi-head">
            <span>持股籃主策略（≥{{ ov.coverage?.basket_min || 4 }} 家）</span>
            <el-tag v-if="basketKpi" size="small" :type="basketKpi.beats ? 'danger' : 'info'" effect="plain">
              {{ basketKpi.beats ? '勝 00981A' : '追蹤中' }}
            </el-tag>
          </div>
          <div v-if="basketKpi" class="kpi-val-pair">
            <b :style="{ color: upColor(basketKpi.main.total_ret) }">{{ fmtSignedPct(basketKpi.main.total_ret, 1) }}</b>
            <span class="muted-text">vs 00981A {{ fmtSignedPct(basketKpi.bench.total_ret, 1) }}</span>
          </div>
          <b v-else class="kpi-val">—</b>
          <small class="kpi-sub">點看策略淨值曲線與訊號回測 →</small>
        </button>
      </div>
    </section>

    <!-- ==================== 2. 4 主分頁工作區 ==================== -->
    <section class="etf-workspace">
      <div class="main-tabs-bar" role="tablist" aria-label="主動式 ETF 分析分頁">
        <div class="main-tabs-list">
          <button
            v-for="t in MAIN_TABS"
            :key="t.key"
            type="button"
            role="tab"
            class="main-tab-btn"
            :aria-selected="activeTab === t.key"
            :class="{ active: activeTab === t.key }"
            @click="selectMainTab(t.key)"
          >
            <span>{{ t.label }}</span>
            <span v-if="t.key === 'verify' && vtHasSuspect" class="warn-dot" title="偵測到 ETF 持股日可能錯開" />
          </button>
        </div>
        <span class="tab-bar-note">持股資料收盤後公布，最早隔天開盤反應</span>
      </div>

      <div class="workspace-body">
        <!-- ========== TAB 1：跨投信動向 ========== -->
        <div v-if="visitedTabs.has('flows')" v-show="activeTab === 'flows'" role="tabpanel" class="tab-panel">
          <div class="sub-toolbar">
            <div class="toolbar-left">
              <el-radio-group :model-value="flowSub" size="small" @update:model-value="selectFlowSub">
                <el-radio-button value="consensus">跨投信共識買賣</el-radio-button>
                <el-radio-button value="relative">相對加重／減輕（每單位持股）</el-radio-button>
              </el-radio-group>

              <el-radio-group
                v-if="flowSub === 'consensus'"
                v-model="days"
                size="small"
                @change="() => loadConsensus(true)"
              >
                <el-radio-button :value="1">當日</el-radio-button>
                <el-radio-button :value="5">近 5 日</el-radio-button>
                <el-radio-button :value="20">近 20 日</el-radio-button>
              </el-radio-group>

              <el-radio-group
                v-else
                v-model="relWindow"
                size="small"
                @change="() => loadRelative(true)"
              >
                <el-radio-button :value="20">近 20 個持股日</el-radio-button>
                <el-radio-button :value="60">近 60 個持股日</el-radio-button>
              </el-radio-group>
            </div>

            <span class="muted-text">
              <template v-if="flowSub === 'consensus'">依投信家數、再依主動金額排序；只列淨方向一致的</template>
              <template v-else-if="relMeta">
                截至 {{ relMeta.as_of }}，{{ relMeta.n_funds }}/{{ relMeta.n_funds_total }} 檔 ETF 滿 {{ relMeta.window }} 個持股日
              </template>
            </span>
          </div>

          <!-- 1A：跨投信共識買賣 -->
          <div v-show="flowSub === 'consensus'" v-loading="cLoading" class="sub-content">
            <div class="two-col-grid">
              <div
                v-for="side in [
                  { key: 'buy', title: '共識買進', rows: buys, acts: BUY, n: 'n_buy', color: UP_COLOR },
                  { key: 'sell', title: '共識賣出', rows: sells, acts: SELL, n: 'n_sell', color: DOWN_COLOR },
                ]"
                :key="side.key"
                class="inner-panel"
              >
                <div class="inner-panel-head">
                  <b :style="{ color: side.color }">{{ side.title }}（{{ side.rows.length }}）</b>
                  <span class="muted-text">點列看個股｜滑過標籤看明細</span>
                </div>
                <el-table
                  :data="side.rows"
                  stripe
                  height="450"
                  size="small"
                  style="cursor: pointer"
                  @row-click="(r) => go(r.stock_id)"
                >
                  <el-table-column label="股票" min-width="118" show-overflow-tooltip>
                    <template #default="{ row }">{{ row.stock_id }} {{ row.name }}</template>
                  </el-table-column>
                  <el-table-column label="家數" width="60" align="center">
                    <template #default="{ row }">
                      <b>{{ row[side.n] }}</b>
                      <el-tooltip
                        v-if="row[side.n + '_minor']"
                        :content="`另有 ${row[side.n + '_minor']} 家小投信（規模 <1%，不計入）`"
                      >
                        <span class="minor-num">+{{ row[side.n + '_minor'] }}</span>
                      </el-tooltip>
                    </template>
                  </el-table-column>
                  <el-table-column label="主動金額" width="88" align="right">
                    <template #default="{ row }">
                      <span :style="{ color: upColor(row.active_amount) }">{{ fmtYi(row.active_amount) }}</span>
                    </template>
                  </el-table-column>
                  <el-table-column label="實際買賣" width="88" align="right">
                    <template #default="{ row }">
                      <span :style="{ color: upColor(row.amount) }">{{ fmtYi(row.amount) }}</span>
                    </template>
                  </el-table-column>
                  <el-table-column label="占成交" width="70" align="right">
                    <template #default="{ row }">{{ row.impact == null ? '—' : fmtPct(Math.abs(row.impact)) }}</template>
                  </el-table-column>
                  <el-table-column label="占股本" width="76" align="right">
                    <template #default="{ row }">{{ fmtPct(row.held_pct, 2) }}</template>
                  </el-table-column>
                  <el-table-column label="ETF" min-width="140">
                    <template #default="{ row }">
                      <el-tooltip
                        v-for="x in sideEtfs(row, side.acts)"
                        :key="x.etf_id"
                        :content="`${x.date}　${x.issuer} ${ACT[x.action].label} ${fmtLots(x.active_shares)}（${fmtYi(x.active_amount)}）` +
                          (x.major ? '' : `｜${minorTip}`)"
                      >
                        <el-tag
                          :type="x.major ? ACT[x.action].type : 'info'"
                          :effect="x.major ? ACT[x.action].effect : 'plain'"
                          size="small"
                          style="margin: 1px 4px 1px 0"
                        >
                          {{ x.etf_id }}
                        </el-tag>
                      </el-tooltip>
                    </template>
                  </el-table-column>
                </el-table>
              </div>
            </div>
            <p class="footnote">
              主動金額＝扣掉「全面等比例增減」後的調整（申購贖回或全面調整持股水位不算）；實際買賣＝股數變化 × 收盤價，是市場上真實的買賣壓力。
              共識以投信家數計，同一家投信的兩檔 ETF 只算一家；只算規模 ≥1% 的投信，灰色標籤的小投信照列、不計入。
              占成交額＝實際買賣 ÷ 期間成交金額；持股占股本＝目前涵蓋的主動 ETF 合計持股 ÷ 發行股數。
            </p>
          </div>

          <!-- 1B：相對加重 / 相對減輕 -->
          <div v-show="flowSub === 'relative'" v-loading="relLoading" class="sub-content">
            <div class="two-col-grid">
              <div
                v-for="side in [
                  { key: 'up', title: '相對加重', rows: relUp, n: 'n_up', color: UP_COLOR },
                  { key: 'down', title: '相對減輕', rows: relDown, n: 'n_down', color: DOWN_COLOR },
                ]"
                :key="side.key"
                class="inner-panel"
              >
                <div class="inner-panel-head">
                  <b :style="{ color: side.color }">{{ side.title }}（{{ side.rows.length }}）</b>
                  <span class="muted-text">依投信家數、再依相對金額排序</span>
                </div>
                <el-table
                  :data="side.rows"
                  stripe
                  height="450"
                  size="small"
                  style="cursor: pointer"
                  @row-click="(r) => go(r.stock_id)"
                >
                  <el-table-column label="股票" min-width="120" show-overflow-tooltip>
                    <template #default="{ row }">{{ row.stock_id }} {{ row.name }}</template>
                  </el-table-column>
                  <el-table-column label="家數" width="64" align="center">
                    <template #default="{ row }">
                      <b>{{ row[side.n] }}</b>
                      <el-tooltip
                        v-if="row[side.n + '_minor']"
                        :content="`另有 ${row[side.n + '_minor']} 家小投信（規模 <1%，不計入）`"
                      >
                        <span class="minor-num">+{{ row[side.n + '_minor'] }}</span>
                      </el-tooltip>
                    </template>
                  </el-table-column>
                  <el-table-column label="相對金額" width="92" align="right">
                    <template #default="{ row }">
                      <span :style="{ color: upColor(row.rel_amount) }">{{ fmtYi(row.rel_amount) }}</span>
                    </template>
                  </el-table-column>
                  <el-table-column label="ETF" min-width="170">
                    <template #default="{ row }">
                      <el-tooltip
                        v-for="x in relEtfs(row, side.key)"
                        :key="x.etf_id"
                        :content="`${x.issuer}　${x.t0} → ${x.t1}　${REL[x.status].label}` +
                          (x.pu != null ? ` ${fmtSignedPct(x.pu, 0)}` : '') + `（${fmtYi(x.excess_amount)}）` + (x.major ? '' : `｜${minorTip}`)"
                      >
                        <el-tag
                          :type="x.major ? REL[x.status].type : 'info'"
                          :effect="x.major ? REL[x.status].effect : 'plain'"
                          size="small"
                          style="margin: 1px 4px 1px 0"
                        >
                          {{ x.etf_id }}
                        </el-tag>
                      </el-tooltip>
                    </template>
                  </el-table-column>
                </el-table>
              </div>
            </div>
            <p class="footnote">
              每單位持股（股數 ÷ 單位數）比期初多 ≥10% 或新建倉＝加重，少 ≥10% 或出清＝減輕；扣掉申購贖回與配股分割。
              相對金額＝比「跟著申購贖回等比例增減」多買（負＝少買）的股數 × 收盤價。上市不滿窗口天數的 ETF 不列入。
            </p>
          </div>
        </div>

        <!-- ========== TAB 2：各檔概況與明細 ========== -->
        <div v-if="visitedTabs.has('funds')" v-show="activeTab === 'funds'" role="tabpanel" class="tab-panel">
          <div class="sub-toolbar">
            <el-radio-group :model-value="fundView" size="small" @update:model-value="selectFundView">
              <el-radio-button value="overview">全體 ETF 概況（{{ ov?.funds?.length || 0 }} 檔）</el-radio-button>
              <el-radio-button value="detail">
                單檔深度明細<template v-if="selectedEtfId">（{{ selectedEtfId }}）</template>
              </el-radio-button>
            </el-radio-group>
            <span class="muted-text">點全體概況任一列即可切入該檔曝險圖與每日異動明細</span>
          </div>

          <!-- 2A：全體 ETF 概況 -->
          <div v-show="fundView === 'overview'" class="inner-panel">
            <el-table
              :data="ov?.funds || []"
              stripe
              size="small"
              style="cursor: pointer"
              :row-class-name="fundRowClass"
              @row-click="(r) => openFund(r.etf_id, date, true)"
            >
              <el-table-column label="ETF" min-width="170" show-overflow-tooltip>
                <template #default="{ row }">{{ row.etf_id }} {{ row.name }}</template>
              </el-table-column>
              <el-table-column prop="issuer" label="投信" width="64" />
              <el-table-column label="持股日" width="96">
                <template #default="{ row }">
                  <span :style="{ color: row.as_of === ov?.as_of ? '' : '#e6a23c' }">{{ row.as_of || '—' }}</span>
                </template>
              </el-table-column>
              <el-table-column label="規模" width="86" align="right">
                <template #default="{ row }">{{ fmtYi(row.nav_total, false) }}</template>
              </el-table-column>
              <el-table-column label="單位數" width="78" align="right">
                <template #default="{ row }">
                  <span :style="{ color: kc(row.flow_k_units) }">{{ fmtKpct(row.flow_k_units) }}</span>
                </template>
              </el-table-column>
              <el-table-column label="全面增減" width="80" align="right">
                <template #default="{ row }">
                  <span :style="{ color: kc(row.flow_k) }">{{ fmtKpct(row.flow_k) }}</span>
                </template>
              </el-table-column>
              <el-table-column label="股票／期貨" width="118" align="right">
                <template #default="{ row }">{{ fmtWeight(row.stock_weight) }}／{{ fmtWeight(row.futures_weight) }}</template>
              </el-table-column>
              <el-table-column label="新建倉" width="62" align="center">
                <template #default="{ row }"><span :style="{ color: UP_COLOR }">{{ row.n_new || '' }}</span></template>
              </el-table-column>
              <el-table-column label="加碼" width="54" align="center">
                <template #default="{ row }"><span :style="{ color: UP_COLOR }">{{ row.n_add || '' }}</span></template>
              </el-table-column>
              <el-table-column label="減碼" width="54" align="center">
                <template #default="{ row }"><span :style="{ color: DOWN_COLOR }">{{ row.n_cut || '' }}</span></template>
              </el-table-column>
              <el-table-column label="出清" width="54" align="center">
                <template #default="{ row }"><span :style="{ color: DOWN_COLOR }">{{ row.n_exit || '' }}</span></template>
              </el-table-column>
              <el-table-column label="實際買／賣" width="142" align="right">
                <template #default="{ row }">
                  <span :style="{ color: UP_COLOR }">{{ fmtYi(row.buy_amt) }}</span>／<span :style="{ color: DOWN_COLOR }">{{ fmtYi(row.sell_amt) }}</span>
                </template>
              </el-table-column>
            </el-table>
            <div v-if="ov?.coverage?.uncovered?.length" class="footnote">
              尚未支援：{{ ov.coverage.uncovered.map((u) => `${u.etf_id}（${u.issuer}）`).join('、') }}
            </div>
          </div>

          <!-- 2B：單檔深度明細 -->
          <div v-show="fundView === 'detail'" v-loading="fLoading" class="sub-content">
            <div class="inner-panel">
              <div class="fund-detail-bar">
                <div class="toolbar-left">
                  <el-select
                    :model-value="selectedEtfId"
                    size="small"
                    style="width: 240px"
                    placeholder="選擇主動式 ETF"
                    @change="(id) => openFund(id, date)"
                  >
                    <el-option
                      v-for="f in ov?.funds || []"
                      :key="f.etf_id"
                      :label="`${f.etf_id} ${f.name}（${f.issuer}）`"
                      :value="f.etf_id"
                    />
                  </el-select>
                  <el-select
                    v-if="fund?.dates?.length"
                    v-model="fundDate"
                    size="small"
                    style="width: 136px"
                    @change="(d) => openFund(fund.etf_id, d)"
                  >
                    <el-option v-for="d in fund.dates" :key="d" :label="d" :value="d" />
                  </el-select>
                  <el-button
                    v-if="selectedEtfId"
                    link
                    type="primary"
                    size="small"
                    @click="go(selectedEtfId)"
                  >
                    看個股線圖 →
                  </el-button>
                </div>

                <div v-if="fund?.snapshot" class="fund-snapshot-stats">
                  <span>規模 <b>{{ fmtYi(fund.snapshot.nav_total, false) }}</b></span>
                  <span>
                    比較 {{ fund.snapshot.prev_as_of || '—' }}：單位數
                    <b :style="{ color: kc(fund.snapshot.flow_k_units) }">{{ fmtKpct(fund.snapshot.flow_k_units) }}</b>、
                    全面增減 <b :style="{ color: kc(fund.snapshot.flow_k) }">{{ fmtKpct(fund.snapshot.flow_k) }}</b>
                  </span>
                  <span>股票 <b>{{ fmtWeight(fund.snapshot.stock_weight) }}</b>＋期貨 <b>{{ fmtWeight(fund.snapshot.futures_weight) }}</b></span>
                  <span v-for="f in fund.futures" :key="f.code" class="muted-text">
                    {{ f.name }} {{ Number(f.contracts).toLocaleString('en-US') }} 口
                  </span>
                </div>
              </div>

              <div ref="chartEl" class="fund-chart" />

              <template v-if="fund">
                <div class="sub-toolbar">
                  <el-radio-group v-model="singleSub" size="small">
                    <el-radio-button value="flows">當日異動（{{ fund.flows.length }}）</el-radio-button>
                    <el-radio-button value="holdings">持股明細（{{ realHoldings.length }}）</el-radio-button>
                  </el-radio-group>
                </div>

                <el-table
                  v-show="singleSub === 'flows'"
                  :data="fund.flows"
                  stripe
                  size="small"
                  max-height="460"
                  style="cursor: pointer"
                  @row-click="(r) => go(r.stock_id)"
                >
                  <el-table-column label="動作" width="96">
                    <template #default="{ row }">
                      <el-tag :type="ACT[row.action].type" :effect="ACT[row.action].effect" size="small">
                        {{ ACT[row.action].label }}
                      </el-tag>
                    </template>
                  </el-table-column>
                  <el-table-column label="股票" min-width="130" show-overflow-tooltip>
                    <template #default="{ row }">{{ row.stock_id }} {{ row.name }}</template>
                  </el-table-column>
                  <el-table-column prop="industry" label="產業" width="104" show-overflow-tooltip />
                  <el-table-column label="前日→本日（張）" width="150" align="right">
                    <template #default="{ row }">{{ fmtLotsAbs(row.shares_prev) }} → {{ fmtLotsAbs(row.shares) }}</template>
                  </el-table-column>
                  <el-table-column label="股數變化" width="100" align="right">
                    <template #default="{ row }">
                      <span :style="{ color: upColor(row.d_shares) }">{{ fmtLots(row.d_shares) }}</span>
                    </template>
                  </el-table-column>
                  <el-table-column label="主動調整" width="100" align="right">
                    <template #default="{ row }">
                      <span :style="{ color: upColor(row.active_shares) }">{{ fmtLots(row.active_shares) }}</span>
                    </template>
                  </el-table-column>
                  <el-table-column label="主動金額" width="96" align="right">
                    <template #default="{ row }">
                      <span :style="{ color: upColor(row.active_amount) }">{{ fmtYi(row.active_amount) }}</span>
                    </template>
                  </el-table-column>
                  <el-table-column label="權重" width="132" align="right">
                    <template #default="{ row }">{{ fmtWeight(row.weight_prev) }} → {{ fmtWeight(row.weight) }}</template>
                  </el-table-column>
                </el-table>

                <div v-show="singleSub === 'holdings'" class="sub-content">
                  <el-table
                    :data="realHoldings"
                    stripe
                    size="small"
                    max-height="460"
                    style="cursor: pointer"
                    @row-click="(r) => go(r.stock_id)"
                  >
                    <el-table-column label="股票" min-width="130" show-overflow-tooltip>
                      <template #default="{ row }">{{ row.stock_id }} {{ row.name }}</template>
                    </el-table-column>
                    <el-table-column prop="industry" label="產業" width="110" show-overflow-tooltip />
                    <el-table-column label="張數" width="100" align="right">
                      <template #default="{ row }">{{ fmtLotsAbs(row.shares) }}</template>
                    </el-table-column>
                    <el-table-column label="權重" width="136">
                      <template #default="{ row }">
                        <el-progress
                          :percentage="Math.min(100, Number(row.weight || 0) * 5)"
                          :stroke-width="10"
                          :format="() => fmtWeight(row.weight)"
                          color="#e6a23c"
                        />
                      </template>
                    </el-table-column>
                    <el-table-column label="當日" width="100">
                      <template #default="{ row }">
                        <el-tag
                          v-if="row.action && row.action !== 'flow'"
                          :type="ACT[row.action].type"
                          :effect="ACT[row.action].effect"
                          size="small"
                        >
                          {{ ACT[row.action].label }}
                        </el-tag>
                      </template>
                    </el-table-column>
                    <el-table-column label="主動調整" width="100" align="right">
                      <template #default="{ row }">
                        <span v-if="row.active_shares != null" :style="{ color: upColor(row.active_shares) }">
                          {{ fmtLots(row.active_shares) }}
                        </span>
                      </template>
                    </el-table-column>
                    <el-table-column :label="`${fund.pu_window} 日每單位`" width="108" align="right">
                      <template #default="{ row }">
                        <span v-if="row.pu_status === 'new'" :style="{ color: UP_COLOR }">新建倉</span>
                        <span
                          v-else-if="row.pu != null"
                          :style="{ color: Math.abs(row.pu) >= 0.1 ? upColor(row.pu) : '#909399' }"
                        >
                          {{ fmtSignedPct(row.pu, 1) }}
                        </span>
                        <span v-else class="muted-text">—</span>
                      </template>
                    </el-table-column>
                  </el-table>
                  <p class="footnote">
                    不含佔位股（權重 0.00%，投信常在很多檔各留 1 張）。
                    {{ fund.pu_window }} 日每單位＝每單位持股（股數 ÷ 單位數）跟 {{ fund.pu_base || '—' }} 比的變化，扣掉申購贖回；±10% 以上才上色。
                  </p>
                </div>

                <p class="footnote">
                  走勢圖：股票＋期貨＝經理人的整體持股水位；灰色柱為單位數（申購增加、贖回減少）。
                  全面增減＝當天最多檔持股一起變動的比例；相對加碼＝全面等比例賣的那天賣得比別檔少。
                </p>
              </template>
              <el-empty v-else-if="!fLoading" description="請選擇上方主動式 ETF 檢視明細" :image-size="60" />
            </div>
          </div>
        </div>

        <!-- ========== TAB 3：策略與訊號回測 ========== -->
        <div v-if="visitedTabs.has('research')" v-show="activeTab === 'research'" role="tabpanel" class="tab-panel">
          <div class="sub-toolbar">
            <div class="toolbar-left">
              <el-radio-group :model-value="researchSub" size="small" @update:model-value="selectResearchSub">
                <el-radio-button value="basket">持股籃策略（vs 00981A）</el-radio-button>
                <el-radio-button value="signal">訊號回測（5 / 10 / 20 日）</el-radio-button>
              </el-radio-group>

              <el-radio-group v-if="researchSub === 'signal'" v-model="btH" size="small" @change="onBtH">
                <el-radio-button :value="5">持有 5 日</el-radio-button>
                <el-radio-button :value="10">10 日</el-radio-button>
                <el-radio-button :value="20">20 日</el-radio-button>
              </el-radio-group>
            </div>

            <span class="muted-text">
              <template v-if="researchSub === 'basket' && bk">
                每週更新（{{ String(bk.computed_at || '').slice(0, 10) }}）｜已扣交易成本
              </template>
              <template v-else-if="researchSub === 'signal' && bt">
                {{ btRange }}｜每週更新（{{ String(bt.computed_at || '').slice(0, 10) }}）｜點列看逐筆事件
              </template>
            </span>
          </div>

          <!-- 3A：持股籃策略 -->
          <div v-show="researchSub === 'basket'" v-loading="bkLoading" class="inner-panel">
            <template v-if="bk && bk.rows.length">
              <div v-if="basketKpi" class="headline-box">{{ basketKpi.headline }}</div>
              <div ref="bkEl" class="basket-chart" />
              <el-table :data="bk.rows" size="small" stripe>
                <el-table-column label="策略" min-width="200">
                  <template #default="{ row }">
                    <b v-if="row.strategy === BK_MAIN || row.strategy === '00981A'">{{ row.name }}</b>
                    <span v-else>{{ row.name }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="期間" width="180">
                  <template #default="{ row }">{{ row.date_from }} ~ {{ row.date_to }}</template>
                </el-table-column>
                <el-table-column label="總報酬" width="84" align="right">
                  <template #default="{ row }">
                    <span :style="{ color: upColor(row.total_ret) }">{{ fmtSignedPct(row.total_ret, 1) }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="年化" width="84" align="right">
                  <template #default="{ row }">{{ fmtSignedPct(row.cagr, 1) }}</template>
                </el-table-column>
                <el-table-column label="同期 00981A" width="96" align="right">
                  <template #default="{ row }">{{ row.bench_cagr == null ? '—' : fmtSignedPct(row.bench_cagr, 1) }}</template>
                </el-table-column>
                <el-table-column label="波動" width="70" align="right">
                  <template #default="{ row }">{{ fmtPct(row.vol, 1) }}</template>
                </el-table-column>
                <el-table-column label="最大回檔" width="84" align="right">
                  <template #default="{ row }">
                    <span :style="{ color: DOWN_COLOR }">{{ fmtSignedPct(row.mdd, 1) }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="檔數" width="56" align="right">
                  <template #default="{ row }">{{ row.avg_n == null ? '—' : Math.round(row.avg_n) }}</template>
                </el-table-column>
                <el-table-column label="每次換手" width="76" align="right">
                  <template #default="{ row }">{{ row.avg_turnover == null ? '—' : fmtPct(row.avg_turnover, 0) }}</template>
                </el-table-column>
                <el-table-column label="成本合計" width="76" align="right">
                  <template #default="{ row }">{{ fmtPct(row.cost_total, 1) }}</template>
                </el-table-column>
                <el-table-column label="月贏 00981A" width="92" align="center">
                  <template #default="{ row }">
                    {{ row.months_beat == null || row.strategy === '00981A' ? '—' : `${row.months_beat}/${row.months}` }}
                  </template>
                </el-table-column>
                <el-table-column label="月超額加總／去掉最好 2 月" width="178" align="right">
                  <template #default="{ row }">
                    <template v-if="row.kind === 'strategy'">
                      <span :style="{ color: upColor(row.excess_sum) }">{{ fmtSignedPct(row.excess_sum, 1) }}</span>
                      ／
                      <span :style="{ color: upColor(row.excess_ex_top2) }">{{ fmtSignedPct(row.excess_ex_top2, 1) }}</span>
                    </template>
                    <span v-else class="muted-text">—</span>
                  </template>
                </el-table-column>
              </el-table>
              <p class="footnote">
                換股日用前一交易日收盤後公布的持股選股、換股日開盤成交，只交易差額；股票買進 0.1425%、賣出 0.1425%＋證交稅 0.3%，
                ETF 賣出證交稅 0.1%。「月贏 00981A」沒有明顯過半、「去掉最好 2 月」接近 0 或為負，代表超額集中在少數月份，不穩定。
                家數只算規模 ≥1% 的投信；主策略等權持有約 30 檔，每月換掉約四分之一。還原價用官方除權息表，00981A、0050 配息已還原。
              </p>
            </template>
            <el-empty v-else-if="!bkLoading" description="尚無持股籃策略回測結果" :image-size="60" />
          </div>

          <!-- 3B：訊號回測 -->
          <div v-show="researchSub === 'signal'" class="inner-panel">
            <template v-if="bt && bt.rows.length">
              <el-table
                :data="btRows"
                size="small"
                stripe
                style="cursor: pointer"
                :row-class-name="btRowClass"
                @row-click="(r) => openSignal(r.signal)"
              >
                <el-table-column label="訊號" min-width="220">
                  <template #default="{ row }">
                    <b>{{ row.name }}</b>
                    <span class="muted-text" style="margin-left: 6px">{{ row.note }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="判讀" width="104">
                  <template #default="{ row }">
                    <el-tag :type="verdict(row).type" size="small" effect="plain">{{ verdict(row).label }}</el-tag>
                  </template>
                </el-table-column>
                <el-table-column prop="n" label="樣本" width="62" align="right" />
                <el-table-column label="超額（持股籃）" width="112" align="right">
                  <template #default="{ row }">
                    <span v-if="row.signal !== 'basket'" :style="{ color: upColor(row.avg_excess_basket) }">
                      {{ fmtSignedPct(row.avg_excess_basket) }}
                    </span>
                    <span v-else class="muted-text">—</span>
                  </template>
                </el-table-column>
                <el-table-column label="超額（大盤）" width="100" align="right">
                  <template #default="{ row }">
                    <span :style="{ color: upColor(row.avg_excess_mkt) }">{{ fmtSignedPct(row.avg_excess_mkt) }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="中位數" width="80" align="right">
                  <template #default="{ row }">{{ fmtSignedPct(row.median_excess_basket) }}</template>
                </el-table-column>
                <el-table-column label="命中率" width="68" align="right">
                  <template #default="{ row }">{{ fmtPct(row.hit, 0) }}</template>
                </el-table-column>
                <el-table-column label="t 值" width="60" align="right">
                  <template #default="{ row }">
                    {{ row.t_stat == null ? '—' : (Number(row.t_stat) > 0 ? '+' : '') + Number(row.t_stat).toFixed(1) }}
                  </template>
                </el-table-column>
                <el-table-column label="月份同向" width="80" align="center">
                  <template #default="{ row }">{{ row.months_ok }}/{{ row.months }}</template>
                </el-table-column>
                <el-table-column label="隔日開盤跳空" width="100" align="right">
                  <template #default="{ row }">{{ fmtSignedPct(row.gap_ex) }}</template>
                </el-table-column>
              </el-table>
              <p class="footnote">
                T+1 開盤進場（持股資料收盤後才公布）、還原價、未扣成本。超額（持股籃）＝減掉當天所有主動 ETF 持股的平均；
                判讀：往預期方向超過 {{ fmtPct(bt.cost, 1) }}（來回成本）、|t| ≥ 2、六成以上月份同方向才標「有效」；明顯往反方向標「反向」。
              </p>

              <template v-if="btSig && btSig !== 'basket'">
                <div class="events-title">
                  {{ btRows.find((r) => r.signal === btSig)?.name }}：最近 100 筆事件（持有 {{ btH }} 日，還沒滿期的顯示 —）
                </div>
                <el-table
                  :data="btEvents"
                  v-loading="btLoading"
                  size="small"
                  stripe
                  max-height="360"
                  style="cursor: pointer"
                  @row-click="(r) => go(r.stock_id)"
                >
                  <el-table-column label="股票" min-width="130" show-overflow-tooltip>
                    <template #default="{ row }">{{ row.stock_id }} {{ row.name }}</template>
                  </el-table-column>
                  <el-table-column prop="industry" label="產業" width="100" show-overflow-tooltip />
                  <el-table-column prop="trade_date" label="訊號日" width="100" />
                  <el-table-column prop="n_issuers" label="家數" width="56" align="center" />
                  <el-table-column label="申購期" width="64" align="center">
                    <template #default="{ row }">{{ row.inflow ? '是' : '' }}</template>
                  </el-table-column>
                  <el-table-column label="報酬" width="84" align="right">
                    <template #default="{ row }">
                      <span :style="{ color: upColor(row.ret) }">{{ fmtSignedPct(row.ret, 1) }}</span>
                    </template>
                  </el-table-column>
                  <el-table-column label="超額（持股籃）" width="112" align="right">
                    <template #default="{ row }">
                      <span :style="{ color: upColor(row.excess_basket) }">{{ fmtSignedPct(row.excess_basket, 1) }}</span>
                    </template>
                  </el-table-column>
                  <el-table-column label="隔日開盤跳空" width="100" align="right">
                    <template #default="{ row }">{{ fmtSignedPct(row.gap_ex, 1) }}</template>
                  </el-table-column>
                </el-table>
              </template>
            </template>
            <el-empty v-else description="尚無訊號回測資料" :image-size="60" />
          </div>
        </div>

        <!-- ========== TAB 4：對照投信驗證 ========== -->
        <div v-if="visitedTabs.has('verify')" v-show="activeTab === 'verify'" v-loading="vtLoading" role="tabpanel" class="tab-panel">
          <div v-if="vt && vt.rows.length" class="inner-panel">
            <div class="inner-panel-head">
              <div>
                <b>對照投信買賣超</b>
                <div class="muted-text" style="margin-top: 2px">{{ vtSummary }}</div>
              </div>
              <el-tag :type="vtHasSuspect ? 'warning' : 'success'" effect="plain" size="small">
                {{ vtHasSuspect ? '⚠️ 有 ETF 持股日可能錯開一天' : '持股日對齊檢查：全數已對齊 ✓' }}
              </el-tag>
            </div>

            <div class="two-col-grid">
              <el-table
                :data="vt.rows"
                size="small"
                stripe
                max-height="360"
                style="cursor: pointer"
                @row-click="(r) => go(r.stock_id)"
              >
                <el-table-column label="股票" min-width="110" show-overflow-tooltip>
                  <template #default="{ row }">{{ row.stock_id }} {{ row.name }}</template>
                </el-table-column>
                <el-table-column label="主動 ETF" width="96" align="right">
                  <template #default="{ row }">
                    <span :style="{ color: upColor(row.etf_shares) }">{{ fmtLots(row.etf_shares) }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="投信買賣超" width="104" align="right">
                  <template #default="{ row }">
                    <span :style="{ color: upColor(row.trust_net) }">{{ fmtLots(row.trust_net) }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="占比" width="66" align="right">
                  <template #default="{ row }">
                    <span v-if="row.share != null">{{ fmtPct(row.share, 0) }}</span>
                    <span v-else style="color: #e6a23c">{{ row.trust_net ? '反向' : '—' }}</span>
                  </template>
                </el-table-column>
              </el-table>

              <div ref="vtEl" class="vt-chart" />
            </div>

            <el-collapse>
              <el-collapse-item
                :title="`持股日對齊檢查（各 ETF 近 ${vt.lag_days} 個持股日，自 ${vt.lag_since}）` +
                  (vtHasSuspect ? '：⚠️ 有 ETF 可能錯開一天' : '：都對齊')"
                name="lag"
              >
                <el-table :data="vt.lag" size="small" stripe>
                  <el-table-column label="ETF" width="90">
                    <template #default="{ row }">
                      <b v-if="row.suspect" style="color: #e6a23c">{{ row.etf_id }} ⚠️</b>
                      <span v-else>{{ row.etf_id }}</span>
                    </template>
                  </el-table-column>
                  <el-table-column prop="issuer" label="投信" width="70" />
                  <el-table-column prop="n" label="主動買賣筆數" width="104" align="right" />
                  <el-table-column label="當天一致" width="86" align="right">
                    <template #default="{ row }"><b>{{ fmtPct(row.same, 0) }}</b></template>
                  </el-table-column>
                  <el-table-column label="前一天" width="76" align="right">
                    <template #default="{ row }">{{ fmtPct(row.prev, 0) }}</template>
                  </el-table-column>
                  <el-table-column label="後一天" width="76" align="right">
                    <template #default="{ row }">{{ fmtPct(row.next, 0) }}</template>
                  </el-table-column>
                  <el-table-column label="判斷" min-width="150">
                    <template #default="{ row }">
                      <span v-if="!row.enough" class="muted-text">樣本不足（{{ vt.lag_min_n }} 筆以下不判斷）</span>
                      <span v-else-if="row.suspect" style="color: #e6a23c">前／後一天比較一致，持股日可能錯開</span>
                      <span v-else :style="{ color: DOWN_COLOR }">當天最一致，已對齊</span>
                    </template>
                  </el-table-column>
                </el-table>
                <p class="footnote" style="margin-top: 8px">
                  依實際買賣金額加權：ETF 的買賣方向跟同一天投信買賣超相同的比例。持股日標錯一天時，前一天或後一天會比較一致。
                  小基金的買賣占投信買賣超太小，一致率接近雜訊。
                </p>
              </el-collapse-item>
            </el-collapse>
          </div>
          <el-empty v-else-if="!vtLoading" description="尚無對照投信買賣超資料" :image-size="60" />
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.active-etf-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

/* ==================== 頂部控制與 4 摘要卡 ==================== */
.etf-hero {
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  border-radius: 10px;
  padding: 12px 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.hero-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.hero-left {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.hero-title {
  margin: 0;
  font-size: 18px;
  font-weight: 700;
  color: var(--el-text-color-primary);
}

.kpi-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}

.kpi-card {
  appearance: none;
  text-align: left;
  padding: 10px 12px;
  border-radius: 8px;
  border: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-lighter);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-variant-numeric: tabular-nums;
  transition: border-color 0.15s ease, background-color 0.15s ease;
}

.kpi-card:hover {
  border-color: var(--el-color-primary);
  background: var(--el-bg-color);
}

.kpi-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.kpi-net {
  font-weight: 600;
}

.kpi-val {
  font-size: 20px;
  font-weight: 700;
  color: var(--el-text-color-primary);
}

.kpi-val-pair {
  display: flex;
  align-items: baseline;
  gap: 6px;
  flex-wrap: wrap;
  font-size: 18px;
}

.kpi-sub {
  font-size: 11px;
  color: var(--el-text-color-secondary);
}

.action-pills {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
  margin-top: 2px;
}

/* ==================== 4 主分頁工作區 ==================== */
.etf-workspace {
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  border-radius: 10px;
  overflow: hidden;
}

.main-tabs-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  background: var(--el-fill-color-lighter);
  border-bottom: 1px solid var(--el-border-color-light);
  padding: 0 12px;
  overflow-x: auto;
}

.main-tabs-list {
  display: flex;
  align-items: center;
  gap: 4px;
}

.main-tab-btn {
  appearance: none;
  border: 0;
  border-bottom: 2px solid transparent;
  background: transparent;
  padding: 10px 16px;
  font-size: 14px;
  font-weight: 500;
  color: var(--el-text-color-regular);
  cursor: pointer;
  white-space: nowrap;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  transition: color 0.15s ease, border-color 0.15s ease, background-color 0.15s ease;
}

.main-tab-btn:hover {
  color: var(--el-color-primary);
}

.main-tab-btn.active {
  color: var(--el-color-primary);
  font-weight: 600;
  border-bottom-color: var(--el-color-primary);
  background: var(--el-bg-color);
}

.warn-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #E6A23C;
}

.tab-bar-note {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  white-space: nowrap;
}

.workspace-body {
  padding: 14px 16px;
}

.tab-panel,
.sub-content {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.sub-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.toolbar-left {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.two-col-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
  align-items: start;
}

.inner-panel {
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  padding: 12px 14px;
  background: var(--el-bg-color);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.inner-panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  font-size: 14px;
}

.fund-detail-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--el-border-color-lighter);
}

.fund-snapshot-stats {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}

.fund-chart {
  width: 100%;
  height: 240px;
}

.basket-chart {
  width: 100%;
  height: 300px;
}

.vt-chart {
  width: 100%;
  height: 360px;
}

.headline-box {
  padding: 8px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-lighter);
  border: 1px solid var(--el-border-color-lighter);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}

.events-title {
  font-weight: 600;
  font-size: 13px;
  margin-top: 4px;
}

.minor-num {
  color: #bbb;
  font-size: 12px;
}

.muted-text {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.footnote {
  margin: 0;
  font-size: 12px;
  line-height: 1.65;
  color: var(--el-text-color-secondary);
}

:deep(.current-row-etf) td {
  background: #fdf6ec !important;
}

@media (max-width: 1120px) {
  .kpi-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .two-col-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 680px) {
  .kpi-grid {
    grid-template-columns: 1fr;
  }
  .tab-bar-note {
    display: none;
  }
}
</style>
