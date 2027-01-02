<script setup>
import StrategyLabPanel from '../components/StrategyLabPanel.vue'
import BrokerFlowPanel from '../components/BrokerFlowPanel.vue'
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import * as XLSX from 'xlsx'
import { getDailyDecision } from '../api'
import { useAuthStore } from '../stores/auth'
import DecisionThemeFilter from '../components/DecisionThemeFilter.vue'
import { themeName } from '../utils/decisionThemes'
import { LIN_RECORD, LIN_RECORD_NOTE } from '../utils/linRecord'
import { buildActiveFilterChips, formatAccountBrief, summarizeMarketPill } from '../utils/dailyDecisionSummary'
import DecisionHistoryPanel from '../components/DecisionHistoryPanel.vue'
import DecisionResearchPanel from '../components/DecisionResearchPanel.vue'
import GrowthResearchPanel from '../components/GrowthResearchPanel.vue'
import FactorResearchPanel from '../components/FactorResearchPanel.vue'
import LinBojinGuide from '../components/LinBojinGuide.vue'
import DecisionSnapshotPanel from '../components/DecisionSnapshotPanel.vue'
import WalkForwardPanel from '../components/WalkForwardPanel.vue'
import AgentResearchPanel from '../components/agent/ResearchPanel.vue'

const initialQuery = new URLSearchParams(window.location.search)
const linDeepLink = initialQuery.get('gate') === 'lin_bojin'
const DEFAULT_PRESET = { label: '強哥＋趨勢持有60日', gate: 'lin_bojin', codes: [], mode: 'trend_hold' }
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const goLoginForHoldings = () => router.push({ path: '/login', query: { redirect: route.fullPath } })
watch(() => auth.authenticated, (nextVal, prevVal) => {
  if (prevVal !== undefined && nextVal !== prevVal && form.account_kind === 'personal') {
    load()
  }
})
const loading = ref(false)
const recalculating = ref(false)
const result = ref({ items: [], summary: {}, calibration: [], holdings: { items: [], industry_counts: {} } })
const view = ref(linDeepLink && ['support_recovery', 'pullback_shadow'].includes(initialQuery.get('view')) ? initialQuery.get('view') : 'selected')

// 5 個頂部主分頁 + 量化研究 3 合 1 子分頁
const MAIN_TABS = [
  { key: 'today', label: '今日決策' },
  { key: 'agent', label: 'AI 盤後研究' },
  { key: 'history', label: '決策追蹤／歷史' },
  { key: 'strategy-lab', label: '驗證與交易履歷' },
  { key: 'research', label: '量化研究' },
]
const initialTab = MAIN_TABS.some((t) => t.key === initialQuery.get('tab')) ? String(initialQuery.get('tab')) : 'today'
const activeTab = ref(initialTab)
const visitedTabs = ref(new Set([initialTab]))
const researchSub = ref('strategy')       // 'strategy' | 'growth' | 'factor'
const visitedResearch = ref(new Set(['strategy']))

// 精簡控制列狀態：3 個可展開抽屜、欄位密度、強哥條件定義展開狀態
const openDrawer = ref(null)              // null | 'themes' | 'combo' | 'risk'
const openedDrawers = ref(new Set())
const tableDensity = ref('compact')       // 'compact' | 'full'
const showLinGuide = ref(false)
const listHead = ref(null)

function selectMainTab(tab) {
  activeTab.value = tab
  visitedTabs.value.add(tab)
}

function selectResearchSub(sub) {
  researchSub.value = sub
  visitedResearch.value.add(sub)
}

function openResearchTab(sub = 'strategy') {
  selectMainTab('research')
  selectResearchSub(sub)
}

function toggleDrawer(name) {
  openDrawer.value = openDrawer.value === name ? null : name
  if (openDrawer.value) openedDrawers.value.add(openDrawer.value)
}

// 帳戶淨值、可用現金記在這台瀏覽器，下次打開不用重填；其他條件每次回到預設
const ACCOUNT_KEY = 'dailyDecision.account'
function savedAccount() {
  try {
    const saved = JSON.parse(localStorage.getItem(ACCOUNT_KEY) || 'null') || {}
    const ok = (v, min) => typeof v === 'number' && Number.isFinite(v) && v >= min
    return {
      ...(ok(saved.capital, 10000) ? { capital: saved.capital } : {}),
      ...(ok(saved.available_capital, 0) ? { available_capital: saved.available_capital } : {}),
    }
  } catch (e) {
    return {}
  }
}

const form = reactive({
  account_kind: 'personal',
  mode: DEFAULT_PRESET.mode,
  gate: DEFAULT_PRESET.gate,
  theme_codes: [],
  combine: [],
  combine_logic: 'all',
  ranking: 'rs',
  capital: 1000000,
  available_capital: 1000000,
  max_total_positions: 10,
  max_total_risk_pct: 4,
  risk_per_trade_pct: 0.75,
  max_new_positions: 3,
  max_industry_positions: 2,
  max_position_pct: 25,
  lot_size: 1000,
  min_amt: 20000000,
  recent: 3,
  lookback: 5,
  expiry: 5,
  // 強哥專用連結沿用原本的基本面下限。
  eps_min: linDeepLink ? 0 : null,
  revenue_yoy_min: linDeepLink ? 0 : null,
  gross_margin_chg_min: linDeepLink ? 0 : null,
  limit: 200,
  ...savedAccount(),
})

const MODEL_ACCOUNT = {
  capital: 1000000, available_capital: 1000000, lot_size: 1,
  risk_per_trade_pct: 0.75, max_new_positions: 3, max_industry_positions: 2,
  max_position_pct: 25, max_total_positions: 10, max_total_risk_pct: 4,
}
let personalSettings = null
watch(() => form.account_kind, (kind) => {
  if (kind === 'model') {
    personalSettings = Object.fromEntries(Object.keys(MODEL_ACCOUNT).map((key) => [key, form[key]]))
    Object.assign(form, MODEL_ACCOUNT)
  } else if (personalSettings) Object.assign(form, personalSettings)
})

const shown = computed(() => {
  const items = result.value.items || []
  if (view.value === 'selected') return items.filter((x) => x.selected)
  if (view.value === 'ready') return items.filter((x) => x.state === 'ready')
  if (view.value === 'momentum') return items.filter((x) => x.state === 'ready' && x.momentum_ok)
  if (view.value === 'consensus') return items.filter((x) => x.consensus_count > 1)
  if (view.value === 'waiting') return items.filter((x) => x.state === 'waiting')
  if (view.value === 'watch') return items.filter((x) => x.state === 'watch')
  if (view.value === 'observation') return items.filter((x) => isLinObservation(x))
  if (view.value === 'support_recovery') return items.filter((x) => isSupportObservation(x))
  if (view.value === 'pullback_shadow') return items.filter((x) => isShadowObservation(x))
  return items
})

const themeFilter = computed(() => result.value.theme_filter || null)
const combinationFilter = computed(() => result.value.combination_filter || null)
const combinationExcluded = computed(() => combinationFilter.value?.excluded_items || [])
const growthConfig = computed(() => result.value.growth_quality_config || null)
const linConfig = computed(() => result.value.lin_bojin_config || null)
const linInfo = (row) => row.lin_bojin || (row.combination_checks || []).find((c) => c.code === 'lin_bojin')?.lin_data || {}
const linObservations = (row) => linInfo(row).observations || (linInfo(row).observation ? [linInfo(row).observation] : [])
const supportObservation = (row) => linObservations(row).find((o) => o.type === 'support_recovery')
const shadowObservation = (row) => linObservations(row).find((o) => o.type === 'pullback_shadow')
const isLinPending = (row) => row.state !== 'ready' && linInfo(row).observation?.eligible
const isLinObservation = (row) => isLinPending(row) && Number(row.eps) > 0 && Number(row.amt20) >= 20000000
const isSupportObservation = (row) => isLinObservation(row) && supportObservation(row)?.eligible
const observationCount = computed(() => (result.value.items || []).filter(isLinObservation).length)
const supportObservationCount = computed(() => (result.value.items || []).filter(isSupportObservation).length)
const isShadowObservation = (row) => isLinObservation(row) && shadowObservation(row)?.eligible
const shadowObservationCount = computed(() => (result.value.items || []).filter(isShadowObservation).length)
watch(linConfig, (config) => {
  if (!config && form.gate !== 'lin_bojin' && ['observation', 'support_recovery', 'pullback_shadow'].includes(view.value)) view.value = 'selected'
})
const RANKINGS = { rs: 'RS 排序（基準）', growth_quality: '營收品質 → RS（實驗）' }
const growthText = (row) => [row.growth_quality?.reason, ...(row.growth_quality?.warnings || [])].filter(Boolean).join('；')
const canExport = computed(() => shown.value.length || combinationExcluded.value.length)
const themeText = (row) => (row.themes || []).map(themeName).join('、')
const displayThemes = (row) => row.display_themes || []
const displayThemeText = (row) => displayThemes(row).map((t) => t.name).join('、') || '族群待補'
const combinationText = (row) => (row.combination_checks || []).map((c) =>
  `${c.label}：${c.passed ? '通過' : '未通過'}（${c.reason}）`).join('；')
const emptyText = computed(() => {
  if (view.value === 'watch') return '目前篩選條件下沒有「觀察」狀態的股票；尚未達到可執行買點的候選會列在這裡'
  if (view.value === 'support_recovery') return '目前篩選條件下沒有符合量縮收復支撐的股票；需最新單季EPS>0，尚未確認買點，不配置部位'
  if (view.value === 'pullback_shadow') return '目前沒有符合強漲回檔縮量長下影的提前觀察；隔日轉強仍不配置部位，需最新單季EPS>0及均額2千萬'
  if (view.value === 'observation') return '目前沒有符合週線壓力、量縮收復支撐或縮量長下影、趨勢與EPS>0的提前觀察股票；尚未確認買點，不配置部位'
  if (view.value === 'selected') return '目前沒有本次入選，可切換「全部可執行」或「全部候選」查看買點與原因'
  if (combinationFilter.value) return '目前沒有符合此檢視的組合候選；可切換「全部候選」，或查看下方未通過加強條件的原因'
  if (themeFilter.value) return '所選族群目前沒有符合此檢視的訊號，可切換「全部候選」或其他篩選條件'
  return '目前條件沒有候選'
})

