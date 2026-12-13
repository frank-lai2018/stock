<script setup>
// 交易復盤：把 trade_log 的已實現交易做橫切分析，回答「我靠什麼賺、又都怎麼賠」
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import * as XLSX from 'xlsx'
import { getTradeReview } from '../api'
import { summarizeTradeReviewCounts, filterTradeReviewItems } from '../utils/phase2Filters'

const router = useRouter()
const data = ref({ count: 0, summary: null, cuts: {}, periods: { months: [], years: [] }, items: [] })
const loading = ref(false)
const activeTab = ref('chart')             // chart | group | detail
const cutKey = ref('hold')
const outcomeFilter = ref('all')           // all | win | loss
const keyword = ref('')
const el = ref(null)
let chart = null
let resizeObserver = null

const UP = '#EA4C4C'
const DOWN = '#3F9E5A'
const CUTS = [
  { key: 'hold', name: '持有天數', hint: '抱多久的績效最好？賠錢的是不是抱太久？' },
  { key: 'momentum', name: '進場動能', hint: '買進當下「近 3 月漲跌」落在哪一段時，你做得最好' },
  { key: 'per', name: '進場本益比', hint: '買進當日 PER 落點；空白＝當天無估值資料（多為 ETF/虧損股）' },
  { key: 'ma60', name: '季線位置', hint: '買在季線上（追勢）vs 季線下（撿便宜），哪種適合你' },
  { key: 'industry', name: '產業', hint: '只列該產業≥3 筆的；看你在哪個產業有真本事' },
  { key: 'trade_type', name: '交易類別', hint: '現股 / 當沖 / 融資 的績效差異' },
]
const cutRows = computed(() => data.value.cuts?.[cutKey.value] || [])
const cutHint = computed(() => CUTS.find((c) => c.key === cutKey.value)?.hint || '')
const s = computed(() => data.value.summary)
const outcomeCounts = computed(() => summarizeTradeReviewCounts(data.value.items))
const filteredItems = computed(() =>
  filterTradeReviewItems(data.value.items, { outcome: outcomeFilter.value, keyword: keyword.value }),
)
const isDetailFiltered = computed(() => outcomeFilter.value !== 'all' || Boolean(keyword.value.trim()))

const money = (v) => (v == null ? '—' : Math.round(v).toLocaleString('en-US'))
const pct = (v) => (v == null ? '—' : (v >= 0 ? '+' : '') + Number(v).toFixed(2) + '%')
const pctR = (v) => (v == null ? '—' : (v >= 0 ? '+' : '') + (Number(v) * 100).toFixed(2) + '%')
const clr = (v) => (v == null ? '' : Number(v) >= 0 ? UP : DOWN)

// 一句話結論：把最值得注意的兩三件事講白
const insights = computed(() => {
  const x = s.value
  if (!x) return []
  const out = []
  if (x.profit_factor != null) {
    out.push(x.profit_factor >= 1.5
      ? `本次樣本獲利因子 ${x.profit_factor}：總獲利為總虧損的 ${x.profit_factor} 倍；仍需結合筆數、期間及回撤評估，不能據此推定未來獲利`
      : `本次樣本獲利因子 ${x.profit_factor}：${x.profit_factor > 1 ? '已實現損益比為正，仍需更多獨立樣本驗證' : '已實現損益比未超過 1，應檢查成本與交易原因'}`)
  }
  if (x.avg_days_win != null && x.avg_days_loss != null) {
    out.push(x.avg_days_loss > x.avg_days_win
      ? `本次樣本獲利交易平均持有 ${x.avg_days_win} 天、虧損交易 ${x.avg_days_loss} 天；需對照原定出場規則，持有天數本身不能判定是否凹單`
      : `本次樣本獲利交易平均持有 ${x.avg_days_win} 天、虧損交易 ${x.avg_days_loss} 天；僅描述持有時間差異，不推定停損策略有效`)
  }
  if (x.lose_avg_mfe != null) {
    out.push(`虧損交易中途平均曾浮盈 ${x.lose_avg_mfe}%${x.turned_loser ? `，其中 ${x.turned_loser} 筆曾浮盈超過 10%` : ''}；若研究移動停利，應另以完整交易及未參與調參期間驗證`)
  }
  const worstCut = (data.value.cuts?.per || []).filter((r) => r.n >= 10)
    .sort((a, b) => (a.avg_ret ?? 0) - (b.avg_ret ?? 0))[0]
  if (worstCut && worstCut.avg_ret < 0) {
    out.push(`本益比分組「${worstCut.label}」共 ${worstCut.n} 筆，樣本勝率 ${worstCut.win_rate}%、平均 ${pct(worstCut.avg_ret)}；分組比較尚需其他期間驗證，不能直接作為排除條件`)
  }
  return out
})

