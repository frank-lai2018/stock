<script setup>
// 美台題材對照：美股最新一個交易日（台灣隔天清晨收盤）各題材籃子的漲跌與台股反應、20 日強弱四象限
// 資料由 fetch_us_prices.py／build_us_theme_daily.py 每晚產生（nightly 的 usprice／ustheme），
// 跟隨度由 analyze_us_tw_themes.py 寫入；說明見 美台題材對照.md
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { getUsThemeCompare } from '../api'
import { QUADRANT_ORDER, countUsQuadrants, filterUsQuadrants } from '../utils/phase2Filters'

const router = useRouter()
const data = ref({ themes: [], indicators: [], medians: {} })
const loading = ref(false)
const activeTab = ref('quad')              // quad = 20日強弱四象限；night = 昨晚美股強勢 → 台股反應
const activeQuadrant = ref('all')          // all | 美強台強 | 美強台弱 | 美弱台強 | 美弱台弱 | 美股無對應
const overnightTable = ref(null)
const quadrantTable = ref(null)

const pctx = (v, d = 1) => (v == null ? '—' : (v >= 0 ? '+' : '') + (Number(v) * 100).toFixed(d) + '%')
const up = (v) => (v == null ? '#999' : v >= 0 ? '#EA4C4C' : '#3F9E5A')
const FOLLOW_TYPE = { 明顯跟隨: 'danger', 有一點: 'warning', 幾乎不跟: 'info' }
const QUADRANT = {
  美強台強: { type: 'danger', note: '全球主流' },
  美強台弱: { type: 'warning', note: '台股還沒跟上' },
  美弱台強: { type: 'primary', note: '台股自己的題材' },
  美弱台弱: { type: 'info', note: '冷門' },
  美股無對應: { type: 'info', note: '美股沒有同業' },
}

// 昨晚美股強勢族群：依美股籃子昨晚漲幅扣 SPY 排序（沒有美股籃子的題材不列）
const overnight = computed(() => (data.value.themes || []).filter((t) => t.us)
  .sort((a, b) => (b.us.ex_1d ?? -9) - (a.us.ex_1d ?? -9)))
// 20 日四象限：象限順序 → 美股 20 日漲幅
const quadrants = computed(() => (data.value.themes || []).filter((t) => t.quadrant)
  .sort((a, b) => QUADRANT_ORDER.indexOf(a.quadrant) - QUADRANT_ORDER.indexOf(b.quadrant) || (b.us?.ret_20d ?? -9) - (a.us?.ret_20d ?? -9)))
const quadrantCounts = computed(() => countUsQuadrants(quadrants.value))
const filteredQuadrants = computed(() => filterUsQuadrants(quadrants.value, activeQuadrant.value))
const visibleQuadrantKeys = computed(() =>
  QUADRANT_ORDER.filter((q) => q !== '美股無對應' || (quadrantCounts.value[q] || 0) > 0),
)

const period = computed(() => {
  const m = data.value.follow_meta
  return m ? `${m.period_from}～${m.period_to}，${m.n_days} 個交易日` : '尚未計算'
})

const leaders = (t, key, n = 2) => [...(t.members || [])].filter((m) => m[key] != null)
  .sort((a, b) => b[key] - a[key]).slice(0, n)
const followTip = (f) => `扣掉兩邊大盤後的隔天相關 ${f.corr_ex?.toFixed(2)}｜美股籃子大漲（前 10%）隔天，台股平均超額 ` +
  `${pctx(f.up_next, 2)}、${Math.round((f.up_win ?? 0) * 100)}% 跑贏大盤｜大跌（後 10%）隔天 ${pctx(f.down_next, 2)}` +
  (f.sox_only ? '｜扣掉費半後這籃美股沒有多出資訊，看費半就夠' : '')

async function load() {
  loading.value = true
  try {
    data.value = await getUsThemeCompare()
  } catch (e) {
    ElMessage.error('載入美台題材對照失敗：' + (e?.response?.data?.detail || e.message))
  } finally {
    loading.value = false
  }
}

const toggle = (table, row) => table.value?.toggleRowExpansion(row)
const goTheme = (code) => router.push({ path: '/themes', query: { code, layer: 3 } })

onMounted(load)
</script>

