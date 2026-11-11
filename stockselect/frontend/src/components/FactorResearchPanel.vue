<script setup>
import { onMounted, ref } from 'vue'
import { getFactorResearch } from '../api'

const report = ref({})
const loading = ref(false)
const error = ref('')
const pct = value => value == null ? '—' : `${(value * 100).toFixed(2)}%`
const number = value => value == null ? '—' : Number(value).toLocaleString('zh-TW')
const multiple = value => value == null ? '—' : `${value.toFixed(2)} 倍`
const pointDelta = value => `${value > 0 ? '+' : ''}${(value * 100).toFixed(2)} 個百分點`

async function load() {
  loading.value = true
  error.value = ''
  try {
    report.value = await getFactorResearch()
  } catch {
    error.value = '讀取因子研究失敗'
  } finally {
    loading.value = false
  }
}

function comparisons(factor) {
  return [
    { name: '同日全候選 RS', ...factor.full_rs },
    { name: '同日同資料 RS（對照）', ...factor.matched_rs },
    { name: '加因子＋RS', ...factor.factor_rs },
  ]
}

function insufficient(factor) {
  if (factor.status === 'insufficient_trades') {
    return `對照完成 ${factor.control_trades} 筆交易，未達 ${report.value.min_control_trades} 筆門檻。`
  }
  if (factor.status === 'insufficient_followup') return '最後訊號尚未滿 20 個交易日的結算期。'
  return `可比較 ${factor.signal_days} 日，未達 ${report.value.min_signal_days} 日門檻。`
}

onMounted(load)
</script>

<template>
  <section v-loading="loading">
    <div class="title-row">
      <h2>單因子增量研究</h2>
      <el-button :loading="loading" @click="load">重新讀取</el-button>
    </div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <template v-else-if="report.variants?.length">
      <p>訊號掃描 {{ report.signal_start }}～{{ report.signal_end }}。各因子依可用資料取相同訊號日與股票做配對比較。</p>
      <p class="muted">各組採趨勢模板、RS 排序、動能 20 日出場、8% 停損、整張交易及 {{ number(report.capital) }} 元初始資金，包含成本及滑價。資料以台灣時間當日 20:00 為界。</p>
      <el-card v-for="factor in report.variants" :key="factor.code" shadow="never" class="factor">
        <template #header><b>{{ factor.label }}</b></template>
        <p>{{ factor.rule }}</p>
        <p class="muted">
          可比較 {{ factor.signal_days }} 日，資料可用 {{ number(factor.available) }}／{{ number(factor.candidates) }} 檔次，通過 {{ number(factor.passed) }} 檔次。
        </p>
        <template v-if="factor.status === 'historical'">
          <p>訊號 {{ factor.signal_start }}～{{ factor.signal_end }}，結算至 {{ factor.data_end }}。因子組相對同資料對照的報酬差為 {{ pointDelta(factor.return_delta) }}。</p>
          <el-table :data="comparisons(factor)" border>
            <el-table-column prop="name" label="比較組" min-width="175" />
            <el-table-column label="組合報酬" width="110"><template #default="{ row }">{{ pct(row.total_return) }}</template></el-table-column>
            <el-table-column label="最大回撤" width="110"><template #default="{ row }">{{ pct(row.max_drawdown) }}</template></el-table-column>
            <el-table-column label="平均曝險" width="110"><template #default="{ row }">{{ pct(row.mean_exposure) }}</template></el-table-column>
            <el-table-column label="換手／初始資金" width="135"><template #default="{ row }">{{ multiple(row.turnover) }}</template></el-table-column>
            <el-table-column prop="trades" label="完成交易" width="95" />
          </el-table>
        </template>
        <el-alert v-else :title="insufficient(factor)" type="info" :closable="false" />
      </el-card>
      <p class="muted">營收採推估可得日。集保及 ETF 使用庫內取得時間限制，歷史修訂與晚報仍可能影響資料涵蓋。研究採現行股票主檔，結果屬歷史樣本。</p>
    </template>
    <el-empty v-else :description="report.message || '等待研究報告'" />
  </section>
</template>

<style scoped>
.title-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.factor { margin: 12px 0; }
.muted { color: #73767a; }
</style>
