<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { Cpu, Refresh, Upload } from '@element-plus/icons-vue'
import { getMemory } from '../api'
import MemoryChart from '../components/MemoryChart.vue'
import MemoryImport from '../components/MemoryImport.vue'
import { change, compareStock, kinds, price, spark, summary, tone } from '../utils/memory'

const board = ref()
const loading = ref(false)
const error = ref('')
const dialog = ref(false)
const selected = ref('')
const kind = ref('spot')
const specs = reactive({})
const stockId = ref('')
const relatedOnly = ref(false)
const historyPage = ref(1)
const groups = computed(() => board.value.groups)
const index = computed(() => {
  const entries = new Map()
  for (const q of board.value.history) {
    const id = q.series + '/' + q.kind
    if (!entries.has(id)) entries.set(id, [])
    entries.get(id).push(q)
  }
  return entries
})
const records = (series, type) => index.value.get(series + '/' + type) || []
const rows = computed(() => groups.value.map(g => {
  const key = specs[g.name]
  const data = records(key, kind.value)
  const points = data.map(q => [q.day, q.usd])
  return { ...g, key, data, points, desc: g.specs.find(([k]) => k === key)[1], last: data.at(-1),
    ...summary(points, board.value.today, kind.value) }
}))
const active = computed(() => rows.value.find(g => g.key === selected.value))
const linked = computed(() => {
  const stocks = board.value.stocks
  const ids = active.value.codes
  const rest = relatedOnly.value ? [] : Object.keys(stocks).filter(id => !ids.includes(id))
  return [...ids, ...rest].map(id => ({ ...stocks[id], related: ids.includes(id),
    ...compareStock(stocks[id].history, active.value) }))
})
const history = computed(() => board.value.history.filter(q => q.series === selected.value)
  .sort((a, b) => b.day.localeCompare(a.day) || b.published.localeCompare(a.published)))
const displayHistory = computed(() => history.value.slice((historyPage.value - 1) * 8, historyPage.value * 8))
const total = computed(() => rows.value.filter(r => r.last).length)
const signed = n => n == null ? '—' : (n > 0 ? '+' : '') + n.toLocaleString('en-US', { maximumFractionDigits: 3 })

function select(key, code = '') {
  const group = groups.value.find(g => g.specs.some(([k]) => k === key))
  specs[group.name] = key
  selected.value = key
  stockId.value = code || (group.codes.includes(stockId.value) ? stockId.value : group.codes[0])
  historyPage.value = 1
}
function switchKind(type) {
  kind.value = type
  for (const g of groups.value) {
    const match = g.specs.find(([key]) => records(key, type).length)
    if (match && !records(specs[g.name], type).length) {
      if (selected.value === specs[g.name]) select(match[0])
      else specs[g.name] = match[0]
    }
  }
}
function linkStock(s) {
  stockId.value = s.code
  document.getElementById('memory-chart').scrollIntoView({ behavior: 'smooth', block: 'nearest' })
}
async function reload(saved) {
  loading.value = true
  error.value = ''
  try {
    board.value = await getMemory()
    if (!selected.value) {
      for (const g of groups.value) {
        const ranked = [...g.specs].sort(([a], [b]) => records(b, kind.value).length - records(a, kind.value).length)
        specs[g.name] = ranked[0][0]
      }
      select((rows.value.find(r => r.points.length >= 2) || rows.value.find(r => r.last) || rows.value[0]).key)
    }
    if (saved) {
      if (saved.kind !== 'outlook') switchKind(saved.kind)
      select(saved.series)
    }
    historyPage.value = 1
  } catch (e) {
    error.value = e.response?.data?.detail || '無法讀取資料，請確認後端已更新後重試'
  } finally { loading.value = false }
}
onMounted(() => reload())
</script>

