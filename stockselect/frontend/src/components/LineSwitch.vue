<script setup>
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useLineStore } from '../stores/line'

const show = defineModel({ type: Boolean })
const line = useLineStore()
const busy = ref(false)

async function run(action, failed) {
  busy.value = true
  try {
    await action()
    return true
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || failed)
    return false
  } finally {
    busy.value = false
  }
}
const read = () => run(line.load, '讀不到 LINE 通知的開關，請確認後端服務。')
async function change(value) {
  if (await run(() => line.turn(value), '沒有改成功，請再試一次。')) ElMessage.success(line.on ? 'LINE 通知已打開' : 'LINE 通知已關閉')
}
</script>

<template>
  <el-dialog v-model="show" title="LINE 通知" width="min(420px, 92vw)" @open="read">
    <div class="state">
      <el-switch :model-value="line.on === true" :loading="busy" :disabled="line.on === null" aria-label="LINE 通知" @change="change" />
      <b>{{ line.on === null ? '還沒讀到目前的狀態' : line.on ? '開啟中' : '已關閉' }}</b>
    </div>
    <ul>
      <li>關閉後，所有 LINE 訊息都不發：兩份選股日報、強哥週四名單、賣出提醒、持股診斷，還有更新失敗的警告。</li>
      <li>每晚的資料更新和網頁內容照常。</li>
      <li>重新打開後，從下一次晚上更新開始發。錯過的日報和名單不補發；該賣還沒賣的股票會一起提醒。</li>
    </ul>
  </el-dialog>
</template>

<style scoped>
.state { display: flex; align-items: center; gap: 10px; font-size: 16px; }
ul { margin: 14px 0 0; padding-left: 20px; color: var(--el-text-color-regular); line-height: 1.7; }
</style>
