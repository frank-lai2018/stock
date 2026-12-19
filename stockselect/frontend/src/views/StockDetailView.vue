<script setup>
import { ref, computed, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  getStock, getFundamentals, getStockPatterns, getStockVpa,
  getDividends, getEtfInfo, getStockThemes, getActiveEtfStock,
} from '../api'
import ActiveEtfPanel from '../components/ActiveEtfPanel.vue'
import PriceChart from '../components/PriceChart.vue'
import MarginPanel from '../components/MarginPanel.vue'
import InstPanel from '../components/InstPanel.vue'
import ProfitPanel from '../components/ProfitPanel.vue'
import HolderPanel from '../components/HolderPanel.vue'
import ValuationPanel from '../components/ValuationPanel.vue'
import WatchlistAddButton from '../components/WatchlistAddButton.vue'
import {
  UP_COLOR, DOWN_COLOR, MUTED_COLOR, isFiniteNum,
  fmtRatioPct, fmtPct, fmtNum, fmtLotsFromShares, trendColor,
  buildSignalBadges, buildKpiItems, summarizeRecentSignals,
} from '../utils/stockDetailSummary'

const route = useRoute()
const router = useRouter()

const stockId = computed(() => String(route.params.id))
const isActiveEtfCode = computed(() => /^00\d{3}A$/.test(stockId.value))

// 核心快照與次要資料
const loading = ref(true)
const s = ref(null)
const etf = ref(null)
const themes = ref([])
const aetf = ref(null)
const vpa = ref([])
const pats = ref([])

// 延遲載入資料（切到對應分頁時才發請求）
const fund = ref(null)
const fundLoading = ref(false)
const fundLoaded = ref(false)
const div = ref(null)
const divLoading = ref(false)
const divLoaded = ref(false)

// 分頁狀態
const MAIN_TABS = [
  { key: 'tech', label: '技術線圖' },
  { key: 'chips', label: '籌碼面' },
  { key: 'fundamental', label: '基本面營收' },
  { key: 'valuation', label: '估值配息' },
]
const initialMain = MAIN_TABS.some((t) => t.key === route.query.tab) ? String(route.query.tab) : 'tech'
const activeTab = ref(initialMain)
const techSub = ref('chart')          // 'chart' | 'signals'
const patFilter = ref('all')          // 'all' | 'bull' | 'bear' | 'neutral'
const chipSub = ref('inst')           // 'inst' | 'holder' | 'margin' | 'active_etf'
const fundSub = ref('profit')         // 'profit' | 'rev'

const visitedMain = ref(new Set([initialMain]))
const visitedChips = ref(new Set(['inst']))
const visitedFund = ref(new Set(['profit']))
const priceChartRef = ref(null)

let disposed = false

// 常數與格式化
const dirColor = { bull: UP_COLOR, bear: DOWN_COLOR, neutral: MUTED_COLOR }
const PHASES = ['承接', '測試', '出貨']
const isEtf = computed(() => s.value?.security_type === 'etf')
const signalBadges = computed(() => buildSignalBadges(s.value, aetf.value))
const kpiItems = computed(() => buildKpiItems(s.value, etf.value))
const signalSummary = computed(() => summarizeRecentSignals(vpa.value, pats.value, 6))
const filteredPats = computed(() => (
  patFilter.value === 'all' ? pats.value : pats.value.filter((p) => p.dir === patFilter.value)
))

// 籌碼 4 卡片摘要資料
const marginUtilBadge = computed(() => {
  const u = s.value?.margin_util
  if (!isFiniteNum(u)) return null
  const v = Number(u)
  if (v >= 50) return { text: '過熱', type: 'danger' }
  if (v >= 30) return { text: '偏高', type: 'warning' }
  return { text: '溫和', type: 'success' }
})

const hasActiveEtf = computed(() => Boolean(aetf.value && Array.isArray(aetf.value.holders) && aetf.value.holders.length))

function triggerChartResize() {
  nextTick(() => {
    if (activeTab.value === 'tech' && techSub.value === 'chart') {
      priceChartRef.value?.resize?.()
    }
    window.dispatchEvent(new Event('resize'))
  })
}

async function ensureFundamentals() {
  if (fundLoaded.value || fundLoading.value) return
  fundLoading.value = true
  try {
    const data = await getFundamentals(stockId.value)
    if (!disposed) {
      fund.value = data
      fundLoaded.value = true
    }
  } catch (e) {
    if (!disposed) ElMessage.error('載入月營收與季報失敗：' + (e?.response?.data?.detail || e.message))
  } finally {
    if (!disposed) fundLoading.value = false
  }
}

async function ensureDividends() {
  if (divLoaded.value || divLoading.value) return
  divLoading.value = true
  try {
    const data = await getDividends(stockId.value)
    if (!disposed) {
      div.value = data
      divLoaded.value = true
    }
  } catch (e) {
    if (!disposed) ElMessage.error('載入配息紀錄失敗：' + (e?.response?.data?.detail || e.message))
  } finally {
    if (!disposed) divLoading.value = false
  }
}

