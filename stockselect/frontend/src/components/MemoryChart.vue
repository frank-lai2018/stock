<script setup>
import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { monthsBack, weeklyAverage, overlay, price, rangeStats } from '../utils/memory'

const props = defineProps({ points: Array, stock: Object, today: String, title: String })
const canvas = ref()
const span = ref(3)
const showStock = ref(true)
const start = computed(() => monthsBack(props.today, span.value))
const visible = computed(() => props.points.filter(([d]) => d >= start.value))
const stats = computed(() => rangeStats(visible.value))
const normalized = computed(() => showStock.value && overlay(visible.value, props.stock.history))
const lines = computed(() => {
  const dual = normalized.value
  const quote = dual?.quote || visible.value
  const series = []
  const line = (name, data, color, width = 2, type = 'solid') => {
    if (!data.some(p => p[1] != null)) return
    series.push({ name, type: 'line', data, showSymbol: data.length < 28, symbol: 'circle', symbolSize: 6,
      lineStyle: { color, width, type }, itemStyle: { color }, emphasis: { focus: 'series' },
      areaStyle: series.length ? undefined : { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
        { offset: 0, color: color + '28' }, { offset: 1, color: color + '02' },
      ]) } })
  }
  line('報價', quote, '#265bdc', 2.6)
  if (dual || (showStock.value && !quote.length)) {
    line(props.stock.name || props.stock.code,
      dual?.stock || props.stock.history.filter(([day]) => day >= start.value), '#07867c', 1.8)
  }
  for (const weeks of [4, 13]) {
    const data = weeklyAverage(props.points, weeks).filter(([d]) => d >= (dual?.day || start.value))
      .map(([day, v]) => [day, dual && v != null ? v / dual.divisor * 100 : v])
    line(weeks + ' 週均', data, weeks === 4 ? '#cb7917' : '#8856cc', 1.6, 'dashed')
  }
  return series
})
let chart, resize
function draw() {
  if (!chart) return
  chart.setOption({
    animation: false, useUTC: true, grid: { left: 4, right: 22, top: 18, bottom: 36, containLabel: true },
    legend: { bottom: 0, itemWidth: 18, itemHeight: 8, textStyle: { color: '#51617c' } },
    tooltip: { trigger: 'axis', renderMode: 'richText', confine: true, valueFormatter: price },
    xAxis: { type: 'time', splitNumber: 4, axisLabel: { hideOverlap: true, color: '#66748c',
      formatter: span.value > 6 ? '{yyyy}/{MM}' : '{MM}/{dd}' }, axisLine: { lineStyle: { color: '#dce3f0' } } },
    yAxis: { type: 'value', scale: true, splitNumber: 4, axisLabel: { color: '#66748c' },
      splitLine: { lineStyle: { color: '#e7ecf3', type: 'dashed' } } },
    series: lines.value,
  }, true)
}
onMounted(() => {
  chart = echarts.init(canvas.value)
  resize = new ResizeObserver(() => chart?.resize())
  resize.observe(canvas.value)
  draw()
})
watch(lines, draw, { flush: 'post' })
onBeforeUnmount(() => { resize?.disconnect(); chart?.dispose(); chart = null })
</script>

<template>
  <div class="line-head">
    <h3>{{ title }}</h3>
    <div class="ranges">
      <button v-for="[n, label] in [[1,'1月'],[3,'3月'],[6,'半年'],[12,'1年'],[36,'3年']]" :key="n"
        :aria-pressed="span === n" @click="span = n">{{ label }}</button>
    </div>
  </div>
  <div class="stats">
    <div><small>區間低點 USD</small><b>{{ price(stats.low) }}</b></div>
    <div><small>區間高點 USD</small><b>{{ price(stats.high) }}</b></div>
    <div><small>目前價格百分位</small><b>{{ stats.rank == null ? '—' : stats.rank + '%' }}</b></div>
  </div>
  <div class="graph">
    <div ref="canvas" class="canvas"></div>
    <span v-if="!lines.length">區間內沒有資料，請切換期間或匯入報價</span>
  </div>
  <div class="line-head">
    <el-checkbox v-model="showStock">疊加 {{ stock.name || stock.code }}</el-checkbox>
    <small>{{ normalized ? '指數（起點 100）' : visible.length ? '報價（美元）' : '還原股價（新台幣）' }}</small>
  </div>
  <small v-if="normalized">
    報價基準 {{ normalized.day }}，股價基準 {{ normalized.stockDay }}。{{ normalized.quote.length === 1 ? '僅一筆報價，尚無趨勢。' : '依報價日對照，公布可能較晚。' }}
  </small>
  <small v-else-if="!visible.length">此期間無報價。{{ lines.length ? '僅顯示個股走勢。' : '' }}</small>
  <small v-else-if="showStock">無同期股價，只顯示報價。</small>
  <small v-else>每週取最後一筆，連續滿 4 週或 13 週才顯示對應均線。</small>
</template>

<style scoped>
.line-head, .ranges, .stats { display:flex; align-items:center }
.line-head { flex-wrap:wrap; gap:6px; justify-content:space-between }
h3 { margin:0; font-size:16px }
.ranges { background:#f1f4f9; border-radius:7px; padding:3px }
.ranges button { background:none; font-size:12px; border:none; color:#55657c; cursor:pointer; padding:4px 8px; border-radius:5px }
.ranges button[aria-pressed=true] { color:#2054c8; background:white; box-shadow:0 1px 4px #17375a19; font-weight:700 }
.stats { margin:14px 0 0 }
.stats div { flex:1; padding-left:12px; border-left:1px solid #e7edf4 }
.stats div:first-child { padding:0; border:0 }
b { display:block; font-size:18px; margin-top:4px }
small { font-size:12px; color:#607089; line-height:1.6 }
.graph { position:relative }
.canvas { height:242px; width:100% }
.graph span { position:absolute; inset:0; background:white; display:grid; place-items:center; color:#61738d; font-size:13px }
</style>
