<script setup>
// 族群熱度：L3 市場題材 / L2 櫃買產業鏈節點的熱度排行、輪動熱力圖、成分明細（領頭羊 vs 落後補漲）
// 資料由 build_theme_daily.py 每晚產生（nightly 的 theme 工作）；說明見 族群分類設計.md
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import * as echarts from 'echarts'
import { getThemeRanking, getThemeHeatmap, getThemeMembers } from '../api'

const route = useRoute()
const router = useRouter()
const layer = ref(Number(route.query.layer) === 2 ? 2 : 3)   // 3=市場題材　2=產業鏈節點；個股頁點族群標籤會帶 ?code=&layer=
const metric = ref('heat_score')
const ranking = ref({ as_of: null, prev: null, rows: [] })
const detail = ref(null)
const heatData = ref(null)
const loading = ref(false)
const heatLoading = ref(false)
const detailLoading = ref(false)
const heatEl = ref(null)
const heatHeight = ref(340)

// 主分頁：帶 ?code= 深連結進來時直達成分股明細，預設顯示族群熱度排行
const initialCode = route.query.code ? String(route.query.code) : ''
const activeTab = ref(initialCode ? 'members' : 'rank')
const visitedTabs = ref(new Set([activeTab.value]))
const selectedCode = ref(initialCode)

let chart = null
let resizeObserver = null

const METRICS = {
  heat_score: { label: '熱度分數', range: [0, 100], fmt: (v) => v.toFixed(0) },
  ret_5d: { label: '5 日報酬', range: [-0.12, 0.12], fmt: (v) => pctx(v) },
  ret_20d: { label: '20 日報酬', range: [-0.25, 0.25], fmt: (v) => pctx(v) },
  breadth_ma20: { label: '站上月線比例', range: [0, 1], fmt: (v) => (v * 100).toFixed(0) + '%' },
}
const TAG = { leader: { type: 'danger', label: '領頭羊' }, laggard: { type: 'warning', label: '落後補漲' } }
const STATUS = { confirmed: '已確認', seed: '待複核' }

const pctx = (v, d = 1) => (v == null ? '—' : (v >= 0 ? '+' : '') + (Number(v) * 100).toFixed(d) + '%')
const up = (v) => (v == null ? '#999' : v >= 0 ? '#EA4C4C' : '#3F9E5A')
const yi = (v) => (v == null ? '—' : (Number(v) / 1e8).toFixed(1) + ' 億')
const syi = (v) => (v == null ? '—' : (Number(v) > 0 ? '+' : '') + (Number(v) / 1e8).toFixed(1) + ' 億')
const lots = (v) => {
  if (v == null) return '—'
  const raw = Number(v) / 1000
  const n = raw === 0 ? 0 : Math.sign(raw) * Math.round(Math.abs(raw))
  const norm = Object.is(n, -0) ? 0 : n
  return (norm >= 0 ? '+' : '') + norm.toLocaleString('en-US') + ' 張'
}

// 主動 ETF 近 5 個持股日在這個族群的淨買（實際買賣金額；後端 services/themes.py 的 _aetf_by_theme）
const aetfTip = (r) => (r.aetf_net == null ? '主動 ETF 近 5 個持股日沒有買賣' :
  `實際買賣 ${syi(r.aetf_net)}（主動調整 ${syi(r.aetf_active)}，扣掉申購贖回的等比例增減）｜` +
  `淨買 ${r.aetf_n_buy} 檔、淨賣 ${r.aetf_n_sell} 檔｜占成分股成交額 ${pctx(r.aetf_ratio, 2)}`)

const selectedThemeName = computed(() => {
  if (detail.value?.name) return detail.value.name
  const row = (ranking.value.rows || []).find((r) => r.code === selectedCode.value)
  return row?.name || ranking.value.rows?.[0]?.name || ''
})

