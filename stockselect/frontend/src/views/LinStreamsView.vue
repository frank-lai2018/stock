<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { getLinStreams, syncLinStreams } from '../api'
import DeepPullbackPanel from '../components/DeepPullbackPanel.vue'

const data = ref(null)
const since = ref('')
const stock = ref('')
const scenario = ref(0)
const tab = ref('episodes')
const busy = ref(false)
const error = ref('')
const selected = computed(() => data.value?.cases[scenario.value])
const rows = computed(() => (selected.value?.rows || []).filter(r => !stock.value || r.stock === stock.value).slice().reverse())
const evidence = computed(() => (data.value?.events || []).filter(r => !stock.value || r.stock === stock.value))
const name = sid => sid ? [sid, data.value?.names[sid]].filter(Boolean).join(' ') : '整體部位'
const video = (item) => 'https://www.youtube.com/watch?v=' + item.video + '&t=' + (item.second || 0) + 's'
const short = d => d ? d.slice(5).replace('-', '/') : '—'
const time = s => Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0')
const pct = v => v == null ? '—' : v.toFixed(2) + '%'

async function load(sync = false) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    if (sync) {
      const result = await syncLinStreams()
      if (result.changed.length) ElMessage.warning('來源有變更，保留初次紀錄。請核對影片 ' + result.changed.join('、'))
      else ElMessage.success('同步完成，新增 ' + result.added + ' 場')
    }
    data.value = await getLinStreams(since.value)
    if (!(stock.value in data.value.names)) stock.value = ''
  } catch (e) {
    error.value = e.response?.data?.detail || '無法取得研究資料，請確認後端與行情資料庫。'
  } finally {
    busy.value = false
  }
}
onMounted(() => load())
</script>

