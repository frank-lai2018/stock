<script setup>
import { ref, computed, onMounted, onBeforeUnmount, nextTick } from 'vue'
import * as echarts from 'echarts'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import DataHealthPanel from '../components/DataHealthPanel.vue'
import {
  getMarketOverview, getMarketIndex, getMovers, getSectors, getMoneyflow,
  getMarketMargin, getDrawingAlerts, getThemeToday, getActiveEtfToday,
} from '../api'
import {
  UP_COLOR, DOWN_COLOR, isFiniteNum, trendColor,
  fmtYi, fmtYiSigned, fmtYiRawSigned, fmtPctSigned, fmtRatioPctSigned,
  fmtWanLot, fmtWanLotSigned, fmtLots, fmtLotsSigned,
  calcBreadthBar, summarizeIndexRange,
} from '../utils/homeSummary'

const route = useRoute()
const router = useRouter()

// 主分頁定義
const MAIN_TABS = [
  { key: 'hot', label: '今日熱點（族群＋主動ETF）' },
  { key: 'market', label: '指數與信用' },
  { key: 'movers', label: '強弱個股榜' },
  { key: 'sectors', label: '類股與資金流向' },
]
const initialTab = MAIN_TABS.some((t) => t.key === route.query.tab) ? String(route.query.tab) : 'hot'
const activeTab = ref(initialTab)
const visitedTabs = ref(new Set([initialTab]))

// 常駐總覽與警報狀態
const ov = ref(null)
const alerts = ref({ count: 0, as_of: null, items: [] })
const alertExpanded = ref(false)
const SIG = {
  break_down: { type: 'success', label: '跌破' },      // 綠＝偏空（台股慣例）
  break_up: { type: 'danger', label: '站上' },
  near: { type: 'warning', label: '接近' },
}

// Tab 1：今日熱點
const themeToday = ref(null)
const aetfToday = ref(null)
const hotLoading = ref(false)

// Tab 2：指數與信用
const idxSel = ref('TWSE')
const IDX_NAME = { TWSE: '加權指數', TPEx: '櫃買指數' }
const idxRows = ref([])
const idxLoading = ref(false)
const marginMarket = ref('ALL')
const marginRows = ref([])
const marginLoading = ref(false)
const marketLoaded = ref(false)
const chartEl = ref(null)
let chart = null
let resizeObserver = null

// Tab 3：強弱個股榜
const moverType = ref('gainers')
const movers = ref([])
const moversLoading = ref(false)
const moversLoaded = ref(false)

// Tab 4：類股與資金流向
const sectorMarket = ref('上市')
const sectors = ref([])
const flow = ref([])
const sectorsLoading = ref(false)
const sectorsLoaded = ref(false)

let disposed = false

// 衍生資料
const breadthBar = computed(() => calcBreadthBar(ov.value?.breadth))
const idxRange = computed(() => summarizeIndexRange(idxRows.value))
const latestMarginRow = computed(() => marginRows.value?.[0] || null)
const alertPreviewItems = computed(() => (alerts.value.items || []).slice(0, 4))
const hasThemeRows = computed(() => Boolean(themeToday.value?.rows?.length))
const hasAetfRows = computed(() => Boolean(aetfToday.value && (aetfToday.value.buys?.length || aetfToday.value.sells?.length)))

function go(id) { router.push(`/stock/${id}`) }
function openTheme(code, layer = 3) { router.push({ path: '/themes', query: { code, layer } }) }

function renderIndexChart() {
  if (!chartEl.value || !idxRows.value.length || !chartEl.value.clientWidth || !chartEl.value.clientHeight) return
  if (!chart) chart = echarts.init(chartEl.value)
  const rows = idxRows.value
  const rise = rows.length > 1 && +rows[rows.length - 1].close >= +rows[0].close
  const col = rise ? '234,76,76' : '63,158,90'
  chart.setOption({
    grid: { left: 64, right: 20, top: 20, bottom: 28 },
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', boundaryGap: false, data: rows.map((r) => String(r.trade_date).slice(0, 10)) },
    yAxis: { type: 'value', scale: true },
    series: [{
      name: IDX_NAME[idxSel.value] || idxSel.value,
      type: 'line',
      showSymbol: false,
      data: rows.map((r) => +r.close),
      lineStyle: { color: `rgb(${col})`, width: 2 },
      areaStyle: { color: `rgba(${col},0.09)` },
    }],
  }, true)
  chart.resize()
}

function observeChart() {
  if (typeof ResizeObserver === 'undefined' || !chartEl.value) return
  resizeObserver?.disconnect()
  resizeObserver = new ResizeObserver(onResize)
  resizeObserver.observe(chartEl.value)
}

