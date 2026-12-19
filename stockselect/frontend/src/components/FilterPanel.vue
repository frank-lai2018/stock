<script setup>
import { ref, computed, onMounted } from 'vue'
import { getIndustries, getThemeOptions } from '../api'
import { FILTER_GROUPS, summarizeScreenerFilters } from '../utils/screenerFilters'

const props = defineProps({
  filters: { type: Object, required: true },   // 直接雙向綁定其屬性（reactive 物件）
  strategies: { type: Object, default: () => ({}) },
  sort: { type: String, default: 'ret_3m' },
  limit: { type: Number, default: 50 },
  activeStrategy: { type: String, default: '' },
  loading: { type: Boolean, default: false },
})
const emit = defineEmits(['search', 'apply', 'reset', 'update:sort', 'update:limit'])

const SORT_COLS = [
  { value: 'ret_3m', label: '近3月報酬' },
  { value: 'ret_12_1', label: '12-1動能' },
  { value: 'rs_rating', label: 'RS評等' },
  { value: 'roe', label: 'ROE' },
  { value: 'per', label: '本益比' },
  { value: 'per_pctile', label: 'PER位階' },
  { value: 'dividend_yield', label: '殖利率' },
  { value: 'rev_yoy', label: '營收YoY' },
  { value: 'eps_yoy', label: 'EPS年增' },
  { value: 'eps_qoq', label: 'EPS季增' },
  { value: 'eps_ttm', label: 'EPS(TTM)' },
  { value: 'gross_margin', label: '毛利率' },
  { value: 'gross_margin_chg', label: '毛利率季增' },
  { value: 'op_margin', label: '營益率' },
  { value: 'op_margin_chg', label: '營益率季增' },
  { value: 'inst_net_20d', label: '法人20日' },
  { value: 'big1000_pct', label: '千張大戶%' },
  { value: 'big1000_chg', label: '大戶5期變化' },
  { value: 'big1000_up_weeks', label: '大戶連增週數' },
  { value: 'retail_chg', label: '散戶變化' },
  { value: 'margin_util', label: '融資使用率' },
  { value: 'short_margin_ratio', label: '券資比' },
  { value: 'amt20', label: '20日均額' },
  { value: 'vpa_accum_20d', label: 'VPA承接' },
  { value: 'vpa_distrib_20d', label: 'VPA出貨' },
]

const openGroup = ref('momentum')   // null | 'momentum' | 'growth' | 'valuation' | 'chips' | 'renko'
const industries = ref([])
const themes3 = ref([])
const themes2 = ref([])

const themeNameByCode = computed(() => Object.fromEntries(
  [...themes3.value, ...themes2.value].map((t) => [t.code, t.name]),
))
const summary = computed(() => summarizeScreenerFilters(props.filters, { themeNameByCode: themeNameByCode.value }))

function toggleGroup(key) {
  openGroup.value = openGroup.value === key ? null : key
}

function clearFilter(key) {
  if (key === 'in_universe') props.filters.in_universe = true
  else if (key === 'security_type') props.filters.security_type = ''
  else delete props.filters[key]
}

onMounted(async () => {
  try { industries.value = await getIndustries() } catch { /* 下拉沒清單不影響篩選 */ }
  try {
    const t = await getThemeOptions()
    themes3.value = t.filter((x) => x.layer === 3)
    themes2.value = t.filter((x) => x.layer === 2)
  } catch { /* 族群表尚未建立時不影響其他篩選 */ }
})
</script>