const GATES = [
  { value: 'trend_template', label: '趨勢模板', short: '趨勢模板成立',
    rule: '可執行訊號＋趨勢模板成立（多頭排列、RS ≥ 70）' },
  { value: 'breakout', label: '型態突破', short: '型態突破可執行',
    rule: '型態突破可執行（量比 ≥ 1.5、離頸線 5% 內、RS ≥ 70）' },
  { value: 'consolidation', label: '整理突破（實驗）', short: '整理突破＋趨勢模板',
    rule: '振幅收斂、量縮後放量突破前 20 日高點，並限制追價' },
  { value: 'weekly', label: '週線突破（實驗）', short: '週線突破＋日線進場點',
    rule: '週線站上往上的 30 週線、週收盤突破前 52 週最高週收盤；日線回到壓力線～+5% 且轉強才進場' },
  { value: 'reclaim', label: '支撐轉強（實驗）', short: '支撐轉強，隔日盤中過觸發價才買',
    rule: '強勢股放量黑 K 回測支撐、隔天紅 K 收復黑 K 半身；再隔一天盤中漲過紅 K 高點一檔才買' },
  { value: 'w_bottom', label: 'W 底測右底（實驗）', short: 'W 底測右底，隔日盤中過觸發價才買',
    rule: '強漲後回檔 8～15%、縮量回測左底；隔天盤中漲過當日高點一檔才買，開盤高於觸發價 2% 放棄' },
  { value: 'lin_bojin', label: '強哥選股條件', short: '強哥圖卡研究版：日線型態／週線前高壓力帶／量縮收復支撐提前觀察',
    rule: '多方型態＋RS ≥70＋往上的20日線；三種買點擇一，隔日含滑價成交價不得高於頸線5%' },
]
const COMBINATION_OPTIONS = [
  { value: 'trust_cost_above', label: '收盤站上投信波段成本（免費PG）' },
  { value: 'trust_cost_near', label: '接近投信波段成本：距離 ±5% 內（免費PG）' },
  { value: 'trust_cost_support', label: '回測投信成本支撐：成本上行且收盤 0%～+5%（免費PG）' },
  { value: 'foreign_cost_above', label: '收盤站上外資波段成本（免費PG）' },
  { value: 'avwap_above', label: '收盤站上突破日錨定 VWAP（免費PG）' },
  { value: 'avwap_near', label: '接近突破日錨定 VWAP：收盤 0%～+5%（免費PG）' },
  { value: 'main_cost_near', label: '接近主力成本（收盤距離 ±5% 內）' },
  { value: 'main_cost_above', label: '收盤站上主力成本' },
  { value: 'main_cost_cross', label: '今日向上突破主力成本' },
  { value: 'main_cost_rising', label: '主力成本高於 5 個交易日前' },
  { value: 'broker_accumulation', label: '主力吃貨跡象：Top15差額正、家數差負（實驗）' },
  { value: 'broker_no_distribution', label: '避開主力倒貨：排除Top15差額負且家數差正（實驗）' },
  { value: 'trust_accumulation', label: '投信積極布局：5日買超占成交量 ≥3%（實驗）' },
  { value: 'foreign_buying', label: '外資持續買超：近5日至少3日（實驗）' },
  { value: 'institution_sync', label: '法人同步買超：外資、投信5日皆正（實驗）' },
  { value: 'short_covering', label: '借券空單減少：近5日餘額下降（實驗）' },
  { value: 'low_daytrade', label: '排除高當沖：當日占比 <40%（實驗）' },
  { value: 'low_margin_growth', label: '排除融資追價：5日增幅 <10%（實驗）' },
  { value: 'holders_retail', label: '大戶增散戶減：近4期千張增、5張以下戶數減（實驗）' },
  { value: 'effective_volume', label: '有效量突破：扣當沖量 ≥前20日均量1.5倍（實驗）' },
  { value: 'trend_template', label: '趨勢模板成立' },
  { value: 'weekly_structure', label: '週線結構成立（已確認突破）' },
  { value: 'weekly', label: '週線買點可執行' },
  { value: 'breakout', label: '型態突破可執行' },
  { value: 'consolidation', label: '整理突破可執行' },
  { value: 'price_action', label: '裸 K 可執行' },
  { value: 'holder_concentration', label: '籌碼集中：近 4 期千張增、400 張以上不減' },
  { value: 'growth_quality', label: '營收成長品質通過（實驗）' },
  { value: 'lin_bojin', label: '強哥選股條件可執行（圖卡研究版）' },
]
const combinationOptions = computed(() => COMBINATION_OPTIONS.filter((c) =>
  c.value !== form.gate && !(form.gate === 'weekly' && c.value === 'weekly_structure')))
const COMBINATION_PRESETS = [
  { label: '量縮收復支撐（提前觀察）', shortLabel: '量縮收復支撐', gate: 'lin_bojin', codes: [], mode: 'trend_hold', view: 'support_recovery', quick: true },
  { label: '縮量長下影（提前觀察）', shortLabel: '縮量長下影', gate: 'lin_bojin', codes: [], mode: 'trend_hold', view: 'pullback_shadow', quick: true },
  { ...DEFAULT_PRESET, shortLabel: '強哥＋趨勢60日', quick: true },
  { label: '強哥＋籌碼集中', shortLabel: '強哥＋籌碼集中', gate: 'lin_bojin', codes: ['holder_concentration'], mode: 'trend_hold', quick: true },
  { label: '週線買點＋趨勢模板', gate: 'weekly', codes: ['trend_template'] },
  { label: '週線買點＋趨勢＋籌碼', gate: 'weekly', codes: ['trend_template', 'holder_concentration'] },
  { label: '成長＋週線＋趨勢＋籌碼', gate: 'weekly', codes: ['growth_quality', 'trend_template', 'holder_concentration'] },
  { label: '週線買點＋整理突破', gate: 'weekly', codes: ['consolidation'] },
  { label: '週線結構＋支撐轉強', gate: 'reclaim', codes: ['weekly_structure'] },
  { label: '週線結構＋W 底買點', gate: 'w_bottom', codes: ['weekly_structure'] },
]
const QUICK_PRESETS = COMBINATION_PRESETS.filter((p) => p.quick)

const isPresetActive = (preset) => form.gate === preset.gate && (!preset.mode || form.mode === preset.mode)
  && form.combine_logic === 'all' && form.ranking === 'rs'
  && form.combine.length === preset.codes.length && preset.codes.every((code) => form.combine.includes(code))
  && view.value === (preset.view || 'all')

async function applyCombination(preset) {
  // 先讓舊請求失效，避免切換途中收到的舊結果把觀察檢視重設。
  ++seq
  clearTimeout(timer)
  loading.value = true
  if (preset.mode) form.mode = preset.mode
  form.gate = preset.gate
  form.combine = [...preset.codes]
  form.combine_logic = 'all'
  form.ranking = 'rs'
  view.value = preset.view || 'all'
  // 等條件 watch 排定的計時器後，再由 load 清除它；每次點選只送一個新請求。
  await nextTick()
  const refreshed = await load()
  if (refreshed && ['support_recovery', 'pullback_shadow'].includes(preset.view) && view.value === preset.view && activeTab.value === 'today') {
    await nextTick()
    listHead.value?.scrollIntoView({ behavior: 'auto', block: 'start' })
  }
}

const isMomentum = computed(() => form.mode !== 'classic')
const gateInfo = computed(() => GATES.find((g) => g.value === form.gate) || GATES[0])
// 表格依「這批資料」算出時的篩選條件判斷，避免切換後、資料還沒回來前顯示錯的原因
const activeGate = computed(() => result.value.gate || form.gate)
const gateMiss = (row) => activeGate.value === 'weekly' ? '週線突破尚未到日線進場點'
  : activeGate.value === 'lin_bojin' ? (linInfo(row).setup_label || '強哥圖卡條件尚未確認')
  : activeGate.value === 'reclaim' ? '沒有支撐轉強訊號' : activeGate.value === 'w_bottom' ? '沒有 W 底測右底訊號'
  : activeGate.value === 'consolidation' ? '整理突破或趨勢模板未成立' : activeGate.value === 'breakout'
  ? (row.breakout_ready ? '' : '型態突破未達可執行')
  : (row.trend_template ? '' : '趨勢模板未成立')

// 大盤濾網膠囊與帳戶簡報
const market = computed(() => result.value.market || null)
const marketPill = computed(() => summarizeMarketPill(market.value, isMomentum.value))
const accountBrief = computed(() => formatAccountBrief(form))

// 條件標籤與抽屜計數
const combineLabelByCode = Object.fromEntries(COMBINATION_OPTIONS.map((c) => [c.value, c.label]))
const themeNameByCode = computed(() => Object.fromEntries(
  (themeFilter.value?.themes || []).map((t) => [t.code, themeName(t)]),
))
const activeFilterSummary = computed(() => buildActiveFilterChips(form, {
  themeNameByCode: themeNameByCode.value,
  combineLabelByCode,
  rankingLabels: RANKINGS,
}))

function removeFilterChip(chip) {
  if (chip.kind === 'theme') form.theme_codes = form.theme_codes.filter((c) => c !== chip.code)
  else if (chip.kind === 'combine') form.combine = form.combine.filter((c) => c !== chip.code)
  else if (chip.kind === 'ranking') form.ranking = 'rs'
  else if (chip.kind === 'min_amt') form.min_amt = 20000000
  else if (chip.kind === 'eps_min') form.eps_min = null
  else if (chip.kind === 'revenue_yoy_min') form.revenue_yoy_min = null
  else if (chip.kind === 'gross_margin_chg_min') form.gross_margin_chg_min = null
  else if (chip.kind === 'recent') form.recent = 3
}

let timer = null
let seq = 0
let requestController = null
const loadedParams = ref({ ...form, theme_codes: '', combine: '' })
async function load({ force = false } = {}) {
  clearTimeout(timer)
  const id = ++seq
  requestController?.abort()
  const controller = new AbortController()
  requestController = controller
  loading.value = true
  recalculating.value = force
  try {
    const params = { ...form, theme_codes: form.theme_codes.join(','), combine: form.combine.join(',') }
    if (force) params.force = true
    // 提前觀察與 LINE 使用同樣的500檔候選上限，避免只載入前200檔漏掉觀察股。
    if (params.mode !== 'classic' && params.gate === 'lin_bojin') params.limit = 500
    if (!params.theme_codes) delete params.theme_codes
    if (!params.combine || form.mode === 'classic') { delete params.combine; delete params.combine_logic }
    for (const key of ['eps_min', 'revenue_yoy_min', 'gross_margin_chg_min']) {
      if (params[key] == null || params[key] === '') delete params[key]
    }
    const data = await getDailyDecision(params, { signal: controller.signal })
    // 條件連續改時，較早送出的請求可能比較晚回來；只採用最後一次的結果
    if (id === seq) {
      result.value = data
      loadedParams.value = params
      if (force) ElMessage.success(`重新掃描完成：${data.scanned || 0} 檔。結果已更新。`)
      return true
    }
    return false
  } catch (e) {
    if (e?.code === 'ERR_CANCELED' || e?.name === 'CanceledError') return false
    if (id === seq) ElMessage.error('今日決策載入失敗：' + (e?.response?.data?.detail || e.message))
    return false
  } finally {
    if (requestController === controller) requestController = null
    if (id === seq) { loading.value = false; recalculating.value = false }
  }
}

// 任何條件一改就重算：模式、篩選條件立刻算；其他欄位等停手 0.7 秒
watch(() => ({ ...form, theme_codes: [...form.theme_codes], combine: [...form.combine] }), (now, before) => {
  clearTimeout(timer)
  const valid = new Set(combinationOptions.value.map((c) => c.value))
  if (now.mode === 'classic' && now.ranking !== 'rs') { form.ranking = 'rs'; return }
  if (now.combine.some((code) => !valid.has(code))) {
    form.combine = now.combine.filter((code) => valid.has(code))
    return
  }
  ++seq
  requestController?.abort()
  requestController = null
  const themesChanged = now.theme_codes.join(',') !== before.theme_codes.join(',')
  const combinationsChanged = now.combine.join(',') !== before.combine.join(',') || now.combine_logic !== before.combine_logic
  const immediate = now.mode !== before.mode || now.gate !== before.gate || now.ranking !== before.ranking || themesChanged || combinationsChanged
  if (themesChanged && now.theme_codes.length && !before.theme_codes.length && view.value === 'selected') view.value = 'all'
  if (combinationsChanged && now.combine.length && view.value === 'selected') view.value = 'all'
  timer = setTimeout(load, immediate ? 0 : 700)
})
watch(() => [form.capital, form.available_capital], ([capital, available]) => {
  if (form.account_kind === 'model') return
  try {
    localStorage.setItem(ACCOUNT_KEY, JSON.stringify({ capital, available_capital: available }))
  } catch (e) {
    // 無痕視窗或封鎖網站資料時存不了，頁面照常可用
  }
})
onBeforeUnmount(() => {
  clearTimeout(timer)
  requestController?.abort()
})