function onResize() {
  if (!chartEl.value?.clientWidth || !chartEl.value?.clientHeight) return
  if (chart) chart.resize()
  else if (idxRows.value.length) renderIndexChart()
}

async function loadIndex() {
  idxLoading.value = true
  try {
    const rows = await getMarketIndex(120, idxSel.value)
    if (disposed) return
    idxRows.value = rows || []
    await nextTick()
    observeChart()
    renderIndexChart()
  } catch (e) {
    if (!disposed) ElMessage.error('載入指數走勢失敗：' + (e?.response?.data?.detail || e.message))
  } finally {
    if (!disposed) idxLoading.value = false
  }
}

async function loadMargin() {
  marginLoading.value = true
  try {
    const rows = await getMarketMargin(20, marginMarket.value)
    if (!disposed) marginRows.value = rows || []
  } catch (e) {
    if (!disposed) ElMessage.error('載入大盤信用交易失敗：' + (e?.response?.data?.detail || e.message))
  } finally {
    if (!disposed) marginLoading.value = false
  }
}

async function loadMovers() {
  moversLoading.value = true
  try {
    const rows = await getMovers(moverType.value, 15)
    if (!disposed) {
      movers.value = rows || []
      moversLoaded.value = true
    }
  } catch (e) {
    if (!disposed) ElMessage.error('載入個股排行失敗：' + (e?.response?.data?.detail || e.message))
  } finally {
    if (!disposed) moversLoading.value = false
  }
}

async function loadSectors() {
  sectorsLoading.value = true
  try {
    const [secRes, flowRes] = await Promise.all([
      getSectors(sectorMarket.value),
      getMoneyflow(sectorMarket.value),
    ])
    if (!disposed) {
      sectors.value = secRes || []
      flow.value = flowRes || []
      sectorsLoaded.value = true
    }
  } catch (e) {
    if (!disposed) ElMessage.error('載入類股與資金流向失敗：' + (e?.response?.data?.detail || e.message))
  } finally {
    if (!disposed) sectorsLoading.value = false
  }
}

async function ensureTabData(tab) {
  if (tab === 'market' && !marketLoaded.value) {
    marketLoaded.value = true
    await Promise.allSettled([loadIndex(), loadMargin()])
  } else if (tab === 'movers' && !moversLoaded.value) {
    await loadMovers()
  } else if (tab === 'sectors' && !sectorsLoaded.value) {
    await loadSectors()
  }
}

function selectMainTab(tab) {
  activeTab.value = tab
  visitedTabs.value.add(tab)
  ensureTabData(tab)
  nextTick(() => {
    if (tab === 'market') {
      observeChart()
      onResize()
    }
  })
}

async function jumpToIndex(indexId) {
  const changed = idxSel.value !== indexId
  idxSel.value = indexId
  activeTab.value = 'market'
  visitedTabs.value.add('market')
  if (!marketLoaded.value) {
    marketLoaded.value = true
    await Promise.allSettled([loadIndex(), loadMargin()])
  } else if (changed) {
    await loadIndex()
  } else {
    await nextTick()
    observeChart()
    onResize()
  }
}

onMounted(async () => {
  hotLoading.value = true
  const [ovRes, alertRes, themeRes, aetfRes] = await Promise.allSettled([
    getMarketOverview(),
    getDrawingAlerts(0.02),
    getThemeToday(10),
    getActiveEtfToday(5),
  ])
  if (disposed) return

  if (ovRes.status === 'fulfilled') {
    ov.value = ovRes.value
  } else {
    const e = ovRes.reason
    ElMessage.error('載入大盤概況失敗：' + (e?.response?.data?.detail || e?.message || '未知錯誤'))
  }
  if (alertRes.status === 'fulfilled' && alertRes.value) alerts.value = alertRes.value
  if (themeRes.status === 'fulfilled') themeToday.value = themeRes.value
  if (aetfRes.status === 'fulfilled') aetfToday.value = aetfRes.value
  hotLoading.value = false

  if (activeTab.value !== 'hot') {
    ensureTabData(activeTab.value)
  }
  window.addEventListener('resize', onResize)
})

onBeforeUnmount(() => {
  disposed = true
  resizeObserver?.disconnect()
  window.removeEventListener('resize', onResize)
  if (chart) chart.dispose()
})
</script>