function selectMainTab(tab) {
  activeTab.value = tab
  visitedMain.value.add(tab)
  if (tab === 'fundamental') ensureFundamentals()
  if (tab === 'valuation') ensureDividends()
  triggerChartResize()
}

function selectTechSub(sub) {
  techSub.value = sub
  triggerChartResize()
}

function selectChipSub(sub) {
  chipSub.value = sub
  visitedChips.value.add(sub)
  triggerChartResize()
}

function selectFundSub(sub) {
  fundSub.value = sub
  visitedFund.value.add(sub)
  if (sub === 'rev') ensureFundamentals()
  triggerChartResize()
}

function jumpFromBadge(badge) {
  if (!badge?.targetTab) return
  selectMainTab(badge.targetTab)
  if (badge.targetTab === 'tech' && badge.targetSubTab) selectTechSub(badge.targetSubTab)
  if (badge.targetTab === 'chips' && badge.targetSubTab) selectChipSub(badge.targetSubTab)
  if (badge.targetTab === 'fundamental' && badge.targetSubTab) selectFundSub(badge.targetSubTab)
}

function openTheme(t) {
  router.push({ path: '/themes', query: { code: t.code, layer: t.layer } })
}

function openActiveEtfPage() {
  router.push({ path: '/active-etf', query: { etf: stockId.value } })
}

const dataDateText = computed(() => {
  const d = s.value?.last_price_date || s.value?.as_of_date
  return d ? String(d).slice(0, 10) : ''
})

onMounted(async () => {
  loading.value = true
  const id = stockId.value
  const [stockRes, themeRes, aetfRes, vpaRes, patRes] = await Promise.allSettled([
    getStock(id),
    getStockThemes(id),
    getActiveEtfStock(id),
    getStockVpa(id, 90),
    getStockPatterns(id, 90),
  ])
  if (disposed) return

  if (stockRes.status === 'fulfilled') {
    s.value = stockRes.value
  } else {
    const e = stockRes.reason
    ElMessage.error('載入失敗：' + (e?.response?.data?.detail || e?.message || '未知錯誤'))
  }
  if (themeRes.status === 'fulfilled') themes.value = themeRes.value || []
  if (aetfRes.status === 'fulfilled') aetf.value = aetfRes.value
  if (vpaRes.status === 'fulfilled') vpa.value = [...(vpaRes.value || [])].reverse()
  if (patRes.status === 'fulfilled') pats.value = [...(patRes.value || [])].reverse()

  if (s.value?.security_type === 'etf') {
    try {
      const etfRes = await getEtfInfo(id)
      if (!disposed) etf.value = etfRes
    } catch { /* ETF 淨值表尚無資料時略過 */ }
  }

  loading.value = false

  // 若透過網址直接進入非預設分頁，補抓該分頁資料
  if (activeTab.value === 'fundamental') ensureFundamentals()
  if (activeTab.value === 'valuation') ensureDividends()
})

onBeforeUnmount(() => {
  disposed = true
})
</script>

