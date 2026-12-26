/** 「強哥雙策略」獨立新股觀察名單的格式化、視角切換與 CSV 匯出輔助函式。 */

export function selectNewMethod(watchlist, methodId) {
  const methods = watchlist?.methods || []
  if (!methods.length) return null
  return methods.find((m) => m.id === methodId) || methods.find((m) => m.id === watchlist?.default_method) || methods[0]
}

export function visibleNewRows(method, topN = 10) {
  const rows = method?.rows || []
  const n = Number(topN) > 0 ? Number(topN) : rows.length
  return rows.slice(0, n)
}

export function fmtPrice(v) {
  return v == null ? '—' : Number(v).toLocaleString('zh-TW', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
}

export function fmtRank(v) {
  return v == null ? '—' : Number(v).toFixed(1)
}

export function fmtSignedPct(v) {
  if (v == null) return '—'
  const n = Number(v)
  return `${n >= 0 ? '+' : ''}${n.toFixed(1)}%`
}

export function fmtPlainPct(v) {
  return v == null ? '—' : `${Number(v).toFixed(1)}%`
}

export function fmtVolRatio(v) {
  return v == null ? '—' : `${Number(v).toFixed(2)}x`
}

export function fmtTurnoverM(amtM) {
  if (amtM == null) return '—'
  const n = Number(amtM)
  if (n >= 100) return `${(n / 100).toFixed(1)} 億`
  return `${Math.round(n * 100).toLocaleString('zh-TW')} 萬`
}

export function fmtHigh60Gap(pct) {
  if (pct == null) return '—'
  const n = Number(pct)
  return n >= 0 ? `突破 +${n.toFixed(1)}%` : `${n.toFixed(1)}%`
}

export function buildNewWatchlistCsv(asOf, method, rows) {
  const columns = [
    'as_of', 'method', 'rank', 'stock', 'name', 'sector', 'close', 'score_pct',
    'amt20_m', 'amt_rank', 'r20_pct', 'r20_rank', 'r5_pct', 'r5_rank',
    'peer5_pct', 'peer5_rank', 'to_high60_pct', 'high60_rank',
    'close_pos_pct', 'close_pos_rank', 'vol_ratio', 'vol_rank',
  ]
  const labels = [
    '訊號日', '觀察視角', '新股順位', '代號', '名稱', '產業', '還原收盤', '綜合百分位',
    '20日均額(百萬)', '均額PR', '近20日漲幅%', '月強度PR', '近5日漲幅%', '週強度PR',
    '5日同業超額%', '同業超額PR', '距60日前高%', '接近前高PR',
    '當日收盤位置%', '收盤位置PR', '當日量比(倍)', '量比PR',
  ]
  const quote = (v) => '"' + String(v ?? '').replaceAll('"', '""') + '"'
  const dataRows = (rows || []).map((r) =>
    columns.map((k) => {
      if (k === 'as_of') return asOf
      if (k === 'method') return method?.name || method?.id || ''
      return r[k]
    }),
  )
  return [labels, ...dataRows].map((row) => row.map(quote).join(',')).join('\r\n')
}
