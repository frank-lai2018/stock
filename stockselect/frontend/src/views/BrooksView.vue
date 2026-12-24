<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { getBrooks } from '../api'
import { BASKET_SHARE, COUNTS, csvText, planBasket, recordResult } from '../utils/brooksPlan'

const KEEP = 'brooks-plan'
const saved = (() => { try { return JSON.parse(localStorage.getItem(KEEP)) || {} } catch { return {} } })()
const data = ref(null)
const busy = ref(false)
const error = ref('')
const count = ref(COUNTS.includes(saved.count) ? saved.count : 20)
const money = ref(Number(saved.money) > 0 ? String(saved.money) : '')
const pool = ref(saved.pool === 'elec' ? 'elec' : 'all')

const market = computed(() => data.value?.market || {})
const main = computed(() => (data.value?.strategies || []).find((s) => s.id === 'S1') || {})
const others = computed(() => (data.value?.strategies || []).filter((s) => s.id !== 'S1'))
const activeList = computed(() => pool.value === 'elec' && data.value?.list_elec?.length ? data.value.list_elec : data.value?.list)
const activeEligible = computed(() => pool.value === 'elec' && data.value?.list_elec?.length ? data.value.eligible_elec : data.value?.eligible)
const plan = computed(() => planBasket(activeList.value, { money: money.value, count: count.value }))
const number = (v, digits = 2, fixed = false) => v == null ? '—' : Number(v).toLocaleString('zh-TW', { maximumFractionDigits: digits, minimumFractionDigits: fixed ? digits : 0 })
const withComma = (v) => String(v ?? '').replace(/\B(?=(\d{3})+(?!\d))/g, ',')
const onlyDigits = (v) => String(v ?? '').replace(/\D/g, '')
const signed = (v, digits = 1) => v == null ? '—' : (v > 0 ? '+' : v < 0 ? '−' : '') + number(Math.abs(v), digits, true) + '%'
const tone = (v) => v == null || v === 0 ? '' : v > 0 ? 'up' : 'down'

watch([count, money, pool], () => { try { localStorage.setItem(KEEP, JSON.stringify({ count: count.value, money: money.value, pool: pool.value })) } catch { /* 無痕模式存不了，不影響使用 */ } })