function render() {
  if (!el.value || !el.value.clientWidth || !el.value.clientHeight) return
  if (!chart) chart = echarts.init(el.value)
  else chart.resize()
  const m = data.value.periods.months || []
  chart.setOption({
    grid: { left: 72, right: 72, top: 34, bottom: 30 },
    tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? '—' : Math.round(v).toLocaleString('en-US')) },
    legend: { data: ['當月已實現', '累計'], top: 0 },
    xAxis: { type: 'category', data: m.map((r) => r.month) },
    yAxis: [{ type: 'value', name: '當月' }, { type: 'value', name: '累計' }],
    dataZoom: [{ type: 'inside' }],
    series: [
      {
        name: '當月已實現',
        type: 'bar',
        data: m.map((r) => ({ value: r.pnl, itemStyle: { color: r.pnl >= 0 ? UP : DOWN } })),
      },
      {
        name: '累計',
        type: 'line',
        yAxisIndex: 1,
        showSymbol: false,
        smooth: true,
        data: m.map((r) => r.cum),
        lineStyle: { color: '#2E7DEE', width: 2 },
        itemStyle: { color: '#2E7DEE' },
      },
    ],
  })
}

async function selectTab(tab) {
  activeTab.value = tab
  if (tab === 'chart') {
    await nextTick()
    render()
  }
}

async function load() {
  loading.value = true
  try {
    data.value = await getTradeReview()
    await nextTick()
    render()
  } catch (e) {
    ElMessage.error('載入失敗：' + (e?.response?.data?.detail || e.message))
  } finally {
    loading.value = false
  }
}

function onResize() {
  if (!el.value?.clientWidth || !el.value?.clientHeight) return
  if (chart) chart.resize()
  else if (data.value.count) render()
}

watch(el, (node) => {
  if (resizeObserver) { resizeObserver.disconnect(); resizeObserver = null }
  if (node && typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(() => {
      if (!node.clientWidth || !node.clientHeight) return
      if (chart) chart.resize()
      else if (data.value.count) render()
    })
    resizeObserver.observe(node)
  }
})

onMounted(() => { load(); window.addEventListener('resize', onResize) })
onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  if (resizeObserver) { resizeObserver.disconnect(); resizeObserver = null }
  if (chart) { chart.dispose(); chart = null }
})

function go(row) { router.push(`/stock/${row.stock_id}`) }

function downloadXlsx() {
  const rows = filteredItems.value
  if (!rows.length) return ElMessage.warning('沒有資料可下載')
  const cols = [
    ['代碼', (r) => r.stock_id], ['名稱', (r) => r.name], ['產業', (r) => r.industry],
    ['類別', (r) => r.trade_type], ['買進日', (r) => r.buy_date], ['賣出日', (r) => r.sell_date],
    ['持有天數', (r) => r.days], ['股數', (r) => r.shares],
    ['買價', (r) => r.buy_price], ['賣價', (r) => r.sell_price],
    ['報酬%', (r) => (r.ret_pct == null ? '' : Number((r.ret_pct * 100).toFixed(2)))],
    ['損益', (r) => r.pnl],
    ['進場近3月%', (r) => (r.entry_ret_3m == null ? '' : Number((r.entry_ret_3m * 100).toFixed(2)))],
    ['進場站季線', (r) => (r.entry_above_ma60 == null ? '' : (r.entry_above_ma60 ? 'Y' : 'N'))],
    ['進場PER', (r) => r.entry_per],
    ['最大浮盈%', (r) => (r.mfe == null ? '' : Number((r.mfe * 100).toFixed(2)))],
    ['最大浮虧%', (r) => (r.mae == null ? '' : Number((r.mae * 100).toFixed(2)))],
  ]
  const aoa = [cols.map((c) => c[0])]
  for (const r of rows) aoa.push(cols.map((c) => { const v = c[1](r); return v == null ? '' : v }))
  const ws = XLSX.utils.aoa_to_sheet(aoa)
  const wb = XLSX.utils.book_new()
  XLSX.utils.book_append_sheet(wb, ws, '交易復盤')
  XLSX.writeFile(wb, 'trade_review.xlsx')
}
</script>