<template>
  <section class="screener-panel">
    <!-- Row 1：預設策略模板 + 排序/筆數/執行 -->
    <div class="panel-row">
      <div class="row-left">
        <b class="panel-title">多因子選股器</b>
        <div class="strategy-pills">
          <el-button
            v-for="(s, k) in strategies"
            :key="k"
            size="small"
            :type="activeStrategy === k ? 'primary' : ''"
            :plain="activeStrategy !== k"
            :title="s.desc"
            @click="emit('apply', k)"
          >
            {{ s.name }}
          </el-button>
          <el-button size="small" link type="info" @click="emit('reset')">重設條件</el-button>
        </div>
      </div>

      <div class="row-right">
        <span class="ctrl-label">排序</span>
        <el-select
          :model-value="sort"
          size="small"
          style="width: 132px"
          @update:model-value="(v) => emit('update:sort', v)"
        >
          <el-option v-for="c in SORT_COLS" :key="c.value" :label="c.label" :value="c.value" />
        </el-select>
        <span class="ctrl-label">筆數</span>
        <el-input-number
          :model-value="limit"
          size="small"
          :min="1"
          :max="500"
          controls-position="right"
          style="width: 90px"
          @update:model-value="(v) => emit('update:limit', v)"
        />
        <el-button type="primary" size="small" :loading="loading" @click="emit('search')">🔍 開始選股</el-button>
      </div>
    </div>

    <!-- Row 2：5 組條件分類抽屜鈕 -->
    <div class="panel-row divider-top">
      <div class="row-left">
        <span class="ctrl-label">篩選條件組</span>
        <el-button
          v-for="g in FILTER_GROUPS"
          :key="g.key"
          size="small"
          :type="openGroup === g.key || summary.counts[g.key] ? 'primary' : ''"
          :plain="openGroup !== g.key"
          @click="toggleGroup(g.key)"
        >
          {{ g.label }}<template v-if="summary.counts[g.key]"> ({{ summary.counts[g.key] }})</template>
          {{ openGroup === g.key ? '▴' : '▾' }}
        </el-button>
      </div>
      <el-button v-if="openGroup" link type="primary" size="small" @click="openGroup = null">
        收合條件區 ▴
      </el-button>
    </div>

    <!-- Row 3：已啟用條件 Tag 條 -->
    <div v-if="summary.chips.length" class="active-chips">
      <span class="ctrl-label">已套用</span>
      <el-tag
        v-for="chip in summary.chips"
        :key="chip.key"
        :type="chip.type"
        effect="plain"
        size="small"
        closable
        @close="clearFilter(chip.key)"
      >
        {{ chip.label }}
      </el-tag>
    </div>

    <!-- 展開的條件分組抽屜（一次只看 1 組，不再出現 38 欄位垂直長牆） -->
    <div v-if="openGroup" class="drawer-box">
      <!-- 組 1：動能與趨勢 -->
      <div v-show="openGroup === 'momentum'" class="field-grid">
        <div class="field">
          <label>證券類別</label>
          <el-select v-model="filters.security_type" size="small" style="width: 145px">
            <el-option label="全部（含 ETF）" value="" />
            <el-option label="只看個股" value="stock" />
            <el-option label="只看 ETF" value="etf" />
          </el-select>
        </div>
        <div class="field">
          <label>產業</label>
          <el-select v-model="filters.industry" size="small" style="width: 155px" filterable clearable placeholder="全部產業">
            <el-option v-for="n in industries" :key="n" :label="n" :value="n" />
          </el-select>
        </div>
        <div class="field">
          <label>族群</label>
          <el-select v-model="filters.theme" size="small" style="width: 175px" filterable clearable placeholder="全部族群">
            <el-option-group label="市場題材">
              <el-option v-for="t in themes3" :key="t.code" :label="`${t.name}（${t.n}）`" :value="t.code" />
            </el-option-group>
            <el-option-group label="產業鏈節點（櫃買）">
              <el-option v-for="t in themes2" :key="t.code" :label="`${t.name}（${t.n}）`" :value="t.code" />
            </el-option-group>
          </el-select>
        </div>
        <div class="field">
          <label>RS評等 ≥</label>
          <el-input-number v-model="filters.rs_rating_min" size="small" :min="0" :max="99" controls-position="right" style="width: 105px" />
        </div>
        <div class="field">
          <label>近3月 ≥</label>
          <el-input-number v-model="filters.ret_3m_min" size="small" :step="0.05" :precision="2" controls-position="right" style="width: 105px" />
          <span class="hint">0.1=10%</span>
        </div>
        <div class="field">
          <label>12-1動能 ≥</label>
          <el-input-number v-model="filters.ret_12_1_min" size="small" :step="0.05" :precision="2" controls-position="right" style="width: 105px" />
        </div>
        <div class="field">
          <label>距52週高 ≥</label>
          <el-input-number v-model="filters.dist_52w_high_min" size="small" :step="0.05" :precision="2" controls-position="right" style="width: 105px" />
          <span class="hint">-0.25=25%內</span>
        </div>
        <div class="field switch-field"><label>站上季線</label><el-switch v-model="filters.above_ma60" size="small" /></div>
        <div class="field switch-field"><label>趨勢範本</label><el-switch v-model="filters.trend_template" size="small" /></div>
        <div class="field switch-field"><label>VCP 收縮</label><el-switch v-model="filters.vcp" size="small" /></div>
        <div class="field switch-field"><label>主力承接</label><el-switch v-model="filters.mf_accumulate" size="small" /></div>
        <div class="field switch-field"><label>主力出貨</label><el-switch v-model="filters.mf_distribute" size="small" /></div>
      </div>

      <!-- 組 2：財報成長 -->
      <div v-show="openGroup === 'growth'" class="field-grid">
        <div class="field"><label>ROE ≥</label><el-input-number v-model="filters.roe_min" size="small" controls-position="right" style="width: 105px" /></div>
        <div class="field"><label>營收YoY ≥</label><el-input-number v-model="filters.rev_yoy_min" size="small" controls-position="right" style="width: 105px" /><span class="hint">%</span></div>
        <div class="field"><label>EPS年增 ≥</label><el-input-number v-model="filters.eps_yoy_min" size="small" :step="10" controls-position="right" style="width: 105px" /><span class="hint">%</span></div>
        <div class="field"><label>EPS季增 ≥</label><el-input-number v-model="filters.eps_qoq_min" size="small" :step="10" controls-position="right" style="width: 105px" /><span class="hint">%</span></div>
        <div class="field"><label>毛利率 ≥</label><el-input-number v-model="filters.gross_margin_min" size="small" controls-position="right" style="width: 105px" /><span class="hint">%</span></div>
        <div class="field"><label>毛利季增 ≥</label><el-input-number v-model="filters.gross_margin_chg_min" size="small" :step="0.5" :precision="1" controls-position="right" style="width: 105px" /><span class="hint">百分點</span></div>
        <div class="field"><label>營益率 ≥</label><el-input-number v-model="filters.op_margin_min" size="small" controls-position="right" style="width: 105px" /><span class="hint">%</span></div>
        <div class="field"><label>負債比 ≤</label><el-input-number v-model="filters.debt_ratio_max" size="small" controls-position="right" style="width: 105px" /><span class="hint">%</span></div>
        <div class="field switch-field"><label>盈餘加速</label><el-switch v-model="filters.eps_accel" size="small" /><span class="hint">連兩季EPS季增</span></div>
        <div class="field switch-field"><label>年增加速</label><el-switch v-model="filters.eps_yoy_accel" size="small" /><span class="hint">年增率逐季擴大</span></div>
      </div>

      <!-- 組 3：估值 -->
      <div v-show="openGroup === 'valuation'" class="field-grid">
        <div class="field"><label>本益比 ≤</label><el-input-number v-model="filters.per_max" size="small" controls-position="right" style="width: 110px" /></div>
        <div class="field">
          <label>PER位階 ≤</label>
          <el-input-number v-model="filters.per_pctile_max" size="small" :min="0" :max="100" :step="10" controls-position="right" style="width: 110px" />
          <span class="hint">近3年百分位，低=便宜</span>
        </div>
        <div class="field"><label>殖利率 ≥</label><el-input-number v-model="filters.dividend_yield_min" size="small" :step="0.5" controls-position="right" style="width: 110px" /><span class="hint">%</span></div>
      </div>

      <!-- 組 4：籌碼與主動 ETF -->
      <div v-show="openGroup === 'chips'" class="field-grid">
        <div class="field">
          <label>主動ETF持有</label>
          <el-select v-model="filters.aetf_held_min" size="small" style="width: 155px" clearable placeholder="不限">
            <el-option v-for="n in [1, 2, 3, 4, 5]" :key="n" :label="`目前 ≥${n} 家投信持有`" :value="n" />
          </el-select>
        </div>
        <div class="field">
          <label>主動ETF加碼</label>
          <el-select v-model="filters.aetf_buy_5d_min" size="small" style="width: 155px" clearable placeholder="不限">
            <el-option v-for="n in [1, 2, 3, 4, 5]" :key="n" :label="`近5日 ≥${n} 家投信`" :value="n" />
          </el-select>
        </div>
        <div class="field">
          <label>主動ETF減碼</label>
          <el-select v-model="filters.aetf_sell_5d_min" size="small" style="width: 155px" clearable placeholder="不限">
            <el-option v-for="n in [1, 2, 3, 4, 5]" :key="n" :label="`近5日 ≥${n} 家投信`" :value="n" />
          </el-select>
        </div>
        <div class="field"><label>法人20日 ≥</label><el-input-number v-model="filters.inst_net_20d_min" size="small" :step="1000000" controls-position="right" style="width: 130px" /><span class="hint">股</span></div>
        <div class="field switch-field"><label>站上投信成本</label><el-switch v-model="filters.trust_above_cost" size="small" /></div>
        <div class="field"><label>距投信成本 ≤</label><el-input-number v-model="filters.trust_gap_max" size="small" :min="1" :max="50" :step="1" controls-position="right" style="width: 96px" /><span class="hint">%（±）</span></div>
        <div class="field switch-field"><label>站上外資成本</label><el-switch v-model="filters.foreign_above_cost" size="small" /></div>
        <div class="field switch-field"><label>站上突破VWAP</label><el-switch v-model="filters.avwap_above" size="small" /></div>
        <div class="field"><label>距突破VWAP ≤</label><el-input-number v-model="filters.avwap_gap_max" size="small" :min="1" :max="50" :step="1" controls-position="right" style="width: 96px" /><span class="hint">%（0~+）</span></div>
        <div class="field"><label>千張大戶% ≥</label><el-input-number v-model="filters.big1000_pct_min" size="small" controls-position="right" style="width: 105px" /></div>
        <div class="field"><label>大戶連增 ≥</label><el-input-number v-model="filters.big1000_up_weeks_min" size="small" :min="0" :max="26" controls-position="right" style="width: 100px" /><span class="hint">週</span></div>
        <div class="field"><label>散戶變化 ≤</label><el-input-number v-model="filters.retail_chg_max" size="small" :step="0.1" :precision="1" controls-position="right" style="width: 105px" /><span class="hint">0=散戶減少</span></div>
        <div class="field"><label>融資使用率 ≤</label><el-input-number v-model="filters.margin_util_max" size="small" :min="0" :max="100" :step="5" controls-position="right" style="width: 105px" /><span class="hint">%</span></div>
        <div class="field"><label>券資比 ≥</label><el-input-number v-model="filters.short_margin_ratio_min" size="small" :step="5" controls-position="right" style="width: 105px" /><span class="hint">%</span></div>
        <div class="field"><label>日均額 ≥</label><el-input-number v-model="filters.amt20_min" size="small" :step="10000000" controls-position="right" style="width: 135px" /><span class="hint">元</span></div>
        <div class="field switch-field"><label>只看母體</label><el-switch v-model="filters.in_universe" size="small" /></div>
      </div>

      <!-- 組 5：磚形圖 / 三線反轉 -->
      <div v-show="openGroup === 'renko'" class="field-grid">
        <div class="field switch-field"><label>磚形圖為多</label><el-switch v-model="filters.renko_bull" size="small" /><span class="hint">Renko 目前紅磚</span></div>
        <div class="field"><label>連續同向 ≥</label><el-input-number v-model="filters.renko_run_min" size="small" :min="1" :max="20" controls-position="right" style="width: 100px" /><span class="hint">塊</span></div>
        <div class="field switch-field"><label>剛翻多</label><el-switch v-model="filters.renko_fresh_bull" size="small" /><span class="hint">10 交易日內由空翻多</span></div>
        <div class="field"><label>翻轉在 ≤</label><el-input-number v-model="filters.renko_flip_days_max" size="small" :min="1" :max="120" controls-position="right" style="width: 100px" /><span class="hint">交易日內</span></div>
        <div class="field switch-field"><label>三線同向</label><el-switch v-model="filters.renko_tlb_agree" size="small" /><span class="hint">兩張圖方向一致</span></div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.screener-panel {
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  border-radius: 10px;
  padding: 12px 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.panel-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.divider-top {
  padding-top: 8px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.row-left,
.row-right,
.strategy-pills {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.strategy-pills :deep(.el-button + .el-button) {
  margin-left: 0;
}

.panel-title {
  font-size: 16px;
  color: var(--el-text-color-primary);
  margin-right: 4px;
}

.ctrl-label {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.active-chips {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.drawer-box {
  background: var(--el-fill-color-lighter);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  padding: 10px 12px;
}

.field-grid {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 16px;
}

.field {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}

.field label {
  color: var(--el-text-color-regular);
  font-weight: 600;
  white-space: nowrap;
}

.switch-field {
  padding: 2px 6px;
  border-radius: 6px;
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-lighter);
}

.hint {
  font-size: 11px;
  color: var(--el-text-color-secondary);
}
</style>
