// 多因子選股器（FilterPanel / ScreenerView）條件分組計數與已套用條件標籤純函式

export const FILTER_GROUPS = [
  {
    key: 'momentum',
    label: '動能與趨勢',
    keys: [
      'security_type', 'industry', 'theme', 'ret_3m_min', 'ret_12_1_min', 'rs_rating_min',
      'dist_52w_high_min', 'above_ma60', 'trend_template', 'vcp', 'mf_accumulate', 'mf_distribute',
    ],
  },
  {
    key: 'growth',
    label: '財報成長',
    keys: [
      'roe_min', 'rev_yoy_min', 'eps_yoy_min', 'eps_qoq_min', 'eps_accel',
      'eps_yoy_accel', 'gross_margin_min', 'gross_margin_chg_min', 'op_margin_min', 'debt_ratio_max',
    ],
  },
  {
    key: 'valuation',
    label: '估值',
    keys: ['per_max', 'per_pctile_max', 'dividend_yield_min'],
  },
  {
    key: 'chips',
    label: '籌碼與主動ETF',
    keys: [
      'aetf_held_min', 'aetf_buy_5d_min', 'aetf_sell_5d_min', 'inst_net_20d_min',
      'trust_above_cost', 'trust_gap_max', 'foreign_above_cost', 'avwap_above', 'avwap_gap_max',
      'big1000_pct_min', 'big1000_up_weeks_min', 'retail_chg_max',
      'margin_util_max', 'short_margin_ratio_min', 'amt20_min', 'in_universe',
    ],
  },
  {
    key: 'renko',
    label: '磚形圖／三線',
    keys: ['renko_bull', 'renko_run_min', 'renko_fresh_bull', 'renko_flip_days_max', 'renko_tlb_agree'],
  },
]

const LABELS = {
  security_type: (v) => (v === 'stock' ? '只看個股' : v === 'etf' ? '只看 ETF' : ''),
  industry: (v) => `產業：${v}`,
  theme: (v, ctx) => `族群：${ctx.themeNameByCode?.[v] || v}`,
  ret_3m_min: (v) => `近3月 ≥ ${(Number(v) * 100).toFixed(0)}%`,
  ret_12_1_min: (v) => `12-1動能 ≥ ${(Number(v) * 100).toFixed(0)}%`,
  rs_rating_min: (v) => `RS ≥ ${v}`,
  dist_52w_high_min: (v) => `距52週高 ≥ ${(Number(v) * 100).toFixed(0)}%`,
  above_ma60: () => '站上季線',
  trend_template: () => '趨勢範本',
  vcp: () => 'VCP 收縮',
  mf_accumulate: () => '主力承接',
  mf_distribute: () => '主力出貨',
  roe_min: (v) => `ROE ≥ ${v}`,
  rev_yoy_min: (v) => `營收YoY ≥ ${v}%`,
  eps_yoy_min: (v) => `EPS年增 ≥ ${v}%`,
  eps_qoq_min: (v) => `EPS季增 ≥ ${v}%`,
  eps_accel: () => '盈餘加速',
  eps_yoy_accel: () => '年增加速',
  gross_margin_min: (v) => `毛利率 ≥ ${v}%`,
  gross_margin_chg_min: (v) => `毛利季增 ≥ ${v}`,
  op_margin_min: (v) => `營益率 ≥ ${v}%`,
  debt_ratio_max: (v) => `負債比 ≤ ${v}%`,
  per_max: (v) => `本益比 ≤ ${v}`,
  per_pctile_max: (v) => `PER位階 ≤ ${v}%`,
  dividend_yield_min: (v) => `殖利率 ≥ ${v}%`,
  aetf_held_min: (v) => `主動ETF持有 ≥${v}家`,
  aetf_buy_5d_min: (v) => `主動ETF加碼 ≥${v}家`,
  aetf_sell_5d_min: (v) => `主動ETF減碼 ≥${v}家`,
  inst_net_20d_min: (v) => `法人20日 ≥ ${Math.round(Number(v) / 1000).toLocaleString('en-US')}張`,
  trust_above_cost: () => '站上投信成本',
  trust_gap_max: (v) => `距投信成本 ≤ ±${v}%`,
  foreign_above_cost: () => '站上外資成本',
  avwap_above: () => '站上突破VWAP',
  avwap_gap_max: (v) => `距突破VWAP 0~${v}%`,
  big1000_pct_min: (v) => `千張大戶 ≥ ${v}%`,
  big1000_up_weeks_min: (v) => `大戶連增 ≥ ${v}週`,
  retail_chg_max: (v) => `散戶變化 ≤ ${v}`,
  margin_util_max: (v) => `融資使用率 ≤ ${v}%`,
  short_margin_ratio_min: (v) => `券資比 ≥ ${v}%`,
  amt20_min: (v) => `日均額 ≥ ${(Number(v) / 1e7).toFixed(0)}千萬`,
  in_universe: (v) => (v === false ? '含非母體股票' : ''),
  renko_bull: () => '磚形圖為多',
  renko_run_min: (v) => `紅磚連 ≥ ${v}塊`,
  renko_fresh_bull: () => '剛翻多(10日內)',
  renko_flip_days_max: (v) => `翻轉 ≤ ${v}日`,
  renko_tlb_agree: () => '三線同向',
}

function isFilterActive(key, value) {
  if (key === 'in_universe') return value === false
  if (value === null || value === undefined || value === '' || value === false) return false
  return true
}

/**
 * 計算各篩選分組的已啟用條件數量與可一鍵清除的 Tag 清單。
 */
export function summarizeScreenerFilters(filters = {}, ctx = {}) {
  const counts = {}
  const chips = []

  for (const g of FILTER_GROUPS) {
    let n = 0
    for (const k of g.keys) {
      const val = filters[k]
      if (!isFilterActive(k, val)) continue
      n++
      const formatter = LABELS[k]
      const label = formatter ? formatter(val, ctx) : `${k}: ${val}`
      if (label) {
        chips.push({
          key: k,
          group: g.key,
          label,
          type: g.key === 'momentum' ? 'danger' : g.key === 'growth' ? 'warning' : g.key === 'valuation' ? 'success' : 'info',
        })
      }
    }
    counts[g.key] = n
  }

  return { counts, chips, totalActive: chips.length }
}