const money = (v) => v == null ? '—' : Math.round(Number(v)).toLocaleString('en-US')
const num = (v, d = 1) => v == null ? '—' : Number(v).toFixed(d)
const pct = (v, d = 1) => v == null ? '—' : `${Number(v).toFixed(d)}%`
const strategyType = (key) => ({ breakout: 'danger', weekly: 'warning', reclaim: 'success', w_bottom: 'info' }[key] || 'primary')
const isBuyStop = (plan) => plan?.entry_type === 'buy_stop'
const stateMeta = {
  ready: { label: '可執行', type: 'success' },
  waiting: { label: '等待確認', type: 'warning' },
  watch: { label: '觀察', type: 'info' },
}
const positiveInterval = (row) => row.positive_ci_low == null ? '訊號日不足'
  : `${pct(row.positive_ci_low)}～${pct(row.positive_ci_high)}`

function historicalText(row) {
  if (linConfig.value) return `強哥圖卡研究版：${LIN_RECORD}`
  if (row.combination_checks || row.growth_quality) return '此實驗尚無校準樣本'
  const h = row.historical_reference
  if (!h) return '決策校準累積中'
  if (h.source === 'pattern_20d') {
    return `型態先驗 n=${h.n}｜20日正報酬 ${pct(h.positive_rate)}｜超額 ${h.avg_excess_pct >= 0 ? '+' : ''}${pct(h.avg_excess_pct)}`
  }
  return `分數校準 ${h.n} 筆｜正報酬 ${pct(h.positive_rate)}｜平均 ${num(h.avg_r, 2)}R`
}

function calibrationName(key) {
  return {
    breakout: '型態突破', price_action: '裸 K', consolidation: '整理突破', weekly: '週線突破',
    reclaim: '支撐轉強', w_bottom: 'W 底測右底', lin_bojin: '強哥圖卡研究版',
  }[key] || key
}

const MODE_LABELS = { momentum: '動能模式', trend_hold: '趨勢持有', classic: '原始規則' }
const VIEW_LABELS = {
  selected: '本次入選', ready: '全部可執行', momentum: '通過動能篩選', consensus: '雙策略共識',
  waiting: '等待確認', watch: '觀察', observation: '提前觀察', support_recovery: '量縮收復支撐',
  pullback_shadow: '縮量長下影', all: '全部候選',
}
const firstCond = (x) => (x.entry_conditions || [])[0] || {}
const condText = (x) => (x.entry_conditions || []).map((c) => `${c.label}：${c.lines.join('；')}`).join('｜')
const xnum = (v, d = 2) => (v == null || v === '' || Number.isNaN(Number(v)) ? '' : Number(Number(v).toFixed(d)))

// 下載 Excel：永遠匯出完整欄位、條件與摘要及目前持股
function downloadXlsx() {
  const rows = shown.value
  if (!canExport.value) return ElMessage.warning('目前檢視沒有資料，可以切到「全部候選」再下載')
  const r = result.value
  const p = loadedParams.value
  const momentum = r.mode !== 'classic'
  const price = (x) => x.position_plan || {}
  const plan = (x) => (x.position_plan?.valid ? x.position_plan : {})
  const yes = (v) => (v ? '是' : '否')
  const PRICE = '0.00'
  const MONEY = '#,##0'
  const cols = [
    ['決策', (x) => (x.selected ? '本次入選' : stateMeta[x.state]?.label), 9],
    ['目前持有', (x) => (x.held ? '是' : ''), 8],
    ['代號', (x) => x.stock_id, 8],
    ['名稱', (x) => x.name, 12],
    ['熱門族群', displayThemeText, 30],
    ['產業（風險分類）', (x) => x.industry, 18],
    ...(r.theme_filter ? [['篩選命中族群', themeText, 30]] : []),
    ...(r.combination_filter ? [['主買點可執行', (x) => yes(x.combination_ready), 12],
      ['組合檢查與原因', combinationText, 70]] : []),
    ['收盤', (x) => xnum(x.close), 9, PRICE],
    ['RS', (x) => xnum(x.rs_rating, 0), 6],
    ...(r.lin_bojin_config ? [
      ['強哥買點', (x) => linInfo(x).setup_label || '', 22],
      ['型態', (x) => linInfo(x).pattern_name || '', 16],
      ['固定頸線', (x) => xnum(linInfo(x).neckline), 12, PRICE],
      ['突破日期', (x) => linInfo(x).breakout_date || '', 12],
      ['距頸線%', (x) => xnum(linInfo(x).extension_pct), 12],
      ['確認量比', (x) => xnum(linInfo(x).volume_ratio), 12],
      ['提前觀察', (x) => isLinObservation(x) ? linInfo(x).observation.label + '（尚未確認買點）' : '', 30],
      ['週壓力下緣', (x) => xnum(linInfo(x).observation?.pressure_band?.low ?? linInfo(x).pressure_band?.low), 12, PRICE],
      ['週壓力上緣', (x) => xnum(linInfo(x).observation?.pressure_band?.high ?? linInfo(x).pressure_band?.high), 12, PRICE],
      ['週壓力測試次數', (x) => xnum(linInfo(x).observation?.pressure_band?.touch_count ?? linInfo(x).pressure_band?.touch_count, 0), 16],
      ['收復支撐', (x) => xnum(supportObservation(x)?.support), 12, PRICE],
      ['支撐收復訊號日', (x) => supportObservation(x)?.signal_date || '', 16],
      ['上影測壓日期', (x) => supportObservation(x)?.test_date || '', 14],
      ['測壓高點（觀察）', (x) => xnum(supportObservation(x)?.test_high), 18, PRICE],
      ['訊號高點（觀察）', (x) => xnum(supportObservation(x)?.signal_high), 18, PRICE],
      ['訊號低點（觀察）', (x) => xnum(supportObservation(x)?.signal_low), 18, PRICE],
      ['支撐後續確認', (x) => supportObservation(x)?.confirmation || '', 60],
      ['長下影訊號日', (x) => shadowObservation(x)?.signal_date || '', 16],
      ['長下影隔日轉強日', (x) => shadowObservation(x)?.confirmation_date || '', 18],
      ['長下影訊號高點', (x) => xnum(shadowObservation(x)?.signal_high), 18, PRICE],
      ['長下影訊號低點', (x) => xnum(shadowObservation(x)?.signal_low), 18, PRICE],
      ['長下影後續確認', (x) => shadowObservation(x)?.confirmation || '', 60],
      ['量能與交易限制提醒', (x) => supportObservation(x)?.volume_note || '', 60],
      ['強哥條件檢查', (x) => (linInfo(x).checks || []).map((c) => `${c.label}：${c.passed ? '通過' : '未通過'}（${c.reason}）`).join('；'), 80],
    ] : []),
    ...(r.growth_quality_config ? [
      ['營收品質分(0～100)', (x) => xnum(x.growth_quality?.score, 1), 12],
      ['營收月份', (x) => x.growth_quality?.revenue_month || '', 12],
      ['近3月營收年增%', (x) => xnum(x.growth_quality?.yoy_3m), 13],
      ['前3月營收年增%', (x) => xnum(x.growth_quality?.previous_yoy_3m), 13],
      ['年增加速(百分點)', (x) => xnum(x.growth_quality?.acceleration_pp), 14],
      ['年增趨勢斜率(%／月)', (x) => xnum(x.growth_quality?.excess_slope_pct), 16],
      ['年增趨勢R²%', (x) => xnum(x.growth_quality?.linearity_pct), 13],
      ['營收資料可用', (x) => yes(x.growth_quality?.available), 12],
      ['營收品質通過', (x) => yes(x.growth_quality?.passed), 12],
      ['營收檢查說明', growthText, 85],
    ] : []),
    ['趨勢模板', (x) => yes(x.trend_template), 8],
    ['突破可執行', (x) => yes(x.breakout_ready), 9],
    ...(momentum ? [['通過篩選', (x) => yes(x.momentum_ok), 8],
                    ['未通過原因', (x) => (x.momentum_ok ? '' : gateMiss(x)), 22]] : []),
    ['策略', (x) => x.strategies.map((s) => `${s.label} ${xnum(s.score, 1)} ${s.pattern_name || ''}`.trim()).join('；'), 34],
    ['策略提醒', (x) => x.strategies.filter((s) => s.blockers?.length).map((s) => `${s.label}：${s.blockers.join('、')}`).join('；'), 44],
    ['共識數', (x) => x.consensus_count, 7],
    ['決策分', (x) => xnum(x.decision_score, 1), 7],
    ['校準調整', (x) => xnum(x.calibration_adjustment, 1), 8],
    ['歷史依據', (x) => historicalText(x), 36],
    ['單季EPS', (x) => xnum(x.eps), 8],
    ['EPS YoY%', (x) => xnum(x.eps_yoy, 1), 9],
    ['營收YoY%', (x) => xnum(x.rev_yoy, 1), 9],
    ['毛利率季增(百分點)', (x) => xnum(x.gross_margin_chg, 1), 10],
    ['參考進場', (x) => isLinPending(x) ? '' : xnum(price(x).entry), 9, PRICE],
    ['進場方式', (x) => isLinPending(x) ? '等待買點確認' : (isBuyStop(price(x)) ? '隔日盤中過觸發價' : '隔日開盤'), 14],
    ['追價上限', (x) => isLinPending(x) ? '' : xnum(price(x).max_entry), 9, PRICE],
    ['停損', (x) => isLinPending(x) ? '' : xnum(price(x).stop), 9, PRICE],
    ['目標', (x) => xnum(price(x).target), 9, PRICE],
    ['R/R', (x) => xnum(price(x).rr), 6],
    ['出場規則', (x) => price(x).exit_rule || '', 26],
    ['建議股數', (x) => plan(x).suggested_shares ?? '', 9, MONEY],
    ['下單方式', (x) => plan(x).order_mode || '', 8],
    ['部位金額', (x) => plan(x).position_value ?? '', 11, MONEY],
    ['占淨值%', (x) => xnum(plan(x).capital_pct, 1), 8],
    ['停損風險金額', (x) => plan(x).risk_amount ?? '', 11, MONEY],
    ['實際風險%', (x) => xnum(plan(x).actual_risk_pct), 9],
    ['部位說明', (x) => (x.position_plan?.valid ? '' : x.position_plan?.reason || ''), 22],
    ['進場條件', (x) => condText(x), 60],
    ['觸發價', (x) => xnum(firstCond(x).trigger_low), 9, PRICE],
    ['買點上限', (x) => xnum(firstCond(x).trigger_high), 9, PRICE],
    ['作廢價', (x) => xnum(firstCond(x).invalid_below), 9, PRICE],
    ['條件期限', (x) => firstCond(x).deadline || '', 14],
    ['取捨理由', (x) => x.selection_reason, 40],
  ]
  const sheet = (aoa, widths, formats = {}) => {
    const ws = XLSX.utils.aoa_to_sheet(aoa)
    ws['!cols'] = widths.map((w) => ({ wch: w }))
    for (let rIdx = 1; rIdx < aoa.length; rIdx++) {
      aoa[rIdx].forEach((_, cIdx) => {
        const cell = ws[XLSX.utils.encode_cell({ r: rIdx, c: cIdx })]
        const z = typeof formats === 'function' ? formats(cell?.v, rIdx, cIdx) : formats[cIdx]
        if (cell?.t === 'n' && z) cell.z = z
      })
    }
    return ws
  }
  const wb = XLSX.utils.book_new()
  XLSX.utils.book_append_sheet(wb, sheet(
    [cols.map((c) => c[0]), ...rows.map((x) => cols.map((c) => c[1](x) ?? ''))], cols.map((c) => c[2]),
    Object.fromEntries(cols.map((c, i) => [i, c[3]]).filter(([, z]) => z))), '決策清單')

  const s = r.settings || {}
  const m = r.market || {}
  const sm = r.summary || {}
  const gateName = momentum ? (GATES.find((g) => g.value === r.gate)?.label || r.gate_label || '') : '—'
  const above = m.above === true ? '站上' : m.above === false ? '跌破' : '資料不足或過期'
  const info = [
    ['項目', '內容'],
    ['資料日', r.as_of || ''],
    ['下載時間', new Date().toLocaleString('zh-TW', { hour12: false })],
    ['模式', MODE_LABELS[r.mode] || r.mode],
    ['篩選條件', gateName],
    ...(r.lin_bojin_config ? [
      ['強哥規則版本', r.lin_bojin_config.version],
      ['強哥規則來源', r.lin_bojin_config.source],
      ...r.lin_bojin_config.rules.map((rule) => [`強哥・${rule.item}`, rule.rule]),
    ] : []),
    ['排序方式', RANKINGS[s.ranking || p.ranking] || RANKINGS.rs],
    ...(r.growth_quality_config ? [
      ['營收品質版本', r.growth_quality_config.version],
      ['營收品質條件', r.growth_quality_config.rule],
      ['營收可得日口徑', r.growth_quality_config.timing],
      ['營收品質公式', '近3月年增0～60%映射0～40分；正斜率時R²×30分；加速0～30百分點映射0～30分；各項截斷，不加RS／籌碼分。'],
    ] : []),
    ...(r.combination_filter ? [
      ['加強條件組合方式', r.combination_filter.logic_label],
      ['加強條件', r.combination_filter.conditions.map((c) => c.label).join('、')],
      ['主策略候選', r.combination_filter.candidate_count],
      ['通過加強條件', r.combination_filter.matched_count],
      ['未通過加強條件', r.combination_filter.excluded_count],
      ['匯出未通過筆數', combinationExcluded.value.length],
      ['組合驗證狀態', r.combination_filter.validation],
      ...(r.combination_filter.holder_evaluated_at ? [['籌碼確認時點', r.combination_filter.holder_evaluated_at]] : []),
    ] : []),
    ['族群篩選', (r.theme_filter?.themes || []).map(themeName).join('、') || '全部族群'],
    ...(r.theme_filter ? [['族群成分（不重複）', r.theme_filter.member_count]] : []),
    ['檢視', VIEW_LABELS[view.value]],
    ['匯出筆數', rows.length],
    ['全部候選', r.total ?? r.count ?? ''],
    ...((r.total || 0) > (r.count || 0)
      ? [['備註', `候選共 ${r.total} 檔，頁面只載入前 ${r.count} 檔，這份檔案只含頁面上的資料`]] : []),
    [r.theme_filter || r.combination_filter ? '全市場掃描檔數' : '掃描檔數', r.scanned ?? ''],
    ['本次入選', sm.selected ?? 0],
    ['可執行候選', sm.ready ?? 0],
    ...(momentum ? [['通過動能篩選', sm.ready_momentum ?? 0]] : []),
    ['等待確認', sm.waiting ?? 0],
    ['雙策略共識', sm.consensus ?? 0],
    ['剩餘可用資金', sm.remaining_capital ?? ''],
    ['剩餘總風險額度', sm.remaining_risk_budget ?? ''],
    ...(momentum ? [['大盤濾網', m.close == null ? '大盤資料不足或過期'
      : `加權指數 ${m.close}｜${m.ma_days} 日線 ${m.ma ?? '—'}｜${above}（資料日 ${m.date || '—'}）`]] : []),
    ['帳戶淨值', s.capital ?? p.capital],
    ['可用現金', s.available_capital ?? p.available_capital],
    ['每檔風險 %', s.risk_per_trade_pct ?? p.risk_per_trade_pct],
    ['最多新倉', s.max_new_positions ?? p.max_new_positions],
    ['總持股上限', s.max_total_positions ?? p.max_total_positions],
    ['總停損風險 %', s.max_total_risk_pct ?? p.max_total_risk_pct],
    ['同產業上限', s.max_industry_positions ?? p.max_industry_positions],
    ['單檔資金上限 %', s.max_position_pct ?? p.max_position_pct],
    ['交易單位', (s.lot_size ?? p.lot_size) === 1 ? '可用零股' : '整張優先'],
    ['流動性（20 日均額 ≥ 元）', p.min_amt],
    ['單季 EPS ≥', p.eps_min ?? '不限'],
    ['營收 YoY ≥ %', p.revenue_yoy_min ?? '不限'],
    ['毛利率季增 ≥ 百分點', p.gross_margin_chg_min ?? '不限'],
    ['突破觀察', `近 ${p.recent} 日`],
    ['模型版本', s.model_version || ''],
    ['方法', r.method || ''],
    ['提醒', '入選代表通過目前規則與資金限制，不是自動買進指令；隔日成交時須重新核對股數、停損、產業與總風險。'],
  ]
  XLSX.utils.book_append_sheet(wb, sheet(info, [22, 100],
    (v) => (Number.isInteger(v) && Math.abs(v) >= 1000 ? MONEY : null)), '條件與摘要')
  if (combinationExcluded.value.length) {
    XLSX.utils.book_append_sheet(wb, sheet([
      ['代號', '名稱', '熱門族群', '篩選命中族群', '收盤', 'RS', '組合檢查與原因'],
      ...combinationExcluded.value.map((x) => [x.stock_id, x.name, displayThemeText(x), themeText(x), xnum(x.close), xnum(x.rs_rating, 0), combinationText(x)]),
    ], [8, 14, 30, 30, 10, 8, 100], { 4: PRICE }), '組合未通過')
  }

  const held = r.holdings?.items || []
  if (held.length) {
    XLSX.utils.book_append_sheet(wb, sheet([
      ['代號', '名稱', '產業', '股數', '收盤', '市值'],
      ...held.map((h) => [h.stock_id, h.name, h.industry, h.shares, xnum(h.close), xnum(h.market_value, 0)]),
    ], [8, 12, 14, 10, 10, 14], { 3: MONEY, 4: PRICE, 5: MONEY }), '目前持股')
  }
  const stamp = (r.as_of || '').replace(/-/g, '') || 'result'
  const gatePart = momentum ? `_${gateName.replace('（實驗）', '')}` : ''
  const themePart = r.theme_filter ? '_族群篩選' : ''
  const combinationPart = r.combination_filter ? `_組合${r.combination_filter.logic_label}` : ''
  XLSX.writeFile(wb, `今日決策_${stamp}_${MODE_LABELS[r.mode] || r.mode}${gatePart}${themePart}${combinationPart}_${VIEW_LABELS[view.value]}.xlsx`)
}

