/** 「強哥雙策略」熟股口袋、週間突破預熱與前瞻對帳看板的純函式邏輯（供元件與單元測試共用）。 */

export function filterWarmupRows(warmup, scope = 'all') {
  const rows = warmup?.rows || []
  if (scope === 'E2') return rows.filter((r) => r.in_e2)
  if (scope === 'Q') return rows.filter((r) => r.in_q)
  return rows
}

export function defaultWarmupScope(engine) {
  if (engine === 'E2') return 'E2'
  if (engine === 'Q') return 'Q'
  return 'all'
}

export function warmupStageTag(stage) {
  if (stage === 'above') return { type: 'danger', text: '暫過 12 週高・週紅' }
  if (stage === 'above_black') return { type: 'warning', text: '過 12 週高・週暫黑' }
  return { type: 'info', text: '距 12 週高 5% 內' }
}

export function familiarSourceBadge(row) {
  const parts = []
  if (row?.named20 > 0) parts.push(`近20場標 ${row.named20} 次`)
  else if (row?.ever_titled) parts.push(`更早標過${row.last_titled ? '（' + row.last_titled.slice(5) + '）' : ''}`)
  if (row?.has_slip) parts.push('曾秀扣訊單')
  return parts.join(' · ') || '歷史熟股'
}

export function buildFamiliarCsv(asOf, method, rows) {
  const columns = [
    'as_of', 'method', 'rank', 'stock', 'name', 'sector', 'close',
    'named20', 'last_titled', 'has_slip', 'cond_count', 'cond_labels',
    'amt20_m', 'bias20_pct', 'r20_pct', 'r5_pct', 'yoy3',
  ]
  const labels = [
    '訊號日', '觀察視角', '順位', '代號', '名稱', '產業', '還原收盤',
    '近20場標題次數', '最近上標題日', '曾秀扣訊單', '符合轉強條件數', '符合條件明細',
    '20日均額(百萬)', '離20日線%', '近20日漲幅%', '近5日漲幅%', '三月營收年增%',
  ]
  const quote = (v) => '"' + String(v ?? '').replaceAll('"', '""') + '"'
  const dataRows = (rows || []).map((r) =>
    columns.map((k) => {
      if (k === 'as_of') return asOf
      if (k === 'method') return method?.name || method?.id || ''
      if (k === 'has_slip') return r.has_slip ? '是' : '否'
      if (k === 'cond_labels') return (r.cond_labels || []).join('、')
      return r[k]
    }),
  )
  return [labels, ...dataRows].map((row) => row.map(quote).join(',')).join('\r\n')
}

export function filterForwardRows(rows, { engine = 'all', sample = 'all', status = 'all' } = {}) {
  return (rows || []).filter((r) => {
    if (engine !== 'all' && r.engine !== engine) return false
    if (sample === 'genuine' && !r.genuine) return false
    if (sample === 'buy' && r.action !== 'buy') return false
    if (status !== 'all' && r.status !== status) return false
    return true
  })
}