<template>
  <div class="us-themes" v-loading="loading">
    <!-- 頂部精簡摘要：美股 4 指標 + 時差說明 -->
    <div class="hero-card">
      <div class="title-row">
        <div class="title-left">
          <h2>美台題材對照</h2>
          <span class="muted small">
            美股 {{ data.us_date || '—' }}（台灣 {{ data.us_close_tw || '—' }} 清晨收盤）｜台股 {{ data.tw_date || '—' }}｜每晚排程更新
          </span>
        </div>
        <div class="title-right">
          <el-tooltip
            placement="bottom-end"
            :content="`美股收盤是台灣隔天清晨：晚上看到的「昨晚美股」已反映在台股當天交易。「台股反應」為美股該場之後第一個台股交易日漲跌（連假顯示待開盤）。跟隨度回測期間：${period}`"
          >
            <span class="timing-pill">ⓘ 時差與跟隨度說明（{{ period }}）</span>
          </el-tooltip>
          <el-button type="primary" size="small" :loading="loading" @click="load">重新整理</el-button>
        </div>
      </div>

      <div v-if="data.indicators?.length" class="indicators">
        <div v-for="i in data.indicators" :key="i.symbol" class="indicator">
          <span class="ind-name">{{ i.name }}</span>
          <b class="num" :style="{ color: up(i.ret_1d) }">{{ pctx(i.ret_1d) }}</b>
          <small class="num">20 日 <span :style="{ color: up(i.ret_20d) }">{{ pctx(i.ret_20d) }}</span></small>
        </div>
      </div>
    </div>

    <el-empty
      v-if="!loading && !data.us_date"
      description="還沒有美股資料：先跑 fetch_us_prices.py --range 5y 與 build_us_theme_daily.py"
    />

    <!-- 主分頁工作區 -->
    <div v-else class="workspace">
      <div class="main-tabs-bar" role="tablist" aria-label="美台題材分頁">
        <button
          type="button"
          role="tab"
          class="main-tab-btn"
          :class="{ active: activeTab === 'quad' }"
          :aria-selected="activeTab === 'quad'"
          @click="activeTab = 'quad'"
        >
          🧭 20 日強弱四象限
          <span class="tab-count">{{ quadrants.length }}</span>
        </button>
        <button
          type="button"
          role="tab"
          class="main-tab-btn"
          :class="{ active: activeTab === 'night' }"
          :aria-selected="activeTab === 'night'"
          @click="activeTab = 'night'"
        >
          🌙 昨晚美股強勢 → 台股反應
          <span class="tab-count">{{ overnight.length }}</span>
        </button>
      </div>

      <div class="tab-body">
        <!-- 分頁 1：20 日強弱四象限（含快篩膠囊） -->
        <section v-show="activeTab === 'quad'" class="tab-panel">
          <div class="quad-toolbar">
            <div class="quad-pills">
              <button
                type="button"
                class="pill-btn"
                :class="{ active: activeQuadrant === 'all' }"
                @click="activeQuadrant = 'all'"
              >
                全部 <span class="pill-count">{{ quadrantCounts.all }}</span>
              </button>
              <button
                v-for="q in visibleQuadrantKeys"
                :key="q"
                type="button"
                class="pill-btn"
                :class="{ active: activeQuadrant === q }"
                @click="activeQuadrant = q"
              >
                {{ q }}・{{ QUADRANT[q].note }}
                <span class="pill-count">{{ quadrantCounts[q] || 0 }}</span>
              </button>
            </div>
            <span class="muted small">
              中位基準：台股 {{ pctx(data.medians?.tw_20d) }}、美股 {{ pctx(data.medians?.us_20d) }}｜回測美股強的題材，之後 20 天台股平均多漲 1.2～1.6%｜點列看美股成分
            </span>
          </div>

          <el-table
            ref="quadrantTable"
            :data="filteredQuadrants"
            row-key="code"
            stripe
            size="small"
            max-height="560"
            class="clickable-table"
            @row-click="(row) => toggle(quadrantTable, row)"
          >
            <el-table-column type="expand">
              <template #default="{ row }">
                <div class="members">
                  <el-table v-if="row.members.length" :data="row.members" size="small" border>
                    <el-table-column prop="symbol" label="代號" width="80" />
                    <el-table-column prop="name" label="名稱" min-width="160" />
                    <el-table-column label="昨晚" width="85" align="right">
                      <template #default="{ row: m }"><span class="num" :style="{ color: up(m.ret_1d) }">{{ pctx(m.ret_1d) }}</span></template>
                    </el-table-column>
                    <el-table-column label="5 日" width="85" align="right">
                      <template #default="{ row: m }"><span class="num" :style="{ color: up(m.ret_5d) }">{{ pctx(m.ret_5d) }}</span></template>
                    </el-table-column>
                    <el-table-column label="20 日" width="85" align="right">
                      <template #default="{ row: m }"><span class="num" :style="{ color: up(m.ret_20d) }">{{ pctx(m.ret_20d) }}</span></template>
                    </el-table-column>
                  </el-table>
                  <span v-else class="muted">美股沒有對應的同業</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="象限" width="170">
              <template #default="{ row }">
                <el-tag size="small" :type="QUADRANT[row.quadrant]?.type || 'info'" effect="dark">{{ row.quadrant }}</el-tag>
                <span class="muted small gap">{{ QUADRANT[row.quadrant]?.note }}</span>
              </template>
            </el-table-column>
            <el-table-column label="題材" min-width="200">
              <template #default="{ row }"><el-link type="primary" @click.stop="goTheme(row.code)">{{ row.name }}</el-link></template>
            </el-table-column>
            <el-table-column label="台股 20 日" width="90" align="right">
              <template #default="{ row }"><b class="num" :style="{ color: up(row.tw?.ret_20d) }">{{ pctx(row.tw?.ret_20d) }}</b></template>
            </el-table-column>
            <el-table-column label="台股 5 日" width="85" align="right">
              <template #default="{ row }"><span class="num" :style="{ color: up(row.tw?.ret_5d) }">{{ pctx(row.tw?.ret_5d) }}</span></template>
            </el-table-column>
            <el-table-column label="台股名次" width="80" align="center">
              <template #default="{ row }">{{ row.tw?.rank ?? '—' }}</template>
            </el-table-column>
            <el-table-column label="美股 20 日" width="90" align="right">
              <template #default="{ row }"><b class="num" :style="{ color: up(row.us?.ret_20d) }">{{ pctx(row.us?.ret_20d) }}</b></template>
            </el-table-column>
            <el-table-column label="扣 SPY" width="85" align="right">
              <template #default="{ row }"><span class="num" :style="{ color: up(row.us?.ex_20d) }">{{ pctx(row.us?.ex_20d) }}</span></template>
            </el-table-column>
            <el-table-column label="美股 5 日" width="85" align="right">
              <template #default="{ row }"><span class="num" :style="{ color: up(row.us?.ret_5d) }">{{ pctx(row.us?.ret_5d) }}</span></template>
            </el-table-column>
            <el-table-column label="美股名次" width="80" align="center">
              <template #default="{ row }">{{ row.us?.rank ?? '—' }}</template>
            </el-table-column>
            <el-table-column label="美股領漲（20 日）" min-width="220">
              <template #default="{ row }">
                <span v-for="m in leaders(row, 'ret_20d')" :key="m.symbol" class="leader">
                  {{ m.name }} <span class="num" :style="{ color: up(m.ret_20d) }">{{ pctx(m.ret_20d, 0) }}</span>
                </span>
              </template>
            </el-table-column>
            <el-table-column label="隔天跟隨度" width="180">
              <template #default="{ row }">
                <template v-if="row.follow">
                  <el-tooltip :content="followTip(row.follow)" placement="top">
                    <el-tag size="small" :type="FOLLOW_TYPE[row.follow.label]" effect="plain">{{ row.follow.label }}</el-tag>
                  </el-tooltip>
                  <el-tag v-if="row.follow.sox_only" size="small" type="info" effect="plain" class="gap">看費半就夠</el-tag>
                </template>
                <span v-else class="muted">—</span>
              </template>
            </el-table-column>
          </el-table>
        </section>

        <!-- 分頁 2：昨晚美股強勢族群 → 台股反應 -->
        <section v-show="activeTab === 'night'" class="tab-panel">
          <div class="night-meta">
            <b>昨晚美股強勢族群 → 台股{{ data.react_date ? ` ${data.react_date} ` : '下個交易日' }}反應</b>
            <span class="muted small">
              依美股籃子昨晚漲幅扣 SPY 排序｜點列展開美股成分｜點題材名直跳族群成分股
              <template v-if="data.react_market">
                ｜台股當天：加權 <b class="num" :style="{ color: up(data.react_market.twse) }">{{ pctx(data.react_market.twse) }}</b>、
                題材中位數 <b class="num" :style="{ color: up(data.react_market.theme_median) }">{{ pctx(data.react_market.theme_median) }}</b>
              </template>
            </span>
          </div>

          <el-table
            ref="overnightTable"
            :data="overnight"
            row-key="code"
            stripe
            size="small"
            max-height="560"
            class="clickable-table"
            @row-click="(row) => toggle(overnightTable, row)"
          >
            <el-table-column type="expand">
              <template #default="{ row }">
                <div class="members">
                  <el-table :data="row.members" size="small" border>
                    <el-table-column prop="symbol" label="代號" width="80" />
                    <el-table-column prop="name" label="名稱" min-width="160" />
                    <el-table-column label="昨晚" width="85" align="right">
                      <template #default="{ row: m }"><span class="num" :style="{ color: up(m.ret_1d) }">{{ pctx(m.ret_1d) }}</span></template>
                    </el-table-column>
                    <el-table-column label="5 日" width="85" align="right">
                      <template #default="{ row: m }"><span class="num" :style="{ color: up(m.ret_5d) }">{{ pctx(m.ret_5d) }}</span></template>
                    </el-table-column>
                    <el-table-column label="20 日" width="85" align="right">
                      <template #default="{ row: m }"><span class="num" :style="{ color: up(m.ret_20d) }">{{ pctx(m.ret_20d) }}</span></template>
                    </el-table-column>
                  </el-table>
                  <div v-if="row.follow" class="muted small follow-line">{{ followTip(row.follow) }}</div>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="題材" min-width="210">
              <template #default="{ row }"><el-link type="primary" @click.stop="goTheme(row.code)">{{ row.name }}</el-link></template>
            </el-table-column>
            <el-table-column label="美股昨晚" width="95" align="right">
              <template #default="{ row }"><span class="num" :style="{ color: up(row.us.ret_1d) }">{{ pctx(row.us.ret_1d) }}</span></template>
            </el-table-column>
            <el-table-column label="扣 SPY" width="90" align="right">
              <template #default="{ row }"><b class="num" :style="{ color: up(row.us.ex_1d) }">{{ pctx(row.us.ex_1d) }}</b></template>
            </el-table-column>
            <el-table-column label="昨晚領漲" min-width="220">
              <template #default="{ row }">
                <span v-for="m in leaders(row, 'ret_1d')" :key="m.symbol" class="leader">
                  {{ m.name }} <span class="num" :style="{ color: up(m.ret_1d) }">{{ pctx(m.ret_1d) }}</span>
                </span>
              </template>
            </el-table-column>
            <el-table-column label="隔天跟隨度" width="180">
              <template #default="{ row }">
                <template v-if="row.follow">
                  <el-tooltip :content="followTip(row.follow)" placement="top">
                    <el-tag size="small" :type="FOLLOW_TYPE[row.follow.label]" effect="plain">{{ row.follow.label }}</el-tag>
                  </el-tooltip>
                  <el-tag v-if="row.follow.sox_only" size="small" type="info" effect="plain" class="gap">看費半就夠</el-tag>
                </template>
                <span v-else class="muted">—</span>
              </template>
            </el-table-column>
            <el-table-column label="台股反應" width="95" align="right">
              <template #default="{ row }">
                <b v-if="row.react_ret != null" class="num" :style="{ color: up(row.react_ret) }">{{ pctx(row.react_ret) }}</b>
                <span v-else class="muted">待開盤</span>
              </template>
            </el-table-column>
            <el-table-column label="台股熱度名次" width="105" align="center">
              <template #default="{ row }">{{ row.tw?.rank ?? '—' }}</template>
            </el-table-column>
          </el-table>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.us-themes {
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-width: 1700px;
  margin: 0 auto;
}

