<script setup>
import { computed, onMounted, ref } from 'vue'
import { getLinForward } from '../api'
import { fmtPlainPct, fmtPrice, fmtSignedPct } from '../utils/linNewWatchlist'
import { filterForwardRows } from '../utils/linScreenerExtras'

const board = ref(null)
const busy = ref(false)
const error = ref('')
const tab = ref('dual')
const engineFilter = ref('all')
const sampleFilter = ref('all')
const statusFilter = ref('all')

const filteredDualRows = computed(() =>
  filterForwardRows(board.value?.dual_rows || [], {
    engine: engineFilter.value,
    sample: sampleFilter.value,
    status: statusFilter.value,
  }),
)

const trendColor = (v) => (v == null ? undefined : Number(v) >= 0 ? '#EA4C4C' : '#3F9E5A')

async function load() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    board.value = await getLinForward()
  } catch (e) {
    error.value = e.response?.data?.detail || '無法讀取前瞻追蹤對帳紀錄。'
  } finally {
    busy.value = false
  }
}

onMounted(() => load())
</script>

<template>
  <div class="forward-board" v-loading="busy">
    <div class="head">
      <div>
        <div class="title-row">
          <h2>前瞻追蹤對帳看板</h2>
          <span class="badge">每晚自動登錄對帳 · 禁止事後改寫</span>
        </div>
        <p class="summary" v-if="board">
          對帳行情截至 <strong>{{ board.as_of || '尚無紀錄' }}</strong>
          <template v-if="board.last_market">
            · 最近登錄日 {{ board.last_market.signal_day }}（{{ board.last_market.genuine ? '收盤後前瞻登錄' : '補登對照' }}）
          </template>
          · 均含單邊滑價 0.1% 與來回稅費 0.6%。
        </p>
      </div>
      <el-button size="small" :disabled="busy" @click="load">重新整理對帳</el-button>
    </div>

    <el-alert v-if="error" :title="error" type="error" :closable="false" />

    <el-tabs v-if="board" v-model="tab">
      <el-tab-pane :label="`雙策略前瞻對帳（${board.dual_rows.length} 筆）`" name="dual">
        <el-table
          :data="board.dual_summary"
          stripe
          empty-text="尚無雙策略前瞻對帳紀錄。"
          style="width: 100%; margin-bottom: 16px"
        >
          <el-table-column label="策略" prop="engine_label" min-width="150" />
          <el-table-column label="訊號動作" prop="action_label" width="105" />
          <el-table-column label="樣本性質" width="110">
            <template #default="{ row }">
              <el-tag :type="row.genuine ? 'primary' : 'info'" size="small">{{ row.sample_label }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="總筆數" prop="total" width="85" />
          <el-table-column label="待進場" prop="pending" width="85" />
          <el-table-column label="持有中（平均帳面）" min-width="150">
            <template #default="{ row }">
              {{ row.open }} 筆
              <span v-if="row.open_mean_pct != null" :style="{ color: trendColor(row.open_mean_pct) }">
                （{{ fmtSignedPct(row.open_mean_pct) }}）
              </span>
            </template>
          </el-table-column>
          <el-table-column label="已出場" prop="closed" width="85" />
          <el-table-column label="已出場勝率" width="110">
            <template #default="{ row }">{{ fmtPlainPct(row.win_rate_pct) }}</template>
          </el-table-column>
          <el-table-column label="已出場平均淨報酬" min-width="140">
            <template #default="{ row }">
              <strong :style="{ color: trendColor(row.closed_mean_pct) }">{{ fmtSignedPct(row.closed_mean_pct) }}</strong>
            </template>
          </el-table-column>
        </el-table>

        <div class="toolbar">
          <el-radio-group v-model="engineFilter" size="small">
            <el-radio-button value="all">全部策略</el-radio-button>
            <el-radio-button value="E2">正式策略 E2</el-radio-button>
            <el-radio-button value="E1">右側底部 E1</el-radio-button>
          </el-radio-group>
          <el-radio-group v-model="sampleFilter" size="small">
            <el-radio-button value="all">全部紀錄</el-radio-button>
            <el-radio-button value="genuine">僅前瞻登錄</el-radio-button>
            <el-radio-button value="buy">僅符合列入</el-radio-button>
          </el-radio-group>
          <el-radio-group v-model="statusFilter" size="small">
            <el-radio-button value="all">全部狀態</el-radio-button>
            <el-radio-button value="open">持有中</el-radio-button>
            <el-radio-button value="closed">已出場</el-radio-button>
          </el-radio-group>
          <span class="count">共 {{ filteredDualRows.length }} 筆</span>
        </div>

        <el-table
          :data="filteredDualRows"
          stripe
          max-height="380"
          empty-text="沒有符合篩選條件的對帳明細。"
          style="width: 100%"
        >
          <el-table-column label="訊號日" prop="signal_day" width="110" />
          <el-table-column label="策略" prop="engine_label" width="115" />
          <el-table-column label="股票" min-width="140">
            <template #default="{ row }">
              <router-link :to="'/stock/' + row.stock">{{ row.stock }} {{ row.name }}</router-link>
            </template>
          </el-table-column>
          <el-table-column label="動作／樣本" min-width="155">
            <template #default="{ row }">
              {{ row.action_label }}{{ row.skip_reason ? '（' + row.skip_reason + '）' : '' }}
              <div class="sub">{{ row.genuine ? '前瞻樣本' : '補登對照' }}</div>
            </template>
          </el-table-column>
          <el-table-column label="進場日／買價" min-width="135">
            <template #default="{ row }">
              {{ row.entry_day || '—' }}
              <div class="sub" v-if="row.buy_price != null">買 {{ fmtPrice(row.buy_price) }}</div>
            </template>
          </el-table-column>
          <el-table-column label="目前狀態" prop="status_label" min-width="165" />
          <el-table-column label="出場日" width="110">
            <template #default="{ row }">{{ row.exit_day || '—' }}</template>
          </el-table-column>
          <el-table-column label="淨報酬（含成本）" width="135">
            <template #default="{ row }">
              <strong :style="{ color: trendColor(row.return_pct) }">{{ fmtSignedPct(row.return_pct) }}</strong>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <el-tab-pane label="研究基準 Q 對帳（雙停利 vs 0050）" name="q">
        <template v-if="!board.q_tracking.started">
          <el-alert
            title="研究基準 Q 前瞻紀錄等待首筆週四排程登錄"
            type="info"
            :closable="false"
            description="研究基準（電子九業週線突破＋型態四過二＋外資營收三層排序）自 2026-12-24 起每週四收盤由 nightly 自動登錄，同步對帳「15% 移動停利」與「淨賺 30% 後放寬至 20% 停利」並與現行引擎二、0050 含息對照；滿 12 個月且至少 50 筆出場後才下結論。"
          />
        </template>
        <template v-else>
          <p class="summary">
            已登錄 {{ board.q_tracking.weeks_count }} 個週四（前瞻週數 {{ board.q_tracking.genuine_weeks }}） · 兩種停利皆已出場
            <strong>{{ board.q_tracking.closed_both_count }}／{{ board.q_tracking.min_closed }} 筆</strong>（檢討門檻：滿 {{ board.q_tracking.min_months }} 個月且 ≥ {{ board.q_tracking.min_closed }} 筆） · 曾收盤淨賺滿 30% 共 {{ board.q_tracking.hit30_count }} 筆。
          </p>

          <el-table
            v-if="board.q_tracking.accounts.length"
            :data="board.q_tracking.accounts"
            stripe
            style="width: 100%; margin-bottom: 16px"
          >
            <el-table-column label="十檔模擬帳戶（200 種買進順序中位數）" prop="name" min-width="210" />
            <el-table-column label="進場筆數" prop="entries" width="100" />
            <el-table-column label="累積報酬" prop="total_return" width="120" />
            <el-table-column label="九成落點區間" prop="range_90" min-width="160" />
            <el-table-column label="最大回檔" prop="max_drawdown" width="120" />
          </el-table>

          <el-table
            :data="board.q_tracking.rows"
            stripe
            max-height="360"
            empty-text="目前已登錄週四尚無符合條件個股。"
            style="width: 100%"
          >
            <el-table-column label="訊號日" prop="signal_day" width="110" />
            <el-table-column label="股票" min-width="140">
              <template #default="{ row }">
                <router-link :to="'/stock/' + row.stock">{{ row.stock }} {{ row.name }}</router-link>
              </template>
            </el-table-column>
            <el-table-column label="先買順序" prop="order" min-width="175" />
            <el-table-column label="動作" min-width="125">
              <template #default="{ row }">{{ row.action_label }}{{ row.genuine ? '' : '・補登' }}</template>
            </el-table-column>
            <el-table-column label="15% 移動停利" min-width="150">
              <template #default="{ row }">
                <span :style="{ color: trendColor(row.base_net_pct) }">{{ fmtSignedPct(row.base_net_pct) }}</span>
                <div class="sub">{{ row.base_status === 'closed' ? row.base_exit_day + ' 出場' : row.base_status === 'open' ? '持有中' : '待進場' }}</div>
              </template>
            </el-table-column>
            <el-table-column label="三成後放寬 20%" min-width="150">
              <template #default="{ row }">
                <span :style="{ color: trendColor(row.wide_net_pct) }">{{ fmtSignedPct(row.wide_net_pct) }}</span>
                <div class="sub">{{ row.wide_status === 'closed' ? row.wide_exit_day + ' 出場' : row.wide_status === 'open' ? '持有中' : '待進場' }}</div>
              </template>
            </el-table-column>
          </el-table>
        </template>
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<style scoped>
.head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
h2 { font-size: 19px; margin: 0; }
.title-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.badge { font-size: 12px; font-weight: 600; color: #4338ca; background: #eef2ff; border: 1px solid #c7d2fe; padding: 2px 8px; border-radius: 999px; }
.summary { color: #596a7e; line-height: 1.7; margin: 8px 0 12px; }
.toolbar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
.count { color: #64748b; font-size: 13px; }
.sub { color: #64748b; font-size: 12.5px; line-height: 1.4; }
</style>
