<script setup>
import { computed, onMounted, ref } from 'vue'
import { getLinScreener } from '../api'
import LinFamiliarWatchlist from '../components/LinFamiliarWatchlist.vue'
import LinForwardBoard from '../components/LinForwardBoard.vue'
import LinQuotaWatchlist from '../components/LinQuotaWatchlist.vue'
import LinPredictionBoard from '../components/LinPredictionBoard.vue'
import LinHoldings from '../components/LinHoldings.vue'
import LinNewWatchlist from '../components/LinNewWatchlist.vue'
import LinWeeklyWarmup from '../components/LinWeeklyWarmup.vue'

const data = ref(null)
const watchTab = ref('familiar')
const asof = ref('')
const engine = ref('E2')
const status = ref('all')
const busy = ref(false)
const error = ref('')
const selected = computed(() => data.value?.strategies.find(s => s.id === engine.value))
const rows = computed(() => (data.value?.rows || []).filter(r => r.engine === engine.value &&
  (status.value === 'all' || r.status === status.value)))
const number = v => v == null ? '—' : Number(v).toLocaleString('zh-TW', { maximumFractionDigits: 2 })
const pct = v => v == null ? '—' : number(v) + '%'
const points = v => v == null ? '—' : Math.round(v).toLocaleString('zh-TW')
const qualifiedText = { E1: '符合條件，僅供觀察', E2: '符合條件，模擬追蹤', Q: '符合條件，觀察中' }
async function load(day = asof.value) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  data.value = null
  try {
    data.value = await getLinScreener(day || undefined)
    asof.value = data.value.as_of
  } catch (e) {
    error.value = e.response?.data?.detail || '無法取得選股資料，請確認後端服務。'
  } finally {
    busy.value = false
  }
}
function download() {
  const columns = ['signal_day', 'engine', 'stock', 'name', 'status', 'reason', 'close', 'yoy3', 'L1', 'L2', 'neck', 'to_neck_pct', 'fm20', 'f5_lots', 'seed', 'order', 'q', 'shapes', 'ext_pct', 'vol_ratio', 'priority']
  const labels = ['訊號日', '策略', '代號', '名稱', '狀態', '原因', '還原收盤', '近三月營收年增%', '左腳', '右腳', '頸線', '距頸線%', '融資減且外資買', '五日外資張數', '核心受惠股', '先買順序', '型態符合項數', '符合的型態', '高於50日線%', '量比', '排序分數']
  const quote = v => '"' + String(v ?? '').replaceAll('"', '""') + '"'
  const csv = [labels, ...rows.value.map(r => columns.map(k => k === 'status' ? (r[k] === 'qualified' ? '符合條件' : '跳過') : r[k]))]
    .map(row => row.map(quote).join(',')).join('\r\n')
  const url = URL.createObjectURL(new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = `強哥選股_${engine.value}_${data.value.as_of}.csv`
  a.click()
  URL.revokeObjectURL(url)
}
onMounted(() => load())
</script>

<template>
  <main class="lin-screen" v-loading="busy">
    <header><div><h1>強哥雙策略選股</h1><p>第十一輪收斂規則 · AI 硬體週線突破與右側底部觀察，另列研究基準、週間突破預熱、熟股／新股觀察與前瞻對帳看板</p></div>
      <span><router-link to="/lin-overview">研究總整理</router-link>　<router-link to="/lin-streams">查看直播研究</router-link></span>
    </header>
    <div class="toolbar">
      <label>訊號日 <input v-model="asof" type="date" :disabled="busy" :max="data?.data_last_day" /></label>
      <el-button type="primary" :disabled="busy" @click="load()">查詢</el-button>
      <el-button :disabled="busy" @click="load('')">最新交易日</el-button>
      <el-button v-if="data?.latest_thursday" :disabled="busy" @click="load(data.latest_thursday)">最近週四 {{ data.latest_thursday }}</el-button>
    </div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <template v-if="data">
      <p class="meta">訊號日 {{ data.as_of }} · 行情快取截至 {{ data.data_last_day }} · 加權指數截至 {{ data.market.index_last_day || '缺漏' }}</p>
      <el-alert v-for="w in data.warnings" :key="w" :title="w" type="warning" :closable="false" />
      <div class="market">
        <div><span>科技指數距 60 日高點</span><strong>{{ pct(data.market.drawdown_pct) }}</strong></div>
        <div><span>科技指數當日／季線</span><strong>{{ data.market.eq_up ? '收漲' : '未收漲' }} · {{ data.market.eq_above_ma60 ? '季線上' : '季線下' }}</strong></div>
        <div><span>加權站上季線（{{ points(data.market.taiex) }}／{{ points(data.market.taiex_ma60) }}）</span><strong>{{ data.market.above_ma60 == null ? '資料不足' : data.market.above_ma60 ? '是' : '否' }}</strong></div>
        <div :class="{ 'bear-alert': data.market.bear_exit }"><span>空頭清倉防線（雙破季線）</span><strong>{{ data.market.bear_exit == null ? '資料不足' : data.market.bear_exit ? '觸發清倉' : '安全續抱' }}</strong></div>
      </div>
      <div class="strategies">
        <button v-for="s in data.strategies" :key="s.id" type="button" :aria-pressed="engine === s.id" @click="engine = s.id">
          <span>{{ s.usage }}</span><h2>{{ s.name }}</h2><p>{{ s.state }}</p>
          <strong>{{ s.qualified }} 檔符合 · {{ s.blocked }} 檔跳過</strong>
        </button>
      </div>
      <section>
        <h2>{{ selected.name }}選股結果</h2>
        <div class="toolbar">
          <el-radio-group v-model="status"><el-radio-button value="all">全部訊號</el-radio-button><el-radio-button value="qualified">符合條件</el-radio-button><el-radio-button value="blocked">跳過</el-radio-button></el-radio-group>
          <el-button :disabled="!rows.length" @click="download">匯出目前清單 CSV</el-button>
        </div>
        <el-table :data="rows" stripe empty-text="此日期與篩選條件沒有訊號，請查看上方策略狀態。" style="width:100%">
          <el-table-column label="股票" min-width="150"><template #default="{ row }"><router-link :to="'/stock/' + row.stock">{{ row.stock }} {{ row.name }}</router-link></template></el-table-column>
          <el-table-column label="狀態／原因" min-width="180"><template #default="{ row }">{{ row.status === 'qualified' ? qualifiedText[engine] : '跳過，' + row.reason }}</template></el-table-column>
          <el-table-column label="還原收盤" min-width="110"><template #default="{ row }">{{ number(row.close) }}</template></el-table-column>
          <el-table-column label="三月營收年增" min-width="135"><template #default="{ row }">{{ pct(row.yoy3) }}</template></el-table-column>
          <template v-if="engine === 'E1'">
            <el-table-column label="左腳／右腳" min-width="140"><template #default="{ row }">{{ number(row.L1) }} / {{ number(row.L2) }}</template></el-table-column>
            <el-table-column label="頸線／距離" min-width="140"><template #default="{ row }">{{ number(row.neck) }} / {{ pct(row.to_neck_pct) }}</template></el-table-column>
            <el-table-column label="融資減＋外資買" min-width="140"><template #default="{ row }">{{ row.fm20 ? '是' : '否／資料不足' }}</template></el-table-column>
            <el-table-column label="五日外資（張）" min-width="135"><template #default="{ row }">{{ number(row.f5_lots) }}</template></el-table-column>
          </template>
          <el-table-column v-else-if="engine === 'E2'" label="核心／受惠股" min-width="140"><template #default="{ row }">{{ row.seed ? '是，優先觀察' : '否' }}</template></el-table-column>
          <template v-else>
            <el-table-column label="先買順序" min-width="190"><template #default="{ row }">{{ row.order }}</template></el-table-column>
            <el-table-column label="型態符合" min-width="230"><template #default="{ row }">{{ row.q }}／4（{{ row.shapes }}）</template></el-table-column>
            <el-table-column label="高於 50 日線" min-width="125"><template #default="{ row }">{{ pct(row.ext_pct) }}</template></el-table-column>
          </template>
        </el-table>
        <p>清單依研究排序排列，同分以股票代號排序。價格為還原價。「符合條件」代表通過固定規則。</p>
      </section>
      <section v-if="data.weekly_warmup"><LinWeeklyWarmup :warmup="data.weekly_warmup" :engine="engine" :above-ma60="data.market.above_ma60" /></section>
      <section>
        <el-tabs v-model="watchTab">
          <el-tab-pane
            v-if="data.familiar_watchlist"
            :label="`熟股口袋觀察（近20場 ${data.familiar_watchlist.pocket_ready_count} 檔／全部熟股 ${data.familiar_watchlist.seen_ready_count} 檔）`"
            name="familiar"
          >
            <LinFamiliarWatchlist :watchlist="data.familiar_watchlist" />
          </el-tab-pane>
          <el-tab-pane
            v-if="data.new_watchlist"
            :label="`獨立新股觀察（未見股 ${data.new_watchlist.unseen_count} 檔）`"
            name="new"
          >
            <LinNewWatchlist :watchlist="data.new_watchlist" />
          </el-tab-pane>
          <el-tab-pane name="quota" label="12＋4＋4 觀察" lazy>
            <LinQuotaWatchlist :key="data.as_of" :day="data.as_of" />
          </el-tab-pane>
        </el-tabs>
      </section>
    </template>
    <section><LinPredictionBoard @changed="load()" /></section>
    <section><LinForwardBoard /></section>
    <section><LinHoldings /></section>
    <template v-if="data">
      <section><h2>固定篩選規則</h2><ul><li v-for="rule in selected.rules" :key="rule">{{ rule }}</li></ul>
        <p>{{ data.exit_rules }}</p><p>{{ data.limitations }}</p>
      </section>
    </template>
  </main>
</template>

<style scoped>
.lin-screen { max-width: 1400px; margin: auto; padding: 24px; color: #243246; }
header, .toolbar { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
header { justify-content: space-between; margin-bottom: 24px; }
h1 { margin: 0; font-size: 28px; } h2 { font-size: 19px; }
p, .meta { color: #596a7e; line-height: 1.7; }
input { padding: 8px; border: 1px solid #ccd4df; border-radius: 5px; font: inherit; }
.market, .strategies { display: grid; gap: 16px; margin: 24px 0; }
.market { grid-template-columns: repeat(4, 1fr); }
.market > div { padding: 18px; background: #f1f5f9; border-radius: 10px; }
.market > div.bear-alert { background: #fef2f2; border: 1px solid #fecaca; color: #991b1b; }
.market span, .market strong { display: block; } .market strong { font-size: 22px; margin-top: 10px; }
.strategies { grid-template-columns: repeat(3, 1fr); }
.strategies button { text-align: left; border: 2px solid #dce4ee; border-radius: 12px; padding: 20px; background: white; cursor: pointer; color: inherit; font: inherit; }
.strategies button[aria-pressed=true] { border-color: #2563eb; background: #eff6ff; }
section { margin: 24px 0; padding: 20px; border: 1px solid #dce4ee; border-radius: 12px; background: white; }
.toolbar { margin-bottom: 16px; } li { margin: 8px 0; line-height: 1.6; }
:deep(.el-alert) { margin: 10px 0; }
@media (max-width: 960px) { .market { grid-template-columns: repeat(2, 1fr); } .strategies { grid-template-columns: 1fr; } }
@media (max-width: 650px) { .lin-screen { padding: 12px; } .market, .strategies { grid-template-columns: 1fr; } }
</style>