onMounted(load)
</script>

<template>
  <div class="decision-center">
    <section class="decision-workspace">
      <!-- ==================== 頂部 5 主分頁導覽列 ==================== -->
      <div class="main-tabs-bar" role="tablist" aria-label="今日決策中心分頁">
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
            {{ t.label }}
          </button>
        </div>
        <div class="tab-bar-meta">
          <span>資料日 {{ result.as_of || '—' }}</span>
          <span>｜</span>
          <span>掃描 {{ result.scanned || 0 }} 檔</span>
        </div>
      </div>

      <div class="workspace-body">
        <!-- ==================== TAB 1：今日決策 ==================== -->
        <div v-show="activeTab === 'today'" role="tabpanel" class="tab-panel">
          <!-- 1. 精簡決策控制列（2 行 + 3 個可展開設定抽屜） -->
          <div class="control-box">
            <!-- Row 1：大盤濾網膠囊 + 帳戶模式 + 主操作 -->
            <div class="ctrl-row">
              <div class="ctrl-left">
                <el-tooltip v-if="marketPill" :content="marketPill.tooltip" placement="top">
                  <el-tag
                    :type="marketPill.tone"
                    :effect="marketPill.tone === 'danger' ? 'dark' : 'plain'"
                    size="default"
                    class="market-pill"
                  >
                    ● {{ marketPill.text }}
                  </el-tag>
                </el-tooltip>

                <el-radio-group v-model="form.account_kind" size="small" aria-label="帳戶計算方式">
                  <el-radio-button value="personal">個人配置</el-radio-button>
                  <el-radio-button value="model">模型基準(100萬)</el-radio-button>
                </el-radio-group>

                <span class="account-brief">{{ accountBrief }}</span>
              </div>

              <div class="ctrl-right">
                <el-button size="small" @click="selectMainTab('agent')">🤖 AI 研究 →</el-button>
                <el-button
                  size="small"
                  type="success"
                  plain
                  :disabled="loading || !canExport"
                  :title="canExport ? '下載目前表格，另附條件、摘要與組合未通過原因' : '目前檢視沒有資料，可以切到「全部候選」'"
                  @click="downloadXlsx"
                >
                  ⬇ 下載 Excel
                </el-button>
                <el-button type="primary" size="small" :loading="loading" @click="load({ force: true })">
                  {{ recalculating ? '重新掃描中…' : '重新計算' }}
                </el-button>
                <span v-if="result.calculation?.forced" class="muted small">
                  {{ new Date(result.calculation.completed_at).toLocaleTimeString('zh-TW', { hour12: false }) }} 已更新
                </span>
              </div>
            </div>

            <!-- Row 2：模式/主買點下拉 + 4 顆最常用捷徑 + 3 顆可展開設定抽屜 -->
            <div class="ctrl-row ctrl-divider">
              <div class="ctrl-left">
                <el-select v-model="form.mode" size="small" style="width: 148px" aria-label="決策模式">
                  <el-option label="趨勢持有（實驗）" value="trend_hold" />
                  <el-option label="動能模式" value="momentum" />
                  <el-option label="原始規則（已停用）" value="classic" />
                </el-select>

                <el-select v-if="isMomentum" v-model="form.gate" size="small" style="width: 175px" aria-label="主買點">
                  <el-option
                    v-for="g in GATES"
                    :key="g.value"
                    :label="`${g.label}${g.value === 'w_bottom' ? '（停用）' : ''}`"
                    :value="g.value"
                  />
                </el-select>

                <div v-if="isMomentum" class="quick-presets">
                  <el-button
                    v-for="preset in QUICK_PRESETS"
                    :key="preset.label"
                    size="small"
                    :type="isPresetActive(preset) ? 'primary' : ''"
                    :plain="!isPresetActive(preset)"
                    :aria-pressed="isPresetActive(preset)"
                    :loading="loading && isPresetActive(preset)"
                    @click="applyCombination(preset)"
                  >
                    {{ preset.shortLabel || preset.label }}
                  </el-button>
                </div>
              </div>

              <div class="ctrl-right">
                <el-button
                  size="small"
                  :type="openDrawer === 'themes' || activeFilterSummary.themeCount ? 'primary' : ''"
                  :plain="openDrawer !== 'themes'"
                  @click="toggleDrawer('themes')"
                >
                  🏷 熱門族群<template v-if="activeFilterSummary.themeCount"> ({{ activeFilterSummary.themeCount }})</template>
                  {{ openDrawer === 'themes' ? '▴' : '▾' }}
                </el-button>
                <el-button
                  size="small"
                  :type="openDrawer === 'combo' || activeFilterSummary.comboFundCount ? 'primary' : ''"
                  :plain="openDrawer !== 'combo'"
                  @click="toggleDrawer('combo')"
                >
                  ⚙ 組合與基本面<template v-if="activeFilterSummary.comboFundCount"> ({{ activeFilterSummary.comboFundCount }})</template>
                  {{ openDrawer === 'combo' ? '▴' : '▾' }}
                </el-button>
                <el-button
                  size="small"
                  :type="openDrawer === 'risk' ? 'primary' : ''"
                  :plain="openDrawer !== 'risk'"
                  @click="toggleDrawer('risk')"
                >
                  💼 帳戶與風控 {{ openDrawer === 'risk' ? '▴' : '▾' }}
                </el-button>
              </div>
            </div>

            <!-- 已套用篩選條件 Tag 條 + 強哥定義快捷鈕 -->
            <div class="active-chips-row">
              <div class="chips-left">
                <span class="muted small">{{ isMomentum ? gateInfo.short : '把突破與裸 K 合併成一張可執行清單' }}</span>
                <template v-if="activeFilterSummary.chips.length">
                  <span class="muted small">｜</span>
                  <el-tag
                    v-for="chip in activeFilterSummary.chips"
                    :key="chip.key"
                    :type="chip.type"
                    effect="plain"
                    size="small"
                    closable
                    @close="removeFilterChip(chip)"
                  >
                    {{ chip.label }}
                  </el-tag>
                </template>
              </div>
              <el-button v-if="linConfig" link type="primary" size="small" @click="showLinGuide = !showLinGuide">
                {{ showLinGuide ? '收起強哥條件定義 ▴' : '強哥條件定義 ⓘ' }}
              </el-button>
            </div>

            <!-- 抽屜 A：熱門族群篩選（延遲載入，原 DecisionThemeFilter 不動） -->
            <div v-if="openedDrawers.has('themes')" v-show="openDrawer === 'themes'" class="drawer-body">
              <DecisionThemeFilter v-model="form.theme_codes" :as-of="result.as_of" />
            </div>

            <!-- 抽屜 B：組合篩選 + 全部預設組合 + 排序與基本面 -->
            <div v-show="openDrawer === 'combo'" class="drawer-body">
              <div v-if="isMomentum" class="combination-controls">
                <div class="combination-heading">
                  <b>組合篩選</b>
                  <el-radio-group v-model="form.combine_logic" size="small" aria-label="加強條件組合方式">
                    <el-radio-button value="all">全部符合（較嚴格）</el-radio-button>
                    <el-radio-button value="any">任一符合</el-radio-button>
                  </el-radio-group>
                  <el-button
                    size="small"
                    :plain="!!form.combine.length"
                    :type="!form.combine.length ? 'primary' : ''"
                    @click="form.combine = []"
                  >
                    單一策略
                  </el-button>
                </div>
                <el-checkbox-group v-model="form.combine" class="combination-checkboxes" aria-label="加強條件（可複選）">
                  <el-checkbox v-for="c in combinationOptions" :key="c.value" :value="c.value">{{ c.label }}</el-checkbox>
                </el-checkbox-group>
                <p class="muted small">主力成本為每日前 15 大分點買賣超差額的 FIFO 試算，按當日成交均價入帳。至少連續 20 日且仍有模擬部位才有估值。突破需昨日收盤在成本線下方或持平、今日收盤在上方。成本條件不必匯入分點 CSV。</p>
                <BrokerFlowPanel @updated="load()" />
                <p class="muted small">免費籌碼條件可搭配全部符合／任一符合。5日餘額變化比較今日與5個交易日前，需6日完整資料。大戶增散戶減比較近4期千張比例與5張以下持股級距戶數（不等於所有散戶）。有效量＝成交股數－當沖成交股數，與前20日有效量均值比較，僅為量能指標。缺漏不通過，新增條件尚待回測。</p>
                <div class="theme-shortcuts">
                  <span class="muted small">全部預設組合：</span>
                  <el-button
                    v-for="preset in COMBINATION_PRESETS"
                    :key="preset.label"
                    size="small"
                    :type="isPresetActive(preset) ? 'primary' : ''"
                    :plain="!isPresetActive(preset)"
                    :aria-pressed="isPresetActive(preset)"
                    :loading="loading && isPresetActive(preset)"
                    @click="applyCombination(preset)"
                  >
                    {{ preset.label }}
                  </el-button>
                </div>
                <div class="muted small">
                  主買點必須可執行，再檢查勾選的加強條件；預設全部符合。週線結構只認已收完且有效的突破。籌碼集中比較最新與四期前比例，需五期完整週資料。
                </div>
              </div>

              <div class="filters secondary">
                <template v-if="isMomentum">
                  <label>候選排序</label>
                  <el-select v-model="form.ranking" size="small" aria-label="候選排序" style="width: 210px">
                    <el-option v-for="(label, value) in RANKINGS" :key="value" :label="label" :value="value" />
                  </el-select>
                </template>
                <label>流動性</label>
                <el-select v-model="form.min_amt" size="small" style="width: 135px">
                  <el-option label="均額 2千萬+" :value="20000000" />
                  <el-option label="均額 5千萬+" :value="50000000" />
                  <el-option label="均額 1億+" :value="100000000" />
                </el-select>
                <label>單季 EPS ≥</label>
                <el-input-number v-model="form.eps_min" size="small" :step="0.5" :precision="2" controls-position="right" style="width: 112px" />
                <label>營收 YoY ≥</label>
                <el-input-number v-model="form.revenue_yoy_min" size="small" :step="5" :precision="1" controls-position="right" style="width: 108px" />
                <span class="unit">%</span>
                <label>毛利率季增 ≥</label>
                <el-input-number v-model="form.gross_margin_chg_min" size="small" :step="0.5" :precision="1" controls-position="right" style="width: 108px" />
                <span class="unit">百分點</span>
                <label>突破觀察</label>
                <el-select v-model="form.recent" size="small" style="width: 100px">
                  <el-option label="近 3 日" :value="3" />
                  <el-option label="近 2 週" :value="10" />
                </el-select>
              </div>
            </div>

            <!-- 抽屜 C：帳戶與風控參數 -->
            <div v-show="openDrawer === 'risk'" class="drawer-body">
              <div class="filters">
                <label>帳戶淨值</label>
                <el-input-number v-model="form.capital" size="small" :disabled="form.account_kind === 'model'" :min="10000" :step="100000" controls-position="right" />
                <label>可用現金</label>
                <el-input-number v-model="form.available_capital" size="small" :disabled="form.account_kind === 'model'" :min="0" :step="100000" controls-position="right" />
                <label>每檔風險</label>
                <el-input-number v-model="form.risk_per_trade_pct" size="small" :disabled="form.account_kind === 'model'" :min="0.1" :max="5" :step="0.1" :precision="2" controls-position="right" style="width: 112px" />
                <span class="unit">%</span>
                <label>最多新倉</label>
                <el-input-number v-model="form.max_new_positions" size="small" :disabled="form.account_kind === 'model'" :min="1" :max="10" controls-position="right" style="width: 96px" />
                <label>總持股上限</label>
                <el-input-number v-model="form.max_total_positions" size="small" :disabled="form.account_kind === 'model'" :min="1" :max="50" controls-position="right" style="width: 96px" />
                <label>總停損風險</label>
                <el-input-number v-model="form.max_total_risk_pct" size="small" :disabled="form.account_kind === 'model'" :min="0.1" :max="20" :step="0.5" controls-position="right" style="width: 100px" />
                <span class="unit">%</span>
                <label>同產業上限</label>
                <el-input-number v-model="form.max_industry_positions" size="small" :disabled="form.account_kind === 'model'" :min="1" :max="10" controls-position="right" style="width: 96px" />
                <label>單檔資金上限</label>
                <el-input-number v-model="form.max_position_pct" size="small" :disabled="form.account_kind === 'model'" :min="5" :max="100" :step="5" controls-position="right" style="width: 100px" />
                <span class="unit">%</span>
                <el-select v-model="form.lot_size" size="small" :disabled="form.account_kind === 'model'" style="width: 100px">
                  <el-option label="整張優先" :value="1000" />
                  <el-option label="可用零股" :value="1" />
                </el-select>
              </div>
              <p v-if="result.account_context" class="muted small" style="margin: 8px 0 0">
                {{ result.account_context.description }}。歷史由 nightly 保存，最近資料日 {{ result.tracking?.last_capture_date || '等待新版nightly' }}。
              </p>
            </div>
          </div>

          <!-- 關鍵安全與政策警示（僅異常／停用／額度用盡時顯示，不平白佔位） -->
          <el-alert
            v-if="result.strategy_policy"
            :title="`${result.strategy_policy.label}：${result.strategy_policy.reason}`"
            :type="result.strategy_policy.can_allocate ? 'warning' : 'error'"
            :closable="false"
            show-icon
          />
          <el-alert
            v-if="result.data_health && (!result.data_health.healthy || result.data_health.stale_prices)"
            :type="result.data_health.healthy ? 'info' : 'error'"
            :closable="false"
            show-icon
          >
            {{ result.data_health.reason || `已排除 ${result.data_health.stale_prices} 檔過期行情` }}
            <div v-for="row in result.data_health.coverage || []" :key="row.market">
              {{ row.market }} {{ row.count }} 檔／基準 {{ row.baseline || '—' }} 檔（{{ pct(row.ratio) }}）
            </div>
          </el-alert>
          <el-alert
            v-if="result.holdings?.items?.length && result.summary?.remaining_risk_budget === 0"
            type="warning"
            :closable="false"
            show-icon
            title="目前持股的停損風險已用盡總額度，暫停新增部位。帳戶淨值與可用現金請填入實際金額。"
          />
          <el-alert
            v-if="result.tracking?.capture_compatible === false"
            title="最近保存的是舊版本快照；本次為即時計算，等待下一次 nightly 保存新版基準。"
            type="info"
            :closable="false"
          />

          <!-- 啟用族群 / 組合 / 營收品質時的精簡範圍說明 -->
          <div v-if="themeFilter || combinationFilter || growthConfig" class="scope-boxes">
            <div v-if="themeFilter" class="scope-line">
              <b>目前族群：</b>
              <el-tag v-for="t in themeFilter.themes" :key="t.code" size="small" effect="plain">{{ themeName(t) }}</el-tag>
              <span class="muted small">成分 {{ themeFilter.member_count }} 檔（不重複）・以下統計與入選在所選族群內計算</span>
            </div>
            <div v-if="combinationFilter" class="combination-scope">
              <b>目前組合：{{ combinationFilter.primary_label }}＋加強條件（{{ combinationFilter.logic_label }}）</b>
              <span class="small">
                ｜主策略候選 {{ combinationFilter.candidate_count }} 檔 → 通過 {{ combinationFilter.matched_count }} 檔、未通過 {{ combinationFilter.excluded_count }} 檔。
              </span>
              <span v-if="combinationFilter.cost_available != null" class="small">
                其中 {{ combinationFilter.cost_available }} 檔有當日成本估值，缺值不通過成本條件。
              </span>
              <span class="small muted">{{ combinationFilter.validation }}</span>
            </div>
            <div v-if="growthConfig" class="combination-scope">
              <b>營收成長品質（實驗）</b>
              <span class="small">｜{{ growthConfig.rule }}（{{ RANKINGS[growthConfig.ranking] }}）。</span>
              <details class="small">
                <summary>評分與資料說明</summary>
                <p>{{ growthConfig.timing }}。用近6期「當月營收／去年同月營收」的對數做線性回歸，觀察年增倍率的持續性；品質分＝近3月年增(0～40)＋正斜率 R²(0～30)＋年增加速(0～30)。</p>
              </details>
            </div>
          </div>

          <!-- 2. 6 張緊湊互動摘要卡 -->
          <div class="summary-grid" :class="{ six: isMomentum }">
            <button type="button" class="summary-card selected" :class="{ active: view === 'selected' }" @click="view = 'selected'">
              <span>本次入選</span><b>{{ result.summary?.selected ?? 0 }}</b>
            </button>
            <button type="button" class="summary-card ready" :class="{ active: view === 'ready' }" @click="view = 'ready'">
              <span>可執行候選</span><b>{{ result.summary?.ready ?? 0 }}</b>
            </button>
            <button v-if="isMomentum" type="button" class="summary-card momentum" :class="{ active: view === 'momentum' }" @click="view = 'momentum'">
              <span>通過動能篩選</span><b>{{ result.summary?.ready_momentum ?? 0 }}</b>
            </button>
            <button type="button" class="summary-card consensus" :class="{ active: view === 'consensus' }" @click="view = 'consensus'">
              <span>雙策略共識</span><b>{{ result.summary?.consensus ?? 0 }}</b>
            </button>
            <button type="button" class="summary-card" :class="{ active: view === 'all' }" @click="view = 'all'">
              <span>全部候選</span><b>{{ result.total ?? result.count ?? 0 }}</b>
            </button>
            <div class="summary-card meta">
              <span>剩餘可用資金</span><b class="money">{{ money(result.summary?.remaining_capital) }}</b>
            </div>
          </div>

          <!-- 3. 檢視篩選列 + 欄位密度切換 -->
          <div ref="listHead" class="list-head">
            <div class="list-actions">
              <el-radio-group v-model="view" size="small">
                <el-radio-button value="selected">本次入選</el-radio-button>
                <el-radio-button value="ready">全部可執行</el-radio-button>
                <el-radio-button v-if="isMomentum" value="momentum">通過動能</el-radio-button>
                <el-radio-button value="consensus">雙策略共識</el-radio-button>
                <el-radio-button value="waiting">等待確認</el-radio-button>
                <el-radio-button value="watch">觀察</el-radio-button>
                <el-radio-button v-if="linConfig" value="observation">提前觀察（{{ observationCount }}）</el-radio-button>
                <el-radio-button v-if="linConfig" value="support_recovery">量縮收復支撐（{{ supportObservationCount }}）</el-radio-button>
                <el-radio-button v-if="linConfig" value="pullback_shadow">縮量長下影（{{ shadowObservationCount }}）</el-radio-button>
                <el-radio-button value="all">全部候選</el-radio-button>
              </el-radio-group>
            </div>

            <div class="list-right">
              <el-radio-group v-model="tableDensity" size="small" aria-label="欄位密度">
                <el-radio-button value="compact">精簡核心欄</el-radio-button>
                <el-radio-button value="full">完整全部欄</el-radio-button>
              </el-radio-group>
              <span class="muted small">
                顯示 {{ shown.length }} 檔
                <template v-if="result.total > result.count">（共 {{ result.total }} 檔，載入前 {{ result.count }} 檔）</template>
              </span>
            </div>
          </div>

          <!-- 強哥提前觀察情境說明 & 按需展開的強哥條件定義 -->
          <el-alert
            v-if="view === 'support_recovery' && linConfig"
            type="info"
            :closable="false"
            show-icon
            :title="`量縮收復支撐｜提前觀察 ${supportObservationCount} 檔`"
          >
            上影線測壓後，量縮回檔並收復前五日支撐；需 RS≥70、站上往上的20日線、最新單季EPS&gt;0。僅列提前觀察，尚未確認買點、不配置部位。
          </el-alert>
          <el-alert
            v-if="view === 'pullback_shadow' && linConfig"
            type="info"
            :closable="false"
            show-icon
            :title="`強漲回檔・縮量長下影｜提前觀察 ${shadowObservationCount} 檔`"
          >
            當日先等待，僅下一交易日收紅並收過訊號高點才標示隔日轉強；訊號高低點固定，最多追蹤 3 個交易日。轉強仍屬提前觀察，不配置部位。
          </el-alert>
          <el-alert v-if="linConfig" type="warning" :closable="false" show-icon :title="LIN_RECORD" style="margin-bottom: 12px">
            {{ LIN_RECORD_NOTE }}<router-link to="/lin-overview">看研究總整理</router-link>
          </el-alert>
          <LinBojinGuide v-if="linConfig && showLinGuide" :config="linConfig" />

          <!-- 4. 決策主表格（直接出現在第一屏！） -->
          <el-table
            v-loading="loading"
            :data="shown"
            stripe
            border
            size="small"
            :empty-text="emptyText"
            style="cursor: pointer"
            @row-click="(row) => router.push(`/stock/${row.stock_id}`)"
          >
            <el-table-column label="決策" width="94" fixed>
              <template #default="{ row }">
                <el-tag v-if="row.selected" type="success" effect="dark" size="small">本次入選</el-tag>
                <el-tag v-else :type="stateMeta[row.state]?.type" effect="plain" size="small">{{ stateMeta[row.state]?.label }}</el-tag>
                <div v-if="row.held" class="held">目前持有</div>
              </template>
            </el-table-column>

            <el-table-column label="股票" width="150" fixed>
              <template #default="{ row }">
                <b>{{ row.stock_id }} {{ row.name }}</b>
                <div v-if="row.trading_restrictions?.status === 'disposal'">
                  <el-tooltip :content="row.trading_restrictions.records.map((x) => x.period + ' ' + x.details).join('；')">
                    <el-tag type="warning" size="small">處置期間・核對撮合</el-tag>
                  </el-tooltip>
                </div>
                <div v-if="displayThemes(row).length" class="stock-themes">
                  <el-tag
                    v-for="t in displayThemes(row).slice(0, 2)"
                    :key="t.code"
                    size="small"
                    type="info"
                    effect="plain"
                    :title="t.full_name || t.name"
                  >
                    {{ t.name }}
                  </el-tag>
                  <el-tooltip v-if="displayThemes(row).length > 2" :content="displayThemeText(row)" placement="top">
                    <el-tag size="small" type="info" effect="plain">+{{ displayThemes(row).length - 2 }}</el-tag>
                  </el-tooltip>
                </div>
                <div v-else class="muted small">族群待補</div>
                <div class="small">收 {{ num(row.close, 2) }}・RS {{ num(row.rs_rating, 0) }}</div>
                <div class="gate-tags">
                  <el-tag v-if="row.trend_template" size="small" type="danger" effect="plain">趨勢模板</el-tag>
                  <el-tag v-if="row.breakout_ready" size="small" type="warning" effect="plain">突破可執行</el-tag>
                </div>
                <div v-if="isMomentum && !row.momentum_ok" class="muted small">{{ gateMiss(row) }}</div>
              </template>
            </el-table-column>

            <el-table-column v-if="themeFilter" label="篩選命中族群" min-width="165">
              <template #default="{ row }">
                <div class="gate-tags">
                  <el-tag v-for="t in row.themes || []" :key="t.code" size="small" effect="plain">{{ themeName(t) }}</el-tag>
                </div>
              </template>
            </el-table-column>

            <el-table-column label="決策分" width="88" align="center" sortable prop="decision_score">
              <template #default="{ row }">
                <div class="big-score">{{ num(row.decision_score, 1) }}</div>
                <div v-if="row.calibration_adjustment" class="small" :class="row.calibration_adjustment > 0 ? 'up' : 'down'">
                  校準 {{ row.calibration_adjustment > 0 ? '+' : '' }}{{ row.calibration_adjustment }}
                </div>
              </template>
            </el-table-column>

            <el-table-column label="策略共識" min-width="180">
              <template #default="{ row }">
                <div v-for="st in row.strategies" :key="st.key" class="strategy-line">
                  <el-tag :type="strategyType(st.key)" size="small" effect="plain" :title="st.label">{{ st.label.replace('（實驗）', '') }}</el-tag>
                  <b>{{ num(st.score, 1) }}</b>
                  <span>{{ st.pattern_name }}</span>
                </div>
                <div v-if="row.consensus_count > 1" class="consensus-text">+{{ row.consensus_bonus }} 分共識</div>
              </template>
            </el-table-column>

            <el-table-column v-if="linConfig" label="強哥條件檢查" min-width="255">
              <template #default="{ row }">
                <b>{{ linInfo(row).setup_label || '尚無此買點' }}</b>
                <div v-if="isLinObservation(row)" class="small observation-note">
                  <div v-for="observed in linObservations(row)" :key="observed.type">
                    <el-tag size="small" type="warning" effect="plain">{{ observed.label }}・尚未確認買點</el-tag>
                    <template v-if="observed.type === 'support_recovery'">
                      <div>收復支撐 {{ num(observed.support, 2) }}・訊號 {{ observed.signal_date }}・追蹤第 {{ observed.age_days }} 日</div>
                      <div>上影測壓 {{ observed.test_date }}・高點 {{ num(observed.test_high, 2) }}</div>
                      <div>訊號高／低 {{ num(observed.signal_high, 2) }}／{{ num(observed.signal_low, 2) }}・訊號量比 {{ num(observed.volume_ratio, 2) }}</div>
                      <div>{{ observed.confirmation }}</div>
                      <div class="muted">{{ observed.volume_note }}</div>
                    </template>
                    <template v-else-if="observed.type === 'pullback_shadow'">
                      <div>{{ observed.turned ? '隔日轉強觀察' : '等待隔日轉強' }}・訊號 {{ observed.signal_date }}・追蹤第 {{ observed.age_days }} 日</div>
                      <div>前段漲幅 {{ pct(observed.gain20_pct, 2) }}・回檔 {{ pct(observed.pullback_pct, 2) }}・下影 {{ pct(observed.lower_shadow_pct, 2) }}</div>
                      <div>固定訊號高／低 {{ num(observed.signal_high, 2) }}／{{ num(observed.signal_low, 2) }}・量比 {{ num(observed.volume_ratio, 3) }}</div>
                      <div>{{ observed.confirmation }}</div>
                      <div class="muted">結構風險參考 {{ pct(observed.structure_risk_pct, 2) }}；{{ observed.volume_note }}</div>
                    </template>
                    <template v-else-if="observed.pressure_band">
                      <div>週壓力 {{ num(observed.pressure_band.low, 2) }}～{{ num(observed.pressure_band.high, 2) }}・{{ observed.pressure_band.touch_count }} 次測試</div>
                      <div>距壓力上緣 {{ pct(observed.extension_pct, 2) }}・觀察量比 {{ num(observed.volume_ratio, 2) }}；不配置部位</div>
                    </template>
                  </div>
                </div>
                <div v-else-if="linInfo(row).pressure_band" class="small">
                  週壓力 {{ num(linInfo(row).pressure_band.low, 2) }}～{{ num(linInfo(row).pressure_band.high, 2) }}・{{ linInfo(row).pressure_band.touch_count }} 次測試
                </div>
                <template v-if="linInfo(row).neckline != null">
                  <div class="small">{{ linInfo(row).pattern_name }}・頸線 {{ num(linInfo(row).neckline, 2) }}</div>
                  <div class="small">距頸線 {{ pct(linInfo(row).extension_pct, 2) }}・量比 {{ num(linInfo(row).volume_ratio, 2) }}</div>
                </template>
                <div v-if="linInfo(row).breakout_date" class="small muted">突破 {{ linInfo(row).breakout_date }}・第 {{ linInfo(row).age_days }} 個交易日</div>
                <div v-for="c in linInfo(row).checks || []" :key="c.label" class="small" :class="c.passed ? 'down' : 'muted'">
                  {{ c.passed ? '✓' : '待確認' }} {{ c.label }}（{{ c.reason }}）
                </div>
              </template>
            </el-table-column>

            <el-table-column v-if="combinationFilter" label="組合檢查" min-width="225">
              <template #default="{ row }">
                <div v-for="c in row.combination_checks || []" :key="`${c.role}-${c.code}`" class="combination-check">
                  <el-tag :type="c.passed ? 'success' : 'warning'" size="small" effect="plain" :title="c.reason">
                    {{ c.passed ? '✓' : '待確認' }} {{ c.label }}
                  </el-tag>
                  <div v-if="!c.passed" class="small muted">{{ c.reason }}</div>
                </div>
              </template>
            </el-table-column>

            <el-table-column v-if="growthConfig" label="營收品質" min-width="225">
              <template #default="{ row }">
                <b>{{ num(row.growth_quality?.score, 1) }} 分</b>
                <el-tag size="small" :type="row.growth_quality?.passed ? 'success' : 'info'" style="margin-left: 6px">
                  {{ row.growth_quality?.passed ? '品質通過' : '未通過' }}
                </el-tag>
                <div class="small">{{ row.growth_quality?.revenue_month?.slice(0, 7) || '無可用月份' }}・近3月年增 {{ pct(row.growth_quality?.yoy_3m, 2) }}</div>
                <div class="small">加速 {{ num(row.growth_quality?.acceleration_pp, 2) }} 百分點・R² {{ pct(row.growth_quality?.linearity_pct, 1) }}</div>
                <el-tooltip :content="growthText(row)" placement="top" trigger="click">
                  <el-button link size="small" @click.stop>檢查原因與低基期提醒</el-button>
                </el-tooltip>
              </template>
            </el-table-column>

            <el-table-column label="交易計畫" width="170">
              <template #default="{ row }">
                <template v-if="isLinPending(row)">
                  <div class="muted">提前觀察，尚未確認買點</div>
                  <div class="small muted">確認後再產生進場與停損計畫；目前不配置部位</div>
                </template>
                <template v-else-if="row.position_plan?.entry != null">
                  <div>{{ isBuyStop(row.position_plan) ? '觸發價' : '參考進場' }} {{ num(row.position_plan.entry, 2) }}</div>
                  <div v-if="row.position_plan.max_entry" class="small">
                    {{ isBuyStop(row.position_plan) ? '開盤上限' : '追價上限' }} {{ num(row.position_plan.max_entry, 2) }}
                  </div>
                  <div class="small muted">{{ row.position_plan.entry_rule }}</div>
                  <div>停損 <b class="down">{{ num(row.position_plan.stop, 2) }}</b></div>
                  <template v-if="row.position_plan.target != null">
                    <div>目標 <b class="up">{{ num(row.position_plan.target, 2) }}</b></div>
                    <div>R/R {{ num(row.position_plan.rr, 2) }}</div>
                  </template>
                  <div v-else class="small muted">不設目標・{{ row.position_plan.exit_rule }}</div>
                </template>
                <span v-else class="down">{{ row.position_plan?.reason }}</span>
              </template>
            </el-table-column>

            <el-table-column label="建議部位" width="175">
              <template #default="{ row }">
                <template v-if="row.position_plan?.valid">
                  <div><b>{{ money(row.position_plan.suggested_shares) }}</b> 股（{{ row.position_plan.order_mode }}）</div>
                  <div>約 {{ money(row.position_plan.position_value) }} 元・{{ pct(row.position_plan.capital_pct) }}</div>
                  <div class="small muted">停損風險 {{ money(row.position_plan.risk_amount) }} 元・{{ pct(row.position_plan.actual_risk_pct, 2) }}</div>
                </template>
                <span v-else-if="row.position_plan?.entry != null" class="down">{{ row.position_plan.reason }}</span>
              </template>
            </el-table-column>

            <!-- 以下 4 欄在切換「完整全部欄」時顯示，降低平時橫向捲動 -->
            <el-table-column v-if="tableDensity === 'full'" label="基本面確認" width="150">
              <template #default="{ row }">
                <div>單季 EPS {{ num(row.eps, 2) }}</div>
                <div>EPS YoY {{ pct(row.eps_yoy) }}</div>
                <div>營收 YoY {{ pct(row.rev_yoy) }}</div>
                <div>毛利季增 {{ pct(row.gross_margin_chg) }}</div>
              </template>
            </el-table-column>

            <el-table-column v-if="tableDensity === 'full' || form.combine.some(c => c.startsWith('main_cost_'))" label="主力成本（估）" min-width="155">
              <template #default="{ row }">
                <template v-if="row.main_cost?.cost">
                  <b style="color:#00857c">{{ num(row.main_cost.cost, 2) }} 元</b>
                  <div>收盤乖離 {{ pct(row.main_cost.gap_pct, 2) }}</div>
                  <div class="small muted">5 日前 {{ num(row.main_cost.prev5, 2) }} · 連續 {{ row.main_cost.days }} 日</div>
                </template>
                <span v-else class="small muted">{{ row.main_cost?.reason || '無估值' }}</span>
              </template>
            </el-table-column>
            <el-table-column v-if="tableDensity === 'full' || form.combine.some(c => c.startsWith('broker_'))" label="券商分點" min-width="200">
              <template #default="{row}">
                <template v-if="row.broker_flow">
                  <div>
                    <el-tag size="small" :type="row.broker_flow.source === 'nstock_top15' ? 'info' : 'primary'" effect="plain" style="margin-right:4px">
                      {{ row.broker_flow.source === 'nstock_top15' ? 'Top15' : '官方完整' }}
                    </el-tag>
                    <b>{{ row.broker_flow.trade_date !== result.as_of ? '舊資料' : ({accumulation:'吃貨跡象',distribution:'倒貨跡象',neutral:'中性',top15_only:'隔日沖檢視'}[row.broker_flow.signal] || '—') }}</b>
                  </div>
                  <div class="small muted">資料日 {{ row.broker_flow.trade_date }}</div>
                  <div>Top15差額 {{ ((row.broker_flow.top15_net_shares || 0)/1000).toFixed(1) }} 張<template v-if="row.broker_flow.branch_diff != null"> · 家數差 {{ row.broker_flow.branch_diff }}</template></div>
                  <div v-if="row.broker_flow.daytrade_buy_pct != null || row.broker_flow.gov_bank_net_shares != null" class="small">
                    <span :style="{ color: (row.broker_flow.daytrade_buy_pct || 0) >= 10 ? '#EA4C4C' : '#606266', fontWeight: (row.broker_flow.daytrade_buy_pct || 0) >= 10 ? 700 : 400 }">
                      隔日沖 {{ Number(row.broker_flow.daytrade_buy_pct || 0).toFixed(1) }}%<template v-if="(row.broker_flow.daytrade_buy_pct || 0) >= 10">⚠️</template>
                    </span>
                    <template v-if="row.broker_flow.gov_bank_net_shares != null">
                      · 官股 {{ (row.broker_flow.gov_bank_net_shares/1000).toFixed(1) }}張
                    </template>
                  </div>
                  <a :href="row.broker_flow.source_url" target="_blank" rel="noopener" class="small">{{ row.broker_flow.source === 'nstock_top15' ? 'nStock排行' : '官方來源・人工匯入' }}</a>
                </template>
                <span v-else class="muted">缺分點資料，待匯入</span>
              </template>
            </el-table-column>

            <el-table-column v-if="tableDensity === 'full'" label="進場條件" min-width="290">
              <template #default="{ row }">
                <div v-for="c in row.entry_conditions || []" :key="c.strategy" class="cond">
                  <div class="cond-head">
                    <el-tag size="small" :type="strategyType(c.strategy)" effect="plain">{{ c.label }}</el-tag>
                    <span v-if="c.deadline" class="small muted">{{ c.deadline }}</span>
                  </div>
                  <div v-for="line in c.lines" :key="line" class="small cond-line">• {{ line }}</div>
                </div>
              </template>
            </el-table-column>

            <el-table-column v-if="tableDensity === 'full'" label="取捨理由" min-width="210">
              <template #default="{ row }">
                <span :class="row.selected ? 'up' : 'muted'">{{ row.selection_reason }}</span>
              </template>
            </el-table-column>

            <el-table-column v-if="tableDensity === 'full'" label="歷史依據" min-width="235">
              <template #default="{ row }">
                <div>{{ historicalText(row) }}</div>
                <div v-if="row.calibration" class="muted small">
                  {{ row.calibration.signal_days }} 個訊號日・{{ row.calibration.stock_count }} 檔・正報酬率 95% 區間 {{ positiveInterval(row.calibration) }}
                </div>
                <div v-else-if="combinationFilter || growthConfig || linConfig" class="muted small">單一策略的校準與績效不適用此實驗</div>
                <div v-else class="muted small">型態先驗與分數校準分開呈現</div>
              </template>
            </el-table-column>
          </el-table>

          <!-- 5. 底部精簡風險提示 + 折疊區（未通過加強條件 / 分數校準與持股限制） -->
          <div class="risk-footer">
            <span>
              ⚠ 入選代表通過目前規則與資金限制，不是自動買進指令；持股未換算停損或觸及停損買批暫以市值 8% 估計。
              <template v-if="result.validation?.message">{{ result.validation.message }}</template>
            </span>
            <el-button link type="primary" size="small" @click="openResearchTab(growthConfig ? 'growth' : 'strategy')">
              查看{{ growthConfig ? '營收品質研究' : '策略研究' }} →
            </el-button>
          </div>

          <el-collapse v-if="combinationFilter?.excluded_count" class="bottom-collapse">
            <el-collapse-item name="combination-exclusions">
              <template #title><b>未通過加強條件（{{ combinationFilter.excluded_count }} 檔）</b></template>
              <div class="small muted" style="margin-bottom: 6px">
                列出主策略候選未通過組合的原因，最多顯示 100 檔；這些股票不納入本次入選與部位配置。
              </div>
              <el-table :data="combinationExcluded" border size="small">
                <el-table-column label="股票" width="170"><template #default="{ row }">{{ row.stock_id }} {{ row.name }}</template></el-table-column>
                <el-table-column label="RS" width="70"><template #default="{ row }">{{ num(row.rs_rating, 0) }}</template></el-table-column>
                <el-table-column label="條件檢查與原因" min-width="400">
                  <template #default="{ row }">
                    <div v-for="c in row.combination_checks" :key="`${c.role}-${c.code}`" class="combination-check">
                      <el-tag :type="c.passed ? 'success' : 'warning'" size="small" effect="plain">{{ c.passed ? '✓' : '未通過' }} {{ c.label }}</el-tag>
                      <span class="small muted"> {{ c.reason }}</span>
                    </div>
                  </template>
                </el-table-column>
              </el-table>
            </el-collapse-item>
          </el-collapse>

          <el-collapse class="bottom-collapse">
            <el-collapse-item name="calibration">
              <template #title><b>分數校準明細與目前持股限制</b></template>
              <el-alert type="info" :closable="false" class="notice">
                盤後訊號採隔日開盤（支撐轉強、W 底測右底是隔日盤中漲到觸發價才買），扣 0.6% 來回成本與每邊 0.1% 滑價。
                只統計本版已度過持有期限且已結算的訊號。正報酬率區間以連續訊號日分塊抽樣，至少累積四塊才顯示。
              </el-alert>
              <el-table
                :data="result.calibration || []"
                size="small"
                border
                :empty-text="combinationFilter ? '此組合尚無專屬校準' : '目前版本尚無已成熟的分數校準樣本'"
              >
                <el-table-column label="策略" width="100"><template #default="{ row }">{{ calibrationName(row.strategy) }}</template></el-table-column>
                <el-table-column prop="score_bucket" label="分數區間" width="100" />
                <el-table-column prop="n" label="已結算筆數" width="100" />
                <el-table-column prop="signal_days" label="訊號日數" width="90" />
                <el-table-column prop="stock_count" label="股票數" width="80" />
                <el-table-column label="先到目標" width="110"><template #default="{ row }">{{ pct(row.target_hit_rate) }}</template></el-table-column>
                <el-table-column label="正報酬率" width="100"><template #default="{ row }">{{ pct(row.positive_rate) }}</template></el-table-column>
                <el-table-column label="正報酬率 95% 區間" width="160"><template #default="{ row }">{{ positiveInterval(row) }}</template></el-table-column>
                <el-table-column label="平均 R" width="100"><template #default="{ row }">{{ num(row.avg_r, 2) }}R</template></el-table-column>
                <el-table-column label="規則版本" width="100">
                  <template #default="{ row }"><span :title="row.fingerprint">{{ row.fingerprint?.slice(0, 10) || '—' }}</span></template>
                </el-table-column>
                <el-table-column label="觀察期間"><template #default="{ row }">{{ row.first_date }}～{{ row.last_date }}</template></el-table-column>
              </el-table>

              <div class="holdings-line">
                <b>交易帳未平倉</b>
                <template v-if="result.holdings_auth_required">
                  <span class="muted">未登入：以空手計算公開訊號，</span>
                  <el-button link type="primary" @click="goLoginForHoldings">🔒 登入以載入個人持股</el-button>
                </template>
                <span v-else-if="!result.holdings?.items?.length" class="muted">目前沒有持股，產業上限從零開始。</span>
                <template v-else>
                  <span>持股風險合計 {{ money(result.holdings.risk_amount) }} 元</span>
                  <el-button link type="primary" @click="selectMainTab('strategy-lab')">管理停損履歷</el-button>
                </template>
                <el-tag v-for="(n, industry) in (result.holdings?.industry_counts || {})" :key="industry" size="small" effect="plain">
                  {{ industry }} {{ n }} 檔
                </el-tag>
              </div>
              <el-table v-if="result.holdings?.items?.length" :data="result.holdings.items" row-key="stock_id" size="small">
                <el-table-column type="expand">
                  <template #default="{ row }">
                    <el-table :data="row.risk_lots || []" size="small" empty-text="此快照尚無買批風險明細">
                      <el-table-column prop="buy_trade_id" label="買進交易編號" width="110" />
                      <el-table-column prop="shares" label="剩餘股數" width="90" />
                      <el-table-column prop="strategy" label="策略" width="105" />
                      <el-table-column prop="version" label="策略版本" min-width="140" show-overflow-tooltip />
                      <el-table-column label="換算後停損" width="110"><template #default="{ row: lot }">{{ num(lot.stop, 2) }}</template></el-table-column>
                      <el-table-column label="停損風險" width="110"><template #default="{ row: lot }">{{ money(lot.risk_amount) }}</template></el-table-column>
                      <el-table-column label="計算方式" min-width="130">
                        <template #default="{ row: lot }">
                          {{ lot.risk_status === 'stop' ? '依停損' : lot.risk_status === 'breached' ? '觸及停損，暫估' : '暫估' }}
                        </template>
                      </el-table-column>
                    </el-table>
                  </template>
                </el-table-column>
                <el-table-column prop="stock_id" label="股票" width="90" />
                <el-table-column prop="name" label="名稱" min-width="100" />
                <el-table-column prop="shares" label="股數" width="90" />
                <el-table-column prop="price_date" label="行情日" width="120" />
                <el-table-column label="停損風險" min-width="130">
                  <template #default="{ row }">
                    {{ money(row.risk_amount) }}
                    <el-tag v-if="row.risk_estimated" size="small" type="warning">含估算</el-tag>
                  </template>
                </el-table-column>
              </el-table>
            </el-collapse-item>
          </el-collapse>

          <div class="method">{{ result.method }}｜模型 {{ result.settings?.model_version || '—' }}</div>
        </div>

        <!-- ==================== TAB 2：AI 盤後研究 ==================== -->
        <div v-if="visitedTabs.has('agent')" v-show="activeTab === 'agent'" role="tabpanel" class="tab-panel">
          <AgentResearchPanel />
        </div>

        <!-- ==================== TAB 3：決策追蹤／歷史 ==================== -->
        <div v-if="visitedTabs.has('history')" v-show="activeTab === 'history'" role="tabpanel" class="tab-panel">
          <DecisionSnapshotPanel :mode="form.mode" :gate="form.gate" />
          <el-alert title="以下為共用訊號追蹤；新版以前的個人配置與模型結果尚未分離，請勿當成固定帳戶績效。" type="info" :closable="false" />
          <el-alert v-if="combinationFilter || growthConfig" type="info" :closable="false">
            以下是單一主策略的歷史，不包含目前的組合篩選或營收排序；實驗查詢不覆寫這些紀錄。
          </el-alert>
          <DecisionHistoryPanel :mode="form.mode" :gate="form.gate" />
        </div>

        <!-- ==================== TAB 4：驗證與交易履歷 ==================== -->
        <div v-if="visitedTabs.has('strategy-lab')" v-show="activeTab === 'strategy-lab'" role="tabpanel" class="tab-panel">
          <StrategyLabPanel @journal-saved="load()" />
        </div>

        <!-- ==================== TAB 5：量化研究（原 3 研究分頁整合） ==================== -->
        <div v-if="visitedTabs.has('research')" v-show="activeTab === 'research'" role="tabpanel" class="tab-panel">
          <div class="research-sub-bar">
            <el-radio-group :model-value="researchSub" size="small" @update:model-value="selectResearchSub">
              <el-radio-button value="strategy">策略研究與滾動驗證</el-radio-button>
              <el-radio-button value="growth">營收品質研究</el-radio-button>
              <el-radio-button value="factor">因子增量研究</el-radio-button>
            </el-radio-group>
          </div>

          <div v-if="visitedResearch.has('strategy')" v-show="researchSub === 'strategy'" class="tab-panel">
            <WalkForwardPanel />
            <el-alert v-if="combinationFilter || growthConfig || linConfig" type="info" :closable="false">
              以下是另行產生的歷史研究，需確認是否包含目前的規則版本；額外族群、籌碼交集尚未完成驗證。<template v-if="linConfig">強哥圖卡研究版{{ LIN_RECORD }}。{{ LIN_RECORD_NOTE }}</template>
            </el-alert>
            <DecisionResearchPanel :key="form.lot_size" :lot-size="form.lot_size" />
          </div>

          <div v-if="visitedResearch.has('growth')" v-show="researchSub === 'growth'" class="tab-panel">
            <GrowthResearchPanel />
          </div>

          <div v-if="visitedResearch.has('factor')" v-show="researchSub === 'factor'" class="tab-panel">
            <FactorResearchPanel />
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.decision-center {
  max-width: 1900px;
  margin: 0 auto;
}

