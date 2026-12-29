<script setup>
import { computed, ref, reactive } from 'vue'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '../stores/auth'
import { importMemory, scanMemory } from '../api'
import { csvLine, kinds } from '../utils/memory'

const props = defineProps({ board: Object, selected: String, kind: String })
const emit = defineEmits(['refresh'])
const auth = useAuthStore()
const mode = ref('single')
const form = reactive({ series: props.selected, kind: props.kind, quoted_on: props.board.today,
  published_at: props.board.today, usd: '', source: '', url: '', note: '' })
const fileText = ref('')
const checked = ref(null)
const error = ref('')
const busy = ref(false)
const scan = ref(null)
const data = computed(() => mode.value === 'csv' ? fileText.value :
  props.board.fields.join(',') + '\n' + csvLine(props.board.fields.map(key => key === 'usd' && form.kind === 'outlook' ? '' : form[key])))
const ready = computed(() => checked.value?.content === data.value)
function download() {
  const href = URL.createObjectURL(new Blob(['\uFEFF' + props.board.fields.join(',') + '\r\n'], { type: 'text/csv;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = href
  a.download = 'memory-template.csv'
  a.click()
  URL.revokeObjectURL(href)
}
async function loadFile(event) {
  checked.value = null
  fileText.value = ''
  error.value = ''
  const file = event.target.files[0]
  if (!file) return
  if (file.size > 8000000) { error.value = '超過 8 MB，請分檔匯入'; return }
  try { fileText.value = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer()) }
  catch { error.value = '無法讀取，請另存成 UTF-8 CSV' }
}
async function run() {
  busy.value = true
  error.value = ''
  try {
    if (mode.value === 'scan') {
      scan.value = await scanMemory()
      emit('refresh')
      return
    }
    const content = data.value
    const preview = !ready.value
    const result = await importMemory(content, preview)
    if (preview) checked.value = { content, ...result }
    else {
      checked.value = null
      ElMessage.success('已新增 ' + result.new + ' 筆，略過 ' + result.skipped + ' 筆')
      emit('refresh', mode.value === 'single' ? { series: form.series, kind: form.kind } : null)
    }
  } catch (e) {
    checked.value = null
    error.value = e.response?.data?.detail || '更新失敗，請確認登入及資料庫權限'
  } finally { busy.value = false }
}
</script>

<template>
  <el-alert v-if="!auth.isAdmin" title="管理員登入後可登錄報價、匯入 CSV 和掃描收件夾。" type="info" :closable="false" />
  <el-tabs v-model="mode" @tab-change="error = ''; checked = null">
    <el-tab-pane label="單筆登錄" name="single">
      <el-form label-position="top" class="form-grid">
        <el-form-item label="產品規格">
          <el-select v-model="form.series">
            <el-option-group v-for="g in board.groups" :key="g.name" :label="g.name">
              <el-option v-for="[key, label] in g.specs" :key="key" :value="key" :label="g.name + ' ' + label" />
            </el-option-group>
          </el-select>
        </el-form-item>
        <el-form-item label="類型">
          <el-select v-model="form.kind"><el-option v-for="(name, key) in kinds" :key="key" :value="key" :label="name" /></el-select>
        </el-form-item>
        <el-form-item label="報價日／展望發布日"><el-input v-model="form.quoted_on" placeholder="YYYY-MM-DD" /></el-form-item>
        <el-form-item label="公布日期（可加台北時間）"><el-input v-model="form.published_at" placeholder="YYYY-MM-DD HH:MM" /></el-form-item>
        <el-form-item v-if="form.kind !== 'outlook'" label="美元均價"><el-input v-model="form.usd" inputmode="decimal" placeholder="最多 6 位小數" /></el-form-item>
        <el-form-item label="資料來源"><el-input v-model="form.source" maxlength="120" /></el-form-item>
        <el-form-item class="wide" label="來源網址（選填）"><el-input v-model="form.url" placeholder="https://" maxlength="500" /></el-form-item>
        <el-form-item class="wide" :label="form.kind === 'outlook' ? '展望說明（必填）' : '備註（選填）'"><el-input v-model="form.note" maxlength="500" /></el-form-item>
      </el-form>
    </el-tab-pane>
    <el-tab-pane label="匯入 CSV" name="csv">
      <el-button link type="primary" @click="download">下載空白範本</el-button>
      <p>使用 UTF-8，kind 填 spot、contract 或 outlook。公布時間格式為 YYYY-MM-DD 或 YYYY-MM-DD HH:MM。展望留空 usd 並填 note。</p>
      <input type="file" accept=".csv" @change="loadFile" />
      <details><summary>查看規格代碼（series）</summary>
        <p v-for="g in board.groups" :key="g.name">{{ g.name }}　{{ g.specs.map(([key, desc]) => desc + ' → ' + key).join(' ｜ ') }}</p>
      </details>
    </el-tab-pane>
    <el-tab-pane label="收件夾" name="scan">
      <p>將有使用權的標準 CSV 放入資料根目錄下的 MemoryInbox。夜間排程會自動掃描，也可立即匯入。成功檔案移至 done，失敗檔案留在原處。</p>
      <p v-if="scan">完成 {{ scan.files }} 個檔案，新增 {{ scan.new }} 筆，略過 {{ scan.skipped }} 筆。</p>
      <p v-for="msg in scan?.errors" :key="msg" class="error">{{ msg }}</p>
    </el-tab-pane>
  </el-tabs>
  <p v-if="mode !== 'scan'">僅登錄有權使用的資料。報價供本站訪客查看，請勿填入私人資訊。更正請填較晚的公布時間，系統會保留舊版本。</p>
  <p v-if="error" class="error">{{ error }}</p>
  <p v-if="ready">共 {{ checked.total }} 筆，將新增 {{ checked.new }} 筆、略過 {{ checked.skipped }} 筆。</p>
  <el-button v-if="auth.isAdmin" type="primary" :loading="busy" :disabled="!!board.setup || (mode === 'csv' && !fileText) || (ready && !checked.new)" @click="run">
    {{ mode === 'scan' ? '立即掃描並匯入' : ready ? '確認寫入' : '檢查資料' }}
  </el-button>
  <router-link v-else-if="!auth.authenticated" to="/login?redirect=/memory">前往登入</router-link>
</template>

<style scoped>
.form-grid { display:grid; grid-template-columns:repeat(2, minmax(0,1fr)); gap:0 16px }
.wide { grid-column:1/-1 }
p { font-size:13px; line-height:1.6; overflow-wrap:anywhere }
details { margin-top:16px; cursor:pointer }
.error { color:#be3232 }
@media(max-width:540px){ .form-grid { grid-template-columns:1fr } }
</style>
