<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { addLinSlip, getLinPredictions, voidLinSlip } from '../api'
import { useAuthStore } from '../stores/auth'
import { groupHit, groupName, position, slipBody } from '../utils/linPredictions'

const emit = defineEmits(['changed'])
const auth = useAuthStore()
const data = ref(null)
const busy = ref(false)
const error = ref('')
const dialog = ref(false)
const saving = ref(false)
const warning = ref('')
const form = ref({})
const tab = ref('archive')
const statuses = { genuine: '前瞻', repeat: '重複單', late: '補登', missing: '缺榜' }
const snapshot = computed(() => data.value?.archived.find(s => s.day === data.value.selected))
const rows = computed(() => Array.from({ length: Math.max(0, ...Object.values(data.value?.ranks || {}).map(a => a.length)) },
  (_, i) => ({ rank: i + 1, ...Object.fromEntries(Object.entries(data.value.ranks).map(([k, a]) => [k, a[i]])) })))
const excluded = computed(() => ['late', 'missing', 'repeat'].map(k =>
  statuses[k] + ' ' + data.value.slips.filter(s => s.status === k).length).join(' · '))

function detail(e) {
  const msg = e.response?.data?.detail
  return typeof msg === 'string' ? msg : Array.isArray(msg) ? '請確認股票、日期、影片與秒數' : e.message
}
async function load(day) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    data.value = await getLinPredictions(day)
  } catch (e) {
    error.value = '無法讀取預測紀錄。' + detail(e)
  } finally {
    busy.value = false
  }
}
function open() {
  warning.value = ''
  form.value = { stock: '', day: '', shown: '', act: 'buy', source: '', second: 0 }
  dialog.value = true
}
async function change(row) {
  if (saving.value) return
  saving.value = true
  warning.value = ''
  try {
    if (row) await voidLinSlip(row.id)
    else await addLinSlip(slipBody(form.value))
    dialog.value = false
    ElMessage.success(row ? '已撤銷，重新統計中' : '已登錄，重新比對中')
    tab.value = 'events'
    await load()
    emit('changed')
  } catch (e) {
    if (row) ElMessage.error(detail(e))
    else warning.value = detail(e)
  } finally {
    saving.value = false
  }
}
onMounted(() => { auth.ensureChecked(); load() })
</script>

