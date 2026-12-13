<script setup>
import { computed, onMounted, ref } from 'vue'
import { getDataHealth } from '../api'
import { summarizeHealthStatus } from '../utils/homeSummary'

const result = ref(null)
const loading = ref(false)
const error = ref('')
const expanded = ref(false)

const labels = { ok: '正常', needs_check: '待確認', missing: '缺資料', unknown: '未知' }
const runLabels = { success: '成功', failed: '失敗', running: '執行中' }
const when = (v) => (v ? new Date(v).toLocaleString('zh-TW', { timeZone: 'Asia/Taipei' }) : '—')
const whenShort = (v) => (
  v ? new Date(v).toLocaleTimeString('zh-TW', { timeZone: 'Asia/Taipei', hour12: false, hour: '2-digit', minute: '2-digit' }) : '—'
)

const status = computed(() => summarizeHealthStatus(result.value, error.value))
const latestRun = computed(() => result.value?.runs?.[0] || null)

async function load() {
  loading.value = true
  error.value = ''
  try {
    result.value = await getDataHealth()
    const summary = summarizeHealthStatus(result.value, '')
    if (summary.autoExpand) expanded.value = true
  } catch {
    error.value = '資料健康狀態讀取失敗，請確認後端及資料庫連線'
    expanded.value = true
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <section
    v-loading="loading && !result && !error"
    class="health-bar"
    :class="`tone-${status.tone}`"
    aria-label="資料與夜間更新狀態"
  >
    <div class="health-head">
      <div class="health-summary">
        <span class="health-dot" :class="`dot-${status.tone}`" />
        <b class="health-title">{{ status.title }}</b>
        <span v-if="result" class="health-meta">
          預期資料日 {{ result.expected_date }}｜檢查於 {{ whenShort(result.checked_at) }}
          <template v-if="latestRun">
            ｜最近排程 {{ runLabels[latestRun.status] || latestRun.status }}
          </template>
        </span>
      </div>
      <div class="health-actions">
        <el-button link type="primary" size="small" @click="expanded = !expanded">
          {{ expanded ? '收起更新明細 ▴' : '展開更新明細 ▾' }}
        </el-button>
        <el-button size="small" :loading="loading" @click="load">重新讀取</el-button>
      </div>
    </div>

    <div v-if="expanded" class="health-detail">
      <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />
      <template v-if="result">
        <el-alert
          :title="result.ok ? '每日必要資料已更新' : '有資料需要確認，請查看日期與排程紀錄'"
          :type="result.ok ? 'success' : 'warning'"
          :closable="false"
          show-icon
        />
        <p class="muted">
          預期資料日 {{ result.expected_date }}；檢查於 {{ when(result.checked_at) }}。{{ result.note }}
        </p>
        <div class="dates">
          <div v-for="d in result.data" :key="d.table" class="date-pill">
            <div class="date-pill-top">
              <b>{{ d.label }}</b>
              <el-tag size="small" :type="d.status === 'ok' ? 'success' : 'warning'">
                {{ labels[d.status] || d.status }}
              </el-tag>
            </div>
            <div class="date-pill-sub">
              <span>{{ d.latest || '—' }}</span>
              <small v-if="d.coverage != null">當期 {{ d.coverage }} 檔</small>
            </div>
          </div>
        </div>
        <el-collapse v-if="result.runs?.length" class="runs">
          <el-collapse-item
            v-for="run in result.runs"
            :key="run.id"
            :name="run.id"
            :title="`${run.requested_date}｜${run.scope === 'manual_check' ? '單項驗證' : 'Nightly'}｜${runLabels[run.status] || run.status}｜${when(run.started_at)}`"
          >
            <el-table :data="run.steps" size="small" border>
              <el-table-column prop="name" label="工作" min-width="180" />
              <el-table-column label="狀態" width="100">
                <template #default="{ row }">{{ runLabels[row.status] || row.status }}</template>
              </el-table-column>
              <el-table-column prop="duration_seconds" label="秒數" width="100" />
              <el-table-column prop="returncode" label="回傳碼" width="90" />
              <el-table-column prop="error" label="錯誤摘要" min-width="220" />
            </el-table>
          </el-collapse-item>
        </el-collapse>
        <p v-else class="muted">尚無新版排程紀錄；下一次執行 nightly 後顯示各工作狀態與耗時。</p>
      </template>
    </div>
  </section>
</template>

<style scoped>
.health-bar {
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  border-radius: 10px;
  overflow: hidden;
}

.health-bar.tone-warning {
  border-color: var(--el-color-warning-light-5);
}

.health-bar.tone-error {
  border-color: var(--el-color-danger-light-5);
}

.health-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  padding: 8px 14px;
  font-size: 13px;
}

.health-summary {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  min-width: 0;
}

.health-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
  background: #909399;
}

.dot-ok { background: #3F9E5A; }
.dot-warning { background: #E6A23C; }
.dot-error { background: #EA4C4C; }

.health-title {
  color: var(--el-text-color-primary);
}

.health-meta {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  font-variant-numeric: tabular-nums;
}

.health-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.health-detail {
  padding: 12px 14px;
  border-top: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-lighter);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.dates {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
  gap: 8px;
}

.date-pill {
  padding: 8px 10px;
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  font-variant-numeric: tabular-nums;
}

.date-pill-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  font-size: 13px;
}

.date-pill-sub {
  margin-top: 4px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.muted {
  margin: 0;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.runs {
  background: var(--el-bg-color);
  border-radius: 6px;
  padding: 0 10px;
}
</style>
