<script setup>
import { onMounted, ref } from 'vue'
import { getDataHealth } from '../api'
const result = ref(null), loading = ref(false), error = ref('')
const labels = { ok: '正常', needs_check: '待確認', missing: '缺資料', unknown: '未知' }
const runLabels = { success: '成功', failed: '失敗', running: '執行中' }
const when = v => v ? new Date(v).toLocaleString('zh-TW', { timeZone: 'Asia/Taipei' }) : '—'
async function load() {
  loading.value = true
  error.value = ''
  try { result.value = await getDataHealth() }
  catch (e) { error.value = '資料健康狀態讀取失敗，請確認後端及資料庫連線' }
  finally { loading.value = false }
}
onMounted(load)
</script>
<template>
  <el-card shadow="never" class="health" v-loading="loading">
    <template #header><div class="heading"><b>資料與夜間更新狀態</b><el-button size="small" @click="load">重新讀取</el-button></div></template>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <template v-if="result">
      <el-alert :title="result.ok ? '每日必要資料已更新' : '有資料需要確認，請查看日期與排程紀錄'" :type="result.ok ? 'success' : 'warning'" :closable="false" />
      <p class="muted">預期資料日 {{ result.expected_date }}；檢查於 {{ when(result.checked_at) }}。{{ result.note }}</p>
      <div class="dates"><div v-for="d in result.data" :key="d.table"><b>{{ d.label }}</b><span>{{ d.latest || '—' }}</span><el-tag size="small" :type="d.status === 'ok' ? 'success' : 'warning'">{{ labels[d.status] }}</el-tag><small v-if="d.coverage != null">當期 {{ d.coverage }} 檔</small></div></div>
      <el-collapse v-if="result.runs?.length" class="runs">
        <el-collapse-item v-for="run in result.runs" :key="run.id" :name="run.id" :title="`${run.requested_date}｜${run.scope === 'manual_check' ? '單項驗證' : 'Nightly'}｜${runLabels[run.status] || run.status}｜${when(run.started_at)}`">
          <el-table :data="run.steps" size="small" border>
            <el-table-column prop="name" label="工作" min-width="180" />
            <el-table-column label="狀態" width="100"><template #default="{row}">{{ runLabels[row.status] || row.status }}</template></el-table-column>
            <el-table-column prop="duration_seconds" label="秒數" width="100" />
            <el-table-column prop="returncode" label="回傳碼" width="90" />
            <el-table-column prop="error" label="錯誤摘要" min-width="220" />
          </el-table>
        </el-collapse-item>
      </el-collapse>
      <p v-else class="muted">尚無新版排程紀錄；下一次執行 nightly 後顯示各工作狀態與耗時。</p>
    </template>
  </el-card>
</template>
<style scoped>
.health{margin-bottom:18px}.heading{display:flex;align-items:center;justify-content:space-between}.dates{display:flex;gap:12px;flex-wrap:wrap}.dates>div{display:flex;gap:8px;align-items:center;padding:8px;background:#f5f7fa;border-radius:4px}.muted{color:#73767a;font-size:13px}.runs{margin-top:12px}
</style>
