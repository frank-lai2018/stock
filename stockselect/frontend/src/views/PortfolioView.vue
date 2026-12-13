<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getPortfolio, getTrades, addTrade, deleteTrade, searchStocks } from '../api'
import { filterPortfolioHoldings } from '../utils/phase2Filters'

const router = useRouter()
const curYear = new Date().getFullYear()
const year = ref(curYear)
const years = ref([curYear])
const data = ref({ items: [], summary: null, realized: [], as_of: null })
const trades = ref([])
const loading = ref(false)
const tab = ref('holdings')
const alertFilter = ref('')          // '' | trim | watch | stop
const levelFilter = ref('')          // '' | strong | watch | reduce
const showAddTrade = ref(false)      // 交易紀錄頁籤內的「新增交易」折疊抽屜

const form = ref({ stock_id: '', label: '', action: 'buy', trade_date: '', shares: null, price: null, fee: null, tax: null, trade_type: '現股', note: '' })
const TRADE_TYPES = ['現股', '現股當沖', '融資', '融券']

// 評級 → 台股慣例上色（strong=紅偏多、reduce=綠偏空）
const LEVEL = {
  strong: { label: '續抱', color: '#EA4C4C' },
  watch: { label: '觀察', color: '#E6A23C' },
  reduce: { label: '減碼', color: '#3F9E5A' },
}
const dirColor = { bull: '#EA4C4C', bear: '#3F9E5A', neutral: '#909399' }

// 停利／停損警示（來自復盤發現：賠錢單中途平均曾浮盈 +3.94%，17 筆曾賺逾 10% 最後收黑）
const ALERT = {
  trim: { label: '該停利', type: 'warning', hint: '曾賺逾 10%，已回吐一半以上獲利' },
  watch: { label: '留意', type: 'info', hint: '曾賺逾 10%，開始回吐獲利' },
  stop: { label: '該停損', type: 'danger', hint: '未實現虧損已逾 10%' },
}

const money = (v) => (v == null ? '—' : Math.round(Number(v)).toLocaleString('en-US'))
const pct = (v) => (v == null ? '—' : (v >= 0 ? '+' : '') + (Number(v) * 100).toFixed(2) + '%')
const up = (v) => (v == null ? '' : Number(v) >= 0 ? '#EA4C4C' : '#3F9E5A')

const filteredHoldings = computed(() =>
  filterPortfolioHoldings(data.value.items, { alert: alertFilter.value, level: levelFilter.value }),
)
const hasHoldingFilter = computed(() => Boolean(alertFilter.value || levelFilter.value))

function toggleAlertFilter(code) {
  alertFilter.value = alertFilter.value === code ? '' : code
  if (alertFilter.value) tab.value = 'holdings'
}

function toggleLevelFilter(code) {
  levelFilter.value = levelFilter.value === code ? '' : code
  if (levelFilter.value) tab.value = 'holdings'
}

function clearHoldingFilters() {
  alertFilter.value = ''
  levelFilter.value = ''
}

async function load() {
  loading.value = true
  try {
    data.value = await getPortfolio(year.value)
    trades.value = await getTrades(year.value)
    if (data.value.years?.length) years.value = data.value.years
    if (data.value.year) year.value = data.value.year
  } catch (e) {
    ElMessage.error('載入失敗：' + (e?.response?.data?.detail || e.message))
  } finally {
    loading.value = false
  }
}

async function querySuggest(qs, cb) {
  const s = (qs || '').trim()
  if (!s) return cb([])
  try {
    const rows = await searchStocks(s)
    cb(rows.map((r) => ({ ...r, value: `${r.stock_id} ${r.name}` })))
  } catch { cb([]) }
}
function onPick(item) {
  form.value.stock_id = item.stock_id
  form.value.label = `${item.stock_id} ${item.name}`
}