<template>
  <section class="memory" v-loading="loading">
    <header>
      <div class="title"><span class="chip"><el-icon size="23"><Cpu /></el-icon></span>
        <div><h1>記憶體報價</h1><small>8 類產品　／　美元均價　／　台北時間</small></div>
      </div>
      <div class="actions">
        <el-button :icon="Refresh" @click="reload()">重新整理</el-button>
        <el-button type="primary" :icon="Upload" :disabled="!board" @click="dialog = true">報價管理</el-button>
      </div>
    </header>
    <el-alert v-if="error" type="error" :title="error" :closable="false" />
    <template v-if="board">
      <el-alert v-if="board.setup" type="warning" :title="board.setup" :closable="false" />
      <el-alert v-if="board.missing.length" type="warning" title="台股基本資料表尚未齊備，部分比較暫無資料" :closable="false" />
      <div class="columns">
        <article class="quotes">
          <div class="heading">
            <div><h2>報價總覽</h2><small>已收錄 {{ total }} / 8 類{{ total ? '（目前規格）' : '' }}</small></div>
            <div class="switch">
              <button v-for="t in ['spot','contract']" :key="t" :aria-pressed="kind === t" @click="switchKind(t)">{{ kinds[t] }}價</button>
            </div>
          </div>
          <div class="scroll">
            <table>
              <thead><tr><th>產品／規格</th><th>均價 USD</th><th>較前次</th><th>近一週</th><th>近一月</th><th>近 12 筆</th><th>資料日</th></tr></thead>
              <tbody>
                <tr v-for="r in rows" :key="r.name" :class="{ picked: r.key === selected }" @click="select(r.key)">
                  <td><button class="product" @click.stop="select(r.key)">{{ r.name }}</button>
                    <select v-if="r.specs.length > 1" :aria-label="r.name + ' 規格'" :value="r.key" @change="select($event.target.value)" @click.stop>
                      <option v-for="[key, label] in r.specs" :value="key" :key="key">{{ label }}{{ records(key, kind).length ? ' •' : '' }}</option>
                    </select>
                    <small v-else>{{ r.desc }}</small>
                  </td>
                  <td><strong>{{ price(r.value) }}</strong><small v-if="r.last" :class="{ old: r.stale }">{{ r.day.slice(5) }} {{ r.stale ? '待更新' : '' }}</small></td>
                  <td v-for="field in ['previous','week','month']" :key="field" :class="tone(r[field])">{{ change(r[field]) }}</td>
                  <td><svg v-if="r.points.length > 1" width="66" height="24" viewBox="0 0 68 24" :class="tone(r.previous)" aria-hidden="true">
                    <polyline :points="spark(r.points.slice(-12))" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" />
                  </svg><span v-else class="muted">—</span></td>
                  <td><template v-if="r.last"><span :title="r.last.source + ' ｜ 公布 ' + r.last.published">{{ r.day }}</span><small :class="r.stale ? 'old' : tone(r.previous)">{{ r.status }}</small></template>
                    <small v-else>尚無報價</small></td>
                </tr>
              </tbody>
            </table>
          </div>
          <p class="foot">點選產品切換走勢，規格旁的 • 代表有資料。{{ kind === 'spot' ? '現貨超過 7 天' : '合約超過 45 天' }}標為待更新，缺少比較基準時顯示 —。</p>
        </article>
        <article id="memory-chart">
          <div class="heading">
            <div><h2>{{ active.name }}</h2><small>{{ active.desc }} · {{ kinds[kind] }}價</small></div>
            <select class="stock-select" aria-label="比較個股" v-model="stockId">
              <option v-for="s in Object.values(board.stocks)" :value="s.code" :key="s.code">{{ s.code }} {{ s.name }}{{ active.codes.includes(s.code) ? ' •' : '' }}</option>
            </select>
          </div>
          <MemoryChart :today="board.today" :stock="board.stocks[stockId]" :points="active.points" title="歷史走勢" />
          <div class="source" v-if="active.last">
            <strong>{{ active.day }}　{{ price(active.value) }} USD</strong>
            <span v-if="active.stale" class="old">　歷史報價</span>
            <small>公布 {{ active.last.published }}　·　{{ active.last.source }}</small>
          </div>
          <div v-else class="source">尚無這個規格的{{ kinds[kind] }}價。可在「報價管理」登錄或匯入。</div>
        </article>
      </div>
      <article class="stocks">
        <div class="heading">
          <div><h2>台股連動</h2>
            <small>{{ board.dates[0] || '尚無股價' }}　·　{{ active.name }} 相關個股優先　·　法人近 5 個交易日淨買賣（張）</small>
          </div>
          <el-checkbox v-model="relatedOnly">只看相關 {{ active.codes.length }} 檔</el-checkbox>
        </div>
        <div class="scroll">
          <table>
            <thead><tr><th>公司／角色</th><th>收盤價</th><th>股價近一月</th><th>同期股價</th><th>同期報價</th><th>股價減報價</th><th>月營收（億）</th><th>營收年增</th><th>外資</th><th>投信</th><th>自營商</th><th>走勢</th></tr></thead>
            <tbody>
              <tr v-for="s in linked" :key="s.code" :class="{ picked: s.code === stockId }">
                <td><router-link :to="'/stock/' + s.code">{{ s.code }} {{ s.name }}</router-link>
                  <small>{{ s.role }} <span v-if="s.related" class="tag">相關</span></small></td>
                <td>{{ price(s.close) }}<small v-if="s.latest !== board.dates[0]">{{ s.latest }}</small></td>
                <td :class="tone(s.monthly)">{{ change(s.monthly) }}</td>
                <td :class="tone(s.same)">{{ change(s.same) }}</td>
                <td :class="tone(active.month)">{{ change(active.month) }}</td>
                <td :class="tone(s.gap)">{{ s.gap == null ? '—' : signed(+s.gap.toFixed(2)) + ' pp' }}</td>
                <td>{{ s.revenue == null ? '—' : (s.revenue / 1e8).toFixed(2) }}<small>{{ s.revenue_month?.slice(0,7) }}</small></td>
                <td :class="tone(s.yoy_pct)">{{ change(s.yoy_pct) }}</td>
                <td v-for="key in ['foreign_net','trust','dealer']" :key="key" :class="tone(s[key])">{{ signed(s[key]) }}</td>
                <td><button class="compare" @click="linkStock(s)">{{ s.code === stockId ? '已選取' : '疊圖' }}</button></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="foot">{{ active.base ? '同期依報價日 ' + active.base + ' 至 ' + active.day + ' 計算，股價取當日或之前最近收盤。' : '缺少一個月的報價基準，暫無同期比較。' }}股價漲跌採還原收盤，缺值用收盤。pp 為百分點。關聯供觀察，未推定受惠方向。法人未滿 5 日不合計。</p>
      </article>
      <article>
        <div class="heading">
          <div><h2>報價與展望紀錄</h2><small>{{ active.name }} {{ active.desc }}　·　展望文字獨立保存，不納入漲跌</small></div>
          <el-pagination v-if="history.length > 8" v-model:current-page="historyPage" :page-size="8" :total="history.length" layout="prev, pager, next" size="small" />
        </div>
        <div v-if="history.length" class="scroll">
          <table class="history">
            <thead><tr><th>報價日</th><th>類型</th><th>美元均價</th><th>公布時間</th><th>資料來源</th><th>說明</th></tr></thead>
            <tbody>
              <tr v-for="q in displayHistory" :key="q.day + q.kind">
                <td>{{ q.day }}</td><td>{{ kinds[q.kind] }}</td><td>{{ price(q.usd) }}</td><td>{{ q.published }}</td>
                <td><a v-if="q.url" :href="q.url" target="_blank" rel="noopener noreferrer">{{ q.source }} ↗</a><span v-else>{{ q.source }}</span></td>
                <td>{{ q.note || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="foot">此規格尚無紀錄。現貨與合約分開統計，預估漲幅不作為實際價格。</p>
      </article>
    </template>
    <el-dialog v-model="dialog" title="報價管理" width="min(580px,94vw)" destroy-on-close>
      <MemoryImport v-if="dialog" :board="board" :selected="selected" :kind="kind" @refresh="reload" />
    </el-dialog>
  </section>
</template>

<style scoped src="./memory.css"></style>