.decision-workspace {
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

.tab-bar-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.workspace-body {
  padding: 14px 16px;
}

.tab-panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

/* ==================== 精簡控制列與抽屜 ==================== */
.control-box {
  background: var(--el-fill-color-lighter);
  border: 1px solid var(--el-border-color-light);
  border-radius: 8px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.ctrl-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px 12px;
  flex-wrap: wrap;
}

.ctrl-divider {
  padding-top: 8px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.ctrl-left,
.ctrl-right,
.quick-presets {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.quick-presets :deep(.el-button + .el-button) {
  margin-left: 0;
}

.market-pill {
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.account-brief {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  font-variant-numeric: tabular-nums;
}

.active-chips-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.chips-left {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.drawer-body {
  padding-top: 8px;
  border-top: 1px dashed var(--el-border-color);
}

.drawer-body :deep(.theme-filter) {
  border-top: 0;
  margin-top: 0;
  padding-top: 0;
}

.combination-controls {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.combination-heading {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 13px;
}

.combination-checkboxes {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 16px;
}

.combination-checkboxes :deep(.el-checkbox) {
  margin-right: 0;
}

.theme-shortcuts {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.theme-shortcuts :deep(.el-button + .el-button) {
  margin-left: 0;
}

.filters {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.filters.secondary {
  border-top: 1px solid var(--el-border-color-lighter);
  padding-top: 10px;
  margin-top: 10px;
}

.filters label {
  color: var(--el-text-color-regular);
  font-size: 12px;
  font-weight: 600;
}

.unit {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  margin-left: -4px;
}

/* ==================== 範圍提示與摘要卡 ==================== */
.scope-boxes {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.scope-line {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  font-size: 13px;
}

.combination-scope {
  border: 1px solid #d9ecff;
  background: #f5faff;
  padding: 8px 12px;
  border-radius: 6px;
  line-height: 1.7;
  font-size: 13px;
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(120px, 1fr));
  gap: 8px;
}

.summary-grid.six {
  grid-template-columns: repeat(6, minmax(118px, 1fr));
}

.summary-card {
  appearance: none;
  text-align: left;
  background: var(--el-fill-color-lighter);
  border: 1px solid var(--el-border-color-light);
  border-left: 4px solid var(--el-border-color);
  border-radius: 8px;
  padding: 8px 12px;
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  cursor: pointer;
  font-variant-numeric: tabular-nums;
  transition: border-color 0.15s ease, box-shadow 0.15s ease, background-color 0.15s ease;
}

.summary-card span {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.summary-card b {
  font-size: 20px;
  color: var(--el-text-color-primary);
}

.summary-card b.money {
  font-size: 16px;
}

.summary-card.selected { border-left-color: #67c23a; }
.summary-card.ready { border-left-color: #409eff; }
.summary-card.momentum { border-left-color: #f56c6c; }
.summary-card.consensus { border-left-color: #e6a23c; }
.summary-card.meta { border-left-color: #606266; cursor: default; }

.summary-card.active {
  background: var(--el-bg-color);
  border-color: var(--el-color-primary);
  box-shadow: 0 0 0 1px var(--el-color-primary);
}

/* ==================== 表格上方檢視列與表內樣式 ==================== */
.list-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  scroll-margin-top: 80px;
}

.list-actions,
.list-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.muted { color: #909399; }
.small { font-size: 12px; }
.gate-tags { display: flex; gap: 4px; flex-wrap: wrap; }
.stock-themes { display: flex; gap: 4px; flex-wrap: wrap; margin: 3px 0; }
.stock-themes :deep(.el-tag) { max-width: 100%; min-width: 0; }
.stock-themes :deep(.el-tag__content) { overflow: hidden; text-overflow: ellipsis; }
.strategy-line { display: grid; grid-template-columns: minmax(70px, max-content) 36px 1fr; align-items: center; gap: 5px; margin: 2px 0; }
.consensus-text { color: #e6a23c; font-size: 12px; margin-top: 3px; }
.combination-check { margin: 3px 0; }
.cond + .cond { margin-top: 6px; }
.cond-head { display: flex; align-items: center; gap: 6px; margin-bottom: 2px; }
.cond-line { color: #606266; line-height: 1.5; }
.big-score { font-size: 19px; font-weight: 700; font-variant-numeric: tabular-nums; }
.held { color: #e6a23c; font-size: 11px; margin-top: 4px; }
.up { color: #EA4C4C; }
.down { color: #3F9E5A; }

/* ==================== 底部提示與折疊區 ==================== */
.risk-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  padding: 8px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-lighter);
  border: 1px solid var(--el-border-color-lighter);
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.bottom-collapse {
  border-radius: 6px;
}

.notice {
  margin-bottom: 10px;
}

.holdings-line {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 12px;
}

.method {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  text-align: right;
}

.research-sub-bar {
  display: flex;
  align-items: center;
  gap: 10px;
}

@media (max-width: 1100px) {
  .summary-grid,
  .summary-grid.six {
    grid-template-columns: repeat(2, 1fr);
  }
  .tab-bar-meta {
    display: none;
  }
}
</style>