<template>
  <div class="review-page" v-loading="loading">
    <el-empty v-if="!loading && !data.count" description="尚無已實現交易（trade_log 需要有配對完成的買賣）" />

    <template v-if="data.count && s">
      <!-- 頂部精簡 KPI + 白話結論 -->
      <div class="summary-card">
        <div class="kpi-grid">
          <div class="kpi-cell">
            <div class="kpi-label">已實現總損益（{{ data.count }} 筆平倉）</div>
            <div class="kpi-value" :style="{ color: clr(s.total_pnl) }">{{ money(s.total_pnl) }}</div>
            <div class="kpi-sub">賺 {{ money(s.gross_win) }}｜賠 {{ money(-s.gross_loss) }}</div>
          </div>
          <div class="kpi-cell">
            <div class="kpi-label">勝率</div>
            <div class="kpi-value">{{ s.win_rate }}%</div>
            <div class="kpi-sub">{{ s.wins }} 勝 / {{ s.losses }} 敗</div>
          </div>
          <div class="kpi-cell">
            <div class="kpi-label">賺賠比（平均獲利 ÷ 平均虧損）</div>
            <div class="kpi-value">{{ s.payoff ?? '—' }}</div>
            <div class="kpi-sub">
              賺 <b :style="{ color: UP }">{{ pct(s.avg_win_pct) }}</b>／賠 <b :style="{ color: DOWN }">{{ pct(s.avg_loss_pct) }}</b>
            </div>
          </div>
          <div class="kpi-cell">
            <div class="kpi-label">獲利因子</div>
            <div class="kpi-value" :style="{ color: s.profit_factor >= 1 ? UP : DOWN }">
              {{ s.profit_factor ?? '—' }}
            </div>
            <div class="kpi-sub">＞1.5 屬穩健、＜1 長期虧損</div>
          </div>
          <div class="kpi-cell">
            <div class="kpi-label">每筆期望值</div>
            <div class="kpi-value" :style="{ color: clr(s.expectancy_pct) }">{{ pct(s.expectancy_pct) }}</div>
            <div class="kpi-sub">最長連勝 {{ s.max_consec_win }}／連敗 {{ s.max_consec_loss }}</div>
          </div>
        </div>

        <div class="insights-strip">
          <div class="insights-head">
            <b>📌 這些數字在說什麼</b>
            <span class="insights-note">
              最大浮盈/浮虧採持有期間未還原價；進場情境（動能／季線／PER）一律以<b>買進日當下</b>資料重算，不含未來資訊
            </span>
          </div>
          <ul class="insights-list">
            <li v-for="(t, i) in insights" :key="i">{{ t }}</li>
          </ul>
        </div>
      </div>

      <!-- 主工作區：三分頁 -->
      <div class="workspace">
        <div class="main-tabs-bar" role="tablist" aria-label="交易復盤分頁">
          <button
            type="button"
            role="tab"
            class="main-tab-btn"
            :class="{ active: activeTab === 'chart' }"
            :aria-selected="activeTab === 'chart'"
            @click="selectTab('chart')"
          >
            📈 月度損益趨勢
          </button>
          <button
            type="button"
            role="tab"
            class="main-tab-btn"
            :class="{ active: activeTab === 'group' }"
            :aria-selected="activeTab === 'group'"
            @click="selectTab('group')"
          >
            📊 分組績效診斷
          </button>
          <button
            type="button"
            role="tab"
            class="main-tab-btn"
            :class="{ active: activeTab === 'detail' }"
            :aria-selected="activeTab === 'detail'"
            @click="selectTab('detail')"
          >
            📋 平倉明細與匯出
            <span class="tab-count">{{ data.count }}</span>
          </button>
        </div>

        <div class="tab-body">
          <!-- 分頁 1：月度損益趨勢 -->
          <section v-show="activeTab === 'chart'" class="tab-panel">
            <div class="panel-head">
              <b>已實現損益（依賣出月份）</b>
              <span class="muted small">滑鼠滾輪可縮放時間區間</span>
            </div>
            <div ref="el" class="chart-box"></div>
            <div class="year-tags">
              <el-tag
                v-for="y in data.periods.years"
                :key="y.year"
                :type="y.pnl >= 0 ? 'danger' : 'success'"
                effect="plain"
              >
                {{ y.year }}：{{ money(y.pnl) }}（{{ y.n }} 筆・勝率 {{ y.win_rate }}%）
              </el-tag>
            </div>
          </section>

          <!-- 分頁 2：分組績效診斷 -->
          <section v-show="activeTab === 'group'" class="tab-panel">
            <div class="group-bar">
              <el-radio-group v-model="cutKey" size="small">
                <el-radio-button v-for="c in CUTS" :key="c.key" :value="c.key">{{ c.name }}</el-radio-button>
              </el-radio-group>
              <span class="muted small">{{ cutHint }}</span>
            </div>
            <el-table :data="cutRows" stripe size="small">
              <el-table-column prop="label" label="分組" width="180" />
              <el-table-column prop="n" label="筆數" width="90" align="right" sortable />
              <el-table-column label="勝率" width="110" align="right" sortable :sort-method="(a, b) => a.win_rate - b.win_rate">
                <template #default="{ row }">
                  <span class="num" :style="{ color: row.win_rate >= 60 ? UP : row.win_rate < 45 ? DOWN : '' }">{{ row.win_rate }}%</span>
                </template>
              </el-table-column>
              <el-table-column label="平均報酬" width="120" align="right" sortable :sort-method="(a, b) => (a.avg_ret ?? 0) - (b.avg_ret ?? 0)">
                <template #default="{ row }"><span class="num" :style="{ color: clr(row.avg_ret) }">{{ pct(row.avg_ret) }}</span></template>
              </el-table-column>
              <el-table-column label="平均持有" width="110" align="right">
                <template #default="{ row }"><span class="num">{{ row.avg_days }} 天</span></template>
              </el-table-column>
              <el-table-column label="總損益" align="right" sortable :sort-method="(a, b) => a.pnl - b.pnl">
                <template #default="{ row }"><span class="num" :style="{ color: clr(row.pnl) }">{{ money(row.pnl) }}</span></template>
              </el-table-column>
            </el-table>
          </section>

          <!-- 分頁 3：平倉明細與匯出（固定高度 + 快篩搜尋） -->
          <section v-show="activeTab === 'detail'" class="tab-panel">
            <div class="detail-bar">
              <div class="detail-bar-left">
                <div class="outcome-pills">
                  <button
                    type="button"
                    class="pill-btn"
                    :class="{ active: outcomeFilter === 'all' }"
                    @click="outcomeFilter = 'all'"
                  >
                    全部 <span class="pill-count">{{ outcomeCounts.all }}</span>
                  </button>
                  <button
                    type="button"
                    class="pill-btn win"
                    :class="{ active: outcomeFilter === 'win' }"
                    @click="outcomeFilter = 'win'"
                  >
                    只看獲利 <span class="pill-count">{{ outcomeCounts.win }}</span>
                  </button>
                  <button
                    type="button"
                    class="pill-btn loss"
                    :class="{ active: outcomeFilter === 'loss' }"
                    @click="outcomeFilter = 'loss'"
                  >
                    只看虧損 <span class="pill-count">{{ outcomeCounts.loss }}</span>
                  </button>
                </div>
                <el-input
                  v-model="keyword"
                  size="small"
                  clearable
                  placeholder="搜尋代碼 / 名稱 / 產業 / 類別…"
                  style="width: 220px"
                />
                <span v-if="isDetailFiltered" class="muted small">
                  顯示 {{ filteredItems.length }} / {{ data.count }} 筆
                </span>
              </div>

              <div class="detail-bar-right">
                <span class="muted small">點列看該股 K 線</span>
                <el-button size="small" type="success" :disabled="!filteredItems.length" @click="downloadXlsx">
                  ⬇ {{ isDetailFiltered ? `下載篩選結果 (${filteredItems.length})` : '下載 Excel' }}
                </el-button>
              </div>
            </div>

            <el-table
              :data="filteredItems"
              stripe
              size="small"
              height="520"
              class="clickable-table"
              @row-click="go"
            >
              <el-table-column prop="stock_id" label="代碼" width="76" fixed />
              <el-table-column prop="name" label="名稱" width="100" fixed />
              <el-table-column prop="buy_date" label="買進" width="106" sortable />
              <el-table-column prop="sell_date" label="賣出" width="106" sortable />
              <el-table-column prop="days" label="持有" width="84" align="right" sortable>
                <template #default="{ row }"><span class="num">{{ row.days }} 天</span></template>
              </el-table-column>
              <el-table-column label="報酬" width="96" align="right" sortable :sort-method="(a, b) => a.ret_pct - b.ret_pct">
                <template #default="{ row }"><span class="num" :style="{ color: clr(row.ret_pct) }">{{ pctR(row.ret_pct) }}</span></template>
              </el-table-column>
              <el-table-column label="損益" width="110" align="right" sortable :sort-method="(a, b) => a.pnl - b.pnl">
                <template #default="{ row }"><span class="num" :style="{ color: clr(row.pnl) }">{{ money(row.pnl) }}</span></template>
              </el-table-column>
              <el-table-column label="最大浮盈" width="100" align="right">
                <template #default="{ row }"><span class="num" :style="{ color: UP }">{{ pctR(row.mfe) }}</span></template>
              </el-table-column>
              <el-table-column label="最大浮虧" width="100" align="right">
                <template #default="{ row }"><span class="num" :style="{ color: DOWN }">{{ pctR(row.mae) }}</span></template>
              </el-table-column>
              <el-table-column label="進場近3月" width="110" align="right">
                <template #default="{ row }"><span class="num" :style="{ color: clr(row.entry_ret_3m) }">{{ pctR(row.entry_ret_3m) }}</span></template>
              </el-table-column>
              <el-table-column label="進場季線" width="94">
                <template #default="{ row }">
                  <el-tag v-if="row.entry_above_ma60 === true" size="small" type="danger" effect="plain">季線上</el-tag>
                  <el-tag v-else-if="row.entry_above_ma60 === false" size="small" type="success" effect="plain">季線下</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="進場PER" width="94" align="right">
                <template #default="{ row }"><span class="num">{{ row.entry_per ?? '—' }}</span></template>
              </el-table-column>
              <el-table-column prop="trade_type" label="類別" width="100" />
              <el-table-column prop="industry" label="產業" min-width="120" show-overflow-tooltip />
            </el-table>
          </section>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.review-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.summary-card {
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  border-radius: 10px;
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.kpi-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 10px;
}

