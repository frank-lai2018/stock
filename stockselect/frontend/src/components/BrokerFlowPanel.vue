<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  getBrokerFlowStatus,
  importBrokerFlowAuto,
  refreshBrokerRankings,
  scanBrokerInbox,
} from '../api'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const emit = defineEmits(['updated'])

const scanning = ref(false)
const uploading = ref(false)
const refreshingTop15 = ref(false)
const status = ref({ items: [], inbox: { inbox_dir: '', exists: false, files: [] } })
const lastReport = ref(null)
const error = ref('')
const fileInputRef = ref(null)

const pendingFiles = computed(() => status.value.inbox?.files || [])
const signalLabel = (row) => ({
  accumulation: '吃貨跡象',
  distribution: '倒貨跡象',
  neutral: '中性',
  top15_only: 'Top15 檢視',
}[row.signal] || row.signal || '—')

const daytradeTip = (row) => {
  const list = row.daytrade_buyers || []
  if (!list.length) return '無知名隔日沖分點淨買超'
  return list.map((b) => `${b.name} +${(b.net_shares / 1000).toFixed(1)}張`).join('、')
}

async function refresh() {
  error.value = ''
  try {
    status.value = await getBrokerFlowStatus()
  } catch (e) {
    error.value = e.response?.data?.detail || '分點資料狀態讀取失敗'
  }
}

async function runScanInbox() {
  scanning.value = true
  error.value = ''
  lastReport.value = null
  try {
    const rep = await scanBrokerInbox()
    lastReport.value = rep
    if (rep.total === 0) {
      ElMessage.info(`收件夾 ${rep.inbox_dir} 目前沒有待處理的 CSV 檔案`)
    } else if (rep.failed === 0 && rep.waiting_price === 0) {
      ElMessage.success(`一鍵匯入完成：入庫 ${rep.imported} 檔、重複同步 ${rep.reused} 檔，原始檔已自動歸檔`)
    } else {
      ElMessage.warning(`掃描 ${rep.total} 檔：入庫 ${rep.imported}、同步 ${rep.reused}、待行情 ${rep.waiting_price}、失敗 ${rep.failed}`)
    }
    await refresh()
    if (rep.imported > 0 || rep.reused > 0) emit('updated')
  } catch (e) {
    error.value = e.response?.data?.detail || e.message || '掃描收件夾失敗'
  } finally {
    scanning.value = false
  }
}

async function runRefreshRankings() {
  refreshingTop15.value = true
  error.value = ''
  try {
    const rep = await refreshBrokerRankings({ limit: 30 })
    ElMessage.success(`候選股 Top15 更新完成：新增 ${rep.fetched} 檔、既有 ${rep.skipped_existing} 檔、失敗 ${rep.failed} 檔`)
    await refresh()
    if (rep.fetched > 0) emit('updated')
  } catch (e) {
    error.value = e.response?.data?.detail || e.message || '更新候選股 Top15 失敗'
  } finally {
    refreshingTop15.value = false
  }
}

async function onMultiFilesChange(ev) {
  const files = Array.from(ev.target.files || [])
  ev.target.value = ''
  if (!files.length) return
  uploading.value = true
  error.value = ''
  lastReport.value = null
  try {
    const payloadFiles = []
    for (const f of files) {
      if (f.size > 8000000) throw new Error(`${f.name} 超過 8MB 上限`)
      const bytes = await f.arrayBuffer()
      let content
      try { content = new TextDecoder('utf-8', { fatal: true }).decode(bytes) }
      catch { content = new TextDecoder('big5', { fatal: true }).decode(bytes) }
      payloadFiles.push({ filename: f.name, content })
    }
    const rep = await importBrokerFlowAuto({ files: payloadFiles })
    lastReport.value = rep
    if (rep.failed === 0 && rep.waiting_price === 0) {
      ElMessage.success(`多檔匯入完成：入庫 ${rep.imported} 檔、重複同步 ${rep.reused} 檔`)
    } else {
      ElMessage.warning(`上傳 ${rep.total} 檔：入庫 ${rep.imported}、同步 ${rep.reused}、待行情 ${rep.waiting_price}、失敗 ${rep.failed}`)
    }
    await refresh()
    if (rep.imported > 0 || rep.reused > 0) emit('updated')
  } catch (e) {
    error.value = e.response?.data?.detail || e.message || '自動匯入失敗'
  } finally {
    uploading.value = false
  }
}

onMounted(refresh)
</script>