<template>
  <div v-loading="busy" class="prediction">
    <div class="head">
      <h2>強哥買進預測對帳</h2>
      <div>
        <el-button :disabled="busy || saving" @click="load()">重新整理</el-button>
        <el-button v-if="auth.isAdmin" type="primary" :disabled="!data?.days.length || busy || saving" @click="open">登錄扣訊單</el-button>
      </div>
    </div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <template v-if="data">
      <p>比對買進日前一個交易日收盤後的三份前 20 名與 12＋4＋4 觀察榜。命中率代表公開買進的涵蓋率，與持股損益分開計算。</p>
      <div class="metrics">
        <div class="progress">
          {{ data.total >= data.target ? '可做第一次檢查' : '第一次檢查進度' }}
          <strong>{{ data.total }} / {{ data.target }} 筆</strong>
          <el-progress :percentage="Math.min(100, 100 * data.total / data.target)" :show-text="false" />
        </div>
        <div v-for="m in data.methods" :key="m.id">
          {{ m.name }}
          <strong>{{ m.rate == null ? '—' : m.rate.toFixed(1) + '%' }}</strong>
          <small>{{ data.total ? '命中 ' + m.hits + ' / ' + data.total + ' 筆' : '等待可核對的前瞻單' }}</small>
        </div>
      </div>
      <div v-if="data.quota" class="paired">
        <b>12＋4＋4 與研究原排名</b>
        <template v-if="data.quota.total">
          <span>共同前瞻 {{ data.quota.total }} 筆</span>
          <span>觀察榜命中 {{ data.quota.hits }} 筆（{{ data.quota.rate }}%）</span>
          <span>原榜命中 {{ data.quota.base }} 筆</span>
          <span>多中 {{ data.quota.added }} 筆 · 掉出 {{ data.quota.lost }} 筆</span>
        </template>
        <span v-else>等待兩榜共同封存後的首筆前瞻單。試算和舊榜不計。</span>
      </div>
      <h3>標過和從沒標過的分開看</h3>
      <el-table :data="data.groups" class="groups">
        <el-table-column prop="name" label="買進前一晚" min-width="105" />
        <el-table-column label="前瞻筆數" min-width="85"><template #default="{ row }">{{ row.total }}</template></el-table-column>
        <el-table-column v-for="m in data.methods" :key="m.id" :label="m.name" min-width="120">
          <template #default="{ row }">{{ groupHit(row, m.id) }}</template>
        </el-table-column>
        <el-table-column label="研究原排名過去成績" min-width="150">
          <template #default="{ row }">{{ row.past.hits }}／{{ row.past.total }}（{{ row.past.rate }}%）</template>
        </el-table-column>
      </el-table>
      <p>標過的股票本來就比較好猜。他 2026 年下半年 33 筆買進有 30 筆標過，總命中率會因此變高。滿 {{ data.target }} 筆只是第一次檢查，過了不算證明，大約要 102 筆才看得出名單有沒有變準。過去成績是歷史回查，不計入前瞻筆數。</p>
      <p>最近封存 {{ data.archived[0]?.day || '尚無' }}　·　未計入 {{ excluded }}
        <span v-if="!auth.isAdmin">　·　請以管理員登入以登錄或撤銷扣訊單</span></p>
      <el-tabs v-model="tab">
        <el-tab-pane label="每日封存排名" name="archive">
          <div v-if="snapshot" class="filters">
            <el-select :model-value="data.selected" aria-label="封存訊號日" style="width: 165px" :disabled="busy" @change="load">
              <el-option v-for="a in data.archived" :key="a.day" :value="a.day" :label="a.day" />
            </el-select>
            <el-tag :type="snapshot.genuine ? 'success' : 'warning'">{{ snapshot.genuine ? '前瞻登錄' : '補登對照，不計分' }}</el-tag>
            <span>封存於 {{ snapshot.recorded.slice(0, 19).replace('T', ' ') }}（台北）</span>
            <span v-if="snapshot.warning">{{ snapshot.warning }}</span>
          </div>
          <el-table :data="rows" stripe max-height="350" empty-text="等待首次盤後封存">
            <el-table-column prop="rank" label="排名" width="75" />
            <el-table-column v-for="m in data.methods" :key="m.id" :label="m.name" min-width="165">
              <template #default="{ row }">
                <router-link v-if="row[m.id]" :to="'/stock/' + row[m.id].stock">{{ row[m.id].stock }} {{ row[m.id].name }}</router-link>
                <span v-else>—</span>
              </template>
            </el-table-column>
            <el-table-column label="12＋4＋4 觀察" min-width="165">
              <template #default="{ row }">
                <router-link v-if="data.quota?.rows[row.rank - 1]" :to="'/stock/' + data.quota.rows[row.rank - 1].stock">
                  {{ data.quota.rows[row.rank - 1].stock }} {{ data.quota.rows[row.rank - 1].name }}
                </router-link>
                <span v-else>—</span>
              </template>
            </el-table-column>
          </el-table>
          <p v-if="!data.quota?.rows.length">這天沒有封存 12＋4＋4。可到上方「12＋4＋4 觀察」查看訊號日試算。</p>
        </el-tab-pane>
        <el-tab-pane :label="'扣訊單明細（' + data.slips.length + '）'" name="events">
          <el-table :data="data.slips" stripe max-height="390" empty-text="尚未登錄新公開的買進或加碼">
            <el-table-column label="買進日" prop="day" width="115" />
            <el-table-column label="股票" width="110">
              <template #default="{ row }">{{ row.stock }} {{ row.act === 'buy' ? '買進' : '加碼' }}</template>
            </el-table-column>
            <el-table-column label="標題紀錄" width="148"><template #default="{ row }">{{ groupName(data.groups, row.group) }}{{ row.reconstructed ? '（回推）' : '' }}</template></el-table-column>
            <el-table-column label="首次公開 ↗" width="125">
              <template #default="{ row }"><a :href="'https://www.youtube.com/watch?v=' + row.video + '&t=' + row.second + 's'" target="_blank" rel="noopener noreferrer">{{ row.shown }}</a></template>
            </el-table-column>
            <el-table-column label="比對日" width="120">
              <template #default="{ row }">
                <el-button v-if="['genuine', 'late'].includes(row.status)" link type="primary" @click="tab = 'archive'; load(row.before)">{{ row.before }}</el-button>
                <span v-else>{{ row.before || '—' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="樣本" width="90"><template #default="{ row }">{{ statuses[row.status] }}</template></el-table-column>
            <el-table-column v-for="m in data.methods" :key="m.id" :label="m.name" min-width="105">
              <template #default="{ row }"><span :class="{ hit: row.positions[m.id] && row.status === 'genuine' }">{{ position(row, m.id) }}</span></template>
            </el-table-column>
            <el-table-column label="12＋4＋4" min-width="115">
              <template #default="{ row }"><span :class="{ hit: row.positions.quota && row.status === 'genuine' }">{{ position(row, 'quota') }}</span></template>
            </el-table-column>
            <el-table-column v-if="auth.isAdmin" label="更正" width="80">
              <template #default="{ row }">
                <el-popconfirm title="撤銷此筆並重新計算？" confirm-button-text="撤銷" cancel-button-text="取消" @confirm="change(row)">
                  <template #reference><el-button link type="danger" :disabled="saving || busy">撤銷</el-button></template>
                </el-popconfirm>
              </template>
            </el-table-column>
          </el-table>
          <p>「不符合資格」表示不在該榜候選範圍，「未進前 20」表示有資格但排名不足。兩者都保留在全體涵蓋率的分母。舊榜沒有封存資格，標題紀錄依現有資料回推。</p>
          <p>同股距上次計入的買進或加碼不超過 5 個交易日，合併為一筆。缺榜、補登與重複單保留明細，排除於分母。</p>
        </el-tab-pane>
      </el-tabs>
    </template>
    <el-dialog v-model="dialog" title="登錄公開扣訊單" width="min(480px, 94vw)" :close-on-click-modal="false" :show-close="!saving">
      <el-form v-if="dialog" label-position="top" @submit.prevent="change()">
        <p>請按單據上的買進日期登錄。只有標題點名的股票先不計分。</p>
        <el-form-item label="股票代號"><el-input v-model.trim="form.stock" maxlength="4" placeholder="四位數代號" /></el-form-item>
        <el-form-item label="動作"><el-radio-group v-model="form.act"><el-radio-button value="buy">買進</el-radio-button><el-radio-button value="add">加碼</el-radio-button></el-radio-group></el-form-item>
        <el-form-item label="單據買進日"><el-select v-model="form.day" filterable placeholder="選擇交易日"><el-option v-for="day in data.days" :key="day" :value="day" :label="day" /></el-select></el-form-item>
        <el-form-item label="首次公開日"><el-date-picker v-model="form.shown" type="date" value-format="YYYY-MM-DD" placeholder="首次秀出這筆單的日期" /></el-form-item>
        <el-form-item label="YouTube 影片網址或 ID"><el-input v-model="form.source" /></el-form-item>
        <el-form-item label="單據出現時間（從影片開頭算起的秒數）"><el-input-number v-model="form.second" :min="0" :max="86400" :precision="0" /></el-form-item>
        <el-alert v-if="warning" type="error" :closable="false" :title="warning" />
        <el-button type="primary" native-type="submit" :loading="saving">儲存並比對</el-button>
      </el-form>
    </el-dialog>
  </div>
</template>

<style scoped>
.head,.filters { display:flex; align-items:center; flex-wrap:wrap; gap:12px }
.head { justify-content:space-between }
h2 { margin:0; font-size:20px }
h3 { margin:20px 0 8px; font-size:16px }
p,.filters,small { color:#52667f; line-height:1.6; font-size:14px }
.filters { margin:4px 0 14px }
.paired { display:flex; flex-wrap:wrap; gap:8px 20px; background:#edf7f5; color:#145950; padding:14px 16px; border-radius:10px; margin-top:12px; font-size:14px }
.metrics { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:12px }
.metrics > div { background:#f5f8fb; padding:16px; border-radius:10px }
.metrics .progress { background:#eef5ff; color:#164b96 }
strong { display:block; margin:6px 0; font-size:24px }
.hit { color:#00745f; font-weight:700 }
a { color:#1d58b5; text-decoration:none }
a:hover { text-decoration:underline }
@media(max-width:850px) { .metrics { grid-template-columns:1fr 1fr } }
@media(max-width:460px) { .metrics > div { padding:10px } strong { font-size:19px } small { font-size:12px } }
</style>