.kpi-cell {
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-extra-light);
  border: 1px solid var(--el-border-color-lighter);
}

.kpi-label {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.kpi-value {
  font-size: 22px;
  font-weight: 700;
  margin-top: 2px;
  font-variant-numeric: tabular-nums;
}

.kpi-sub {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  margin-top: 2px;
  font-variant-numeric: tabular-nums;
}

.insights-strip {
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-lighter);
  border: 1px solid var(--el-border-color-lighter);
}

.insights-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 13px;
  margin-bottom: 4px;
}

.insights-note {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.insights-list {
  margin: 0;
  padding-left: 18px;
  font-size: 13px;
  line-height: 1.75;
  color: var(--el-text-color-regular);
}

.workspace {
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  border-radius: 10px;
  overflow: hidden;
}

.main-tabs-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  padding: 0 12px;
  background: var(--el-fill-color-lighter);
  border-bottom: 1px solid var(--el-border-color-light);
}

.main-tab-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 11px 16px;
  border: 0;
  border-bottom: 2px solid transparent;
  background: transparent;
  color: var(--el-text-color-regular);
  font-size: 14px;
  cursor: pointer;
  transition: color 0.15s ease, background 0.15s ease, border-color 0.15s ease;
}

.main-tab-btn:hover {
  color: var(--el-color-primary);
}