<template>
  <div v-loading="loading && !s" class="stock-detail-page">
    <!-- 未載入出錯時的最小標頭 -->
    <div v-if="!s && !loading" class="empty-header">
      <el-button size="small" @click="router.back()">← 返回</el-button>
      <el-empty description="查無個股快照資料" :image-size="72" />
    </div>

    <template v-if="s">
      <!-- ==================== 1. 頂部常駐摘要區（Hero Header） ==================== -->
      <section class="stock-hero">
        <!-- Row 1：代號名稱 + 操作 + 收盤價 -->
        <div class="hero-top">
          <div class="hero-identity">
            <el-button size="small" @click="router.back()">← 返回</el-button>
            <span class="hero-code">{{ s.stock_id }}</span>
            <h1 class="hero-name">{{ s.name }}</h1>
            <el-tag size="small" type="info" effect="plain">
              {{ s.market || '台股' }}<template v-if="s.industry">・{{ s.industry }}</template>
            </el-tag>
            <WatchlistAddButton :row="s" size="small" label="加入自選" />
            <el-button
              v-if="isActiveEtfCode"
              link
              type="primary"
              size="small"
              @click="openActiveEtfPage"
            >
              看每日持股異動 →
            </el-button>
          </div>

          <div class="hero-price-block">
            <div class="hero-price-row">
              <span class="hero-price-label">最新收盤</span>
              <span class="hero-price">{{ s.close ?? '—' }}</span>
            </div>
            <div class="hero-price-sub">
              <template v-if="isFiniteNum(s.dist_52w_high)">
                距 52 週高點
                <span :style="{ color: trendColor(s.dist_52w_high) }">
                  {{ fmtRatioPct(s.dist_52w_high, 1, true) }}
                </span>
              </template>
              <template v-if="isFiniteNum(s.dist_52w_high) && dataDateText">｜</template>
              <template v-if="dataDateText">資料日 {{ dataDateText }}</template>
            </div>
          </div>
        </div>

        <!-- Row 2：關鍵訊號徽章 + 所屬族群 -->
        <div v-if="signalBadges.length || themes.length" class="hero-meta-row">
          <div class="hero-badges">
            <el-tooltip
              v-for="b in signalBadges"
              :key="b.key"
              :content="b.tooltip"
              placement="top"
              :disabled="!b.tooltip"
            >
              <el-tag
                :type="b.type"
                :effect="b.effect"
                size="small"
                class="signal-badge"
                @click="jumpFromBadge(b)"
              >
                {{ b.label }}
              </el-tag>
            </el-tooltip>
          </div>

          <div v-if="themes.length" class="hero-themes">
            <span class="themes-label">族群</span>
            <el-tag
              v-for="t in themes"
              :key="t.code"
              :type="t.layer === 3 ? 'danger' : 'info'"
              effect="plain"
              size="small"
              class="theme-tag"
              :title="t.layer === 3 ? '市場題材（點看族群熱度）' : '櫃買產業鏈節點（點看族群熱度）'"
              @click="openTheme(t)"
            >
              {{ t.name }}<template v-if="t.heat_rank"> #{{ t.heat_rank }}</template>
            </el-tag>
          </div>
        </div>

        <!-- Row 3：精簡 KPI 橫條 -->
        <div class="hero-kpis">
          <el-tooltip
            v-for="item in kpiItems"
            :key="item.key"
            :content="item.tooltip"
            placement="top"
            :disabled="!item.tooltip"
          >
            <div class="kpi-cell">
              <span class="kpi-label">{{ item.label }}</span>
              <b class="kpi-value" :style="{ color: item.color || undefined }">{{ item.value }}</b>
              <small v-if="item.sub" class="kpi-sub" :style="{ color: item.subColor || undefined }">{{ item.sub }}</small>
            </div>
          </el-tooltip>
        </div>
      </section>

      <!-- ==================== 2. 主分頁工作區（4 主分頁） ==================== -->
      <section class="stock-workspace">
        <div class="main-tabs-bar" role="tablist" aria-label="個股資訊分頁">
          <div class="main-tabs-list">
            <button
              v-for="t in MAIN_TABS"
              :key="t.key"
              type="button"
              role="tab"
              class="main-tab-btn"
              :aria-selected="activeTab === t.key"
              :class="{ active: activeTab === t.key }"
              @click="selectMainTab(t.key)"
            >
              <span>{{ t.label }}</span>
              <span v-if="t.key === 'chips' && hasActiveEtf" class="tab-dot" title="有主動式 ETF 持有" />
            </button>
          </div>
        </div>

        <div class="workspace-body">
          <!-- ========== TAB 1：技術線圖 ========== -->
          <div v-if="visitedMain.has('tech')" v-show="activeTab === 'tech'" role="tabpanel" class="tab-panel">
            <div class="sub-toolbar">
              <el-radio-group :model-value="techSub" size="small" @update:model-value="selectTechSub">
                <el-radio-button value="chart">K 線主圖</el-radio-button>
                <el-radio-button value="signals">
                  價量診斷 &amp; K 棒型態（近 90 日・{{ signalSummary.total }}）
                </el-radio-button>
              </el-radio-group>
              <span v-if="techSub === 'signals'" class="sub-hint">
                VPA 承接 {{ signalSummary.vpaByPhase['承接'] }} / 測試 {{ signalSummary.vpaByPhase['測試'] }} / 出貨 {{ signalSummary.vpaByPhase['出貨'] }}
                ｜K 棒 偏多 {{ signalSummary.patByDir.bull }} / 偏空 {{ signalSummary.patByDir.bear }}
              </span>
            </div>

            <!-- 1A：K 線主圖 -->
            <div v-show="techSub === 'chart'" class="tech-chart-wrap">
              <PriceChart
                ref="priceChartRef"
                :stock-id="stockId"
                height="clamp(430px, calc(100vh - 395px), 680px)"
              />

              <!-- 底部一行精簡近期價量 / K 棒快覽 -->
              <div class="recent-signal-bar">
                <div class="recent-signal-items">
                  <span class="recent-signal-title">近期價量／K 棒</span>
                  <template v-if="signalSummary.recent.length">
                    <el-tag
                      v-for="item in signalSummary.recent"
                      :key="item.id"
                      :color="dirColor[item.dir]"
                      size="small"
                      style="color: #fff; border: 0"
                    >
                      {{ item.date.slice(5, 10) }} [{{ item.kind }}] {{ item.name }}
                    </el-tag>
                  </template>
                  <span v-else class="muted-text">近 90 日無明顯價量或 K 棒型態訊號</span>
                </div>
                <el-button
                  v-if="signalSummary.total"
                  link
                  type="primary"
                  size="small"
                  @click="selectTechSub('signals')"
                >
                  看近 90 日完整明細 ({{ signalSummary.total }}) →
                </el-button>
              </div>
            </div>

            <!-- 1B：價量診斷 & K 棒型態（雙欄並排） -->
            <div v-show="techSub === 'signals'" class="signals-grid">
              <div class="inner-panel">
                <div class="inner-panel-head">
                  <b>價量診斷（主力承接／測試／出貨・近 90 日）</b>
                  <span class="muted-text">
                    承接 {{ signalSummary.vpaByPhase['承接'] }}｜測試 {{ signalSummary.vpaByPhase['測試'] }}｜出貨 {{ signalSummary.vpaByPhase['出貨'] }}
                  </span>
                </div>
                <div v-if="vpa.length" class="vpa-list">
                  <div v-for="ph in PHASES" :key="ph" class="vpa-row">
                    <b
                      class="vpa-phase"
                      :style="{ color: ph === '承接' ? UP_COLOR : ph === '出貨' ? DOWN_COLOR : MUTED_COLOR }"
                    >{{ ph }}</b>
                    <div class="tag-cloud">
                      <template v-for="(v, i) in vpa.filter((x) => x.phase === ph)" :key="i">
                        <el-tag
                          :color="dirColor[v.dir]"
                          size="small"
                          style="color: #fff; border: 0"
                          :title="v.name"
                        >
                          {{ String(v.date).slice(5, 10) }} {{ v.name }}
                        </el-tag>
                      </template>
                      <span v-if="!vpa.some((x) => x.phase === ph)" class="muted-text">—</span>
                    </div>
                  </div>
                </div>
                <el-empty v-else description="近 90 日無明顯價量訊號" :image-size="54" />
                <p class="panel-footnote">
                  訊號源自《不說謊的價量》VPA：量能倍數 × 振幅 × 收盤位置判讀。承接偏多、出貨偏空，僅供籌碼參考。
                </p>
              </div>

              <div class="inner-panel">
                <div class="inner-panel-head">
                  <b>近 90 日 K 棒型態（陰陽線）</b>
                  <el-radio-group v-model="patFilter" size="small">
                    <el-radio-button value="all">全部 {{ signalSummary.patCount }}</el-radio-button>
                    <el-radio-button value="bull">偏多 {{ signalSummary.patByDir.bull }}</el-radio-button>
                    <el-radio-button value="bear">偏空 {{ signalSummary.patByDir.bear }}</el-radio-button>
                    <el-radio-button value="neutral">中性 {{ signalSummary.patByDir.neutral }}</el-radio-button>
                  </el-radio-group>
                </div>
                <div v-if="filteredPats.length" class="tag-cloud">
                  <el-tag
                    v-for="(p, i) in filteredPats"
                    :key="i"
                    :color="dirColor[p.dir]"
                    size="small"
                    style="color: #fff; border: 0"
                  >
                    {{ String(p.date).slice(5, 10) }} {{ p.name }}
                  </el-tag>
                </div>
                <el-empty v-else description="無符合條件的 K 棒型態" :image-size="54" />
                <p class="panel-footnote">
                  <span :style="{ color: UP_COLOR }">■</span> 偏多
                  <span :style="{ color: DOWN_COLOR, marginLeft: '10px' }">■</span> 偏空
                  <span :style="{ color: MUTED_COLOR, marginLeft: '10px' }">■</span> 中性
                </p>
              </div>
            </div>
          </div>

          <!-- ========== TAB 2：籌碼面 ========== -->
          <div v-if="visitedMain.has('chips')" v-show="activeTab === 'chips'" role="tabpanel" class="tab-panel">
            <!-- 4 張籌碼總覽卡（兼子分頁切換器） -->
            <div class="chip-summary-grid">
              <button
                type="button"
                class="chip-card"
                :class="{ active: chipSub === 'inst' }"
                @click="selectChipSub('inst')"
              >
                <div class="chip-card-head">
                  <span>三大法人（近 20 日）</span>
                  <span v-if="chipSub === 'inst'" class="chip-active-label">檢視中</span>
                </div>
                <b class="chip-card-val" :style="{ color: trendColor(s.inst_net_20d) || undefined }">
                  {{ fmtLotsFromShares(s.inst_net_20d, true) }}
                </b>
                <small class="chip-card-sub">
                  近 20 日合計｜外資持股 {{ isFiniteNum(s.foreign_ratio) ? fmtPct(s.foreign_ratio, 2) : '—' }}
                </small>
              </button>

              <button
                type="button"
                class="chip-card"
                :class="{ active: chipSub === 'holder' }"
                @click="selectChipSub('holder')"
              >
                <div class="chip-card-head">
                  <span>集保股權分散</span>
                  <span v-if="chipSub === 'holder'" class="chip-active-label">檢視中</span>
                </div>
                <div class="chip-card-val-row">
                  <b class="chip-card-val">{{ isFiniteNum(s.big1000_pct) ? fmtPct(s.big1000_pct, 2) : '—' }}</b>
                  <span v-if="Number(s.big1000_up_weeks) >= 2" class="chip-streak" :style="{ color: UP_COLOR }">
                    連增 {{ s.big1000_up_weeks }} 週
                  </span>
                  <span v-else-if="Number(s.big1000_down_weeks) >= 2" class="chip-streak" :style="{ color: DOWN_COLOR }">
                    連減 {{ s.big1000_down_weeks }} 週
                  </span>
                </div>
                <small class="chip-card-sub">
                  千張 5 期 {{ fmtPct(s.big1000_chg, 2, true) }}｜散戶 {{ isFiniteNum(s.retail_pct) ? fmtPct(s.retail_pct, 2) : '—' }}
                </small>
              </button>

              <button
                type="button"
                class="chip-card"
                :class="{ active: chipSub === 'margin' }"
                @click="selectChipSub('margin')"
              >
                <div class="chip-card-head">
                  <span>融資融券</span>
                  <el-tag v-if="marginUtilBadge" :type="marginUtilBadge.type" size="small" effect="plain">
                    {{ marginUtilBadge.text }}
                  </el-tag>
                </div>
                <b class="chip-card-val">
                  使用率 {{ isFiniteNum(s.margin_util) ? fmtPct(s.margin_util, 2) : '—' }}
                </b>
                <small class="chip-card-sub">
                  券資比 {{ isFiniteNum(s.short_margin_ratio) ? fmtPct(s.short_margin_ratio, 2) : '—' }}｜20日融資 {{ fmtNum(s.margin_chg_20d, 0, true) }} 張
                </small>
              </button>

              <button
                type="button"
                class="chip-card"
                :class="{ active: chipSub === 'active_etf' }"
                @click="selectChipSub('active_etf')"
              >
                <div class="chip-card-head">
                  <span>主動式 ETF</span>
                  <el-tag v-if="hasActiveEtf && aetf.in_basket" type="danger" size="small" effect="dark">
                    持股籃★
                  </el-tag>
                  <span v-else-if="chipSub === 'active_etf'" class="chip-active-label">檢視中</span>
                </div>
                <b class="chip-card-val">
                  <template v-if="hasActiveEtf">{{ aetf.n_issuers }} 家投信（{{ aetf.n_etfs }} 檔）</template>
                  <template v-else>目前無持有</template>
                </b>
                <small class="chip-card-sub">
                  <template v-if="hasActiveEtf">
                    合計 {{ fmtNum(Math.round(Number(aetf.total_shares || 0) / 1000)) }} 張
                    <template v-if="aetf.held_pct != null">｜占股本 {{ (Number(aetf.held_pct) * 100).toFixed(2) }}%</template>
                  </template>
                  <template v-else>未出現在追蹤主動式 ETF 成分股</template>
                </small>
              </button>
            </div>

            <!-- 選中的籌碼子面板（圖表 + 明細表直接顯示） -->
            <div class="inner-panel">
              <InstPanel
                v-if="visitedChips.has('inst')"
                v-show="chipSub === 'inst'"
                :stock-id="stockId"
              />
              <HolderPanel
                v-if="visitedChips.has('holder')"
                v-show="chipSub === 'holder'"
                :stock-id="stockId"
              />
              <MarginPanel
                v-if="visitedChips.has('margin')"
                v-show="chipSub === 'margin'"
                :stock-id="stockId"
              />
              <div v-if="visitedChips.has('active_etf')" v-show="chipSub === 'active_etf'">
                <ActiveEtfPanel v-if="hasActiveEtf" :data="aetf" />
                <el-empty v-else description="目前無主動式 ETF 持有此股" :image-size="64" />
              </div>
            </div>
          </div>

          <!-- ========== TAB 3：基本面營收 ========== -->
          <div v-if="visitedMain.has('fundamental')" v-show="activeTab === 'fundamental'" role="tabpanel" class="tab-panel">
            <div class="sub-toolbar">
              <el-radio-group :model-value="fundSub" size="small" @update:model-value="selectFundSub">
                <el-radio-button value="profit">獲利能力趨勢（三率 + EPS）</el-radio-button>
                <el-radio-button value="rev">月營收與季報明細</el-radio-button>
              </el-radio-group>

              <div class="fund-inline-summary">
                <span>
                  單季 EPS <b :style="{ color: trendColor(s.eps) || undefined }">{{ isFiniteNum(s.eps) ? fmtNum(s.eps, 2) : '—' }}</b>
                  <template v-if="isFiniteNum(s.eps_qoq) || isFiniteNum(s.eps_yoy)">
                    （季增 <b :style="{ color: trendColor(s.eps_qoq) || undefined }">{{ fmtPct(s.eps_qoq, 1, true) }}</b>・年增
                    <b :style="{ color: trendColor(s.eps_yoy) || undefined }">{{ fmtPct(s.eps_yoy, 1, true) }}</b>）
                  </template>
                </span>
                <span>
                  毛利率 <b>{{ fmtPct(s.gross_margin, 2) }}</b>
                  <template v-if="isFiniteNum(s.gross_margin_chg)">
                    （<span :style="{ color: trendColor(s.gross_margin_chg) || undefined }">{{ fmtPct(s.gross_margin_chg, 2, true) }}</span>）
                  </template>
                </span>
                <span>
                  月營收 YoY <b :style="{ color: trendColor(s.rev_yoy) || undefined }">{{ fmtPct(s.rev_yoy, 1, true) }}</b>
                </span>
              </div>
            </div>

            <!-- 3A：獲利能力（圖表 + 季報明細表） -->
            <div v-if="visitedFund.has('profit')" v-show="fundSub === 'profit'" class="inner-panel">
              <ProfitPanel :stock-id="stockId" />
            </div>

            <!-- 3B：月營收與季報明細（左右並排） -->
            <div v-show="fundSub === 'rev'" v-loading="fundLoading" class="rev-grid">
              <div class="inner-panel">
                <div class="inner-panel-head">
                  <b>近期月營收</b>
                  <span v-if="fund?.monthly_revenue?.length" class="muted-text">近 {{ fund.monthly_revenue.length }} 個月</span>
                </div>
                <el-table v-if="fund?.monthly_revenue?.length" :data="fund.monthly_revenue" height="420" size="small" stripe>
                  <el-table-column label="月份" width="96">
                    <template #default="{ row }">{{ String(row.revenue_month).slice(0, 7) }}</template>
                  </el-table-column>
                  <el-table-column label="營收(元)" align="right" min-width="130">
                    <template #default="{ row }">{{ fmtNum(row.revenue) }}</template>
                  </el-table-column>
                  <el-table-column label="MoM" align="right" width="84">
                    <template #default="{ row }">
                      <span :style="{ color: trendColor(row.mom_pct) }">{{ fmtPct(row.mom_pct, 2, true) }}</span>
                    </template>
                  </el-table-column>
                  <el-table-column label="YoY" align="right" width="88">
                    <template #default="{ row }">
                      <span :style="{ color: trendColor(row.yoy_pct) }">{{ fmtPct(row.yoy_pct, 2, true) }}</span>
                    </template>
                  </el-table-column>
                </el-table>
                <el-empty v-else-if="!fundLoading" description="無月營收資料" :image-size="60" />
              </div>

              <div class="inner-panel">
                <div class="inner-panel-head">
                  <b>近季財報</b>
                  <span v-if="fund?.quarterly?.length" class="muted-text">近 {{ fund.quarterly.length }} 季</span>
                </div>
                <el-table v-if="fund?.quarterly?.length" :data="fund.quarterly" height="420" size="small" stripe>
                  <el-table-column label="期別" width="106">
                    <template #default="{ row }">{{ String(row.period_date).slice(0, 10) }}</template>
                  </el-table-column>
                  <el-table-column label="EPS" align="right" width="72">
                    <template #default="{ row }">{{ row.eps ?? '—' }}</template>
                  </el-table-column>
                  <el-table-column label="ROE" align="right" width="70">
                    <template #default="{ row }">{{ row.roe ?? '—' }}</template>
                  </el-table-column>
                  <el-table-column label="毛利%" align="right" width="76">
                    <template #default="{ row }">{{ row.gross_margin ?? '—' }}</template>
                  </el-table-column>
                  <el-table-column label="營益%" align="right" width="76">
                    <template #default="{ row }">{{ row.op_margin ?? '—' }}</template>
                  </el-table-column>
                  <el-table-column label="淨利%" align="right" width="76">
                    <template #default="{ row }">{{ row.net_margin ?? '—' }}</template>
                  </el-table-column>
                  <el-table-column label="負債比%" align="right" width="80">
                    <template #default="{ row }">{{ row.debt_ratio ?? '—' }}</template>
                  </el-table-column>
                </el-table>
                <el-empty v-else-if="!fundLoading" description="無季報資料" :image-size="60" />
              </div>
            </div>
          </div>

          <!-- ========== TAB 4：估值配息 ========== -->
          <div v-if="visitedMain.has('valuation')" v-show="activeTab === 'valuation'" role="tabpanel" class="tab-panel">
            <!-- ETF 淨值 / 折溢價 / 規模（ETF 專屬） -->
            <div v-if="etf && etf.latest" class="inner-panel">
              <div class="inner-panel-head">
                <div class="etf-head-left">
                  <b>ETF 淨值 ／ 折溢價 ／ 規模</b>
                  <el-button
                    v-if="isActiveEtfCode"
                    link
                    type="primary"
                    size="small"
                    @click="openActiveEtfPage"
                  >
                    看每日持股異動 →
                  </el-button>
                </div>
                <span class="muted-text">淨值日 {{ String(etf.latest.trade_date).slice(0, 10) }}</span>
              </div>
              <div class="etf-stats-grid">
                <div class="etf-stat">
                  <span>淨值</span>
                  <b>{{ etf.latest.nav ?? '—' }}</b>
                </div>
                <div class="etf-stat">
                  <span>市價</span>
                  <b>{{ etf.latest.close ?? '—' }}</b>
                </div>
                <div class="etf-stat">
                  <span>折溢價</span>
                  <b :style="{ color: trendColor(etf.latest.premium_discount) || undefined }">
                    {{ etf.latest.premium_discount == null
                      ? '—'
                      : (etf.latest.premium_discount > 0 ? '+' : '') + etf.latest.premium_discount + '%' }}
                  </b>
                </div>
                <div class="etf-stat">
                  <span>規模 (AUM)</span>
                  <b>{{ etf.latest.aum ? (etf.latest.aum / 1e8).toFixed(2) + ' 億' : '—' }}</b>
                </div>
                <div class="etf-stat">
                  <span>單位數</span>
                  <b>{{ etf.latest.units ? fmtNum(etf.latest.units) : '—' }}</b>
                </div>
              </div>
              <p class="panel-footnote">折溢價 = (市價 − 淨值) / 淨值；淨值為投信揭露值，僅供參考。</p>
            </div>

            <!-- 本益比河流圖（一般個股顯示） -->
            <div v-if="!isEtf" class="inner-panel">
              <div class="inner-panel-head">
                <b>本益比河流圖（相對自身歷史，貴還是便宜）</b>
              </div>
              <ValuationPanel :stock-id="stockId" />
            </div>

            <!-- 配息紀錄 -->
            <div v-loading="divLoading" class="inner-panel">
              <div class="inner-panel-head">
                <div class="div-head-left">
                  <b>配息紀錄</b>
                  <el-tag v-if="div && div.items?.length" type="danger" effect="dark" size="small">
                    近 12 月現金配息 {{ div.ttm_cash }} 元
                    <template v-if="div.ttm_yield">・年化 {{ div.ttm_yield }}%</template>
                  </el-tag>
                  <span v-if="div && div.items?.length" class="muted-text">{{ div.ttm_count }} 次/年</span>
                </div>
              </div>
              <el-table v-if="div && div.items?.length" :data="div.items" height="300" size="small" stripe>
                <el-table-column label="除息日" width="120">
                  <template #default="{ row }">{{ row.ex_cash_date ? String(row.ex_cash_date).slice(0, 10) : '—' }}</template>
                </el-table-column>
                <el-table-column label="現金股利" align="right" width="110">
                  <template #default="{ row }"><span :style="{ color: UP_COLOR }">{{ row.cash_dividend ?? '—' }}</span></template>
                </el-table-column>
                <el-table-column label="股票股利" align="right" width="110">
                  <template #default="{ row }">{{ row.stock_dividend || '—' }}</template>
                </el-table-column>
                <el-table-column label="發放日" width="120">
                  <template #default="{ row }">{{ row.cash_pay_date ? String(row.cash_pay_date).slice(0, 10) : '—' }}</template>
                </el-table-column>
                <el-table-column label="所屬" min-width="96">
                  <template #default="{ row }">{{ row.year_label }}</template>
                </el-table-column>
              </el-table>
              <el-empty v-else-if="!divLoading" description="近 3 年無配息紀錄" :image-size="60" />
            </div>
          </div>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.stock-detail-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.empty-header {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 12px;
}

