<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { getDecisionSnapshot } from '../api'
const props = defineProps({ mode: String, gate: String })
const snapshots = ref([]), loading = ref(false), error = ref('')
let seq = 0, controller
async function load() {
  const id = ++seq
  controller?.abort()
  controller = new AbortController()
  const signal = controller.signal
  loading.value = true
  error.value = ''
  try {
    const responses = await Promise.all(['model', 'personal'].map(account_kind => getDecisionSnapshot({ account_kind, mode: props.mode, gate: props.gate }, { signal })))
    if (id === seq) snapshots.value = responses.map((r,i) => ({ kind: i ? '個人配置' : '模型基準', ...r.snapshot }))
  } catch(e) { if (id === seq && e.code !== 'ERR_CANCELED') error.value = '夜間快照讀取失敗' }
  finally { if (id === seq) loading.value = false }
}
onMounted(load)
watch(() => [props.mode, props.gate], load)
onBeforeUnmount(() => { ++seq; controller?.abort() })
</script>
<template>
  <el-card shadow="never" v-loading="loading" style="margin-bottom:20px">
    <template #header><b>Nightly 保存的模型基準與個人配置</b></template>
    <p>模型每天獨立以100萬元、無既有持股比較；個人配置使用 nightly 當次固定資金設定及交易帳持股。畫面即時調整不改寫這些紀錄。</p>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <el-table :data="snapshots" border>
      <el-table-column prop="kind" label="帳戶" width="120" />
      <el-table-column label="資料日／版本" width="170"><template #default="{row}">{{ row.observed_date || '—' }}<el-tag v-if="row.compatible === false" type="warning" size="small">舊版本快照</el-tag><el-tag v-if="row.response?.account_context?.forward_eligible === false" type="info" size="small">歷史基準</el-tag></template></el-table-column>
      <el-table-column label="資金／現金" min-width="170"><template #default="{row}">{{ row.response?.settings?.capital?.toLocaleString() || '—' }}／{{ row.response?.settings?.available_capital?.toLocaleString() || '—' }}</template></el-table-column>
      <el-table-column label="既有持股" width="110"><template #default="{row}">{{ row.response?.holdings?.items?.length ?? '—' }}</template></el-table-column>
      <el-table-column label="入選" width="80"><template #default="{row}">{{ row.response?.summary?.selected ?? '—' }}</template></el-table-column>
      <el-table-column label="股票與原因" min-width="300"><template #default="{row}"><template v-if="row.response"><el-tag v-for="s in row.response.items.filter(x => x.selected)" :key="s.stock_id" style="margin:3px">{{ s.stock_id }} {{ s.name }}</el-tag><span v-if="!row.response.summary.selected">{{ row.response.strategy_policy?.can_allocate === false ? row.response.strategy_policy.reason : '無入選；可查看下方候選及風險限制' }}</span></template><span v-else>等待新版nightly保存</span></template></el-table-column>
    </el-table>
  </el-card>
</template>