.main-tab-btn.active {
  color: var(--el-color-primary);
  font-weight: 600;
  background: var(--el-bg-color);
  border-bottom-color: var(--el-color-primary);
}

.tab-count {
  padding: 1px 6px;
  border-radius: 999px;
  font-size: 11px;
  background: var(--el-fill-color);
  color: var(--el-text-color-secondary);
  font-variant-numeric: tabular-nums;
}

.tab-body {
  padding: 14px 16px;
}

.tab-panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.panel-head {
  display: flex;
  align-items: baseline;
  gap: 10px;
  font-size: 14px;
}

.chart-box {
  width: 100%;
  height: 320px;
}

.year-tags {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.group-bar,
.detail-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
}

.detail-bar-left,
.detail-bar-right {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.outcome-pills {
  display: flex;
  align-items: center;
  gap: 6px;
}

.pill-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 10px;
  border-radius: 6px;
  border: 1px solid var(--el-border-color);
  background: var(--el-bg-color);
  color: var(--el-text-color-regular);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s ease;
}

.pill-btn.win {
  color: #EA4C4C;
}

.pill-btn.loss {
  color: #3F9E5A;
}

.pill-btn.active {
  background: var(--el-color-primary);
  border-color: var(--el-color-primary);
  color: #fff;
  font-weight: 600;
}

.pill-count {
  font-variant-numeric: tabular-nums;
  opacity: 0.85;
}

.clickable-table {
  cursor: pointer;
}

.num {
  font-variant-numeric: tabular-nums;
}

.muted {
  color: #909399;
}

.small {
  font-size: 12px;
}

@media (max-width: 1100px) {
  .kpi-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
