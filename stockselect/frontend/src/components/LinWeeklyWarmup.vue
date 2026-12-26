<script setup>
import { computed, ref, watch } from 'vue'
import { fmtPrice, fmtSignedPct, fmtVolRatio } from '../utils/linNewWatchlist'
import { defaultWarmupScope, filterWarmupRows, warmupStageTag } from '../utils/linScreenerExtras'

const props = defineProps({
  warmup: { type: Object, required: true },
  engine: { type: String, default: 'E2' },
  aboveMa60: { type: Boolean, default: null },
})

const scope = ref(defaultWarmupScope(props.engine))
watch(
  () => props.engine,
  (next) => {
    if (next === 'E2' || next === 'Q') scope.value = next
  },
)

const rows = computed(() => filterWarmupRows(props.warmup, scope.value))
const trendColor = (v) => (v == null ? undefined : Number(v) >= 0 ? '#EA4C4C' : '#3F9E5A')
</script>

<template>
  <div class="warmup">
    <div class="title-row">
      <h2>{{ warmup.is_thursday ? '接近 12 週突破預熱觀察（差臨門一腳）' : '本週四突破預熱觀察（週間盤後預習）' }}</h2>
      <span class="badge">預熱觀察 · 週四收盤才算正式訊號</span>
    </div>
    <p class="summary">
      <template v-if="!warmup.is_thursday">
        訊號日 {{ warmup.as_of }} 非週四，上方正式策略與研究基準不開新倉；此處列出<strong>營收成長已達標（單月年增 &gt; 0%、近三月年增 ≥ 20%）、站上 50 日線且 20 日均額 ≥ 2,000 萬</strong>的電子股中，週間暫過 12 週高點（{{ warmup.above_count }} 檔）或距離 12 週高點 5% 內（{{ warmup.near_count }} 檔）的預熱候選。
      </template>
      <template v-else>
        訊號日 {{ warmup.as_of }} 為週四，正式突破股已列於上方主表；此處另列營收與均線皆已達標、距離 12 週高點 0%～5% 內（或過高但本週收黑）的臨門一腳觀察股（共 {{ warmup.rows.length }} 檔）。
      </template>
      <span v-if="aboveMa60 === false" class="warn-inline">（注意：目前加權指數在 60 日季線下，即使週四突破亦會列為跳過不買）</span>
    </p>

    <div class="toolbar">
      <el-radio-group v-model="scope" aria-label="預熱篩選範圍">
        <el-radio-button value="E2">對應正式策略 E2（AI 硬體）</el-radio-button>
        <el-radio-button value="Q">對應研究基準 Q（型態 ≥ 2 項）</el-radio-button>
        <el-radio-button value="all">全部營收達標電子股</el-radio-button>
      </el-radio-group>
      <span class="count">顯示 {{ rows.length }} 檔</span>
    </div>

    <el-table
      :data="rows"
      stripe
      max-height="420"
      empty-text="目前篩選範圍內沒有接近或暫過 12 週高點的營收達標電子股。"
      style="width: 100%"
    >
      <el-table-column label="股票" min-width="145">
        <template #default="{ row }">
          <router-link :to="'/stock/' + row.stock">{{ row.stock }} {{ row.name }}</router-link>
          <div class="sub">{{ row.sector }}</div>
        </template>
      </el-table-column>
      <el-table-column label="週間位置" min-width="155">
        <template #default="{ row }">
          <el-tag :type="warmupStageTag(row.stage).type" size="small">{{ warmupStageTag(row.stage).text }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="收盤／12 週高點" min-width="145">
        <template #default="{ row }">
          {{ fmtPrice(row.close) }} / {{ fmtPrice(row.high12w) }}
          <div class="sub" :style="{ color: trendColor(row.gap12_pct) }">距高點 {{ fmtSignedPct(row.gap12_pct) }}</div>
        </template>
      </el-table-column>
      <el-table-column label="三月營收年增" min-width="115">
        <template #default="{ row }">{{ fmtSignedPct(row.yoy3) }}</template>
      </el-table-column>
      <el-table-column label="策略歸屬" min-width="150">
        <template #default="{ row }">
          <div>{{ row.in_e2 ? (row.seed ? 'E2 AI 核心種子' : 'E2 AI 題材') : '非 AI 清單' }}</div>
          <div class="sub">Q 型態 {{ row.q }}／4{{ row.in_q ? '（達標）' : '' }}</div>
        </template>
      </el-table-column>
      <el-table-column label="Q 先買順序／型態明細" min-width="215">
        <template #default="{ row }">
          <div>順序{{ row.order }}</div>
          <div class="sub">{{ row.shapes || '尚未符合控盤型態' }}</div>
        </template>
      </el-table-column>
      <el-table-column label="高於50日線／量比" min-width="130">
        <template #default="{ row }">
          {{ fmtSignedPct(row.ext50_pct) }}
          <div class="sub">量比 {{ fmtVolRatio(row.vol_ratio) }}</div>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<style scoped>
h2 { font-size: 19px; margin: 0; }
.title-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.badge { font-size: 12px; font-weight: 600; color: #b45309; background: #fffbeb; border: 1px solid #fde68a; padding: 2px 8px; border-radius: 999px; }
.summary { color: #596a7e; line-height: 1.7; margin: 8px 0 14px; }
.warn-inline { color: #b91c1c; font-weight: 600; }
.toolbar { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
.count { color: #64748b; font-size: 13.5px; }
.sub { color: #64748b; font-size: 12.5px; line-height: 1.4; }
</style>