async function load() {
  busy.value = true
  error.value = ''
  try {
    data.value = await getBrooks()
  } catch (e) {
    error.value = e.response?.data?.detail || '無法取得資料，請確認後端服務。'
  } finally {
    busy.value = false
  }
}
function download() {
  const text = csvText(['資料日', '名次', '代號', '名稱', '收盤', '離一年高點%', '60 日波動%', '20 日均成交額（億）', '可買股數'],
    plan.value.rows.map((r) => [data.value.as_of, r.rank, r.id, r.name, r.close, r.from_high, r.daily_move, r.amount, r.shares]))
  const url = URL.createObjectURL(new Blob(['\ufeff' + text], { type: 'text/csv;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = `Brooks月選_${pool.value === 'elec' ? '電子短期_' : ''}${data.value.as_of}.csv`
  a.click()
  URL.revokeObjectURL(url)
}
onMounted(load)
</script>

<template>
  <main class="brooks" v-loading="busy">
    <header>
      <div>
        <h1>Brooks 月選</h1>
        <p>每月最後一個交易日收盤後看一次，可以買就隔天開盤買一籃，達到目標整籃一起賣。</p>
      </div>
      <span v-if="data" class="meta">資料日 {{ data.as_of }}</span>
    </header>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <template v-if="data">
      <el-alert v-for="w in data.warnings" :key="w" :title="w" type="warning" :closable="false" />

      <section class="verdict" :class="market.allowed ? 'yes' : 'wait'">
        <h2>{{ market.allowed ? 'S1 可以買' : 'S1 現在不能買' }}</h2>
        <p>{{ market.reason }}{{ market.next }}</p>
        <p v-if="!data.is_month_end" class="note">今天不是月底，先用今天的收盤代替。正式結果以每月最後一個交易日收盤為準。</p>
        <dl>
          <div><dt>加權指數</dt><dd>{{ number(market.close, 0) }}</dd></div>
          <div><dt>20 個月均線</dt><dd>{{ number(market.ema20, 0) }}</dd></div>
          <div><dt>連續在均線之上</dt><dd>{{ market.run }} 個月</dd></div>
          <div><dt>和五年平均相比</dt><dd>{{ signed(market.above_five_year, 0) }}</dd></div>
        </dl>
        <p class="small"><b>買什麼</b>　{{ main.buy }}，{{ main.limit }}</p>
        <p class="small"><b>過去成績</b>　{{ main.stats }}</p>
      </section>

      <section>
        <h2>S1 以外的三種策略</h2>
        <div class="cards">
          <article v-for="s in others" :key="s.id">
            <div class="card-head"><h3>{{ s.id }}　{{ s.name }}</h3><span class="badge" :class="s.tone">{{ s.label }}</span></div>
            <p>{{ s.why }}</p>
            <p class="small"><b>買什麼</b>　{{ s.buy }}，{{ s.limit }}</p>
            <p class="small"><b>接下來</b>　{{ s.next }}</p>
            <p class="small"><b>過去成績</b>　{{ s.stats }}</p>
          </article>
        </div>
      </section>

      <section>
        <h2>S1 名單</h2>
        <el-alert v-if="!market.allowed" title="現在不能買，這份名單只供對照。" type="warning" :closable="false" />
        <el-alert v-if="pool === 'elec'" title="電子短期籃（S1電短，觀察選項）：大盤允許時買，整籃淨賺 10% 隔天開盤全部賣出、最多抱 120 個交易日、不停損。台股過去 85.0% 獲利、每籃 +5.9%，大盤走過頭時只有 31%，非獨立樣本外驗證，先做每月前瞻紀錄觀察。" type="info" :closable="false" />
        <div class="toolbar">
          <template v-if="data.list_elec?.length">
            <span>範圍</span>
            <el-radio-group v-model="pool">
              <el-radio-button value="all">全部（主力 S1）</el-radio-button>
              <el-radio-button value="elec">只選電子（S1電短）</el-radio-button>
            </el-radio-group>
          </template>
          <span>買幾檔</span>
          <el-radio-group v-model="count"><el-radio-button v-for="n in COUNTS" :key="n" :value="n">{{ n }} 檔</el-radio-button></el-radio-group>
          <label>總資金 <el-input v-model="money" class="money" inputmode="numeric" placeholder="選填" clearable :formatter="withComma" :parser="onlyDigits" /> 元</label>
          <el-button @click="download">下載 CSV</el-button>
        </div>
        <p v-if="money" class="meta">一籃最多用七成資金，也就是 {{ number(money * BASKET_SHARE, 0) }} 元，每檔約 {{ number(plan.each, 0) }} 元，依股數計算約花 {{ number(plan.used, 0) }} 元。</p>
        <el-table :data="plan.rows" stripe style="width: 100%">
          <el-table-column label="名次" prop="rank" width="70" />
          <el-table-column label="股票" min-width="150"><template #default="{ row }"><router-link :to="'/stock/' + row.id">{{ row.id }} {{ row.name }}</router-link></template></el-table-column>
          <el-table-column label="收盤" min-width="90" align="right"><template #default="{ row }">{{ number(row.close) }}</template></el-table-column>
          <el-table-column label="離一年高點" min-width="110" align="right"><template #default="{ row }">{{ signed(row.from_high) }}</template></el-table-column>
          <el-table-column label="60 日波動" min-width="105" align="right"><template #default="{ row }">{{ number(row.daily_move, 2, true) }}%</template></el-table-column>
          <el-table-column label="20 日均成交額" min-width="125" align="right"><template #default="{ row }">{{ number(row.amount, 2, true) }} 億</template></el-table-column>
          <el-table-column v-if="money" label="可買股數" min-width="100" align="right"><template #default="{ row }">{{ number(row.shares, 0) }}</template></el-table-column>
        </el-table>
        <p class="meta">從 {{ activeEligible }} 檔合格{{ pool === 'elec' && data.list_elec?.length ? '電子（含半導體）' : '' }}股票中，挑波動小、離一年高點近的前 {{ activeList?.length || 20 }} 檔。</p>
      </section>

      <section>
        <h2>每月名單與結果</h2>
        <p v-if="!data.records.length" class="empty">還沒有名單。第一份會在 {{ data.first_record }} 收盤後自動存下來，存過就不再更改。</p>
        <el-table v-else :data="data.records" :row-key="(r) => r.signal + r.strategy" stripe style="width: 100%">
          <el-table-column type="expand">
            <template #default="{ row }">
              <div class="stocks">
                <p class="meta">{{ row.reason }}　存檔時間 {{ row.recorded }}<template v-if="row.missing.length">　沒有成交價：{{ row.missing.join('、') }}</template></p>
                <router-link v-for="s in row.stocks" :key="s.id" :to="'/stock/' + s.id">{{ s.id }} {{ s.name }} <b :class="tone(s.pct)">{{ signed(s.pct) }}</b></router-link>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="月底" min-width="110"><template #default="{ row }">{{ row.signal }}</template></el-table-column>
          <el-table-column label="策略" prop="strategy" width="70" />
          <el-table-column label="當時能不能買" min-width="120"><template #default="{ row }">{{ row.allowed ? '可以' : '不能，只對照' }}</template></el-table-column>
          <el-table-column label="狀態" min-width="130"><template #default="{ row }">{{ row.state }}<template v-if="row.day">，第 {{ row.day }} 日</template></template></el-table-column>
          <el-table-column label="整籃" min-width="150" align="right"><template #default="{ row }"><b :class="tone(recordResult(row).value)">{{ signed(recordResult(row).value) }}</b><small>{{ recordResult(row).text }}</small></template></el-table-column>
          <el-table-column label="前 10 檔" min-width="95" align="right"><template #default="{ row }"><span :class="tone(row.avg10)">{{ signed(row.avg10) }}</span></template></el-table-column>
          <el-table-column label="同期加權指數" min-width="120" align="right"><template #default="{ row }"><span :class="tone(row.index)">{{ signed(row.index) }}</span></template></el-table-column>
          <el-table-column label="賣出目標" min-width="95" align="right"><template #default="{ row }">{{ row.goal == null ? '—' : '+' + row.goal + '%' }}</template></el-table-column>
        </el-table>
      </section>

      <section>
        <h2>規則</h2>
        <ul>
          <li><b>能不能買</b>　加權指數月收盤已連續 20 個月以上在 20 個月均線之上，或連續 15 個月以上的走勢結束還沒滿 10 個月，就不買。</li>
          <li><b>賣出</b>　整籃平均漲幅半年內達到 30%、一年內 25%、兩年內 20%、之後 15%，隔天開盤全部賣出。不停損，最長抱 960 個交易日，每月看一次就夠。</li>
          <li><b>合理期待</b>　每籃 85% 至 90% 獲利、平均 +14% 至 +17%，平均抱一年半。買在大空頭前一兩年會大賠，1997 年買的賠 46% 至 56%。</li>
          <li>以上都是歷史回測，實際結果請看上面的每月名單。完整說明在專案的 <code>ai_brook/I_Brooks_有效策略.md</code>。</li>
        </ul>
      </section>
    </template>
  </main>
</template>

<style scoped>
.brooks { max-width: 1200px; margin: auto; padding: 24px; color: #243246; }
header { display: flex; justify-content: space-between; align-items: flex-end; gap: 12px; flex-wrap: wrap; margin-bottom: 20px; }
h1 { margin: 0; font-size: 28px; } h2 { margin: 0 0 12px; font-size: 19px; } h3 { margin: 0; font-size: 16px; }
p { margin: 8px 0; line-height: 1.7; } header p, .meta, .small, .empty { color: #596a7e; } .meta, .small { font-size: 14px; }
section { margin: 20px 0; padding: 20px; border: 1px solid #dce4ee; border-radius: 12px; background: #fff; }
.verdict { border-left-width: 6px; } .verdict h2 { font-size: 24px; }
.verdict.wait { border-left-color: #d97706; background: #fffbeb; } .verdict.yes { border-left-color: #15803d; background: #f0fdf4; }
.note { font-size: 14px; color: #596a7e; }
dl { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 16px 0 0; }
dt { font-size: 14px; color: #596a7e; } dd { margin: 4px 0 0; font-size: 20px; font-weight: 600; }
.cards { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; }
article { padding: 16px; border: 1px solid #dce4ee; border-radius: 10px; }
.card-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.badge { padding: 3px 10px; border-radius: 6px; font-size: 14px; white-space: nowrap; }
.badge.yes { background: #dcfce7; color: #166534; } .badge.small { background: #fef3c7; color: #92400e; } .badge.wait { background: #eef2f7; color: #475569; }
.money { width: 150px; }
.toolbar { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin: 12px 0; }
.up { color: #c62828; } .down { color: #15803d; }
small { display: block; color: #596a7e; font-size: 12px; }
.stocks { display: flex; flex-wrap: wrap; gap: 8px 20px; padding: 8px 16px; } .stocks .meta { width: 100%; }
ul { margin: 0; padding-left: 20px; } li { margin: 8px 0; line-height: 1.7; }
:deep(.el-alert) { margin: 10px 0; }
@media (max-width: 1000px) { .cards { grid-template-columns: 1fr; } }
@media (max-width: 800px) { .brooks { padding: 12px; } dl { grid-template-columns: repeat(2, 1fr); } }
</style>