async function selectTab(tab) {
  activeTab.value = tab
  visitedTabs.value.add(tab)
  if (tab === 'heat') {
    if (!heatData.value) {
      await loadHeat()
    } else {
      await nextTick()
      render(heatData.value)
    }
  } else if (tab === 'members') {
    const target = selectedCode.value || ranking.value.rows?.[0]?.code
    if (target && (!detail.value || detail.value.code !== target)) {
      await openTheme(target, false)
    }
  }
}

async function load(code) {
  loading.value = true
  try {
    ranking.value = await getThemeRanking(layer.value, layer.value === 3 ? 50 : 40)
    const fallbackCode = ranking.value.rows[0]?.code || ''
    if (code) {
      selectedCode.value = code
      await openTheme(code, true)
    } else {
      if (!selectedCode.value) selectedCode.value = fallbackCode
      if (activeTab.value === 'heat') {
        await loadHeat()
      } else if (activeTab.value === 'members' && selectedCode.value) {
        await openTheme(selectedCode.value, false)
      }
    }
  } catch (e) {
    ElMessage.error('載入族群熱度失敗：' + (e?.response?.data?.detail || e.message))
  } finally {
    loading.value = false
  }
}

async function loadHeat() {
  heatLoading.value = true
  try {
    const h = await getThemeHeatmap(layer.value, { days: 20, top: layer.value === 3 ? 20 : 25, metric: metric.value })
    heatData.value = h
    heatHeight.value = Math.max(260, h.themes.length * 24 + 70)
    await nextTick()
    render(h)
  } catch (e) {
    ElMessage.error('載入輪動熱力圖失敗：' + (e?.response?.data?.detail || e.message))
  } finally {
    heatLoading.value = false
  }
}

function render(h) {
  if (!h || !heatEl.value || !heatEl.value.clientWidth || !heatEl.value.clientHeight) return
  if (!chart) chart = echarts.init(heatEl.value)
  else chart.resize()                                        // 族群數變了 → 容器高度變了
  const m = METRICS[metric.value]
  const n = h.themes.length
  const codes = h.themes.map((t) => t.code).reverse()       // 第 1 名放最上面
  const names = h.themes.map((t) => t.name).reverse()
  const cells = h.cells.map(([x, y, v]) => [x, n - 1 - y, v])
  chart.off('click')                                         // 每次重畫換成這次的族群清單
  chart.on('click', (p) => { if (p.data) openTheme(codes[p.data[1]], true) })
  chart.setOption({
    grid: { left: 8, right: 16, top: 8, bottom: 56, containLabel: true },
    tooltip: {
      formatter: (p) => `${names[p.data[1]]}<br/>${h.dates[p.data[0]]}　${m.label}：<b>${p.data[2] == null ? '—' : m.fmt(p.data[2])}</b>`,
    },
    xAxis: { type: 'category', data: h.dates.map((d) => d.slice(5)), splitArea: { show: true } },
    yAxis: { type: 'category', data: names, axisLabel: { width: 190, overflow: 'truncate' } },
    visualMap: {
      min: m.range[0], max: m.range[1], calculable: true, orient: 'horizontal', left: 'center', bottom: 0,
      itemHeight: 160, precision: metric.value === 'heat_score' ? 0 : 2,
      inRange: { color: ['#3F9E5A', '#f4f4f4', '#EA4C4C'] },          // 綠冷紅熱（台股慣例）
    },
    series: [{ type: 'heatmap', data: cells, emphasis: { itemStyle: { borderColor: '#333', borderWidth: 1 } } }],
  }, true)
}

async function openTheme(code, switchToMembers = true) {
  if (!code) return
  selectedCode.value = code
  if (switchToMembers) {
    activeTab.value = 'members'
    visitedTabs.value.add('members')
  }
  detailLoading.value = true
  try {
    detail.value = await getThemeMembers(code)
  } catch (e) {
    ElMessage.error('載入族群成分失敗：' + (e?.response?.data?.detail || e.message))
  } finally {
    detailLoading.value = false
  }
}

