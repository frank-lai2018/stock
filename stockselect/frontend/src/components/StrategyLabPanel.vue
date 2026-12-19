<script setup>
import { ref, onMounted, computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api from '../api'
import { useAuthStore } from '../stores/auth'
const emit = defineEmits(['journal-saved'])
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const data=ref({}), busy=ref(false), message=ref(''), diagnostic=ref(null)
const evidenceCode=ref(''), evidencePage=ref(1)
const evidenceRows=computed(()=>(data.value.evidence||[]).slice((evidencePage.value-1)*20,evidencePage.value*20))
async function findEvidence(){try{data.value.evidence=(await api.get('/strategy-lab/evidence',{params:{stock_id:evidenceCode.value||undefined}})).data;evidencePage.value=1}catch{message.value='讀取公告版本失敗'}}
const sid=ref('6672'), observed=ref(''), details=ref(false)
const journal=ref({trade_id:null,strategy:'',version:'',signal_date:'',planned_stop:null,stop_date:null,exit_reason:'',deviation:''})
const publication=ref({stock_id:'',source:'',published_at:'',title:''})
async function load(){try{data.value=(await api.get('/strategy-lab')).data}catch{message.value='讀取研究工作台失敗'}}
async function action(path,body={}){
  busy.value=true
  message.value='處理中…'
  try {
    const r=(await api.post('/strategy-lab/'+path,body)).data
    message.value=r.message||r.note||'已完成'
    if(r.sources) message.value+='；'+r.sources.map(x=>`${x.source}：${x.status}，新增${x.added??0}`).join('／')
    if(path==='journal') emit('journal-saved')
    await load()
  } catch(e) {
    message.value=e.response?.data?.detail||'未完成，請檢查資料或服務日誌'
  } finally {
    busy.value=false
  }
}
async function diagnose(){busy.value=true;try{diagnostic.value=(await api.get('/strategy-lab/diagnose',{params:{stock_id:sid.value,observed:observed.value}})).data;message.value=diagnostic.value.message}catch(e){message.value=e.response?.data?.detail||'診斷失敗'}finally{busy.value=false}}
const goLogin=()=>router.push({path:'/login',query:{redirect:route.fullPath}})
watch(()=>auth.authenticated,load)
const money=v=>v==null?'—':Math.round(v).toLocaleString()
const exitLabel=r=>({loss:'停損',win:'目標出場',timeout:'持有期限到期',trend:'趨勢出場',ma_exit:'均線出場'})[r.status]||r.status||'待核對'
const paperStrategy=computed(()=>{
  const paper=data.value.paper
  if(!paper) return ''
  const mode={momentum:'動能20日',trend_hold:'趨勢持有60日'}[paper.mode]||paper.mode
  const gate={trend_template:'趨勢模板',lin_bojin:'強哥'}[paper.gate]||paper.gate
  return `${mode}＋${gate}（${paper.lot_size===1000?'整張':'允許零股'}）`
})
onMounted(load)
</script>
<template>
<section class="lab">
<h2>策略驗證與交易履歷</h2>
<p>每日決策保存成功後更新模擬帳戶。這裡可查看帳戶或手動重算。</p>
<el-button @click="load">重新讀取工作台</el-button>
<el-alert v-if="data.research_running" title="歷史研究正在背景計算，原報告保留；完成後可到「策略研究」重新讀取結果。" type="info" :closable="false"/>
<p v-else class="muted">Walk-forward：{{data.walk_forward?.message||'尚無結果'}}<span v-if="data.walk_forward?.computed_at">｜{{data.walk_forward.computed_at}}</span></p>
<el-alert v-if="message" :title="String(message)" :closable="false" class="notice" />
<h3>連續模擬帳戶</h3>
<p>動能20日＋趨勢模板，初始資金100萬元，整張交易。現金與持股跨日延續，使用同版本、當日盤後保存的訊號。</p>
<el-button :loading="busy" @click="action('paper/update')">更新連續帳戶</el-button>
<el-alert v-if="data.paper_status==='outdated'" title="下方為封存帳戶。新版等待首個符合條件的盤後快照。" type="warning" :closable="false" />
<el-alert v-else-if="data.paper_status==='stale'" :title="`帳戶尚未更新至 ${data.paper_expected_date}`" type="warning" :closable="false" />
<el-empty v-else-if="data.paper_status==='unavailable'" description="等待首個符合條件的盤後快照" :image-size="55" />
<div v-if="data.paper" class="summary">
  <div><b>{{paperStrategy}}</b>｜{{data.paper.start}}～{{data.paper.as_of}}｜訊號 {{data.paper.signal_days}} 日<span v-if="data.paper.missing_signal_days">｜缺少快照 {{data.paper.missing_signal_days}} 日</span></div>
  <div>淨值 {{money(data.paper.curve?.at(-1)?.equity)}}｜現金 {{money(data.paper.curve?.at(-1)?.cash)}}｜未平倉 {{data.paper.open_positions}} 檔｜0050 淨值 {{money(data.paper.benchmark?.at(-1)?.equity)}}</div>
</div>
<el-table v-if="data.paper?.holdings" :data="data.paper.holdings" empty-text="目前無未平倉部位">
  <el-table-column prop="stock_id" label="持股" />
  <el-table-column prop="entry_date" label="進場日" />
  <el-table-column prop="shares" label="股數" />
  <el-table-column label="持股估值"><template #default="{row}">{{money(row.market_value)}}</template></el-table-column>
</el-table>
<details v-if="data.paper?.skipped?.length">
  <summary>未成交 {{data.paper.skipped.length}} 筆</summary>
  <el-table :data="data.paper.skipped">
    <el-table-column prop="stock_id" label="股票" />
    <el-table-column prop="observed_date" label="訊號日" />
    <el-table-column prop="reason" label="原因" />
  </el-table>
</details>
<el-table v-if="data.paper" :data="data.paper.trades" empty-text="尚無已完成交易"><el-table-column prop="stock_id" label="股票"/><el-table-column prop="entry_date" label="進場日"/><el-table-column prop="exit_date" label="出場日"/><el-table-column prop="shares" label="股數"/><el-table-column label="扣成本報酬"><template #default="{row}">{{(row.net_return*100).toFixed(2)}}%</template></el-table-column><el-table-column label="出場原因"><template #default="{row}">{{exitLabel(row)}}</template></el-table-column></el-table>
<div v-for="x in data.paper?.limitations||[]" :key="x" class="muted">{{x}}</div>
<h3>實際交易策略履歷</h3>
<p>用買進交易編號保存策略版本與目前採用的停損。決策中心採該筆最新履歷。停損基準日留空時採訊號日，遇公司行動會按還原因子換算。</p>
<el-alert v-if="data.private_locked || !auth.authenticated" type="info" :closable="false" show-icon class="notice">
  <template #title>
    個人交易策略履歷與損益歸因需登入後檢視與編輯
    <el-button size="small" type="primary" plain style="margin-left: 10px" @click="goLogin">🔒 前往登入</el-button>
  </template>
</el-alert>
<template v-else>
  <div class="fields"><el-input-number v-model="journal.trade_id" :min="1" placeholder="交易編號"/><el-input v-model="journal.strategy" placeholder="買進策略"/><el-input v-model="journal.version" placeholder="策略版本／快照識別"/><el-date-picker v-model="journal.signal_date" value-format="YYYY-MM-DD" placeholder="原訊號日期"/><el-input-number v-model="journal.planned_stop" :min="0.01" placeholder="停損價"/><el-date-picker v-model="journal.stop_date" value-format="YYYY-MM-DD" placeholder="停損基準日（選填）"/><el-input v-model="journal.exit_reason" placeholder="出場原因"/><el-input v-model="journal.deviation" placeholder="操作偏差／補充"/><el-button :loading="busy" @click="action('journal',journal)">追加履歷</el-button></div>
  <el-table :data="data.attribution||[]"><el-table-column prop="strategy" label="策略"/><el-table-column prop="version" label="版本"/><el-table-column prop="matched_lots" label="配對批次"/><el-table-column prop="net_pnl" label="扣費稅已實現損益"/></el-table>
  <details><summary>已保存履歷</summary><div v-for="r in data.journals||[]" :key="r.id">交易{{r.trade_id}}｜{{r.created_at}}｜{{r.payload.strategy}}／{{r.payload.version}}｜訊號{{r.payload.signal_date}}｜停損{{r.payload.planned_stop}}｜{{r.payload.exit_reason}}｜{{r.payload.deviation}}</div></details>
</template>
<h3>歷史漏選／誤選診斷</h3>
<div class="fields"><el-input v-model="sid" placeholder="股票代號"/><el-date-picker v-model="observed" value-format="YYYY-MM-DD" placeholder="診斷日期"/><el-button :loading="busy" @click="diagnose">回放當日條件</el-button></div>
<div v-for="r in diagnostic?.decisions||[]" :key="r.mode+r.gate"><b>{{r.mode}}／{{r.gate}}：{{r.selected?'入選':'未入選'}}</b> {{r.reason}}<div v-for="c in r.checks" :key="c.label">{{c.passed?'✓':'待確認'}} {{c.label}}：{{c.reason}}</div></div>
<details v-if="diagnostic"><summary>原始掃描與資料來源</summary><pre>{{JSON.stringify(diagnostic,null,2)}}</pre></details>
<h3>官方處置與財報版本</h3>
<p>同步上市／上櫃處置、營收及一般業財報。首次觀測時間不等於公告時間；歷史未保存部分保持未知。處置期間仍須核對官方措施。</p>
<el-button :loading="busy" @click="action('sources/sync')">同步官方資料並保存版本</el-button>
<el-table :data="data.disposals||[]"><el-table-column prop="stock_id" label="處置股票" width="100"/><el-table-column label="期間"><template #default="{row}">{{row.payload.DispositionPeriod}}</template></el-table-column><el-table-column label="官方措施"><template #default="{row}"><details><summary>查看措施與預收款要求</summary>{{row.payload.Detail||row.payload.DisposalCondition}}</details></template></el-table-column></el-table>
<div class="fields"><el-input v-model="publication.stock_id" placeholder="股票代號"/><el-input v-model="publication.source" placeholder="官方公告網址"/><el-input v-model="publication.published_at" placeholder="實際公告時間，例如2026-10-31T18:00:00+08:00"/><el-input v-model="publication.title" placeholder="公告標題／修訂說明"/><el-button :loading="busy" @click="action('publications',publication)">保存已核對公告時間</el-button></div>
<div class="fields"><el-input v-model="evidenceCode" placeholder="查詢個股公告版本，例如6672"/><el-button @click="findEvidence">查詢公告版本</el-button></div>
<el-table :data="evidenceRows"><el-table-column prop="stock_id" label="股票" width="85"/><el-table-column prop="observed_at" label="首次觀測"/><el-table-column prop="published_at" label="實際公告（空白為未知）"/><el-table-column prop="source" label="官方來源" show-overflow-tooltip/><el-table-column label="原始版本"><template #default="{row}"><details><summary>版本 {{row.id}}</summary><pre>{{JSON.stringify(row.payload,null,2)}}</pre></details></template></el-table-column></el-table>
<el-pagination v-model:current-page="evidencePage" :page-size="20" :total="data.evidence?.length||0" layout="prev,pager,next,total"/>
</section>
</template>
<style scoped>.lab{line-height:1.8}.fields{display:flex;gap:10px;flex-wrap:wrap;margin:12px 0}.fields>.el-input{width:230px}.notice,.summary{margin:12px 0}.muted{color:#737983;font-size:13px}h3{border-top:1px solid #ebeef5;padding-top:18px;margin-top:24px}pre{white-space:pre-wrap;overflow-wrap:anywhere}details{margin:12px 0}summary{cursor:pointer;color:#409eff}</style>