/* ==================== 頂部常駐摘要區 ==================== */
.stock-hero {
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  border-radius: 10px;
  padding: 12px 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.hero-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.hero-identity {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.hero-code {
  font-size: 20px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.02em;
  color: var(--el-text-color-primary);
}

.hero-name {
  margin: 0;
  font-size: 20px;
  font-weight: 700;
  color: var(--el-text-color-primary);
}

.hero-price-block {
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.hero-price-row {
  display: flex;
  align-items: baseline;
  justify-content: flex-end;
  gap: 8px;
}

.hero-price-label {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.hero-price {
  font-size: 24px;
  font-weight: 700;
  line-height: 1.1;
  color: var(--el-text-color-primary);
}

.hero-price-sub {
  margin-top: 2px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.hero-meta-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px 16px;
  flex-wrap: wrap;
  padding-top: 8px;
  border-top: 1px solid var(--el-border-color-extra-light);
}

.hero-badges,
.hero-themes {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.signal-badge,
.theme-tag {
  cursor: pointer;
}

.themes-label {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

/* KPI 精簡橫條 */
.hero-kpis {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(96px, 1fr));
  gap: 8px;
}

.kpi-cell {
  background: var(--el-fill-color-light);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  padding: 6px 10px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  font-variant-numeric: tabular-nums;
}

.kpi-label {
  font-size: 11px;
  color: var(--el-text-color-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.kpi-value {
  font-size: 14px;
  font-weight: 600;
  color: var(--el-text-color-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.kpi-sub {
  font-size: 11px;
  line-height: 1.2;
}

/* ==================== 主分頁工作區 ==================== */
.stock-workspace {
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  border-radius: 10px;
  overflow: hidden;
}

.main-tabs-bar {
  background: var(--el-fill-color-lighter);
  border-bottom: 1px solid var(--el-border-color-light);
  padding: 0 12px;
  overflow-x: auto;
}

.main-tabs-list {
  display: flex;
  align-items: center;
  gap: 4px;
}

.main-tab-btn {
  appearance: none;
  border: 0;
  border-bottom: 2px solid transparent;
  background: transparent;
  padding: 10px 18px;
  font-size: 14px;
  font-weight: 500;
  color: var(--el-text-color-regular);
  cursor: pointer;
  white-space: nowrap;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  transition: color 0.15s ease, border-color 0.15s ease, background-color 0.15s ease;
}

.main-tab-btn:hover {
  color: var(--el-color-primary);
}

.main-tab-btn.active {
  color: var(--el-color-primary);
  font-weight: 600;
  border-bottom-color: var(--el-color-primary);
  background: var(--el-bg-color);
}

.tab-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #EA4C4C;
}

.workspace-body {
  padding: 14px 16px;
}

.tab-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.sub-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.sub-hint,
.muted-text {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

/* ==================== 技術線圖分頁 ==================== */
.tech-chart-wrap {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.recent-signal-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  padding: 8px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-lighter);
  border: 1px solid var(--el-border-color-lighter);
}

.recent-signal-items {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.recent-signal-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--el-text-color-primary);
  margin-right: 4px;
}

.signals-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.vpa-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.vpa-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.vpa-phase {
  width: 34px;
  flex-shrink: 0;
  padding-top: 2px;
  font-size: 13px;
}

.tag-cloud {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

/* ==================== 籌碼面：4 卡片總覽 ==================== */
.chip-summary-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}

.chip-card {
  appearance: none;
  text-align: left;
  padding: 12px 14px;
  border-radius: 8px;
  border: 1px solid var(--el-border-color-light);
  background: var(--el-fill-color-lighter);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-variant-numeric: tabular-nums;
  transition: border-color 0.15s ease, box-shadow 0.15s ease, background-color 0.15s ease;
}

.chip-card:hover {
  border-color: var(--el-color-primary-light-5);
}

.chip-card.active {
  background: var(--el-bg-color);
  border-color: var(--el-color-primary);
  box-shadow: 0 0 0 1px var(--el-color-primary);
}

.chip-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.chip-active-label {
  font-size: 11px;
  color: var(--el-color-primary);
  font-weight: 600;
}

.chip-card-val-row {
  display: flex;
  align-items: baseline;
  gap: 8px;
  flex-wrap: wrap;
}

.chip-card-val {
  font-size: 18px;
  font-weight: 700;
  color: var(--el-text-color-primary);
}

.chip-streak {
  font-size: 12px;
  font-weight: 600;
}

.chip-card-sub {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

/* ==================== 基本面營收 ==================== */
.fund-inline-summary {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
  font-size: 13px;
  color: var(--el-text-color-regular);
  font-variant-numeric: tabular-nums;
}

.rev-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

/* ==================== 估值配息 / 通用內層面板 ==================== */
.inner-panel {
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  padding: 14px;
  background: var(--el-bg-color);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.inner-panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  font-size: 14px;
}

.etf-head-left,
.div-head-left {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.etf-stats-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 10px;
}

.etf-stat {
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  border: 1px solid var(--el-border-color-lighter);
  font-variant-numeric: tabular-nums;
}

.etf-stat span {
  display: block;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.etf-stat b {
  display: block;
  margin-top: 4px;
  font-size: 17px;
  color: var(--el-text-color-primary);
}

.panel-footnote {
  margin: 0;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

@media (max-width: 1080px) {
  .chip-summary-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .signals-grid,
  .rev-grid {
    grid-template-columns: 1fr;
  }
  .etf-stats-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .chip-summary-grid {
    grid-template-columns: 1fr;
  }
  .hero-price-block {
    text-align: left;
  }
  .hero-price-row {
    justify-content: flex-start;
  }
}
</style>
