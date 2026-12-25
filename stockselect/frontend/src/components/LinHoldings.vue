<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { getLinHoldings } from '../api'
import { useAuthStore } from '../stores/auth'
import { useLineStore } from '../stores/line'
import { count, day, price, signed, verdict } from '../utils/linHoldings'

const auth = useAuthStore()
const line = useLineStore()
const data = ref(null)
const busy = ref(false)
const error = ref('')
const total = computed(() => count(data.value?.rows || []))
const color = (v) => (v == null ? undefined : v >= 0 ? '#EA4C4C' : '#3F9E5A')

async function load() {
  data.value = null
  error.value = ''
  await auth.ensureChecked()
  if (!auth.authenticated) return
  busy.value = true
  try {
    data.value = await getLinHoldings()
  } catch (e) {
    error.value = e.response?.data?.detail || '無法檢查手上的股票，請確認後端服務。'
  } finally {
    busy.value = false
  }
}
let started = false                       // 第一次載入時登入狀態也會變，不要重複查詢
onMounted(async () => {
  await load()
  started = true
})
watch(() => auth.authenticated, () => started && load())
</script>

<template>
  <div v-loading="busy">
    <h2>手上的股票該不該賣</h2>
    <p v-if="auth.checked && !auth.authenticated">
      登入後，這裡會列出你交易帳上每一檔的賣出價。<router-link to="/login?redirect=/lin-screener">登入</router-link>
    </p>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <template v-if="data">
      <p v-if="data.rows.length">
        行情到 {{ data.as_of }}：<strong>{{ total.sell }} 檔該賣</strong>，{{ total.hold }} 檔續抱。同一天買的算一筆。
      </p>
      <el-alert
        v-if="data.rows.length && data.market.checked !== data.as_of"
        :title="`大盤轉弱這一條${data.market.checked ? '只檢查到 ' + data.market.checked : '沒有檢查，資料讀不到'}`"
        type="warning"
        :closable="false"
      />
      <el-table :data="data.rows" stripe empty-text="交易帳上沒有要檢查的股票。買進後在「持股診斷」記一筆，當晚就會檢查。" style="width: 100%">
        <el-table-column label="股票" min-width="105">
          <template #default="{ row }"><router-link :to="'/stock/' + row.stock">{{ row.stock }} {{ row.name }}</router-link></template>
        </el-table-column>
        <el-table-column label="該不該賣" min-width="170">
          <template #default="{ row }">
            <el-tag :type="verdict(row, data.as_of).type" size="small" effect="dark">{{ verdict(row, data.as_of).label }}</el-tag>
            <div class="why">{{ [verdict(row, data.as_of).why, ...row.notes].filter(Boolean).join('；') }}</div>
          </template>
        </el-table-column>
        <el-table-column label="買進" min-width="125">
          <template #default="{ row }">
            {{ row.price == null ? '配股' : price(row.price) }}<div class="why">{{ day(row.day, data.as_of) }}，{{ price(row.shares) }} 股</div>
          </template>
        </el-table-column>
        <el-table-column label="收盤" min-width="80">
          <template #default="{ row }">{{ price(row.close) }}<div class="why" :style="{ color: color(row.gain_pct) }">{{ signed(row.gain_pct) }}</div></template>
        </el-table-column>
        <el-table-column label="買進後最高收盤" min-width="115">
          <template #default="{ row }">{{ price(row.peak) }}<div class="why">{{ row.peak_day ? day(row.peak_day, data.as_of) : row.peak ? '就是買價' : '' }}</div></template>
        </el-table-column>
        <el-table-column label="收盤跌到就賣" min-width="105">
          <template #default="{ row }">{{ price(row.sell_close) }}</template>
        </el-table-column>
        <el-table-column label="盤中碰到就賣" min-width="105">
          <template #default="{ row }">{{ price(row.sell_low) }}</template>
        </el-table-column>
        <el-table-column label="買進前的週四名單" min-width="130">
          <template #default="{ row }">{{ row.lists.join('、') || '不在名單上' }}</template>
        </el-table-column>
      </el-table>
      <p>
        每晚收盤後檢查，任何一條成立，就是下一個交易日開盤賣：盤中碰到買價的八成；收盤比買進後最高的收盤價低 15%（沒漲過就和買價比）；加權和電子股平均都在季線下。成立過就算數，之後漲回來也一樣。除權息以前的最高價，已經換算成現在的價位。
      </p>
      <p>
        <template v-if="auth.isAdmin && line.on !== null">{{ line.on ? '有新的該賣時，當晚會發 LINE。' : 'LINE 通知關著，該賣時不會提醒，請自己回來看。' }}</template>賣了請記到<router-link to="/portfolio">交易帳</router-link>，就不會再列出來。不在名單上的股票只供參考。<template v-if="data.not_checked.length">沒有檢查：{{ data.not_checked.join('、') }}，ETF 不在研究範圍。</template>
      </p>
    </template>
  </div>
</template>

<style scoped>
h2 { font-size: 19px; margin-top: 0; }
p { color: #596a7e; line-height: 1.7; }
.why { color: #596a7e; font-size: 13px; line-height: 1.5; }
</style>