<template>
  <main v-loading="busy" class="live">
    <header>
      <div><h1>強哥直播研究</h1>
        <p>比對公開點名、撤標與揭牌前型態。模擬結果不代表會員績效，不影響選股或配置。</p>
      </div>
      <el-button type="primary" :loading="busy" @click="load(true)">同步最新直播</el-button>
    </header>
    <DeepPullbackPanel />
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <template v-if="data">
      <el-alert v-for="w in data.warnings" :key="w" :title="w" type="warning" :closable="false" />
      <div class="line">
        <el-radio-group v-model="since" :disabled="busy" @change="load()">
          <el-radio-button value="">全部場次</el-radio-button>
          <el-radio-button value="2026-12-02">從 2026/12/02 起</el-radio-button>
        </el-radio-group>
        <span v-if="data.shows.length">{{ data.shows[0].day }} 至 {{ data.shows.at(-1).day }} · {{ data.shows.length }} 場 · 行情截至 {{ data.as_of || '未知' }}</span>
      </div>
      <div class="cases">
        <button v-for="(c,i) in data.cases" :key="i" type="button" :aria-pressed="scenario === i" @click="scenario=i;tab='episodes'">
          <span>{{ i ? '連續兩場未列名' : '一場未列名' }}後退出</span>
          <strong>{{ pct(c.win_rate) }}</strong>
          <span>全樣本模擬勝率 · {{ c.wins }} 勝 / {{ c.closed }} 筆已結束</span>
          <span>每筆平均淨報酬 {{ pct(c.mean) }}</span>
        </button>
      </div>
      <p class="hint">點選上方情境切換明細。兩組結束的交易可能不同，樣本小，無法判斷哪種退出方式較好。</p>
      <div class="line">
        <el-select v-model="stock" filterable clearable placeholder="全部股票" style="width:220px" aria-label="篩選股票">
          <el-option v-for="(label,sid) in data.names" :key="sid" :value="sid" :label="name(sid)" />
        </el-select>
        <el-button v-for="id in ['7717','6173','3105']" :key="id" :type="stock===id?'primary':'default'" plain @click="stock=stock===id?'':id">{{ name(id) }}</el-button>
        <span>篩選僅影響下方明細</span>
      </div>
      <el-tabs v-model="tab">
        <el-tab-pane :label="'標記區間 · '+rows.length" name="episodes">
          <el-table :data="rows" stripe max-height="530" empty-text="沒有符合的標記區間">
            <el-table-column label="股票" min-width="154" fixed>
              <template #default="{row}"><router-link :to="'/stock/'+row.stock">{{ name(row.stock) }}</router-link></template>
            </el-table-column>
            <el-table-column label="首見至末見" width="144">
              <template #default="{row}">{{ short(row.start) }} – {{ short(row.last) }}</template>
            </el-table-column>
            <el-table-column label="撤標確認" width="96"><template #default="{row}">{{ short(row.removed) }}</template></el-table-column>
            <el-table-column label="模擬進場" min-width="123"><template #default="{row}">{{ short(row.entry) }} {{ row.buy }}</template></el-table-column>
            <el-table-column label="模擬退出" min-width="123"><template #default="{row}">{{ short(row.exit) }} {{ row.sell }}</template></el-table-column>
            <el-table-column label="淨報酬" width="100"><template #default="{row}"><b :class="{gain:row.net>0,loss:row.net<0}">{{ pct(row.net) }}</b></template></el-table-column>
            <el-table-column label="狀態" prop="status" width="102" />
            <el-table-column label="首見前 5 個交易日的型態" min-width="226">
              <template #default="{row}"><div v-for="p in row.patterns" :key="p.day+p.label">{{ short(p.day) }} {{ p.label }} · {{ p.price }}</div><span v-if="!row.patterns.length">—</span></template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
        <el-tab-pane :label="'影片證據 · '+evidence.length" name="events">
          <el-table :data="evidence" stripe empty-text="尚未人工核對這檔股票的片段">
            <el-table-column label="節目與片段" width="164"><template #default="{row}"><a :href="video(row)" target="_blank" rel="noopener">{{ row.day }} {{ time(row.second) }} ↗</a></template></el-table-column>
            <el-table-column label="股票" min-width="150"><template #default="{row}">{{ name(row.stock) }}</template></el-table-column>
            <el-table-column label="事件" prop="kind" width="98" />
            <el-table-column label="可辨識日" prop="known" width="125" />
            <el-table-column label="回述操作日" width="120"><template #default="{row}">{{ row.action || '—' }}</template></el-table-column>
            <el-table-column label="核對紀錄" prop="note" min-width="270" />
          </el-table>
        </el-tab-pane>
        <el-tab-pane label="逐場標題" name="shows">
          <p>保留所有場次以便核對缺席。點選股票即可標亮，沒有節目的日期不計入。</p>
          <div v-for="s in [...data.shows].reverse()" :key="s.video" class="show">
            <a :href="video(s)" target="_blank" rel="noopener">{{ s.day }} ↗</a>
            <div><button v-for="sid in s.stocks" :key="sid" type="button" :aria-pressed="stock===sid" @click="stock=stock===sid?'':sid">{{ data.names[sid] }}</button></div>
          </div>
        </el-tab-pane>
      </el-tabs>
      <details>
        <summary>資料範圍與計算方式</summary>
        <p>同步只讀取<a href="https://www.youtube.com/@a2330a/streams" target="_blank" rel="noopener">強哥頻道</a>近期 RSS 中符合格式的標題。影片證據另經人工核對，匿名圖事後辨識不會提前進場。標題可能經過編輯，歷史結果為回溯估算。</p>
        <p>以樣本首場已有的股票為起點不明，排除該段交易。其後新增標記按節目日後、晚於 RSS 發布時間的首個交易日開盤進場。撤標達門檻才按同一原則退出。停牌或一價鎖停略過進場，無法賣出則順延。價格為原始開盤，報酬採還原價，每邊滑價 0.1%，來回成本 0.6%。</p>
        <p>標題模擬不套用正式策略的資金與大盤門檻。週 W 回測與下降線突破僅為研究假設，數字為當日估算的頸線或趨勢線。第一場已列名、未形成型態或資料不足以判斷時以橫線顯示。</p>
      </details>
    </template>
  </main>
</template>
<style scoped>
.live{max-width:1380px;margin:6px auto;color:#23364b;font-size:14px;font-variant-numeric:tabular-nums}
h1{font-size:25px;margin:0}
header,.line,.show{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
header{justify-content:space-between}
p,.line,details{color:#576980;line-height:1.7;margin:8px 0 16px}
.cases{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
button{color:inherit;cursor:pointer;font:inherit}
.cases button{border-radius:12px;border:1px solid #d6dfe9;background:white;display:grid;text-align:left;grid-template-columns:1fr auto;align-items:center;gap:4px;padding:16px 20px}
.cases span:first-child{font-weight:600;font-size:16px}
.cases strong{grid-row:1/4;grid-column:2;font-size:31px}
button[aria-pressed=true]{background:#edf6ff;border-color:#3979bd;color:#13538d}
.hint{font-size:13px}
.line .el-button{margin:0}
a{color:#1262a4;text-decoration:none}a:hover{text-decoration:underline}
.gain{color:#ac303c}.loss{color:#08735c}
.show{padding:10px 0;border-bottom:1px solid #e3e9ee;flex-wrap:nowrap}
.show a{white-space:nowrap}
.show button{margin:3px;padding:6px 10px;border-radius:5px;border:1px solid #d2dfeb}
.show button:not([aria-pressed=true]){background:#fafbfd}
details{margin-top:18px}summary{cursor:pointer;font-weight:600}
@media(max-width:820px){.cases{grid-template-columns:1fr}.cases strong{font-size:22px}.cases button{padding:12px}.live{font-size:13px}}
</style>
