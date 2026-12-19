<script setup>
import { computed, ref } from 'vue'
import { getDeepPullback } from '../api'

const data = ref(null)
const loading = ref(false)
const error = ref('')
const labels = { original: '原強哥（日報）', deep: '深度回檔', combined: '兩者合併' }
const rows = computed(() => Object.entries(data.value?.backtest?.rows || {})
  .map(([key, row]) => ({ name: labels[key], ...row })))
const pct = value => value == null ? '—' : value.toFixed(2) + '%'
async function load() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  try {
    data.value = await getDeepPullback()
  } catch {
    data.value = null
    error.value = '讀取失敗，請確認行情資料與研究服務。'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <details @toggle="event => event.target.open && !data && load()">
    <summary>強勢股深度回檔轉強 <small>實驗觀察 · 不加入正式配置</small></summary>
    <p>RS ≥ 90、已公布單季 EPS 為正、20 日均額至少 2,000 萬。前一日收盤較前 20 日高點回落 15%～35%，近兩日最低價距支撐 3% 以內。今日守住支撐、收盤上漲，且出現紅 K、長下影、量縮或突破下降線之一。</p>
    <div class="bar">
      <strong>全市場觀察 {{ data?.as_of }}</strong>
      <span v-if="data && !data.warning">檢查 {{ data.scanned }} 檔高 RS 獲利股，符合 {{ data.items.length }} 檔</span>
      <el-button size="small" :loading="loading" @click="load">重新掃描</el-button>
    </div>
    <el-alert v-if="error || data?.warning" :title="error || data.warning" type="warning" :closable="false" />
    <template v-else-if="data">
      <p v-if="data.market?.above === true">加權指數站上 60 日線，實驗名單僅供觀察。</p>
      <p v-else class="blocked">{{ data.market?.above === false ? '加權指數未站上 60 日線' : '缺少大盤資料' }}，禁止開新倉。</p>
      <el-table :data="data.items" max-height="320" empty-text="本日無符合條件的股票" stripe>
        <el-table-column label="股票" min-width="150" fixed>
          <template #default="{ row }">{{ row.stock_id }} {{ row.name }}</template>
        </el-table-column>
        <el-table-column prop="rs" label="RS" width="65" />
        <el-table-column prop="eps" label="單季 EPS" width="96" />
        <el-table-column label="前日回檔" width="100">
          <template #default="{ row }">{{ pct(row.pullback_pct) }}</template>
        </el-table-column>
        <el-table-column prop="close" label="收盤" width="86" />
        <el-table-column label="支撐" min-width="145">
          <template #default="{ row }">{{ row.kind }} {{ row.support }}</template>
        </el-table-column>
        <el-table-column label="轉強條件" min-width="175">
          <template #default="{ row }">{{ row.reasons.join('、') }}</template>
        </el-table-column>
      </el-table>
    </template>
    <template v-if="rows.length">
      <h3>歷史模擬 · {{ data.backtest.start }} 至 {{ data.backtest.end }}</h3>
      <el-table :data="rows" stripe>
        <el-table-column prop="name" label="策略" min-width="155" fixed />
        <el-table-column prop="n" label="已平倉" width="90" />
        <el-table-column v-for="(label, key) in { win_pct: '淨勝率', avg: '平均每筆', total: '累積報酬', annualized: '年化報酬', max_dd: '最大回撤' }"
          :key="key" :label="label" min-width="105" align="right">
          <template #default="{ row }">{{ pct(row[key]) }}</template>
        </el-table-column>
      </el-table>
      <p>全市場獨立模擬，與下方直播場次及篩選分開。各組 100 萬元，單股交易，隔日開盤、雙邊各 0.1% 滑價、來回成本 0.6%。沿用 60 日大盤門檻、8% 停損、50 日線出場與 60 日持有限制。勝率按已平倉淨損益計算，累積報酬含期末持股市值。歷史股票池可能有存續偏誤。</p>
    </template>
  </details>
</template>

<style scoped>
details{margin:16px 0;padding:14px 18px;border:1px solid #cedded;border-radius:10px;background:white}
summary{font-weight:650;cursor:pointer;color:#193f65}
small{font-weight:400;color:#536982;margin-left:10px}
p,.bar{color:#536982;line-height:1.7;font-size:14px}
.bar{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
h3{font-size:16px;margin:24px 0 8px}
.blocked{color:#944812;font-weight:600}
</style>
