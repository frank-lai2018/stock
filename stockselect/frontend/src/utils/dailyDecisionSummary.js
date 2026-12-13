// 今日決策中心（DailyDecisionView）精簡控制列、條件標籤與大盤濾網膠囊純函式

export function isFiniteNum(v) {
  return v != null && v !== '' && Number.isFinite(Number(v))
}

export function fmtWan(v) {
  if (!isFiniteNum(v)) return '—'
  const n = Number(v)
  if (Math.abs(n) >= 10000) {
    const wan = n / 10000
    return `${Number.isInteger(wan) ? wan : wan.toFixed(1)} 萬`
  }
  return Math.round(n).toLocaleString('en-US')
}

export function formatAccountBrief(form) {
  if (!form) return ''
  if (form.account_kind === 'model') {
    return '模型基準：每日固定 100 萬・無既有持股・單筆風險 0.75%・可用零股'
  }
  const lotText = Number(form.lot_size) === 1 ? '可用零股' : '整張優先'
  return `淨值 ${fmtWan(form.capital)}・可用 ${fmtWan(form.available_capital)}・單筆風險 ${form.risk_per_trade_pct}%・${lotText}`
}

export function summarizeMarketPill(market, isMomentum) {
  if (!isMomentum) return null
  if (!market || market.above == null) {
    return {
      tone: 'warning',
      text: '大盤資料不足或過期・暫停開新倉',
      tooltip: '請確認加權指數行情是否已更新至最新交易日',
    }
  }
  const gap = isFiniteNum(market.gap_pct)
    ? ` (${Number(market.gap_pct) >= 0 ? '+' : ''}${Number(market.gap_pct).toFixed(1)}%)`
    : ''
  const closeStr = isFiniteNum(market.close) ? Math.round(Number(market.close)).toLocaleString('en-US') : '—'
  const maStr = isFiniteNum(market.ma) ? Math.round(Number(market.ma)).toLocaleString('en-US') : '—'
  const tooltip = `加權指數 ${closeStr}｜${market.ma_days} 日線 ${maStr}${gap}｜資料日 ${market.date || '—'}`
  if (market.above) {
    return {
      tone: 'success',
      text: `大盤站上 ${market.ma_days} 日線${gap}・可開新倉`,
      tooltip,
    }
  }
  return {
    tone: 'danger',
    text: `大盤跌破 ${market.ma_days} 日線${gap}・暫停開新倉`,
    tooltip,
  }
}

/**
 * 彙整目前已套用的進階篩選條件，產出可一鍵清除的 Tag 清單與抽屜計數。
 */
export function buildActiveFilterChips(form, { themeNameByCode = {}, combineLabelByCode = {}, rankingLabels = {} } = {}) {
  if (!form) return { chips: [], themeCount: 0, comboFundCount: 0 }
  const chips = []
  const themes = Array.isArray(form.theme_codes) ? form.theme_codes : []
  const combine = form.mode !== 'classic' && Array.isArray(form.combine) ? form.combine : []

  for (const code of themes) {
    chips.push({
      key: `theme:${code}`,
      kind: 'theme',
      code,
      label: `族群：${themeNameByCode[code] || code}`,
      type: 'danger',
      removable: true,
    })
  }

  for (const code of combine) {
    const short = (combineLabelByCode[code] || code).split('：')[0]
    chips.push({
      key: `combine:${code}`,
      kind: 'combine',
      code,
      label: `加強：${short}`,
      type: 'primary',
      removable: true,
    })
  }

  let fundExtraCount = 0
  if (form.mode !== 'classic' && form.ranking && form.ranking !== 'rs') {
    fundExtraCount++
    chips.push({
      key: 'ranking',
      kind: 'ranking',
      label: `排序：${rankingLabels[form.ranking] || form.ranking}`,
      type: 'warning',
      removable: true,
    })
  }
  if (isFiniteNum(form.min_amt) && Number(form.min_amt) !== 20000000) {
    fundExtraCount++
    const amtLabel = Number(form.min_amt) >= 1e8
      ? `${Number(form.min_amt) / 1e8} 億+`
      : `${Math.round(Number(form.min_amt) / 1e7)} 千萬+`
    chips.push({
      key: 'min_amt',
      kind: 'min_amt',
      label: `均額 ${amtLabel}`,
      type: 'info',
      removable: true,
    })
  }
  if (isFiniteNum(form.eps_min)) {
    fundExtraCount++
    chips.push({
      key: 'eps_min',
      kind: 'eps_min',
      label: `單季 EPS ≥ ${form.eps_min}`,
      type: 'info',
      removable: true,
    })
  }
  if (isFiniteNum(form.revenue_yoy_min)) {
    fundExtraCount++
    chips.push({
      key: 'revenue_yoy_min',
      kind: 'revenue_yoy_min',
      label: `營收 YoY ≥ ${form.revenue_yoy_min}%`,
      type: 'info',
      removable: true,
    })
  }
  if (isFiniteNum(form.gross_margin_chg_min)) {
    fundExtraCount++
    chips.push({
      key: 'gross_margin_chg_min',
      kind: 'gross_margin_chg_min',
      label: `毛利季增 ≥ ${form.gross_margin_chg_min}`,
      type: 'info',
      removable: true,
    })
  }
  if (Number(form.recent) === 10) {
    fundExtraCount++
    chips.push({
      key: 'recent',
      kind: 'recent',
      label: '突破觀察：近 2 週',
      type: 'info',
      removable: true,
    })
  }

  return {
    chips,
    themeCount: themes.length,
    comboFundCount: combine.length + fundExtraCount,
  }
}
