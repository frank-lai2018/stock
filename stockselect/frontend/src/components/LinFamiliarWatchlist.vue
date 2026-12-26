<script setup>
import { computed, ref, watch } from 'vue'
import { fmtPrice, fmtSignedPct, fmtTurnoverM, selectNewMethod, visibleNewRows } from '../utils/linNewWatchlist'
import { buildFamiliarCsv, familiarSourceBadge } from '../utils/linScreenerExtras'

const props = defineProps({
  watchlist: { type: Object, required: true },
})

const methodId = ref(props.watchlist?.default_method || 'pocket')
const topN = ref(20)

watch(
  () => props.watchlist?.default_method,
  (next) => {
    if (next && !(props.watchlist?.methods || []).some((m) => m.id === methodId.value)) {
      methodId.value = next
    }
  },
)

const activeMethod = computed(() => selectNewMethod(props.watchlist, methodId.value))
const rows = computed(() => visibleNewRows(activeMethod.value, topN.value))
const trendColor = (v) => (v == null ? undefined : Number(v) >= 0 ? '#EA4C4C' : '#3F9E5A')

function exportCsv() {
  if (!rows.value.length || !activeMethod.value) return
  const csv = buildFamiliarCsv(props.watchlist.as_of, activeMethod.value, rows.value)
  const url = URL.createObjectURL(new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = `強哥熟股口袋_${activeMethod.value.id}_${props.watchlist.as_of}.csv`
  a.click()
  URL.revokeObjectURL(url)
}
</script>

<template>
  <div class="familiar-watch">
    <div class="title-row">
      <h2>強哥熟股口袋觀察名單</h2>
      <span class="badge">近七成買進來自熟股 · 保留原排名</span>
    </div>
    <p class="summary">
      截至 {{ watchlist.as_of }} 已收錄 {{ watchlist.shows_count }} 場直播：達流動性門檻的歷史熟股共
      <strong>{{ watchlist.seen_ready_count }} 檔</strong>（其中近 20 場直播常標口袋股 <strong>{{ watchlist.pocket_ready_count }} 檔</strong>），與「獨立新股觀察名單」完全互斥互補。
    </p>

    <div class="toolbar">
      <el-radio-group v-model="methodId" aria-label="熟股排序視角">
        <el-radio-button v-for="m in watchlist.methods" :key="m.id" :value="m.id">{{ m.name }}</el-radio-button>
      </el-radio-group>
      <el-radio-group v-model="topN" aria-label="熟股顯示檔數">
        <el-radio-button :value="10">前 10 名</el-radio-button>
        <el-radio-button :value="20">前 20 名</el-radio-button>
        <el-radio-button :value="30">前 30 名</el-radio-button>
      </el-radio-group>
      <el-button :disabled="!rows.length" @click="exportCsv">匯出熟股名單 CSV</el-button>
    </div>

    <p v-if="activeMethod" class="method-note">{{ activeMethod.backtest }}</p>

    <el-table
      :data="rows"
      stripe
      empty-text="此日期尚無符合流動性門檻的歷史熟股資料。"
      style="width: 100%"
    >
      <el-table-column label="順位" width="68">
        <template #default="{ row }"><strong>#{{ row.rank }}</strong></template>
      </el-table-column>
      <el-table-column label="熟股" min-width="150">
        <template #default="{ row }">
          <router-link :to="'/stock/' + row.stock">{{ row.stock }} {{ row.name }}</router-link>
          <div class="sub">{{ row.sector || '其他' }}</div>
        </template>
      </el-table-column>
      <el-table-column label="直播／扣訊紀錄" min-width="185">
        <template #default="{ row }">
          <div>{{ familiarSourceBadge(row) }}</div>
        </template>
      </el-table-column>
      <el-table-column label="轉強條件（5 項）" min-width="220">
        <template #default="{ row }">
          <strong>{{ row.cond_count }}／5</strong>
          <div class="sub">{{ row.cond_labels.length ? row.cond_labels.join('、') : '目前未觸發轉強條件' }}</div>
        </template>
      </el-table-column>
      <el-table-column label="還原收盤" min-width="100">
        <template #default="{ row }">{{ fmtPrice(row.close) }}</template>
      </el-table-column>
      <el-table-column label="20 日均額" min-width="110">
        <template #default="{ row }">{{ fmtTurnoverM(row.amt20_m) }}</template>
      </el-table-column>
      <el-table-column label="離 20 日線" min-width="105">
        <template #default="{ row }">
          <span :style="{ color: trendColor(row.bias20_pct) }">{{ fmtSignedPct(row.bias20_pct) }}</span>
        </template>
      </el-table-column>
      <el-table-column label="近 20 日／5 日" min-width="130">
        <template #default="{ row }">
          <span :style="{ color: trendColor(row.r20_pct) }">{{ fmtSignedPct(row.r20_pct) }}</span>
          <div class="sub" :style="{ color: trendColor(row.r5_pct) }">5日 {{ fmtSignedPct(row.r5_pct) }}</div>
        </template>
      </el-table-column>
      <el-table-column label="三月營收年增" min-width="115">
        <template #default="{ row }">{{ fmtSignedPct(row.yoy3) }}</template>
      </el-table-column>
    </el-table>

    <details class="notes">
      <summary>熟股口袋名單定義與研究限制（點擊展開）</summary>
      <ul>
        <li v-for="rule in watchlist.rules" :key="rule">{{ rule }}</li>
      </ul>
    </details>
  </div>
</template>

<style scoped>
h2 { font-size: 19px; margin: 0; }
.title-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.badge { font-size: 12px; font-weight: 600; color: #0f766e; background: #f0fdfa; border: 1px solid #99f6e4; padding: 2px 8px; border-radius: 999px; }
.summary, .method-note { color: #596a7e; line-height: 1.7; margin: 8px 0 14px; }
.method-note { font-size: 13.5px; }
.toolbar { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 10px; }
.sub { color: #64748b; font-size: 12.5px; line-height: 1.4; }
.notes { margin-top: 14px; color: #596a7e; font-size: 13.5px; line-height: 1.7; }
.notes summary { cursor: pointer; font-weight: 600; color: #334155; }
.notes ul { margin: 8px 0 0; padding-left: 20px; }
.notes li { margin: 6px 0; }
</style>
