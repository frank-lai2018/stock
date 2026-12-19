<script setup>
// 三大法人買賣超（外資／投信／自營，單位：張）：近5/10/20日累積摘要 + 分項長條/合計累積線 + 下方逐日表。
import { ref, onMounted, onBeforeUnmount, watch, computed } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { getInstTrades } from '../api'
import { summarizeInstWindows } from '../utils/stockDetailSummary'

const props = defineProps({ stockId: { type: String, required: true } })

const tf = ref('D')
const rows = ref([])
const dailyRows = ref([])
const dailyStockId = ref('')
const el = ref(null)
let chart = null
let resizeObserver = null
let loadSeq = 0
const BARS = { D: 60, W: 52, M: 36, Q: 16 }

const tableRows = computed(() => [...rows.value].reverse())     // 表格新到舊
const windowSummaries = computed(() => summarizeInstWindows(dailyRows.value, [5, 10, 20]))
const clr = (v) => (v == null || Number(v) === 0 ? '' : Number(v) > 0 ? '#EA4C4C' : '#3F9E5A')
const sign = (v) => (v == null ? '—' : (Number(v) > 0 ? '+' : '') + Number(v).toLocaleString('en-US'))
const dstr = (d) => String(d).slice(0, 10)
const shortRange = (w) => (w.startDate && w.endDate ? `${w.startDate.slice(5)}～${w.endDate.slice(5)}` : '')

function render() {
  if (!el.value || !el.value.clientWidth || !el.value.clientHeight) return
  if (!chart) chart = echarts.init(el.value)
  const x = rows.value.map((r) => dstr(r.trade_date))
  let cum = 0
  const cumTotal = rows.value.map((r) => (cum += Number(r.total_lots || 0)))   // 合計累積
  chart.setOption({
    grid: { left: 60, right: 60, top: 30, bottom: 30 },
    tooltip: { trigger: 'axis' },
    legend: { data: ['外資', '投信', '自營', '合計累積'], top: 0 },
    xAxis: { type: 'category', data: x },
    yAxis: [
      { type: 'value', name: '單日(張)', scale: true },
      { type: 'value', name: '累積(張)', scale: true },
    ],
    series: [
      { name: '外資', type: 'bar', data: rows.value.map((r) => r.foreign_lots), itemStyle: { color: '#EA4C4C' } },
      { name: '投信', type: 'bar', data: rows.value.map((r) => r.trust_lots), itemStyle: { color: '#E6A23C' } },
      { name: '自營', type: 'bar', data: rows.value.map((r) => r.dealer_lots), itemStyle: { color: '#409EFF' } },
      { name: '合計累積', type: 'line', yAxisIndex: 1, showSymbol: false, data: cumTotal,
        lineStyle: { color: '#909399', width: 2 }, itemStyle: { color: '#909399' } },
    ],
  }, true)
  chart.resize()
}

async function load() {
  const seq = ++loadSeq
  const sid = props.stockId
  const curTf = tf.value
  try {
    const needDaily = curTf !== 'D' && dailyStockId.value !== sid
    const [data, dailyData] = await Promise.all([
      getInstTrades(sid, curTf, BARS[curTf]),
      needDaily ? getInstTrades(sid, 'D', BARS.D) : Promise.resolve(null),
    ])
    if (seq !== loadSeq) return
    rows.value = data || []
    if (curTf === 'D') {
      dailyRows.value = rows.value
      dailyStockId.value = sid
    } else if (dailyData) {
      dailyRows.value = dailyData
      dailyStockId.value = sid
    }
    render()
  } catch (e) {
    if (seq !== loadSeq) return
    ElMessage.error('載入法人買賣失敗：' + (e?.response?.data?.detail || e.message))
  }
}
function onResize() {
  if (!el.value?.clientWidth || !el.value?.clientHeight) return
  if (chart) chart.resize()
  else if (rows.value.length) render()
}

