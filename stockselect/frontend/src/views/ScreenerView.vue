<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import * as XLSX from 'xlsx'
import { getStrategies, runScreen } from '../api'
import FilterPanel from '../components/FilterPanel.vue'
import ResultTable from '../components/ResultTable.vue'
import ResultThemeFilter from '../components/ResultThemeFilter.vue'
import { filterItemsByThemes } from '../utils/resultThemes'

const filters = reactive({ in_universe: true, security_type: '' })
const sort = ref('ret_3m')
const limit = ref(100)
const strategies = ref({})
const items = ref([])
const themeCodes = ref([])
const count = ref(0)
const asOf = ref('')
const loading = ref(false)
const appliedKey = ref('')
const appliedTag = ref('')
const shownItems = computed(() => filterItemsByThemes(items.value, themeCodes.value))

// 策略 tag 顯示名對應（其他未列者顯示策略原名）
const TAG_LABELS = { minervini: 'VCP口袋名單' }

onMounted(async () => {
  try {
    strategies.value = await getStrategies()
  } catch (e) {
    ElMessage.error('無法連到後端 /api（確認 uvicorn 有跑在 :8000）')
  }
})

function cleanFilters() {
  const out = {}
  for (const k in filters) {
    const v = filters[k]
    if (v !== null && v !== undefined && v !== '') out[k] = v
  }
  return out
}

async function search(fromStrategy = false) {
  if (!fromStrategy) {
    appliedKey.value = ''
    appliedTag.value = ''
  }
  loading.value = true
  try {
    const res = await runScreen({ filters: cleanFilters(), sort: sort.value, desc: true, limit: limit.value })
    items.value = res.items
    count.value = res.count
    asOf.value = res.as_of
  } catch (e) {
    ElMessage.error('查詢失敗：' + (e?.response?.data?.detail || e.message))
  } finally {
    loading.value = false
  }
}

function resetFilters() {
  for (const k in filters) delete filters[k]
  filters.in_universe = true
  filters.security_type = ''
  themeCodes.value = []
  sort.value = 'ret_3m'
  limit.value = 100
  appliedKey.value = ''
  appliedTag.value = ''
}

const EXPORT_COLS = [
  ['stock_id', '代碼'], ['name', '名稱'], ['industry', '產業'], ['display_themes', '題材族群', 'themes'],
  ['security_type', '類別'], ['rs_rating', 'RS評等'],
  ['ret_3m', '近3月%', 'pct'], ['ret_12_1', '12-1動能%', 'pct'],
  ['roe', 'ROE'], ['per', 'PER'], ['dividend_yield', '殖利率%'], ['rev_yoy', '營收YoY%'],
  ['inst_net_20d', '法人20日(股)'], ['big1000_pct', '千張大戶%'],
  ['vpa_accum_20d', '承接'], ['vpa_distrib_20d', '出貨'],
  ['above_ma60', '站季線', 'bool'], ['trend_template', '趨勢範本', 'bool'],
  ['vcp', 'VCP', 'bool'], ['mf_accumulate', '主力承接', 'bool'], ['mf_distribute', '主力出貨', 'bool'],
  ['close', '收盤'], ['last_patterns', 'K棒型態', 'pats'],
]
function cell(row, key, fmt) {
  const v = row[key]
  if (fmt === 'pct') return v == null ? '' : (Number(v) * 100).toFixed(2)
  if (fmt === 'bool') return v ? '是' : ''
  if (fmt === 'pats') return (v || []).map((p) => p.name).join('、')
  if (fmt === 'themes') return (v || []).map((t) => t.name).join('、')
  return v == null ? '' : v
}
function csvEscape(s) {
  s = String(s)
  return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s
}
function fname(ext) {
  return `screen_${(asOf.value || '').replace(/-/g, '') || 'result'}.${ext}`
}
function download() {
  if (!shownItems.value.length) return ElMessage.warning('目前沒有結果可下載')
  const header = EXPORT_COLS.map((c) => c[1]).join(',')
  const lines = shownItems.value.map((r) => EXPORT_COLS.map((c) => csvEscape(cell(r, c[0], c[2]))).join(','))
  const csv = '\ufeff' + [header, ...lines].join('\r\n')
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = fname('csv')
  a.click()
  URL.revokeObjectURL(url)
}
function downloadXlsx() {
  if (!shownItems.value.length) return ElMessage.warning('目前沒有結果可下載')
  const aoa = [EXPORT_COLS.map((c) => c[1])]
  for (const r of shownItems.value) {
    aoa.push(EXPORT_COLS.map((c) => {
      const v = cell(r, c[0], c[2])
      return (c[2] === 'pct' || ['rs_rating', 'roe', 'per', 'dividend_yield', 'rev_yoy',
        'inst_net_20d', 'big1000_pct', 'vpa_accum_20d', 'vpa_distrib_20d', 'close'].includes(c[0]))
        && v !== '' ? Number(v) : v
    }))
  }
  const ws = XLSX.utils.aoa_to_sheet(aoa)
  const wb = XLSX.utils.book_new()
  XLSX.utils.book_append_sheet(wb, ws, '選股結果')
  XLSX.writeFile(wb, fname('xlsx'))
}

function applyStrategy(key) {
  const s = strategies.value[key]
  if (!s) return
  const keepType = filters.security_type
  for (const k in filters) delete filters[k]
  Object.assign(filters, s.filters)
  filters.security_type = keepType ?? ''
  sort.value = s.sort || 'ret_3m'
  if (s.limit) limit.value = s.limit
  appliedKey.value = key
  appliedTag.value = TAG_LABELS[key] || s.name
  search(true)
}
</script>

<template>
  <div class="screener-page">
    <FilterPanel
      :filters="filters"
      :strategies="strategies"
      :active-strategy="appliedKey"
      :loading="loading"
      v-model:sort="sort"
      v-model:limit="limit"
      @search="() => search(false)"
      @apply="applyStrategy"
      @reset="resetFilters"
    />

    <section class="results-card">
      <div class="results-bar">
        <div class="bar-left">
          <el-tag v-if="asOf" size="small" type="info" effect="plain">資料日 {{ asOf }}</el-tag>
          <el-tag type="success" size="small">
            符合 {{ shownItems.length }} 檔<template v-if="themeCodes.length"> / 共 {{ count }}</template>
          </el-tag>
          <el-tag v-if="appliedTag" type="danger" effect="dark" size="small">{{ appliedTag }}</el-tag>
          <span class="muted">點任一列看個股 K 線</span>
        </div>
        <div class="bar-right">
          <el-button size="small" type="success" plain :disabled="!shownItems.length" @click="downloadXlsx">⬇ 下載 Excel</el-button>
          <el-button size="small" :disabled="!shownItems.length" @click="download">⬇ CSV</el-button>
        </div>
      </div>

      <ResultThemeFilter v-if="items.length" v-model="themeCodes" :items="items" :filtered-count="shownItems.length" />

      <ResultTable :items="shownItems" :loading="loading" selectable />
    </section>
  </div>
</template>

<style scoped>
.screener-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.results-card {
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  border-radius: 10px;
  padding: 12px 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.results-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.bar-left,
.bar-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.muted {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
</style>