.hero-card {
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  border-radius: 10px;
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.title-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.title-left {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 10px;
}

.title-left h2 {
  margin: 0;
  font-size: 18px;
  font-weight: 700;
}

.title-right {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.timing-pill {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  padding: 4px 10px;
  border-radius: 999px;
  background: var(--el-fill-color-lighter);
  border: 1px solid var(--el-border-color-lighter);
  cursor: help;
}

.indicators {
  display: grid;
  grid-template-columns: repeat(4, minmax(150px, 1fr));
  gap: 10px;
}

.indicator {
  display: flex;
  align-items: baseline;
  gap: 8px;
  padding: 10px 14px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  background: var(--el-fill-color-extra-light);
}

.ind-name {
  font-size: 13px;
  color: var(--el-text-color-regular);
}

.indicator b {
  font-size: 19px;
}

.indicator small {
  color: #909399;
  margin-left: auto;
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

.quad-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
}

.quad-pills {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.pill-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 10px;
  border-radius: 6px;
  border: 1px solid var(--el-border-color);
  background: var(--el-bg-color);
  color: var(--el-text-color-regular);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s ease;
}

.pill-btn:hover {
  border-color: var(--el-color-primary-light-3);
  color: var(--el-color-primary);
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

.night-meta {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 10px;
  font-size: 13px;
}

.clickable-table {
  cursor: pointer;
}

.muted {
  color: #909399;
}

.small {
  font-size: 12px;
}

.gap {
  margin-left: 6px;
}

.num {
  font-variant-numeric: tabular-nums;
}

.members {
  padding: 4px 48px 8px;
  max-width: 640px;
}

.follow-line {
  margin-top: 6px;
}

.leader {
  margin-right: 12px;
  white-space: nowrap;
}

@media (max-width: 900px) {
  .indicators {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