onMounted(() => {
  if (typeof ResizeObserver !== 'undefined' && el.value) {
    resizeObserver = new ResizeObserver(onResize)
    resizeObserver.observe(el.value)
  }
  load()
  window.addEventListener('resize', onResize)
})
watch([tf, () => props.stockId], load)
onBeforeUnmount(() => { resizeObserver?.disconnect(); window.removeEventListener('resize', onResize); if (chart) chart.dispose() })
</script>

<template>
  <div>
    <!-- 近 5 / 10 / 20 個交易日累積摘要 -->
    <div v-if="dailyRows.length" class="inst-window-grid">
      <div v-for="w in windowSummaries" :key="w.days" class="inst-window-card">
        <div class="inst-window-head">
          <span class="inst-window-title">近 {{ w.days }} 日累積</span>
          <span class="inst-window-range">
            {{ shortRange(w) }}<template v-if="w.actualDays < w.days">（共 {{ w.actualDays }} 日）</template>
          </span>
        </div>
        <div class="inst-window-total" :style="{ color: clr(w.total) || undefined }">
          {{ sign(w.total) }} <span class="inst-window-unit">張</span>
        </div>
        <div class="inst-window-breakdown">
          <span>外資 <b :style="{ color: clr(w.foreign) || undefined }">{{ sign(w.foreign) }}</b></span>
          <span>投信 <b :style="{ color: clr(w.trust) || undefined }">{{ sign(w.trust) }}</b></span>
          <span>自營 <b :style="{ color: clr(w.dealer) || undefined }">{{ sign(w.dealer) }}</b></span>
        </div>
      </div>
    </div>

    <div class="inst-toolbar">
      <el-radio-group v-model="tf" size="small">
        <el-radio-button value="D">日</el-radio-button>
        <el-radio-button value="W">週</el-radio-button>
        <el-radio-button value="M">月</el-radio-button>
        <el-radio-button value="Q">季</el-radio-button>
      </el-radio-group>
      <span class="inst-hint">單位：張（正＝買超、負＝賣超）；外資含外資自營、自營含避險；灰線為圖表區間累計</span>
    </div>

    <div ref="el" style="width: 100%; height: 260px"></div>

    <el-table :data="tableRows" height="320" size="small" stripe style="margin-top: 8px">
      <el-table-column label="日期" width="110"><template #default="{ row }">{{ dstr(row.trade_date) }}</template></el-table-column>
      <el-table-column label="外資" align="right"><template #default="{ row }"><span :style="{ color: clr(row.foreign_lots) }">{{ sign(row.foreign_lots) }}</span></template></el-table-column>
      <el-table-column label="投信" align="right"><template #default="{ row }"><span :style="{ color: clr(row.trust_lots) }">{{ sign(row.trust_lots) }}</span></template></el-table-column>
      <el-table-column label="自營" align="right"><template #default="{ row }"><span :style="{ color: clr(row.dealer_lots) }">{{ sign(row.dealer_lots) }}</span></template></el-table-column>
      <el-table-column label="合計" align="right"><template #default="{ row }"><b :style="{ color: clr(row.total_lots) }">{{ sign(row.total_lots) }}</b></template></el-table-column>
    </el-table>
  </div>
</template>

<style scoped>
.inst-window-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin-bottom: 12px;
}

.inst-window-card {
  padding: 10px 12px;
  border: 1px solid #ebeef5;
  border-radius: 8px;
  background: #fafafa;
}

.inst-window-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 6px;
  margin-bottom: 4px;
}

.inst-window-title {
  font-size: 13px;
  font-weight: 600;
  color: #303133;
}

.inst-window-range {
  font-size: 11px;
  color: #909399;
}

.inst-window-total {
  font-size: 18px;
  font-weight: 700;
  line-height: 1.3;
  color: #303133;
  margin-bottom: 6px;
}

.inst-window-unit {
  font-size: 12px;
  font-weight: 400;
  color: #909399;
}

.inst-window-breakdown {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 12px;
  font-size: 12px;
  color: #606266;
}

.inst-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 10px;
  margin-bottom: 8px;
}

.inst-hint {
  color: #999;
  font-size: 12px;
}

@media (max-width: 768px) {
  .inst-window-grid {
    grid-template-columns: 1fr;
  }
}
</style>