<template>
  <div class="home-page">
    <!-- 1. 精簡資料健康狀態條（正常 1 行，異常自動展開） -->
    <DataHealthPanel />

    <!-- 2. 4 張常駐大盤總覽卡 -->
    <section class="overview-grid" aria-label="大盤總覽">
      <button type="button" class="ov-card clickable" @click="jumpToIndex('TWSE')">
        <div class="ov-head">
          <span>加權指數 TWSE</span>
          <span class="ov-date">資料日 {{ ov?.as_of || '—' }}</span>
        </div>
        <template v-if="ov?.taiex">
          <div class="ov-main">
            <b class="ov-num" :style="{ color: trendColor(ov.taiex.change) || undefined }">
              {{ ov.taiex.close.toFixed(2) }}
            </b>
            <span class="ov-delta" :style="{ color: trendColor(ov.taiex.change) || undefined }">
              {{ ov.taiex.change >= 0 ? '▲' : '▼' }}
              {{ ov.taiex.change != null ? Math.abs(ov.taiex.change).toFixed(2) : '—' }}
              ({{ fmtPctSigned(ov.taiex.pct) }})
            </span>
          </div>
        </template>
        <div v-else class="ov-main"><b class="ov-num">—</b></div>
        <span class="ov-hint">點卡看近 120 日走勢 →</span>
      </button>

      <button type="button" class="ov-card clickable" @click="jumpToIndex('TPEx')">
        <div class="ov-head">
          <span>櫃買指數 TPEx</span>
          <span class="ov-date">資料日 {{ ov?.tpex?.date || '—' }}</span>
        </div>
        <template v-if="ov?.tpex">
          <div class="ov-main">
            <b class="ov-num" :style="{ color: trendColor(ov.tpex.change) || undefined }">
              {{ ov.tpex.close.toFixed(2) }}
            </b>
            <span class="ov-delta" :style="{ color: trendColor(ov.tpex.change) || undefined }">
              {{ ov.tpex.change >= 0 ? '▲' : '▼' }}
              {{ ov.tpex.change != null ? Math.abs(ov.tpex.change).toFixed(2) : '—' }}
              ({{ fmtPctSigned(ov.tpex.pct) }})
            </span>
          </div>
        </template>
        <div v-else class="ov-main"><b class="ov-num">—</b></div>
        <span class="ov-hint">點卡看近 120 日走勢 →</span>
      </button>

      <div class="ov-card">
        <div class="ov-head">
          <span>市場廣度（漲跌家數）</span>
          <span class="ov-date">總成交值 <b>{{ fmtYi(ov?.total_amount) }}</b></span>
        </div>
        <div class="breadth-nums">
          <b :style="{ color: UP_COLOR }">▲ {{ ov?.breadth?.up ?? '—' }}</b>
          <span class="breadth-flat">平 {{ ov?.breadth?.flat ?? '—' }}</span>
          <b :style="{ color: DOWN_COLOR }">▼ {{ ov?.breadth?.down ?? '—' }}</b>
        </div>
        <div class="breadth-track" :title="`上漲 ${breadthBar.upPct}%｜平盤 ${breadthBar.flatPct}%｜下跌 ${breadthBar.downPct}%`">
          <div class="breadth-seg up-seg" :style="{ width: `${breadthBar.upPct}%` }" />
          <div class="breadth-seg flat-seg" :style="{ width: `${breadthBar.flatPct}%` }" />
          <div class="breadth-seg down-seg" :style="{ width: `${breadthBar.downPct}%` }" />
        </div>
      </div>

      <button type="button" class="ov-card clickable" @click="selectMainTab('market')">
        <div class="ov-head">
          <span>大盤融資餘額</span>
          <span class="ov-date">融資日 {{ ov?.margin?.date || '—' }}</span>
        </div>
        <template v-if="ov?.margin">
          <div class="ov-main">
            <b class="ov-num">{{ fmtWanLot(ov.margin.balance) }}</b>
            <span class="ov-delta" :style="{ color: trendColor(ov.margin.change) || undefined }">
              {{ ov.margin.change >= 0 ? '▲' : '▼' }}
              {{ fmtWanLotSigned(ov.margin.change) }} ({{ fmtPctSigned(ov.margin.pct) }})
            </span>
          </div>
        </template>
        <div v-else class="ov-main"><b class="ov-num">—</b></div>
        <span class="ov-hint">點卡看大盤信用交易與維持率 →</span>
      </button>
    </section>

    <!-- 3. 手繪線警報條（有觸發才顯示，預設精簡 1 行可展開完整明細） -->
    <section v-if="alerts.count" class="alert-bar" aria-label="手繪線警報">
      <div class="alert-head">
        <div class="alert-summary">
          <b>✏ 手繪線警報</b>
          <el-tag type="danger" effect="dark" size="small">{{ alerts.count }} 筆</el-tag>
          <el-tag
            v-for="row in alertPreviewItems"
            :key="`${row.stock_id}-${row.signal}-${row.line}`"
            :type="SIG[row.signal]?.type || 'info'"
            effect="plain"
            size="small"
            class="alert-pill"
            @click="go(row.stock_id)"
          >
            {{ SIG[row.signal]?.label }}・{{ row.stock_id }} {{ row.name }}
            <template v-if="row.gap != null">
              ({{ (row.gap >= 0 ? '+' : '') + (row.gap * 100).toFixed(1) }}%)
            </template>
          </el-tag>
          <span v-if="alerts.count > alertPreviewItems.length" class="muted-text">
            等共 {{ alerts.count }} 筆（{{ alerts.as_of }}）
          </span>
        </div>
        <el-button link type="primary" size="small" @click="alertExpanded = !alertExpanded">
          {{ alertExpanded ? '收起明細表 ▴' : '展開明細表 ▾' }}
        </el-button>
      </div>

      <div v-if="alertExpanded" class="alert-table-wrap">
        <div class="alert-sub-note">
          你在個股 K 線上畫的線延伸到 {{ alerts.as_of }}，與收盤比對；點列直跳個股看圖
        </div>
        <el-table
          :data="alerts.items"
          size="small"
          stripe
          style="cursor: pointer"
          @row-click="(r) => go(r.stock_id)"
        >
          <el-table-column label="訊號" width="82">
            <template #default="{ row }">
              <el-tag :type="SIG[row.signal]?.type || 'info'" size="small" effect="dark">
                {{ SIG[row.signal]?.label || row.signal }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="stock_id" label="代碼" width="76" />
          <el-table-column prop="name" label="名稱" width="110" />
          <el-table-column prop="text" label="說明" min-width="200" />
          <el-table-column label="收盤" width="88" align="right">
            <template #default="{ row }">{{ row.close }}</template>
          </el-table-column>
          <el-table-column label="線價位" width="88" align="right">
            <template #default="{ row }">{{ row.line }}</template>
          </el-table-column>
          <el-table-column label="距線" width="88" align="right">
            <template #default="{ row }">
              <span :style="{ color: trendColor(row.gap) }">
                {{ row.gap == null ? '—' : (row.gap >= 0 ? '+' : '') + (row.gap * 100).toFixed(2) + '%' }}
              </span>
            </template>
          </el-table-column>
          <el-table-column label="線別" width="145">
            <template #default="{ row }">
              <span class="muted-strong">{{ row.tool_name }}</span>
              <span class="muted-text" style="margin-left: 4px">{{ row.period }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="note" label="備註" min-width="120" show-overflow-tooltip />
        </el-table>
      </div>
    </section>

    <!-- 4. 主分頁工作區（4 主分頁） -->
    <section class="home-workspace">
      <div class="main-tabs-bar" role="tablist" aria-label="首頁盤勢分頁">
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
        <div class="quick-links">
          <el-button link type="primary" size="small" @click="router.push('/daily-decision')">今日決策中心 →</el-button>
          <el-button link type="primary" size="small" @click="router.push('/watchlist')">自選股 →</el-button>
        </div>
      </div>

      <div class="workspace-body">
        <!-- ========== TAB 1：今日熱點（族群熱度 + 主動 ETF 動向） ========== -->
        <div v-if="visitedTabs.has('hot')" v-show="activeTab === 'hot'" v-loading="hotLoading" role="tabpanel" class="tab-panel">
          <div v-if="hasThemeRows" class="inner-panel">
            <div class="inner-panel-head">
              <div class="panel-title-group">
                <b>今日族群熱度</b>
                <span class="muted-text">
                  市場題材｜資料日 {{ themeToday.as_of }}｜名次變化對照 {{ themeToday.prev }}｜點列看成分股
                </span>
              </div>
              <el-button link type="primary" size="small" @click="router.push('/themes')">完整排行與熱力圖 →</el-button>
            </div>

            <div class="theme-grid">
              <el-table
                :data="themeToday.rows"
                size="small"
                stripe
                style="cursor: pointer"
                @row-click="(r) => openTheme(r.code)"
              >
                <el-table-column label="名次" width="54" align="center">
                  <template #default="{ row }"><b>{{ row.heat_rank }}</b></template>
                </el-table-column>
                <el-table-column label="變化" width="58" align="center">
                  <template #default="{ row }">
                    <span v-if="row.rank_chg > 0" :style="{ color: UP_COLOR }">▲{{ row.rank_chg }}</span>
                    <span v-else-if="row.rank_chg < 0" :style="{ color: DOWN_COLOR }">▼{{ -row.rank_chg }}</span>
                    <span v-else class="muted-text">—</span>
                  </template>
                </el-table-column>
                <el-table-column prop="name" label="題材" min-width="150" show-overflow-tooltip />
                <el-table-column label="5日" width="72" align="right">
                  <template #default="{ row }">
                    <span :style="{ color: trendColor(row.ret_5d) }">{{ fmtRatioPctSigned(row.ret_5d) }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="20日" width="76" align="right">
                  <template #default="{ row }">
                    <span :style="{ color: trendColor(row.ret_20d) }">{{ fmtRatioPctSigned(row.ret_20d) }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="站月線" width="74" align="right">
                  <template #default="{ row }">{{ Math.round((row.breadth_ma20 || 0) * 100) }}%</template>
                </el-table-column>
                <el-table-column label="法人" width="70" align="right">
                  <template #default="{ row }">
                    <span :style="{ color: trendColor(row.inst_ratio) }">{{ fmtRatioPctSigned(row.inst_ratio) }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="熱度" width="60" align="right">
                  <template #default="{ row }"><b>{{ Number(row.heat_score).toFixed(0) }}</b></template>
                </el-table-column>
              </el-table>

              <div class="spotlight-box">
                <div v-for="sp in themeToday.spotlight" :key="sp.code" class="spotlight-item">
                  <div class="spotlight-title" @click="openTheme(sp.code)">{{ sp.name }}</div>
                  <div class="spotlight-line">
                    <el-tag size="small" type="danger" effect="plain">領頭羊</el-tag>
                    <span
                      v-for="x in sp.leaders"
                      :key="x.stock_id"
                      class="stock-chip"
                      @click="go(x.stock_id)"
                    >
                      {{ x.name }} <b :style="{ color: trendColor(x.ret_20d) }">{{ fmtRatioPctSigned(x.ret_20d) }}</b>
                    </span>
                  </div>
                  <div class="spotlight-line">
                    <el-tag size="small" type="warning" effect="plain">落後補漲</el-tag>
                    <span
                      v-for="x in sp.laggards"
                      :key="x.stock_id"
                      class="stock-chip"
                      @click="go(x.stock_id)"
                    >
                      {{ x.name }} <b :style="{ color: trendColor(x.ret_20d) }">{{ fmtRatioPctSigned(x.ret_20d) }}</b>
                    </span>
                    <span v-if="!sp.laggards?.length" class="muted-text">（無：落後者皆跌破季線）</span>
                  </div>
                </div>

                <div v-if="themeToday.nodes?.length" class="radar-box">
                  <div class="muted-text">產業鏈雷達</div>
                  <div class="radar-list">
                    <span
                      v-for="n in themeToday.nodes"
                      :key="n.code"
                      class="stock-chip"
                      @click="openTheme(n.code, 2)"
                    >
                      #{{ n.heat_rank }} {{ n.name }}
                      <b :style="{ color: trendColor(n.ret_20d) }">20日 {{ fmtRatioPctSigned(n.ret_20d) }}</b>
                    </span>
                  </div>
                </div>
                <div class="footnote">落後補漲＝20 日報酬低於族群中位數、但仍站上季線。</div>
              </div>
            </div>
          </div>

          <div v-if="hasAetfRows" class="inner-panel">
            <div class="inner-panel-head">
              <div class="panel-title-group">
                <b>主動 ETF 動向</b>
                <span class="muted-text">
                  持股日 {{ aetfToday.as_of }}｜已更新 {{ aetfToday.updated.length }}/{{ aetfToday.n_funds }} 檔｜
                  涵蓋約 {{ Math.round((aetfToday.coverage.pct || 0) * 100) }}% 規模｜點股票看個股
                </span>
              </div>
              <el-button link type="primary" size="small" @click="router.push('/active-etf')">看全部 →</el-button>
            </div>

            <div class="aetf-grid">
              <div
                v-for="side in [
                  { title: '共識買進', color: UP_COLOR, rows: aetfToday.buys, n: 'n_buy' },
                  { title: '共識賣出', color: DOWN_COLOR, rows: aetfToday.sells, n: 'n_sell' },
                ]"
                :key="side.title"
                class="aetf-card"
              >
                <div class="aetf-side-title" :style="{ color: side.color }">{{ side.title }}</div>
                <div
                  v-for="r in side.rows"
                  :key="r.stock_id"
                  class="aetf-row"
                  @click="go(r.stock_id)"
                >
                  <div class="aetf-row-left">
                    <b>{{ r.stock_id }} {{ r.name }}</b>
                    <span class="muted-text">
                      {{ r[side.n] }} 家<template v-if="r[side.n + '_minor']">+{{ r[side.n + '_minor'] }}</template>（{{ r.etfs.join('、') }}）
                    </span>
                  </div>
                  <b class="aetf-amt" :style="{ color: trendColor(r.active_amount) }">
                    {{ fmtYiSigned(r.active_amount) }}
                  </b>
                </div>
                <div v-if="!side.rows.length" class="muted-text">—</div>
              </div>
            </div>

            <p class="footnote">
              金額為主動調整（扣掉申購贖回等全面等比例增減）；家數只算規模 ≥1% 的投信，「+N」是另外的小投信；持股資料收盤後才公布，最早隔天開盤反應。
            </p>
          </div>

          <el-empty
            v-if="!hotLoading && !hasThemeRows && !hasAetfRows"
            description="尚無今日族群熱度或主動 ETF 動向資料"
            :image-size="68"
          />
        </div>

        <!-- ========== TAB 2：指數與信用 ========== -->
        <div v-if="visitedTabs.has('market')" v-show="activeTab === 'market'" role="tabpanel" class="tab-panel">
          <div v-loading="idxLoading" class="inner-panel">
            <div class="inner-panel-head">
              <div class="panel-title-group">
                <b>指數走勢（近 120 交易日）</b>
                <el-radio-group v-model="idxSel" size="small" @change="loadIndex">
                  <el-radio-button value="TWSE">加權指數</el-radio-button>
                  <el-radio-button value="TPEx">櫃買指數</el-radio-button>
                </el-radio-group>
              </div>
              <span v-if="idxRange" class="muted-text tabular">
                {{ IDX_NAME[idxSel] }} 區間 {{ idxRange.low.toFixed(2) }} – {{ idxRange.high.toFixed(2) }}
                <template v-if="isFiniteNum(idxRange.periodPct)">
                  ｜期間
                  <b :style="{ color: trendColor(idxRange.periodPct) }">{{ fmtPctSigned(idxRange.periodPct) }}</b>
                </template>
              </span>
            </div>
            <div ref="chartEl" class="index-chart" />
          </div>

          <div v-loading="marginLoading" class="inner-panel">
            <div class="inner-panel-head">
              <div class="panel-title-group">
                <b>大盤信用交易（近 20 日）</b>
                <el-radio-group v-model="marginMarket" size="small" @change="loadMargin">
                  <el-radio-button value="ALL">合計</el-radio-button>
                  <el-radio-button value="TWSE">上市</el-radio-button>
                  <el-radio-button value="TPEx">上櫃</el-radio-button>
                </el-radio-group>
                <span class="muted-text">融資餘額(億)＋增減、融券餘額(張)＋增減；維持率為自算約值</span>
              </div>
              <span v-if="latestMarginRow && latestMarginRow.maint_ratio != null" class="muted-text tabular">
                最新維持率 <b>{{ latestMarginRow.maint_ratio.toFixed(2) }}%</b>
              </span>
            </div>
            <el-table :data="marginRows" stripe height="340" size="small">
              <el-table-column prop="date" label="日期" width="110" />
              <el-table-column label="融資餘額(億)" align="right" width="125">
                <template #default="{ row }">{{ row.margin_yi != null ? row.margin_yi.toFixed(2) : '—' }}</template>
              </el-table-column>
              <el-table-column label="融資增減(億)" align="right" width="125">
                <template #default="{ row }">
                  <span :style="{ color: trendColor(row.margin_chg_yi) }">{{ fmtYiRawSigned(row.margin_chg_yi) }}</span>
                </template>
              </el-table-column>
              <el-table-column label="維持率" align="right" width="105">
                <template #default="{ row }">{{ row.maint_ratio != null ? row.maint_ratio.toFixed(2) + '%' : '—' }}</template>
              </el-table-column>
              <el-table-column label="融券餘額(張)" align="right" width="130">
                <template #default="{ row }">{{ fmtLots(row.short_lots) }}</template>
              </el-table-column>
              <el-table-column label="融券增減(張)" align="right" min-width="120">
                <template #default="{ row }">
                  <span :style="{ color: trendColor(row.short_chg) }">{{ fmtLotsSigned(row.short_chg) }}</span>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </div>

        <!-- ========== TAB 3：強弱個股榜 ========== -->
        <div v-if="visitedTabs.has('movers')" v-show="activeTab === 'movers'" v-loading="moversLoading" role="tabpanel" class="tab-panel">
          <div class="inner-panel">
            <div class="inner-panel-head">
              <div class="panel-title-group">
                <el-radio-group v-model="moverType" size="small" @change="loadMovers">
                  <el-radio-button value="gainers">漲幅榜</el-radio-button>
                  <el-radio-button value="losers">跌幅榜</el-radio-button>
                  <el-radio-button value="active">成交值榜</el-radio-button>
                </el-radio-group>
                <span class="muted-text">日均額 ≥ 2,000 萬｜點列直跳個股頁</span>
              </div>
              <span v-if="ov?.as_of" class="muted-text tabular">資料日 {{ ov.as_of }}</span>
            </div>

            <el-table
              :data="movers"
              stripe
              height="520"
              size="small"
              style="cursor: pointer"
              @row-click="(r) => go(r.stock_id)"
            >
              <el-table-column prop="stock_id" label="代碼" width="90" />
              <el-table-column prop="name" label="名稱" width="130" />
              <el-table-column prop="industry" label="產業" min-width="150" show-overflow-tooltip />
              <el-table-column label="收盤" align="right" width="110">
                <template #default="{ row }">{{ row.close }}</template>
              </el-table-column>
              <el-table-column label="漲跌幅" align="right" width="120">
                <template #default="{ row }">
                  <b :style="{ color: trendColor(row.chg_pct) }">{{ fmtPctSigned(row.chg_pct) }}</b>
                </template>
              </el-table-column>
              <el-table-column label="成交值" align="right" width="120">
                <template #default="{ row }">{{ fmtYi(row.amount) }}</template>
              </el-table-column>
            </el-table>
          </div>
        </div>

        <!-- ========== TAB 4：類股與資金流向 ========== -->
        <div v-if="visitedTabs.has('sectors')" v-show="activeTab === 'sectors'" v-loading="sectorsLoading" role="tabpanel" class="tab-panel">
          <div class="sub-toolbar">
            <div class="panel-title-group">
              <b>市場別</b>
              <el-radio-group v-model="sectorMarket" size="small" @change="loadSectors">
                <el-radio-button value="上市">上市</el-radio-button>
                <el-radio-button value="上櫃">上櫃</el-radio-button>
              </el-radio-group>
              <span class="muted-text">切換上市／上櫃時，同步更新類股漲跌與資金流向</span>
            </div>
          </div>

          <div class="sectors-grid">
            <div class="inner-panel">
              <div class="inner-panel-head">
                <b>類股漲跌</b>
                <span class="muted-text">成員股等權平均｜點列看代表股</span>
              </div>
              <el-table
                :data="sectors"
                height="470"
                size="small"
                stripe
                style="cursor: pointer"
                @row-click="(r) => go(r.top_id)"
              >
                <el-table-column prop="industry" label="產業" width="148" show-overflow-tooltip />
                <el-table-column label="平均漲跌" align="right" width="96">
                  <template #default="{ row }">
                    <b :style="{ color: trendColor(row.avg_pct) }">{{ fmtPctSigned(row.avg_pct) }}</b>
                  </template>
                </el-table-column>
                <el-table-column label="檔數" align="right" width="64" prop="n" />
                <el-table-column label="代表股" min-width="150">
                  <template #default="{ row }">
                    {{ row.top_id }} {{ row.top_name }}
                    <span :style="{ color: trendColor(row.top_pct) }">&nbsp;{{ fmtPctSigned(row.top_pct) }}</span>
                  </template>
                </el-table-column>
              </el-table>
            </div>

            <div class="inner-panel">
              <div class="inner-panel-head">
                <b>資金流向（成交值佔比）</b>
                <span class="muted-text">較前一日百分點變化</span>
              </div>
              <el-table :data="flow" height="470" size="small" stripe>
                <el-table-column prop="industry" label="產業" width="138" show-overflow-tooltip />
                <el-table-column label="佔比" min-width="140">
                  <template #default="{ row }">
                    <div class="flow-bar-cell">
                      <el-progress
                        :percentage="Math.min(Number(row.share_pct) || 0, 100)"
                        :stroke-width="10"
                        :show-text="false"
                        style="flex: 1"
                      />
                      <span class="flow-pct tabular">{{ row.share_pct }}%</span>
                    </div>
                  </template>
                </el-table-column>
                <el-table-column label="較前一日" align="right" width="92">
                  <template #default="{ row }">
                    <span :style="{ color: trendColor(row.chg_pct) }">{{ fmtPctSigned(row.chg_pct) }}</span>
                  </template>
                </el-table-column>
              </el-table>
            </div>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.home-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.tabular {
  font-variant-numeric: tabular-nums;
}

/* ==================== 4 張大盤總覽卡 ==================== */
.overview-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.ov-card {
  appearance: none;
  text-align: left;
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  border-radius: 10px;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 5px;
  font-variant-numeric: tabular-nums;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}

.ov-card.clickable {
  cursor: pointer;
}

.ov-card.clickable:hover {
  border-color: var(--el-color-primary);
}

.ov-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.ov-date {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.ov-main {
  display: flex;
  align-items: baseline;
  gap: 8px;
  flex-wrap: wrap;
}

.ov-num {
  font-size: 24px;
  font-weight: 700;
  line-height: 1.15;
  color: var(--el-text-color-primary);
}

.ov-delta {
  font-size: 12px;
  font-weight: 600;
}

.ov-hint {
  font-size: 11px;
  color: var(--el-text-color-secondary);
}

.breadth-nums {
  display: flex;
  align-items: baseline;
  gap: 12px;
  font-size: 15px;
  margin-top: 2px;
}

.breadth-flat {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.breadth-track {
  display: flex;
  height: 8px;
  border-radius: 999px;
  overflow: hidden;
  background: var(--el-fill-color-light);
  margin-top: 4px;
}

.breadth-seg {
  height: 100%;
  transition: width 0.25s ease;
}

.up-seg { background: #EA4C4C; }
.flat-seg { background: #C0C4CC; }
.down-seg { background: #3F9E5A; }

/* ==================== 手繪線警報條 ==================== */
.alert-bar {
  background: var(--el-bg-color);
  border: 1px solid rgba(234, 76, 76, 0.4);
  border-radius: 10px;
  overflow: hidden;
}

.alert-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  padding: 8px 14px;
  font-size: 13px;
}

.alert-summary {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.alert-pill {
  cursor: pointer;
}

.alert-table-wrap {
  padding: 10px 14px 14px;
  border-top: 1px solid var(--el-border-color-lighter);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.alert-sub-note {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

/* ==================== 主分頁工作區 ==================== */
.home-workspace {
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

.quick-links {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.workspace-body {
  padding: 14px 16px;
}

.tab-panel {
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

.panel-title-group {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.muted-text {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.muted-strong {
  color: var(--el-text-color-regular);
}

.footnote {
  margin: 0;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

/* ==================== Tab 1：族群熱度 + 主動 ETF ==================== */
.theme-grid {
  display: grid;
  grid-template-columns: minmax(0, 7fr) minmax(0, 5fr);
  gap: 14px;
  align-items: start;
}

.spotlight-box {
  background: var(--el-fill-color-lighter);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  font-size: 13px;
}

.spotlight-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.spotlight-item + .spotlight-item {
  padding-top: 8px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.spotlight-title {
  font-weight: 600;
  cursor: pointer;
  color: var(--el-text-color-primary);
}

.spotlight-title:hover {
  color: var(--el-color-primary);
}

.spotlight-line {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  line-height: 1.7;
}

.stock-chip {
  cursor: pointer;
  font-variant-numeric: tabular-nums;
}

.stock-chip:hover {
  text-decoration: underline;
}

.radar-box {
  padding-top: 8px;
  border-top: 1px dashed var(--el-border-color);
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.radar-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 14px;
  font-size: 12px;
}

.aetf-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.aetf-card {
  background: var(--el-fill-color-lighter);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.aetf-side-title {
  font-size: 13px;
  font-weight: 600;
}

.aetf-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 3px 6px;
  border-radius: 6px;
  cursor: pointer;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}

.aetf-row:hover {
  background: var(--el-bg-color);
}

.aetf-row-left {
  display: flex;
  align-items: baseline;
  gap: 6px;
  flex-wrap: wrap;
  min-width: 0;
}

.aetf-amt {
  white-space: nowrap;
}

/* ==================== Tab 2：指數走勢 ==================== */
.index-chart {
  width: 100%;
  height: 280px;
}

/* ==================== Tab 4：類股與資金流向 ==================== */
.sectors-grid {
  display: grid;
  grid-template-columns: minmax(0, 7fr) minmax(0, 5fr);
  gap: 14px;
}

.flow-bar-cell {
  display: flex;
  align-items: center;
  gap: 8px;
}

.flow-pct {
  width: 46px;
  text-align: right;
  font-size: 12px;
  color: var(--el-text-color-regular);
}

@media (max-width: 1120px) {
  .overview-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .theme-grid,
  .sectors-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 680px) {
  .overview-grid,
  .aetf-grid {
    grid-template-columns: 1fr;
  }
  .quick-links {
    display: none;
  }
}
</style>
