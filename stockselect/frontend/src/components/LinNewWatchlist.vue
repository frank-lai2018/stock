<script setup>
import { computed, ref, watch } from 'vue'
import {
  buildNewWatchlistCsv,
  fmtHigh60Gap,
  fmtPlainPct,
  fmtPrice,
  fmtRank,
  fmtSignedPct,
  fmtTurnoverM,
  fmtVolRatio,
  selectNewMethod,
  visibleNewRows,
} from '../utils/linNewWatchlist'

const props = defineProps({
  watchlist: { type: Object, required: true },
})

const methodId = ref(props.watchlist?.default_method || 'leader')
const topN = ref(10)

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
  const csv = buildNewWatchlistCsv(props.watchlist.as_of, activeMethod.value, rows.value)
  const url = URL.createObjectURL(new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = `強哥新股觀察_${activeMethod.value.id}_${props.watchlist.as_of}.csv`
  a.click()
  URL.revokeObjectURL(url)
}
</script>

<template>
  <div class="new-watch">
    <div class="head">
      <div>
        <div class="title-row">
          <h2>獨立新股觀察名單</h2>
          <span class="badge">保留原排名 · 獨立觀察</span>
        </div>
        <p class="summary">
          截至 {{ watchlist.as_of }} 收盤後已知資料：全市場達流動性門檻 {{ watchlist.ready_count }} 檔，扣除曾上直播標題或已公開買進／加碼扣訊單後，共
          <strong>{{ watchlist.unseen_count }} 檔未見股</strong>。
        </p>
      </div>
    </div>

    <div class="toolbar">
      <el-radio-group v-model="methodId" aria-label="新股排序視角">
        <el-radio-button v-for="m in watchlist.methods" :key="m.id" :value="m.id">{{ m.name }}</el-radio-button>
      </el-radio-group>
      <el-radio-group v-model="topN" aria-label="顯示檔數">
        <el-radio-button :value="10">前 10 名</el-radio-button>
        <el-radio-button :value="20">前 20 名</el-radio-button>
      </el-radio-group>
      <el-button :disabled="!rows.length" @click="exportCsv">匯出新股名單 CSV</el-button>
    </div>

    <p v-if="activeMethod" class="method-note">
      排序特徵：<strong>{{ activeMethod.features.join('、') }}</strong>（未見股池內百分位等權平均） · {{ activeMethod.backtest }}
    </p>

    <el-table
      :data="rows"
      stripe
      empty-text="此日期未見股候選池不足 60 個交易日或無符合門檻股票。"
      style="width: 100%"
    >
      <el-table-column label="順位" width="68">
        <template #default="{ row }"><strong>#{{ row.rank }}</strong></template>
      </el-table-column>
      <el-table-column label="未見股" min-width="150">
        <template #default="{ row }">
          <router-link :to="'/stock/' + row.stock">{{ row.stock }} {{ row.name }}</router-link>
          <div class="sub">{{ row.sector || '其他' }}</div>
        </template>
      </el-table-column>
      <el-table-column label="綜合 PR" min-width="95">
        <template #default="{ row }"><strong>{{ fmtRank(row.score_pct) }}</strong></template>
      </el-table-column>
      <el-table-column label="還原收盤" min-width="100">
        <template #default="{ row }">{{ fmtPrice(row.close) }}</template>
      </el-table-column>
      <el-table-column label="20 日均額" min-width="120">
        <template #default="{ row }">
          {{ fmtTurnoverM(row.amt20_m) }}
          <div class="sub">PR {{ fmtRank(row.amt_rank) }}</div>
        </template>
      </el-table-column>

      <template v-if="activeMethod?.id === 'leader'">
        <el-table-column label="近 20 日漲幅" min-width="125">
          <template #default="{ row }">
            <span :style="{ color: trendColor(row.r20_pct) }">{{ fmtSignedPct(row.r20_pct) }}</span>
            <div class="sub">PR {{ fmtRank(row.r20_rank) }}</div>
          </template>
        </el-table-column>
        <el-table-column label="近 5 日漲幅" min-width="120">
          <template #default="{ row }">
            <span :style="{ color: trendColor(row.r5_pct) }">{{ fmtSignedPct(row.r5_pct) }}</span>
            <div class="sub">PR {{ fmtRank(row.r5_rank) }}</div>
          </template>
        </el-table-column>
        <el-table-column label="5 日同業超額" min-width="130">
          <template #default="{ row }">
            <span :style="{ color: trendColor(row.peer5_pct) }">{{ fmtSignedPct(row.peer5_pct) }}</span>
            <div class="sub">PR {{ fmtRank(row.peer5_rank) }}</div>
          </template>
        </el-table-column>
        <el-table-column label="距 60 日高／量比" min-width="145">
          <template #default="{ row }">
            <span :style="{ color: trendColor(row.to_high60_pct) }">{{ fmtHigh60Gap(row.to_high60_pct) }}</span>
            <div class="sub">量比 {{ fmtVolRatio(row.vol_ratio) }}</div>
          </template>
        </el-table-column>
      </template>

      <template v-else>
        <el-table-column label="距 60 日前高" min-width="135">
          <template #default="{ row }">
            <span :style="{ color: trendColor(row.to_high60_pct) }">{{ fmtHigh60Gap(row.to_high60_pct) }}</span>
            <div class="sub">PR {{ fmtRank(row.high60_rank) }}</div>
          </template>
        </el-table-column>
        <el-table-column label="當日收盤位置" min-width="125">
          <template #default="{ row }">
            {{ fmtPlainPct(row.close_pos_pct) }}
            <div class="sub">PR {{ fmtRank(row.close_pos_rank) }}</div>
          </template>
        </el-table-column>
        <el-table-column label="當日量比" min-width="115">
          <template #default="{ row }">
            {{ fmtVolRatio(row.vol_ratio) }}
            <div class="sub">PR {{ fmtRank(row.vol_rank) }}</div>
          </template>
        </el-table-column>
        <el-table-column label="近 20 日漲幅" min-width="125">
          <template #default="{ row }">
            <span :style="{ color: trendColor(row.r20_pct) }">{{ fmtSignedPct(row.r20_pct) }}</span>
            <div class="sub">PR {{ fmtRank(row.r20_rank) }}</div>
          </template>
        </el-table-column>
      </template>
    </el-table>

    <details class="notes">
      <summary>新股觀察名單定義與研究限制（點擊展開）</summary>
      <ul>
        <li v-for="rule in watchlist.rules" :key="rule">{{ rule }}</li>
      </ul>
    </details>
  </div>
</template>

<style scoped>
h2 { font-size: 19px; margin: 0; }
.title-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.badge { font-size: 12px; font-weight: 600; color: #1d4ed8; background: #eff6ff; border: 1px solid #bfdbfe; padding: 2px 8px; border-radius: 999px; }
.summary, .method-note { color: #596a7e; line-height: 1.7; margin: 8px 0 14px; }
.method-note { font-size: 13.5px; }
.toolbar { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 10px; }
.sub { color: #64748b; font-size: 12.5px; line-height: 1.4; }
.notes { margin-top: 14px; color: #596a7e; font-size: 13.5px; line-height: 1.7; }
.notes summary { cursor: pointer; font-weight: 600; color: #334155; }
.notes ul { margin: 8px 0 0; padding-left: 20px; }
.notes li { margin: 6px 0; }
</style>
