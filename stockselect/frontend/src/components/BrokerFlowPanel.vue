<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { getBrokerFlowStatus, importBrokerFlowCSV } from '../api'
import { useAuthStore } from '../stores/auth'
const auth = useAuthStore()
const emit = defineEmits(['updated'])
const stock = ref('')
const day = ref('')
const market = ref('twse')
const file = ref(null)
const busy = ref(false)
const status = ref({ items: [] })
const error = ref('')
async function refresh() {
  try { status.value = await getBrokerFlowStatus(); if (!day.value) day.value = status.value.as_of || '' }
  catch (e) { error.value = e.response?.data?.detail || '分點資料狀態讀取失敗' }
}
async function upload() {
  if (!file.value || !stock.value || !day.value) return ElMessage.warning('請填股票代號、交易日期並選擇官方CSV')
  busy.value = true
  error.value = ''
  try {
    if (file.value.size > 8000000) throw new Error('檔案不能超過8MB')
    const bytes = await file.value.arrayBuffer()
    let content
    try { content = new TextDecoder('utf-8', { fatal: true }).decode(bytes) }
    catch { content = new TextDecoder('big5', { fatal: true }).decode(bytes) }
    const data = await importBrokerFlowCSV({ stock_id: stock.value.trim(), trade_date: day.value, market: market.value, content })
    ElMessage.success(`已匯入 ${data.branch_count} 個分點，Top15差額 ${(data.top15_net_shares / 1000).toFixed(2)} 張`)
    await refresh()
    emit('updated')
  } catch (e) { error.value = e.response?.data?.detail || e.message || '匯入失敗' }
  finally { busy.value = false }
}
onMounted(refresh)
</script>
<template>
  <el-collapse>
    <el-collapse-item name="broker-csv" :title="`券商分點・免費官方CSV匯入（行情日 ${status.as_of || '—'}，已有 ${status.current_count || 0} 檔）`">
      <p>官方查詢需逐檔驗證碼，可免費下載完整CSV後匯入。讀入後自動統計Top15分點買賣超與買賣家數差。網頁公開查詢與全市場自動下載的權限不同，目前採人工下載、系統分析。</p>
      <p><a href="https://bsr.twse.com.tw/bshtm/bsWelcome.aspx" target="_blank" rel="noopener">上市官方買賣日報表</a>　
        <a href="https://www.tpex.org.tw/zh-tw/mainboard/trading/info/brokerBS.html" target="_blank" rel="noopener">上櫃官方買賣日報表</a></p>
      <p>吃貨跡象＝前15大淨買超合計－前15大淨賣超合計 >0，且淨買超分點家數－淨賣超分點家數 <0。倒貨跡象為前者 <0、後者 >0，其餘為中性。分點為交易通路，無法據此確認特定主力身分。缺資料或日期不同不通過篩選。</p>
      <div v-if="auth.isAdmin" class="broker-import">
        <el-input v-model="stock" placeholder="股票代號，例如2330" style="width:180px" aria-label="匯入分點股票代號" />
        <el-select v-model="market" style="width:100px" aria-label="分點市場"><el-option label="上市" value="twse" /><el-option label="上櫃" value="tpex" /></el-select>
        <input v-model="day" type="date" aria-label="分點交易日期" />
        <input type="file" accept=".csv" aria-label="官方券商分點CSV" @change="file = $event.target.files[0]" />
        <el-button :loading="busy" @click="upload">匯入並重新篩選</el-button>
      </div>
      <p v-else>共用市場資料匯入請先以管理員登入。</p>
      <p>請指定檔案的實際日期與股票，系統會核對檔案標頭、買賣總股數及當日行情成交量。支援UTF-8／Big5完整明細，排行摘要不能用來計算完整家數差。歷史檔案僅作研究留存，未當作當時已知的回測資料。</p>
      <el-alert v-if="error" :title="String(error)" type="error" :closable="false" />
      <el-table :data="status.items" size="small" empty-text="尚未匯入完整分點CSV，無法判斷吃貨／倒貨">
        <el-table-column prop="stock_id" label="股票" width="85" />
        <el-table-column prop="trade_date" label="資料日期" width="110" />
        <el-table-column label="分點判讀" width="110"><template #default="{row}">{{ {accumulation:'吃貨跡象',distribution:'倒貨跡象',neutral:'中性'}[row.signal] }}</template></el-table-column>
        <el-table-column label="Top15差額（張）"><template #default="{row}">{{ (row.top15_net_shares/1000).toFixed(2) }}</template></el-table-column>
        <el-table-column prop="branch_diff" label="買賣家數差" />
        <el-table-column prop="branch_count" label="分點數" />
      </el-table>
    </el-collapse-item>
  </el-collapse>
</template>
<style scoped>.broker-import { display:flex;flex-wrap:wrap;gap:10px;align-items:center; } p { line-height:1.7;color:#606266; }</style>