async function add() {
  if (!form.value.stock_id) return ElMessage.warning('請先搜尋並選擇股票')
  if (!form.value.trade_date) return ElMessage.warning('請選擇交易日期')
  if (!form.value.shares) return ElMessage.warning('請填股數')
  if (form.value.price === null || form.value.price === undefined || form.value.price < 0)
    return ElMessage.warning('請填價格（配股填 0）')
  try {
    await addTrade({
      stock_id: form.value.stock_id, action: form.value.action, trade_date: form.value.trade_date,
      shares: form.value.shares, price: form.value.price,
      fee: form.value.fee, tax: form.value.tax,
      trade_type: form.value.trade_type || null, note: form.value.note || null,
    })
    ElMessage.success('已記錄')
    form.value = {
      stock_id: '', label: '', action: form.value.action, trade_date: form.value.trade_date,
      shares: null, price: null, fee: null, tax: null, trade_type: form.value.trade_type, note: '',
    }
    await load()
  } catch (e) {
    ElMessage.error('儲存失敗：' + (e?.response?.data?.detail || e.message))
  }
}

async function delTrade(row) {
  try {
    await ElMessageBox.confirm(
      `刪除這筆交易？${row.stock_id} ${row.action === 'buy' ? '買' : '賣'} ${row.shares}股 @${row.price}`,
      '刪除交易', { type: 'warning' },
    )
  } catch { return }
  await deleteTrade(row.id)
  await load()
}

function go(row) { router.push(`/stock/${row.stock_id}`) }

onMounted(load)
</script>