<template>
  <el-collapse>
    <el-collapse-item
      name="broker-csv"
      :title="`券商分點・收件夾一鍵匯入與隔日沖檢查（行情日 ${status.as_of || '—'}｜官方完整 ${status.current_count || 0} 檔・Top15 ${status.top15_count || 0} 檔${pendingFiles.length ? `・待入庫 ${pendingFiles.length} 檔` : ''}）`"
    >
      <p class="intro">
        <b>操作流程：</b>
        先看系統自動抓取的候選股 Top15（過濾隔日沖重倉股），最後要重倉下單的 1～3 檔再到
        <a href="https://bsr.twse.com.tw/bshtm/bsWelcome.aspx" target="_blank" rel="noopener">上市官方日報</a>
        ／
        <a href="https://www.tpex.org.tw/zh-tw/mainboard/trading/info/brokerBS.html" target="_blank" rel="noopener">上櫃官方日報</a>
        過驗證碼下載 CSV，全部直接丟進收件資料夾，按下方一鍵按鈕即可自動辨識股號、上市櫃與交易日並寫入 PostgreSQL（成功後自動歸檔至 <code>archived/</code>）。
      </p>

      <div v-if="auth.isAdmin" class="inbox-bar">
        <div class="inbox-path">
          <span>收件資料夾：<code>{{ status.inbox?.inbox_dir || 'H:\\data\\BrokerInbox' }}</code></span>
          <el-tag :type="pendingFiles.length ? 'warning' : 'info'" size="small" effect="plain">
            {{ pendingFiles.length ? `待匯入 ${pendingFiles.length} 檔 CSV` : '收件夾目前無待處理檔' }}
          </el-tag>
          <el-button link type="primary" size="small" @click="refresh">重新檢查</el-button>
        </div>

        <div class="inbox-actions">
          <el-button type="primary" :loading="scanning" @click="runScanInbox">
            📥 掃描收件夾一鍵匯入 DB{{ pendingFiles.length ? ` (${pendingFiles.length})` : '' }}
          </el-button>
          <el-button :loading="refreshingTop15" @click="runRefreshRankings">
            🔄 更新候選股 Top15（隔日沖／官股）
          </el-button>
          <el-button :loading="uploading" plain @click="fileInputRef?.click()">
            選擇多檔 CSV 直接自動匯入
          </el-button>
          <input
            ref="fileInputRef"
            type="file"
            accept=".csv"
            multiple
            style="display: none"
            aria-label="批次選擇官方券商分點CSV"
            @change="onMultiFilesChange"
          />
        </div>

        <div v-if="pendingFiles.length" class="pending-list">
          待掃描：{{ pendingFiles.join('、') }}
        </div>
      </div>
      <p v-else>共用市場資料匯入請先以管理員登入。</p>

      <el-alert v-if="error" :title="String(error)" type="error" :closable="false" style="margin: 8px 0" />

      <div v-if="lastReport?.results?.length" class="scan-report">
        <div v-for="r in lastReport.results" :key="`${r.file}-${r.stock_id || ''}`" class="report-row">
          <el-tag
            size="small"
            :type="r.status === 'imported' || r.status === 'reused' ? 'success' : r.status === 'waiting_price' ? 'warning' : 'danger'"
          >
            {{ { imported: '已入庫', reused: '已同步', waiting_price: '待行情', failed: '失敗' }[r.status] || r.status }}
          </el-tag>
          <b>{{ r.file }}</b>
          <span v-if="r.stock_id">({{ r.stock_id }} · {{ r.trade_date }})</span>
          <span class="muted">{{ r.message }}</span>
          <span v-if="r.branch_count" class="muted">
            ｜{{ r.branch_count }} 分點・Top15 {{ r.top15_net_lots >= 0 ? '+' : '' }}{{ r.top15_net_lots }}張・家數差 {{ r.branch_diff }}・隔日沖 {{ r.daytrade_buy_pct }}%
          </span>
        </div>
      </div>

      <el-table :data="status.items" size="small" empty-text="尚未匯入分點資料（可將官方 CSV 丟進收件夾按一鍵掃描，或點上方更新候選股 Top15）" style="margin-top: 8px">
        <el-table-column prop="stock_id" label="股票" width="80" />
        <el-table-column prop="trade_date" label="資料日期" width="105" />
        <el-table-column label="來源" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.source === 'nstock_top15' ? 'info' : 'primary'" effect="plain">
              {{ row.source === 'nstock_top15' ? 'Top15' : '官方完整' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="分點判讀" width="100">
          <template #default="{ row }">{{ signalLabel(row) }}</template>
        </el-table-column>
        <el-table-column label="Top15差額(張)" width="115">
          <template #default="{ row }">
            <span :style="{ color: (row.top15_net_shares || 0) >= 0 ? '#EA4C4C' : '#3F9E5A' }">
              {{ ((row.top15_net_shares || 0) / 1000).toFixed(1) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="家數差" width="80">
          <template #default="{ row }">{{ row.branch_diff ?? '—' }}</template>
        </el-table-column>
        <el-table-column label="隔日沖買超%" width="115">
          <template #default="{ row }">
            <el-tooltip :content="daytradeTip(row)" placement="top">
              <span :style="{ color: (row.daytrade_buy_pct || 0) >= 10 ? '#EA4C4C' : '#606266', fontWeight: (row.daytrade_buy_pct || 0) >= 10 ? 700 : 400 }">
                {{ row.daytrade_buy_pct != null ? `${Number(row.daytrade_buy_pct).toFixed(1)}%` : '—' }}
                <template v-if="(row.daytrade_buy_pct || 0) >= 10">⚠️</template>
              </span>
            </el-tooltip>
          </template>
        </el-table-column>
        <el-table-column label="八大官股(張)" width="110">
          <template #default="{ row }">
            <span v-if="row.gov_bank_net_shares != null" :style="{ color: row.gov_bank_net_shares >= 0 ? '#EA4C4C' : '#3F9E5A' }">
              {{ (row.gov_bank_net_shares / 1000).toFixed(1) }}
            </span>
            <span v-else>—</span>
          </template>
        </el-table-column>
        <el-table-column prop="branch_count" label="分點數" width="75" />
      </el-table>
    </el-collapse-item>
  </el-collapse>
</template>

<style scoped>
.intro { line-height: 1.7; color: #606266; margin: 0 0 10px; }
.inbox-bar { display: flex; flex-direction: column; gap: 8px; padding: 10px 12px; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; margin-bottom: 8px; }
.inbox-path { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 13px; color: #475569; }
.inbox-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.pending-list { font-size: 12px; color: #b45309; word-break: break-all; }
.scan-report { display: flex; flex-direction: column; gap: 4px; padding: 8px 10px; background: #f8fafc; border-radius: 6px; margin: 8px 0; font-size: 12px; }
.report-row { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.muted { color: #64748b; }
code { background: #eef2f7; padding: 1px 5px; border-radius: 4px; font-size: 12px; }
</style>
