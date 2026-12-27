<script setup>
import { computed, onMounted, ref } from 'vue'
import { getLinQuota } from '../api'
import { quotaCsv, quotaGroups } from '../utils/linPredictions'

const props = defineProps({ day: { type: String, required: true } })
const data = ref(null)
const error = ref('')
const busy = ref(false)
const group = ref('all')
const rows = computed(() => (data.value?.rows || []).map((r, i) => ({ ...r, rank: i + 1 })))
const visible = computed(() => rows.value.filter(r => group.value === 'all' || group.value === r.group))
const labels = { preview: '試算 · 未封存，不計分', genuine: '前瞻封存', late: '補登 · 不計分' }
async function load() {
  busy.value = true
  error.value = ''
  try {
    data.value = await getLinQuota(props.day)
  } catch (e) {
    error.value = e.response?.data?.detail || '暫時無法取得觀察榜，請稍後重試。'
  } finally {
    busy.value = false
  }
}
function download() {
  const csv = quotaCsv(props.day, labels[data.value.source], visible.value)
  const url = URL.createObjectURL(new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = `強哥12_4_4_${props.day}_${group.value}.csv`
  a.click()
  URL.revokeObjectURL(url)
}
onMounted(load)
</script>

<template>
  <div class="quota-watch" v-loading="busy">
    <div class="actions">
      <h2>12＋4＋4 觀察名單</h2>
      <span>{{ day }}</span>
      <el-tag v-if="data" :type="data.source === 'genuine' ? 'success' : 'warning'">{{ labels[data.source] }}</el-tag>
      <el-button :disabled="busy" @click="load">重新整理</el-button>
      <el-button :disabled="!visible.length || busy || !!error" @click="download">匯出目前清單 CSV</el-button>
    </div>
    <p>近 20 場標過取 12 檔，更早標過取 4 檔，從沒標過取 4 檔。各組依研究原排名選取，缺額按原排名遞補。只供觀察，不觸發交易或 LINE。</p>
    <el-alert v-if="error || data?.warning" :title="error || data.warning" type="warning" :closable="false" />
    <template v-if="data && !error">
      <div class="actions">
        <el-radio-group v-model="group">
          <el-radio-button value="all">全部 {{ rows.length }}</el-radio-button>
          <el-radio-button v-for="(name, key) in quotaGroups" :key="key" :value="key">
            {{ name }} {{ rows.filter(r => r.group === key).length }}
          </el-radio-button>
        </el-radio-group>
        <span>比原榜多列 {{ rows.filter(r => r.original > 20).length }} 檔</span>
      </div>
      <el-table :data="visible" stripe max-height="540" empty-text="此組沒有候選股">
        <el-table-column prop="rank" label="榜內" width="64" />
        <el-table-column label="股票" min-width="144">
          <template #default="{ row }"><router-link :to="'/stock/' + row.stock">{{ row.stock }} {{ row.name }}</router-link></template>
        </el-table-column>
        <el-table-column label="標題紀錄" min-width="118"><template #default="{ row }">{{ quotaGroups[row.group] }}</template></el-table-column>
        <el-table-column prop="original" label="原排名" min-width="85" />
        <el-table-column label="對照原榜" min-width="112"><template #default="{ row }">
          <el-tag v-if="row.original > 20" type="primary">額外列入</el-tag><span v-else>兩榜都有</span>
        </template></el-table-column>
      </el-table>
    </template>
  </div>
</template>

<style scoped>
.actions { display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin:10px 0 14px }
h2 { font-size:19px; margin:0 }
p,span { font-size:14px; color:#52667f; line-height:1.65 }
a { color:#1d58b5; text-decoration:none }
a:hover { text-decoration:underline }
</style>