function switchLayer() {
  detail.value = null
  heatData.value = null
  selectedCode.value = ''
  if (activeTab.value === 'members') activeTab.value = 'rank'
  load()
}

function rowClass({ row }) { return selectedCode.value && row.code === selectedCode.value ? 'current-theme' : '' }
function onResize() {
  if (!heatEl.value?.clientWidth || !heatEl.value?.clientHeight) return
  if (chart) chart.resize()
  else if (heatData.value) render(heatData.value)
}
function go(id) { router.push(`/stock/${id}`) }

watch(heatEl, (el) => {
  if (resizeObserver) { resizeObserver.disconnect(); resizeObserver = null }
  if (el && typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(() => {
      if (!el.clientWidth || !el.clientHeight) return
      if (chart) chart.resize()
      else if (heatData.value) render(heatData.value)
    })
    resizeObserver.observe(el)
  }
})

onMounted(async () => {
  await load(initialCode || undefined)
  window.addEventListener('resize', onResize)
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  if (resizeObserver) { resizeObserver.disconnect(); resizeObserver = null }
  if (chart) { chart.dispose(); chart = null }
})
</script>

<template>
  <div class="theme-page">
    <div class="workspace">
      <div class="main-tabs-bar" role="tablist" aria-label="族群熱度分頁">
        <div class="tabs-left">
          <button
            type="button"
            role="tab"
            class="main-tab-btn"
            :class="{ active: activeTab === 'rank' }"
            :aria-selected="activeTab === 'rank'"
            @click="selectTab('rank')"
          >
            🏆 族群熱度排行
            <span v-if="ranking.rows?.length" class="tab-count">{{ ranking.rows.length }}</span>
          </button>
          <button
            type="button"
            role="tab"
            class="main-tab-btn"
            :class="{ active: activeTab === 'heat' }"
            :aria-selected="activeTab === 'heat'"
            @click="selectTab('heat')"
          >
            🔥 20 日輪動熱力圖
          </button>
          <button
            type="button"
            role="tab"
            class="main-tab-btn"
            :class="{ active: activeTab === 'members' }"
            :aria-selected="activeTab === 'members'"
            @click="selectTab('members')"
          >
            📋 成分股明細{{ selectedThemeName ? `（${selectedThemeName}）` : '' }}
          </button>
        </div>

        <div class="tabs-right">
          <el-radio-group v-model="layer" size="small" @change="switchLayer">
            <el-radio-button :value="3">市場題材</el-radio-button>
            <el-radio-button :value="2">產業鏈節點</el-radio-button>
          </el-radio-group>
          <span class="meta-text">
            資料日 {{ ranking.as_of || '—' }}｜對照 {{ ranking.prev || '—' }}
          </span>
        </div>
      </div>

      <div class="tab-body">
        <!-- 分頁 1：族群熱度排行 -->
        <section v-show="activeTab === 'rank'" class="tab-panel">
          <div class="panel-hint">
            點任一族群列直接切換到「成分股明細」；首頁／個股頁帶 <code>?code=...</code> 連進來也會自動開啟成分股。
          </div>
          <el-table
            :data="ranking.rows"
            v-loading="loading"
            stripe
            height="540"
            :row-class-name="rowClass"
            class="clickable-table"
            @row-click="(r) => openTheme(r.code, true)"
          >
            <el-table-column label="名次" width="62" align="center">
              <template #default="{ row }"><b>{{ row.heat_rank }}</b></template>
            </el-table-column>
            <el-table-column label="變化" width="66" align="center">
              <template #default="{ row }">
                <span v-if="row.rank_chg == null" class="muted">新</span>
                <span v-else-if="row.rank_chg > 0" style="color: #EA4C4C">▲{{ row.rank_chg }}</span>
                <span v-else-if="row.rank_chg < 0" style="color: #3F9E5A">▼{{ -row.rank_chg }}</span>
                <span v-else class="muted">—</span>
              </template>
            </el-table-column>
            <el-table-column label="族群" min-width="220" show-overflow-tooltip>
              <template #default="{ row }">
                <span class="theme-name">{{ row.name }}</span>
                <el-tooltip v-if="row.n_seed > 0" :content="`含 ${row.n_seed} 檔起手名單尚未複核`">
                  <span style="color: #e6a23c">＊</span>
                </el-tooltip>
              </template>
            </el-table-column>
            <el-table-column prop="n_members" label="檔數" width="62" align="right" />
            <el-table-column label="1日" width="80" align="right">
              <template #default="{ row }"><span class="num" :style="{ color: up(row.ret_1d) }">{{ pctx(row.ret_1d) }}</span></template>
            </el-table-column>
            <el-table-column label="5日" width="80" align="right">
              <template #default="{ row }"><span class="num" :style="{ color: up(row.ret_5d) }">{{ pctx(row.ret_5d) }}</span></template>
            </el-table-column>
            <el-table-column label="20日" width="84" align="right">
              <template #default="{ row }"><span class="num" :style="{ color: up(row.ret_20d) }">{{ pctx(row.ret_20d) }}</span></template>
            </el-table-column>
            <el-table-column label="站上月線" width="120">
              <template #default="{ row }">
                <el-progress
                  :percentage="Math.round((row.breadth_ma20 || 0) * 100)"
                  :stroke-width="10"
                  :color="(row.breadth_ma20 || 0) >= 0.5 ? '#EA4C4C' : '#3F9E5A'"
                />
              </template>
            </el-table-column>
            <el-table-column label="量比" width="66" align="right">
              <template #default="{ row }">
                <span class="num" :style="{ color: row.vol_ratio >= 1.2 ? '#EA4C4C' : row.vol_ratio < 0.8 ? '#3F9E5A' : '' }">
                  {{ row.vol_ratio == null ? '—' : Number(row.vol_ratio).toFixed(2) }}
                </span>
              </template>
            </el-table-column>
            <el-table-column label="法人" width="76" align="right">
              <template #default="{ row }"><span class="num" :style="{ color: up(row.inst_ratio) }">{{ pctx(row.inst_ratio) }}</span></template>
            </el-table-column>
            <el-table-column label="主動ETF 5日" width="104" align="right">
              <template #default="{ row }">
                <el-tooltip :content="aetfTip(row)">
                  <span class="num" :style="{ color: row.aetf_net == null ? '#ccc' : up(Number(row.aetf_net)) }">{{ syi(row.aetf_net) }}</span>
                </el-tooltip>
              </template>
            </el-table-column>
            <el-table-column label="熱度" width="130">
              <template #default="{ row }">
                <el-progress
                  :percentage="Math.round(row.heat_score || 0)"
                  :stroke-width="10"
                  :format="(p) => p"
                  :color="[{ color: '#3F9E5A', percentage: 40 }, { color: '#e6a23c', percentage: 70 }, { color: '#EA4C4C', percentage: 100 }]"
                />
              </template>
            </el-table-column>
          </el-table>
          <div class="footnote">
            熱度＝20 日動能 30%＋5 日動能 15%＋站上月線 20%＋20 日新高 10%＋量比 10%＋法人 15%，各項先轉成同層級內的百分位（相對熱度）。
            成分股只計入交易滿 60 天、20 日均成交額 ≥500 萬的股票；等權平均容易被單一飆股拉高，搭配「站上月線」一起看。
            主動ETF 5日＝涵蓋的主動 ETF 近 5 個持股日（{{ ranking.aetf_dates?.[0] || '—' }}～{{ ranking.aetf_dates?.slice(-1)[0] || '—' }}）
            在成分股的實際買賣淨額，不計入熱度分數；游標移上去看主動調整金額與占成交額。
          </div>
        </section>

        <!-- 分頁 2：20 日輪動熱力圖 -->
        <section v-if="visitedTabs.has('heat')" v-show="activeTab === 'heat'" class="tab-panel" v-loading="heatLoading">
          <div class="heat-toolbar">
            <el-radio-group v-model="metric" size="small" @change="loadHeat">
              <el-radio-button v-for="(m, k) in METRICS" :key="k" :value="k">{{ m.label }}</el-radio-button>
            </el-radio-group>
            <span class="meta-text">目前熱度前 {{ layer === 3 ? 20 : 25 }} 名 × 近 20 個交易日｜點任一格子直接切進該族群成分股</span>
          </div>
          <div ref="heatEl" class="heat-canvas" :style="{ width: '100%', height: heatHeight + 'px' }"></div>
        </section>

        <!-- 分頁 3：成分股明細 -->
        <section v-if="visitedTabs.has('members')" v-show="activeTab === 'members'" class="tab-panel" v-loading="detailLoading">
          <div class="member-bar">
            <div class="member-bar-left">
              <el-select
                v-model="selectedCode"
                filterable
                size="small"
                placeholder="選擇族群"
                style="width: 220px"
                @change="(c) => openTheme(c, false)"
              >
                <el-option
                  v-for="r in ranking.rows"
                  :key="r.code"
                  :label="`#${r.heat_rank} ${r.name}`"
                  :value="r.code"
                />
              </el-select>

              <template v-if="detail">
                <b class="detail-title">{{ detail.name }}</b>
                <template v-if="detail.daily">
                  <span class="stat-pill">熱度第 <b>{{ detail.daily.heat_rank }}</b> 名（{{ Number(detail.daily.heat_score).toFixed(1) }}）</span>
                  <span class="stat-pill">20日 <b class="num" :style="{ color: up(detail.daily.ret_20d) }">{{ pctx(detail.daily.ret_20d) }}</b></span>
                  <span class="stat-pill">站上月線 <b>{{ Math.round(detail.daily.breadth_ma20 * 100) }}%</b></span>
                  <span class="stat-pill">法人 <b class="num" :style="{ color: up(detail.daily.inst_ratio) }">{{ pctx(detail.daily.inst_ratio) }}</b></span>
                </template>
                <span v-else class="meta-text">（成分股不足 5 檔，未計算熱度）</span>
                <el-tooltip v-if="detail.aetf" :content="aetfTip(detail.aetf)">
                  <span class="stat-pill">主動ETF 5日 <b class="num" :style="{ color: up(Number(detail.aetf.aetf_net || 0)) }">{{ syi(detail.aetf.aetf_net) }}</b></span>
                </el-tooltip>
                <span class="meta-text">共 {{ detail.rows.length }} 檔｜20 日報酬中位數 {{ pctx(detail.median_ret_20d) }}</span>
              </template>
            </div>

            <el-button link type="primary" size="small" @click="selectTab('rank')">← 回族群排行</el-button>
          </div>

          <div v-if="detail?.note" class="detail-note">{{ detail.note }}</div>

          <el-table
            v-if="detail"
            :data="detail.rows"
            stripe
            max-height="560"
            class="clickable-table"
            @row-click="(r) => go(r.stock_id)"
          >
            <el-table-column label="" width="92">
              <template #default="{ row }">
                <el-tag v-if="row.tag" :type="TAG[row.tag].type" size="small" effect="plain">{{ TAG[row.tag].label }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="stock_id" label="代碼" width="72" />
            <el-table-column prop="name" label="名稱" width="110" show-overflow-tooltip />
            <el-table-column prop="industry" label="官方產業" width="110" show-overflow-tooltip />
            <el-table-column v-if="detail.layer === 3" label="角色／狀態" width="110">
              <template #default="{ row }">
                {{ row.role || '—' }}
                <span v-if="row.status === 'seed'" style="color: #e6a23c; font-size: 12px">（{{ STATUS[row.status] }}）</span>
              </template>
            </el-table-column>
            <el-table-column label="收盤" width="80" align="right">
              <template #default="{ row }"><span class="num">{{ row.close == null ? '—' : Number(row.close) }}</span></template>
            </el-table-column>
            <el-table-column label="1日" width="76" align="right">
              <template #default="{ row }"><span class="num" :style="{ color: up(row.ret_1d) }">{{ pctx(row.ret_1d) }}</span></template>
            </el-table-column>
            <el-table-column label="5日" width="76" align="right">
              <template #default="{ row }"><span class="num" :style="{ color: up(row.ret_5d) }">{{ pctx(row.ret_5d) }}</span></template>
            </el-table-column>
            <el-table-column label="20日" width="80" align="right">
              <template #default="{ row }"><span class="num" :style="{ color: up(row.ret_20d) }">{{ pctx(row.ret_20d) }}</span></template>
            </el-table-column>
            <el-table-column label="月線／季線" width="92" align="center">
              <template #default="{ row }">
                <span :style="{ color: row.above_ma20 ? '#EA4C4C' : '#3F9E5A' }">{{ row.above_ma20 ? '上' : '下' }}</span>
                ／
                <span :style="{ color: row.above_ma60 ? '#EA4C4C' : '#3F9E5A' }">{{ row.above_ma60 ? '上' : '下' }}</span>
              </template>
            </el-table-column>
            <el-table-column prop="rs_rating" label="RS" width="56" align="right" />
            <el-table-column label="法人20日" width="100" align="right">
              <template #default="{ row }"><span class="num" :style="{ color: up(row.inst_net_20d) }">{{ lots(row.inst_net_20d) }}</span></template>
            </el-table-column>
            <el-table-column label="主動ETF 5日" width="104" align="right">
              <template #default="{ row }">
                <el-tooltip v-if="row.aetf_net != null" :content="`實際買賣 ${syi(row.aetf_net)}（主動調整 ${syi(row.aetf_active)}）`">
                  <span class="num" :style="{ color: up(Number(row.aetf_net)) }">{{ syi(row.aetf_net) }}</span>
                </el-tooltip>
                <span v-else style="color: #ccc">—</span>
              </template>
            </el-table-column>
            <el-table-column label="日均成交" width="88" align="right">
              <template #default="{ row }">
                <span class="num" :style="{ color: row.in_universe ? '' : '#bbb' }">{{ yi(row.amt20) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="為什麼在這個族群" min-width="200" show-overflow-tooltip>
              <template #default="{ row }"><span style="color: #888; font-size: 12px">{{ row.evidence }}</span></template>
            </el-table-column>
          </el-table>
          <el-empty v-else-if="!detailLoading" description="請從「族群熱度排行」或上方下拉選單選擇一個族群" />

          <div v-if="detail" class="footnote">
            領頭羊＝20 日報酬前 3 名；落後補漲＝20 日報酬低於族群中位數、但仍站上季線。灰色成交額＝未達母體門檻（不計入族群熱度）。
            主動ETF 5日＝近 5 個持股日主動 ETF 的實際買賣淨額。點列進個股頁。
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.theme-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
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
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  padding: 0 14px 0 8px;
  background: var(--el-fill-color-lighter);
  border-bottom: 1px solid var(--el-border-color-light);
}

.tabs-left {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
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

.tabs-right {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  padding: 6px 0;
}

.meta-text {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.tab-body {
  padding: 14px 16px;
}

.tab-panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.panel-hint {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.panel-hint code {
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-regular);
}

.heat-toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}

.heat-canvas {
  min-height: 260px;
}

.member-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-lighter);
  border: 1px solid var(--el-border-color-lighter);
}

.member-bar-left {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  font-size: 13px;
}

.detail-title {
  font-size: 15px;
  color: var(--el-text-color-primary);
}

.stat-pill {
  font-size: 13px;
  color: var(--el-text-color-regular);
}

.detail-note {
  color: var(--el-text-color-regular);
  font-size: 13px;
}

.clickable-table {
  cursor: pointer;
}

.theme-name {
  font-weight: 500;
}

.num {
  font-variant-numeric: tabular-nums;
}

.muted {
  color: #999;
}

.footnote {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.6;
}

:deep(.current-theme) td {
  background: #fdf6ec !important;
}
</style>
