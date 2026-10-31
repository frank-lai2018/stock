<script setup>
import { onMounted, ref } from 'vue'
import { getWalkForward } from '../api'
const result = ref(null), error = ref(''), loading = ref(false)
const percent = n => n == null ? '—' : (Number(n)*100).toFixed(2)+'%'
async function load() {
  loading.value = true
  error.value = ''
  try { result.value = await getWalkForward() }
  catch(e) { error.value = '滾動驗證結果讀取失敗' }
  finally { loading.value = false }
}
onMounted(load)
</script>
<template>
  <el-card shadow="never" v-loading="loading">
    <template #header><b>Walk-forward 滾動驗證與行情狀態</b></template>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <el-alert v-if="result" :title="result.message" type="info" :closable="false" />
    <p>預設：訓練252個交易日 → 隔離60日 → 測試63日，再向前滾動。每折只依訓練期選擇策略；沒有正Sharpe且至少10筆已結算交易的策略時，測試期持有現金。停用策略不參與選擇。</p>
    <p>歷史滾動驗證仍包含曾研究過的行情；真正前向紀錄從新版 nightly 凍結保存後開始累積。重工作僅安排週日。</p>
    <template v-if="result?.folds?.length">
      <p>測試期串接報酬 {{ percent(result.portfolio.total_return) }}；最大回撤 {{ percent(result.portfolio.max_drawdown) }}；更新 {{ result.computed_at }}</p>
      <el-table :data="result.folds" border>
        <el-table-column label="訓練" min-width="200"><template #default="{row}">{{ row.train_start }}～{{ row.train_end }}</template></el-table-column>
        <el-table-column label="測試" min-width="200"><template #default="{row}">{{ row.test_start }}～{{ row.test_end }}</template></el-table-column>
        <el-table-column label="訓練選出的策略" min-width="180"><template #default="{row}">{{ row.selected ? `${row.selected.mode}／${row.selected.gate}` : '持有現金' }}</template></el-table-column>
        <el-table-column label="測試報酬" width="115"><template #default="{row}">{{ percent(row.test.total_return) }}</template></el-table-column>
        <el-table-column label="最大回撤" width="115"><template #default="{row}">{{ percent(row.test.max_drawdown) }}</template></el-table-column>
        <el-table-column label="行情分布／分段報酬" min-width="270"><template #default="{row}"><div v-for="(r,k) in row.regimes" :key="k">{{ { bull:'多頭', bear:'空頭', range:'盤整', unknown:'資料不足' }[k] }}：{{ r.days }}日／{{ percent(r.compounded_return) }}</div></template></el-table-column>
      </el-table>
      <ul><li v-for="note in result.limitations" :key="note">{{ note }}</li></ul>
    </template>
    <el-empty v-else description="等待週日完成同版本的滾動驗證；不沿用舊版績效" />
  </el-card>
</template>