<template>
  <div class="portfolio-page">
    <!-- 頂部摘要卡：年度切換 + 5 格 KPI（含可點快篩） -->
    <div class="summary-card">
      <div class="top-meta">
        <div class="top-meta-left">
          <b class="page-title">持股診斷與交易紀錄</b>
          <el-select v-model="year" size="small" style="width: 108px" @change="load">
            <el-option v-for="y in years" :key="y" :label="`${y} 年`" :value="y" />
          </el-select>
          <el-tag v-if="year === curYear" type="danger" effect="plain" size="small">當年度</el-tag>
          <el-tag v-else type="info" effect="plain" size="small">歷史交易</el-tag>
          <el-tag v-if="data.as_of" size="small" effect="plain">資料日 {{ data.as_of }}</el-tag>
        </div>
        <span class="meta-note">
          損益統計為 {{ year }} 年度；未平倉／未實現／診斷分佈為目前持股當下快照
        </span>
      </div>

      <div v-if="data.summary" class="kpi-grid">
        <div class="kpi-cell">
          <div class="kpi-label">總市值（未平倉）</div>
          <div class="kpi-value">{{ money(data.summary.total_value) }}</div>
          <div class="kpi-sub">
            未實現 <b :style="{ color: up(data.summary.unrealized) }">{{ money(data.summary.unrealized) }}（{{ pct(data.summary.unrealized_pct) }}）</b>
          </div>
        </div>

        <div class="kpi-cell">
          <div class="kpi-label">已實現損益（{{ year }}）</div>
          <div class="kpi-value" :style="{ color: up(data.summary.realized_total) }">
            {{ money(data.summary.realized_total) }}
          </div>
          <div class="kpi-sub">
            平倉 {{ data.summary.closed_n }} 筆｜勝率 {{ data.summary.win_rate ?? '—' }}%
          </div>
        </div>

        <div class="kpi-cell">
          <div class="kpi-label">總損益（{{ year }}已實現＋未實現）</div>
          <div class="kpi-value" :style="{ color: up(data.summary.total_pnl) }">
            {{ money(data.summary.total_pnl) }}
          </div>
          <div class="kpi-sub">
            平均RS {{ data.summary.avg_rs ?? '—' }}｜承接 {{ data.summary.accum_n }}／出貨 {{ data.summary.distrib_n }}
          </div>
        </div>

        <div class="kpi-cell">
          <div class="kpi-label">停利／停損快篩（點即篩）</div>
          <div v-if="data.summary.alerts" class="pill-row">
            <button
              type="button"
              class="filter-pill warn"
              :class="{ active: alertFilter === 'trim' }"
              @click="toggleAlertFilter('trim')"
            >
              該停利 <b>{{ data.summary.alerts.trim }}</b>
            </button>
            <button
              type="button"
              class="filter-pill info"
              :class="{ active: alertFilter === 'watch' }"
              @click="toggleAlertFilter('watch')"
            >
              留意 <b>{{ data.summary.alerts.watch }}</b>
            </button>
            <button
              type="button"
              class="filter-pill danger"
              :class="{ active: alertFilter === 'stop' }"
              @click="toggleAlertFilter('stop')"
            >
              該停損 <b>{{ data.summary.alerts.stop }}</b>
            </button>
          </div>
          <div class="kpi-sub">最後加碼日起算最大浮盈，回吐過半提醒</div>
        </div>

        <div class="kpi-cell">
          <div class="kpi-label">診斷分佈（{{ data.summary.n }} 檔，點即篩）</div>
          <div class="pill-row">
            <button
              type="button"
              class="filter-pill danger"
              :class="{ active: levelFilter === 'strong' }"
              @click="toggleLevelFilter('strong')"
            >
              續抱 <b>{{ data.summary.levels.strong }}</b>
            </button>
            <button
              type="button"
              class="filter-pill warn"
              :class="{ active: levelFilter === 'watch' }"
              @click="toggleLevelFilter('watch')"
            >
              觀察 <b>{{ data.summary.levels.watch }}</b>
            </button>
            <button
              type="button"
              class="filter-pill down"
              :class="{ active: levelFilter === 'reduce' }"
              @click="toggleLevelFilter('reduce')"
            >
              減碼 <b>{{ data.summary.levels.reduce }}</b>
            </button>
          </div>
          <div class="kpi-sub">點選任一條件立即過濾持股清單</div>
        </div>
      </div>
    </div>

    <!-- 主工作區：統一分頁殼 -->
    <div class="workspace">
      <div class="main-tabs-bar" role="tablist" aria-label="持股診斷分頁">
        <button
          type="button"
          role="tab"
          class="main-tab-btn"
          :class="{ active: tab === 'holdings' }"
          :aria-selected="tab === 'holdings'"
          @click="tab = 'holdings'"
        >
          🩺 持股診斷
          <span class="tab-count">{{ data.items.length }}</span>
        </button>
        <button
          type="button"
          role="tab"
          class="main-tab-btn"
          :class="{ active: tab === 'trades' }"
          :aria-selected="tab === 'trades'"
          @click="tab = 'trades'"
        >
          📒 交易紀錄（{{ year }}）
          <span class="tab-count">{{ trades.length }}</span>
        </button>
        <button
          type="button"
          role="tab"
          class="main-tab-btn"
          :class="{ active: tab === 'realized' }"
          :aria-selected="tab === 'realized'"
          @click="tab = 'realized'"
        >
          💰 已實現績效（{{ year }}）
          <span class="tab-count">{{ data.realized.length }}</span>
        </button>
      </div>

      <div class="tab-body">
        <!-- 分頁 1：持股診斷 -->
        <section v-show="tab === 'holdings'" class="tab-panel">
          <div class="panel-toolbar">
            <div class="toolbar-left">
              <span class="muted small">點列看個股 K 線</span>
              <template v-if="hasHoldingFilter">
                <el-tag v-if="alertFilter" size="small" :type="ALERT[alertFilter]?.type" closable @close="alertFilter = ''">
                  警示：{{ ALERT[alertFilter]?.label }}
                </el-tag>
                <el-tag v-if="levelFilter" size="small" effect="plain" closable @close="levelFilter = ''">
                  診斷：{{ LEVEL[levelFilter]?.label }}
                </el-tag>
                <span class="muted small">顯示 {{ filteredHoldings.length }} / {{ data.items.length }} 檔</span>
                <el-button link type="primary" size="small" @click="clearHoldingFilters">清除篩選</el-button>
              </template>
            </div>
          </div>

          <el-table
            :data="filteredHoldings"
            v-loading="loading"
            stripe
            height="58vh"
            class="clickable-table"
            @row-click="go"
          >
            <el-table-column prop="stock_id" label="代碼" width="72" fixed />
            <el-table-column prop="name" label="名稱" width="96" fixed />
            <el-table-column label="診斷" width="128">
              <template #default="{ row }">
                <el-tag :color="LEVEL[row.level]?.color" style="color: #fff; border: 0" effect="dark" size="small">
                  {{ LEVEL[row.level]?.label }}
                </el-tag>
                <b v-if="row.score != null" class="num" style="margin-left: 6px">{{ row.score }}</b>
              </template>
            </el-table-column>
            <el-table-column label="關鍵訊號" min-width="200">
              <template #default="{ row }">
                <el-tag
                  v-for="(r, i) in row.reasons"
                  :key="i"
                  size="small"
                  :color="dirColor[r.dir]"
                  style="color: #fff; border: 0; margin: 1px 2px"
                >
                  {{ r.text }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="股數" width="90"><template #default="{ row }"><span class="num">{{ money(row.shares) }}</span></template></el-table-column>
            <el-table-column label="均成本" width="84"><template #default="{ row }"><span class="num">{{ row.cost ?? '—' }}</span></template></el-table-column>
            <el-table-column label="現價" width="76"><template #default="{ row }"><span class="num">{{ row.close ?? '—' }}</span></template></el-table-column>
            <el-table-column label="未實現" width="150">
              <template #default="{ row }">
                <span class="num" :style="{ color: up(row.unrealized_pct) }">{{ pct(row.unrealized_pct) }}</span>
                <span v-if="row.unrealized != null" class="num" style="color: #999; font-size: 12px"> {{ money(row.unrealized) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="曾賺" width="120">
              <template #default="{ row }">
                <span class="num" :style="{ color: up(row.peak_gain) }">{{ pct(row.peak_gain) }}</span>
                <div v-if="row.peak_date" style="color: #bbb; font-size: 11px; line-height: 1">
                  高點 {{ row.peak_date.slice(5) }} @{{ row.peak_price }}
                </div>
              </template>
            </el-table-column>
            <el-table-column label="回吐" width="110">
              <template #default="{ row }">
                <span v-if="row.giveback != null" class="num" style="color: #3F9E5A">
                  −{{ (row.giveback * 100).toFixed(1) }}pp
                </span>
                <span v-else>—</span>
                <div v-if="row.giveback_ratio != null" style="color: #bbb; font-size: 11px; line-height: 1">
                  吐回 {{ (row.giveback_ratio * 100).toFixed(0) }}%
                </div>
              </template>
            </el-table-column>
            <el-table-column label="警示" width="92">
              <template #default="{ row }">
                <el-tooltip v-if="row.alert" :content="ALERT[row.alert].hint" placement="top">
                  <el-tag :type="ALERT[row.alert].type" size="small" effect="dark">{{ ALERT[row.alert].label }}</el-tag>
                </el-tooltip>
              </template>
            </el-table-column>
            <el-table-column label="支撐/壓力" width="126">
              <template #default="{ row }">
                <span class="num" style="color: #8E44AD">{{ row.support ?? '—' }}</span>
                <span style="color: #999"> / </span>
                <span class="num" style="color: #FF7A00">{{ row.resistance ?? '—' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="RS" width="60">
              <template #default="{ row }">
                <b class="num" :style="{ color: (row.rs_rating || 0) >= 70 ? '#EA4C4C' : '#909399' }">{{ row.rs_rating ?? '—' }}</b>
              </template>
            </el-table-column>
            <el-table-column label="K棒型態" width="116">
              <template #default="{ row }">
                <el-tag
                  v-for="(p, i) in (row.last_patterns || [])"
                  :key="i"
                  size="small"
                  :color="dirColor[p.dir]"
                  style="color: #fff; border: 0; margin: 1px 2px"
                >
                  {{ p.name }}
                </el-tag>
              </template>
            </el-table-column>
          </el-table>
          <el-empty v-if="!loading && !data.items.length" description="尚無未平倉持股，請於「交易紀錄」加入買進" />
          <el-empty v-else-if="!loading && !filteredHoldings.length" description="目前篩選條件下沒有符合的持股">
            <el-button size="small" @click="clearHoldingFilters">清除篩選</el-button>
          </el-empty>
        </section>

        <!-- 分頁 2：交易紀錄（新增交易改為折疊抽屜） -->
        <section v-show="tab === 'trades'" class="tab-panel">
          <div class="panel-toolbar">
            <span class="muted small">
              {{ year }} 年共 {{ trades.length }} 筆交易紀錄｜賣出以 FIFO 配對買進自動計算已實現損益
            </span>
            <el-button size="small" :type="showAddTrade ? 'default' : 'primary'" @click="showAddTrade = !showAddTrade">
              {{ showAddTrade ? '收合新增表單 ▴' : '＋ 新增交易 ▾' }}
            </el-button>
          </div>

          <div v-show="showAddTrade" class="add-trade-drawer">
            <div class="trade-form-row">
              <el-radio-group v-model="form.action" size="small">
                <el-radio-button value="buy">買進</el-radio-button>
                <el-radio-button value="sell">賣出</el-radio-button>
              </el-radio-group>
              <el-autocomplete
                v-model="form.label"
                :fetch-suggestions="querySuggest"
                :debounce="250"
                :trigger-on-focus="false"
                clearable
                size="small"
                placeholder="搜尋代碼 / 名稱"
                style="width: 190px"
                @select="onPick"
              >
                <template #default="{ item }"><b style="color: #ea4c4c">{{ item.stock_id }}</b>&nbsp;{{ item.name }}</template>
              </el-autocomplete>
              <el-select
                v-model="form.trade_type"
                size="small"
                placeholder="交易類別"
                allow-create
                filterable
                default-first-option
                style="width: 120px"
              >
                <el-option v-for="t in TRADE_TYPES" :key="t" :label="t" :value="t" />
              </el-select>
              <el-date-picker
                v-model="form.trade_date"
                size="small"
                type="date"
                value-format="YYYY-MM-DD"
                placeholder="交易日"
                style="width: 140px"
              />
              <el-input-number v-model="form.shares" size="small" :min="0" :step="1000" controls-position="right" placeholder="股數" style="width: 120px" />
              <span class="muted small">股</span>
              <el-input-number v-model="form.price" size="small" :min="0" :step="0.5" :precision="2" controls-position="right" placeholder="價格" style="width: 112px" />
              <span class="muted small">元</span>
              <el-input-number v-model="form.fee" size="small" :min="0" :step="1" controls-position="right" placeholder="手續費" style="width: 108px" />
              <el-input-number v-model="form.tax" size="small" :min="0" :step="1" controls-position="right" placeholder="證交稅" style="width: 108px" />
              <el-input v-model="form.note" size="small" placeholder="備註" style="width: 130px" />
              <el-button type="primary" size="small" @click="add">記錄</el-button>
            </div>
            <div class="muted small" style="margin-top: 6px">
              手續費/證交稅可留空（視為 0）；賣出以 FIFO 配對買進，自動算已實現損益。<b>配股（股票股利）以「買進」記錄、價格填 0</b>，可攤低平均成本。日後補歷史紀錄照樣填即可。
            </div>
          </div>

          <el-table :data="trades" v-loading="loading" stripe height="56vh">
            <el-table-column label="日期" width="120"><template #default="{ row }">{{ String(row.trade_date).slice(0, 10) }}</template></el-table-column>
            <el-table-column label="動作" width="70">
              <template #default="{ row }">
                <el-tag :type="row.action === 'buy' ? 'danger' : 'success'" size="small" effect="dark">
                  {{ row.action === 'buy' ? '買' : '賣' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="股票" width="140">
              <template #default="{ row }">{{ row.stock_id }} {{ row.name }}</template>
            </el-table-column>
            <el-table-column label="類別" width="90">
              <template #default="{ row }">{{ row.trade_type || '—' }}</template>
            </el-table-column>
            <el-table-column label="股數" width="100"><template #default="{ row }"><span class="num">{{ money(row.shares) }}</span></template></el-table-column>
            <el-table-column label="價格" width="90" prop="price" />
            <el-table-column label="手續費" width="80"><template #default="{ row }"><span class="num">{{ row.fee ?? '—' }}</span></template></el-table-column>
            <el-table-column label="證交稅" width="80"><template #default="{ row }"><span class="num">{{ row.tax ?? '—' }}</span></template></el-table-column>
            <el-table-column label="損益(賣)" width="110">
              <template #default="{ row }">
                <b v-if="row.pnl != null" class="num" :style="{ color: up(row.pnl) }">{{ money(row.pnl) }}</b>
                <span v-else style="color: #ccc">—</span>
              </template>
            </el-table-column>
            <el-table-column label="備註" min-width="110"><template #default="{ row }">{{ row.note }}</template></el-table-column>
            <el-table-column label="操作" width="70" fixed="right">
              <template #default="{ row }">
                <el-button link type="danger" size="small" @click="delTrade(row)">刪除</el-button>
              </template>
            </el-table-column>
          </el-table>
          <el-empty v-if="!loading && !trades.length" :description="`${year} 年尚無交易紀錄`" />
        </section>

        <!-- 分頁 3：已實現績效 -->
        <section v-show="tab === 'realized'" class="tab-panel">
          <el-table :data="data.realized" v-loading="loading" stripe height="60vh">
            <el-table-column label="股票" width="140">
              <template #default="{ row }">{{ row.stock_id }} {{ row.name }}</template>
            </el-table-column>
            <el-table-column label="買進日" width="120" prop="buy_date" />
            <el-table-column label="賣出日" width="120" prop="sell_date" />
            <el-table-column label="持有天" width="80"><template #default="{ row }"><span class="num">{{ row.days }}</span></template></el-table-column>
            <el-table-column label="股數" width="100"><template #default="{ row }"><span class="num">{{ money(row.shares) }}</span></template></el-table-column>
            <el-table-column label="買價" width="90" prop="buy_price" />
            <el-table-column label="賣價" width="90" prop="sell_price" />
            <el-table-column label="報酬率" width="100">
              <template #default="{ row }"><span class="num" :style="{ color: up(row.ret_pct) }">{{ pct(row.ret_pct) }}</span></template>
            </el-table-column>
            <el-table-column label="損益" min-width="110">
              <template #default="{ row }"><b class="num" :style="{ color: up(row.pnl) }">{{ money(row.pnl) }}</b></template>
            </el-table-column>
          </el-table>
          <el-empty v-if="!loading && !data.realized.length" :description="`${year} 年尚無已實現（平倉）交易`" />
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.portfolio-page {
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

.top-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
}

.top-meta-left {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.page-title {
  font-size: 16px;
}

.meta-note {
  color: var(--el-text-color-secondary);
  font-size: 12px;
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
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.kpi-label {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.kpi-value {
  font-size: 21px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.kpi-sub {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.pill-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 2px;
}

.filter-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 8px;
  border-radius: 6px;
  border: 1px solid var(--el-border-color);
  background: var(--el-bg-color);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s ease;
  font-variant-numeric: tabular-nums;
}

.filter-pill.warn { color: #d98200; border-color: rgba(230, 162, 60, 0.45); background: rgba(230, 162, 60, 0.08); }
.filter-pill.danger { color: #EA4C4C; border-color: rgba(234, 76, 76, 0.4); background: rgba(234, 76, 76, 0.08); }
.filter-pill.down { color: #3F9E5A; border-color: rgba(63, 158, 90, 0.4); background: rgba(63, 158, 90, 0.08); }
.filter-pill.info { color: var(--el-text-color-secondary); }

.filter-pill.active {
  color: #fff;
  background: var(--el-color-primary);
  border-color: var(--el-color-primary);
}

.filter-pill.warn.active { background: #E6A23C; border-color: #E6A23C; }
.filter-pill.danger.active { background: #EA4C4C; border-color: #EA4C4C; }
.filter-pill.down.active { background: #3F9E5A; border-color: #3F9E5A; }
.filter-pill.info.active { background: #606266; border-color: #606266; }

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

.panel-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
}

.toolbar-left {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.add-trade-drawer {
  padding: 12px;
  border-radius: 8px;
  background: var(--el-fill-color-lighter);
  border: 1px solid var(--el-border-color-lighter);
}

.trade-form-row {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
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

@media (max-width: 1150px) {
  .kpi-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
